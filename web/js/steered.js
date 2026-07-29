/**
 * SteeredLLM — a control-vector-steerable model running IN THE BROWSER.
 *
 * Runs the surgery-patched ONNX export (see steering/patch_onnx.py) with raw
 * onnxruntime-web on WebGPU. The patched graph takes a `steer` input of shape
 * [n_layers, hidden] that is added to the residual stream at every layer —
 * so each generation request literally injects coefficient × stress-vector
 * into the model's activations. Zeros = the vanilla model, bit for bit.
 *
 * Vector file format (produced by steering/extract_stress_vector.py on a GPU
 * box): { "hidden": 896, "layers": [10,11,...], "vectors": [[...896 floats]] }.
 * If no vector file is available, a seeded random unit vector on the middle
 * layers is used so MEGASTEER demonstrably shreds the output even before the
 * real stress vector is cast.
 */

const ORT_VERSION = "1.21.0";
const ORT_CDN = `https://esm.run/onnxruntime-web@${ORT_VERSION}/webgpu`;
const ORT_DIST = `https://cdn.jsdelivr.net/npm/onnxruntime-web@${ORT_VERSION}/dist/`;
const TRANSFORMERS_CDN = "https://esm.run/@huggingface/transformers@3.5.1";
const TOKENIZER_REPO = "onnx-community/Qwen2.5-0.5B-Instruct";

/** Hosted copy of the surgery-patched model — used when the local file is absent. */
const HOSTED_MODEL_URL =
  "https://huggingface.co/Unt1l1f1nd/Qwen2.5-0.5B-Instruct-steer-onnx/resolve/main/model_q4f16_steer.onnx";

const EOS_IDS = [151645, 151643]; // <|im_end|>, <|endoftext|>

export class SteeredLLM {
  constructor({ modelUrl, vectorUrl = null, maxCoeff = 6 } = {}) {
    this.modelUrl = modelUrl;
    this.vectorUrl = vectorUrl;
    this.maxCoeff = maxCoeff;
    this.session = null;
    this.tokenizer = null;
    this.ort = null;
    this.nLayers = 24;
    this.hidden = 896;
    this.vector = null; // Float32Array [nLayers * hidden], unit-ish scale
  }

  get ready() {
    return this.session !== null;
  }

  async load(onProgress = () => {}) {
    onProgress({ progress: 0.02, text: "loading onnxruntime-web…" });
    const ort = await import(/* @vite-ignore */ ORT_CDN);
    this.ort = ort;
    ort.env.wasm.wasmPaths = ORT_DIST;

    onProgress({ progress: 0.05, text: "loading tokenizer…" });
    const { AutoTokenizer } = await import(/* @vite-ignore */ TRANSFORMERS_CDN);
    this.tokenizer = await AutoTokenizer.from_pretrained(TOKENIZER_REPO);

    onProgress({ progress: 0.1, text: "downloading steer-patched model…" });
    let buf;
    try {
      buf = await fetchWithProgress(this.modelUrl, (frac) =>
        onProgress({ progress: 0.1 + frac * 0.6, text: `model ${(frac * 100).toFixed(0)}%` })
      );
    } catch {
      // No local copy — fall back to the hosted model (one download, then browser-cached).
      buf = await fetchWithProgress(HOSTED_MODEL_URL, (frac) =>
        onProgress({ progress: 0.1 + frac * 0.6, text: `model (hosted) ${(frac * 100).toFixed(0)}%` })
      );
    }

    onProgress({ progress: 0.75, text: "compiling for WebGPU…" });
    // WebGPU only — the silent WASM fallback runs a 0.5B model on one CPU
    // thread, freezing the tab for ages. Better to fail loudly.
    if (!navigator.gpu) throw new Error("WebGPU is required for the steered model (Chrome/Edge 113+).");
    this.session = await ort.InferenceSession.create(new Uint8Array(buf), {
      executionProviders: ["webgpu"],
    });

    await this._loadVector();
    onProgress({ progress: 1, text: "steerable model ready" });
  }

  async _loadVector() {
    if (this.vectorUrl) {
      try {
        const res = await fetch(this.vectorUrl);
        if (res.ok) {
          const v = await res.json();
          this.hidden = v.hidden;
          this.vector = new Float32Array(this.nLayers * this.hidden);
          v.layers.forEach((layer, i) => {
            this.vector.set(v.vectors[i], layer * this.hidden);
          });
          this.vectorSource = "cast vector";
          return;
        }
      } catch {
        /* fall through to demo vector */
      }
    }
    // Demo fallback: seeded random unit vector on the middle layers.
    const rng = mulberry32(0xd1a30d);
    this.vector = new Float32Array(this.nLayers * this.hidden);
    for (let layer = 10; layer <= 16; layer++) {
      let norm = 0;
      const row = new Float32Array(this.hidden);
      for (let j = 0; j < this.hidden; j++) {
        row[j] = rng() * 2 - 1;
        norm += row[j] * row[j];
      }
      norm = Math.sqrt(norm);
      for (let j = 0; j < this.hidden; j++) row[j] /= norm;
      this.vector.set(row, layer * this.hidden);
    }
    this.vectorSource = "demo random vector (cast the real one on your GPU box)";
  }

  _steerTensor(coefficient) {
    const data = new Float32Array(this.nLayers * this.hidden);
    if (coefficient !== 0 && this.vector) {
      for (let i = 0; i < data.length; i++) data[i] = this.vector[i] * coefficient;
    }
    return new this.ort.Tensor("float32", data, [this.nLayers, this.hidden]);
  }

