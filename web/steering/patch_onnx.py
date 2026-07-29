"""
ONNX graph surgery: make a decoder-only transformer steerable in the browser.

Adds a `steer` input of shape [num_layers, hidden] to the graph. For every
transformer layer i, the layer's final residual add (`/model/layers.{i}/Add_1`)
gets an extra `+ steer[i]` — i.e. a control vector injected into the residual
stream, with the coefficient folded into the vector by the caller at runtime.
Feeding zeros reproduces the original model bit-for-bit.

Usage:
    python patch_onnx.py --model ../models/model_q4f16.onnx \
                         --out   ../models/model_q4f16_steer.onnx --verify

Tested against onnx-community/Qwen2.5-0.5B-Instruct (24 layers, hidden 896,
fp32 activations). Works on any optimum-style export with the same node naming.
"""

import argparse
import re

import numpy as np
import onnx
from onnx import TensorProto, helper


def find_layer_outputs(graph: onnx.GraphProto) -> dict[int, onnx.NodeProto]:
    """Map layer index -> the layer's final residual Add node (`Add_1`)."""
    pattern = re.compile(r"^/model/layers\.(\d+)/Add_1$")
    layers = {}
    for node in graph.node:
        m = pattern.match(node.name)
        if m and node.op_type == "Add":
            layers[int(m.group(1))] = node
    return layers


def residual_value_info(model: onnx.ModelProto) -> tuple[int, int]:
    """(hidden_size, elem_type) of the layer-output residual tensors."""
    pattern = re.compile(r"^/model/layers\.\d+/Add_1_output_0$")
    for vi in model.graph.value_info:
        if pattern.match(vi.name):
            t = vi.type.tensor_type
            dims = [d.dim_value for d in t.shape.dim]
            if dims and dims[-1] > 0:
                return dims[-1], t.elem_type
    raise SystemExit("Could not infer hidden size/type — pass --hidden explicitly.")


def patch(model_path: str, out_path: str, hidden: int | None) -> tuple[int, int]:
    model = onnx.load(model_path)
    graph = model.graph

    layer_adds = find_layer_outputs(graph)
    if not layer_adds:
        raise SystemExit("No /model/layers.N/Add_1 nodes found — different export style?")
    n_layers = max(layer_adds) + 1
    inferred_hidden, elem_type = residual_value_info(model)
    if hidden is None:
        hidden = inferred_hidden

    # New graph input: steer [n_layers, hidden], fp32. Zeros = vanilla model.
    steer_input = helper.make_tensor_value_info("steer", TensorProto.FLOAT, [n_layers, hidden])
    graph.input.append(steer_input)

    new_nodes = []
    for i, add_node in sorted(layer_adds.items()):
        orig_output = add_node.output[0]
        pre_steer = f"{orig_output}_pre_steer"
        add_node.output[0] = pre_steer

        idx_init = helper.make_tensor(f"steer_idx_{i}", TensorProto.INT64, [], [i])
        graph.initializer.append(idx_init)

        gather = helper.make_node(
            "Gather",
            inputs=["steer", f"steer_idx_{i}"],
            outputs=[f"steer_row_{i}"],
            name=f"/steer/Gather_{i}",
            axis=0,
        )
        chain = [gather]
        row_name = f"steer_row_{i}"
        if elem_type != TensorProto.FLOAT:
            # Residual stream is fp16 in q4f16 exports — cast the fp32 input row.
            chain.append(
                helper.make_node(
                    "Cast",
                    inputs=[row_name],
                    outputs=[f"{row_name}_cast"],
                    name=f"/steer/Cast_{i}",
                    to=elem_type,
                )
            )
            row_name = f"{row_name}_cast"
        chain.append(
            helper.make_node(
                "Add",
                inputs=[pre_steer, row_name],
                outputs=[orig_output],
                name=f"/steer/Add_{i}",
            )
        )
        new_nodes.append((add_node, chain))

    # Insert each chain right after its layer's Add_1 to keep topological order.
    node_list = list(graph.node)
    for add_node, chain in new_nodes:
        pos = node_list.index(add_node)
        for offset, n in enumerate(chain):
            node_list.insert(pos + 1 + offset, n)
    del graph.node[:]
    graph.node.extend(node_list)

    onnx.checker.check_model(model, full_check=False)
    onnx.save(model, out_path)
    return n_layers, hidden


def verify(orig_path: str, patched_path: str, n_layers: int, hidden: int) -> None:
    import onnxruntime as ort

    def make_feed(steer: np.ndarray | None):
        seq = 4
        feed = {
            "input_ids": np.array([[1, 15, 25, 35]], dtype=np.int64),
            "attention_mask": np.ones((1, seq), dtype=np.int64),
            "position_ids": np.arange(seq, dtype=np.int64)[None, :],
        }
        for i in range(n_layers):
            feed[f"past_key_values.{i}.key"] = np.zeros((1, 2, 0, 64), dtype=np.float32)
            feed[f"past_key_values.{i}.value"] = np.zeros((1, 2, 0, 64), dtype=np.float32)
        if steer is not None:
            feed["steer"] = steer
        return feed

    so = ort.SessionOptions()
    so.log_severity_level = 3
    orig = ort.InferenceSession(orig_path, so, providers=["CPUExecutionProvider"])
    patched = ort.InferenceSession(patched_path, so, providers=["CPUExecutionProvider"])

    ref = orig.run(["logits"], make_feed(None))[0]
    zero = patched.run(["logits"], make_feed(np.zeros((n_layers, hidden), dtype=np.float32)))[0]
    diff = np.abs(ref - zero).max()
    print(f"zero-steer max |Δlogit| vs original: {diff:.2e}  {'OK' if diff < 1e-4 else 'MISMATCH!'}")

    rng = np.random.default_rng(7)
    vec = np.zeros((n_layers, hidden), dtype=np.float32)
    vec[n_layers // 2] = rng.standard_normal(hidden).astype(np.float32) * 4.0
    steered = patched.run(["logits"], make_feed(vec))[0]
    sdiff = np.abs(ref - steered).max()
    print(f"random-steer max |Δlogit|: {sdiff:.3f}  {'OK (moved)' if sdiff > 0.01 else 'NO EFFECT!'}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--hidden", type=int, default=None)
    ap.add_argument("--verify", action="store_true")
    args = ap.parse_args()

    n_layers, hidden = patch(args.model, args.out, args.hidden)
    print(f"patched {n_layers} layers, hidden {hidden} → {args.out}")
    if args.verify:
        verify(args.model, args.out, n_layers, hidden)