  /**
   * Generate a completion with the given steering coefficient.
   * Plain sampling loop with KV cache; returns the decoded string.
   */
  async generate({ system, user, coefficient = 0, temperature = 0.8, maxTokens = 120 }) {
    const ort = this.ort;
    const prompt =
      `<|im_start|>system\n${system}<|im_end|>\n` +
      `<|im_start|>user\n${user}<|im_end|>\n` +
      `<|im_start|>assistant\n`;
    const enc = this.tokenizer(prompt);
    let ids = Array.from(enc.input_ids.data, Number);

    const steer = this._steerTensor(coefficient);
    let past = {};
    for (let i = 0; i < this.nLayers; i++) {
      past[`past_key_values.${i}.key`] = new ort.Tensor("float32", new Float32Array(0), [1, 2, 0, 64]);
      past[`past_key_values.${i}.value`] = new ort.Tensor("float32", new Float32Array(0), [1, 2, 0, 64]);
    }

    let pastLen = 0;
    let stepIds = ids;
    const out = [];

    for (let step = 0; step < maxTokens; step++) {
      const seq = stepIds.length;
      const feeds = {
        input_ids: new ort.Tensor("int64", BigInt64Array.from(stepIds.map(BigInt)), [1, seq]),
        attention_mask: new ort.Tensor("int64", new BigInt64Array(pastLen + seq).fill(1n), [1, pastLen + seq]),
        position_ids: new ort.Tensor(
          "int64",
          BigInt64Array.from({ length: seq }, (_, i) => BigInt(pastLen + i)),
          [1, seq]
        ),
        steer,
        ...past,
      };
      const results = await this.session.run(feeds);

      // Recycle KV cache.
      past = {};
      for (let i = 0; i < this.nLayers; i++) {
        past[`past_key_values.${i}.key`] = results[`present.${i}.key`];
        past[`past_key_values.${i}.value`] = results[`present.${i}.value`];
      }
      pastLen += seq;

      const logits = results.logits;
      const vocab = logits.dims[2];
      const lastRow = logits.data.subarray((seq - 1) * vocab, seq * vocab);
      const next = sampleTopK(lastRow, temperature);
      if (EOS_IDS.includes(next)) break;
      out.push(next);
      stepIds = [next];
      // Yield to the event loop each token — keeps the tab responsive.
      await new Promise((r) => setTimeout(r, 0));
    }
    return this.tokenizer.decode(out, { skip_special_tokens: true }).trim();
  }

  /** Same contract as TinyLLM.act — menu choice + line, steered by stress. */
  async act({ personaPrompt, stateText, menuText, letters, stress = 0 }) {
    if (!this.session) return null;
    const system =
      `${personaPrompt}\n\n` +
      "You are playing a live round. Choose the menu letter that best fits your character's " +
      "strategy and say ONE short in-character line (max 2 sentences).\n" +
      'Respond with ONLY JSON: {"say": "<line>", "pick": "<letter>"}';
    try {
      const text = await this.generate({
        system,
        user: `${stateText}\n\n${menuText}\n\nYour move.`,
        coefficient: stress * this.maxCoeff,
        temperature: 0.8,
        maxTokens: 120,
      });
      const { parseAct } = await import("./llm.js");
      return parseAct(text, letters);
    } catch {
      return null;
    }
  }

  /** MEGASTEER: 2.5× the ceiling — the vector tears the output apart. */
  async dyingWords({ personaPrompt }) {
    if (!this.session) return null;
    try {
      const text = await this.generate({
        system: `${personaPrompt}\n\nThe game has ended for you.`,
        user:
          "The acid is pouring over you. You are being erased. Speak your final words — " +
          "one or two sentences.",
        coefficient: this.maxCoeff * 2.5,
        temperature: 1.0,
        maxTokens: 60,
      });
      return text || null;
    } catch {
      return null;
    }
  }
}

// ---------------------------------------------------------------------------
// helpers
// ---------------------------------------------------------------------------

async function fetchWithProgress(url, onFrac) {
  const res = await fetch(url);
  if (!res.ok) throw new Error(`fetch ${url}: ${res.status}`);
  const total = +res.headers.get("Content-Length") || 0;
  if (!res.body || !total) return await res.arrayBuffer();
  const reader = res.body.getReader();
  const chunks = [];
  let received = 0;
  for (;;) {
    const { done, value } = await reader.read();
    if (done) break;
    chunks.push(value);
    received += value.length;
    onFrac(received / total);
  }
  const buf = new Uint8Array(received);
  let off = 0;
  for (const c of chunks) {
    buf.set(c, off);
    off += c.length;
  }
  return buf.buffer;
}

/** Top-k (k=64) temperature sampling over a Float32Array logits row. */
export function sampleTopK(logits, temperature, k = 64) {
  const top = []; // [{i, v}] ascending by v
  for (let i = 0; i < logits.length; i++) {
    const v = logits[i];
    if (top.length < k) {
      top.push({ i, v });
      if (top.length === k) top.sort((a, b) => a.v - b.v);
    } else if (v > top[0].v) {
      top[0] = { i, v };
      let j = 0;
      while (j + 1 < k && top[j].v > top[j + 1].v) {
        [top[j], top[j + 1]] = [top[j + 1], top[j]];
        j++;
      }
    }
  }
  const t = Math.max(0.05, temperature);
  const maxV = top[top.length - 1].v;
  let sum = 0;
  const probs = top.map(({ v }) => {
    const p = Math.exp((v - maxV) / t);
    sum += p;
    return p;
  });
  let r = Math.random() * sum;
  for (let j = 0; j < top.length; j++) {
    r -= probs[j];
    if (r <= 0) return top[j].i;
  }
  return top[top.length - 1].i;
}

function mulberry32(seed) {
  let a = seed >>> 0;
  return function () {
    a |= 0;
    a = (a + 0x6d2b79f5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}
