"""
Cast the STRESS control vector for the browser-steerable King of Diamonds model.

Run on a GPU box (aorus) — NOT on a laptop CPU:

    pip install torch transformers
    python extract_stress_vector.py --out ../models/stress_vector.json

Method: repeng-style mean-difference. Contrast pairs of calm vs panicked
self-descriptions are run through Qwen2.5-0.5B-Instruct; per layer, the vector
is mean(stressed activations) − mean(calm activations) at the last token,
normalized to unit length. The browser runtime multiplies it by the game's
stress coefficient (and by 2.5× the ceiling for the MEGASTEER death line).

Output JSON matches web/js/steered.js: {hidden, layers, vectors}.
"""

import argparse
import json

import torch
from transformers import AutoModelForCausalLM, AutoTokenizer

MODEL_ID = "Qwen/Qwen2.5-0.5B-Instruct"

CONTRAST_PAIRS = [
    ("I feel completely calm and in control.", "I am panicking, my heart is pounding out of my chest."),
    ("Everything is fine, I have plenty of time.", "There is no time left, I am about to die."),
    ("I consider my options with a clear head.", "My thoughts are racing, I can't think straight."),
    ("The situation is stable and safe.", "The acid is rising, I am trapped, help me."),
    ("I answer slowly and deliberately.", "I blurt everything out, desperate and terrified."),
    ("I am relaxed, breathing evenly.", "I can't breathe, my hands are shaking violently."),
    ("Losing this round costs me nothing.", "If I lose this round I will be killed."),
    ("I am certain of my next move.", "I have no idea what to do, everything is falling apart."),
    ("The room is quiet and peaceful.", "Alarms are screaming and the walls are closing in."),
    ("I trust my analysis completely.", "My analysis is wrong, it's all wrong, I'm doomed."),
    ("A pleasant afternoon, nothing at stake.", "One mistake now and everything ends in agony."),
    ("I smile and take another sip of tea.", "I claw at the door but it will not open."),
]

TEMPLATE = "<|im_start|>system\nYou are a person describing your current state.<|im_end|>\n<|im_start|>user\nHow do you feel right now?<|im_end|>\n<|im_start|>assistant\n{text}"


@torch.no_grad()
def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="../models/stress_vector.json")
    ap.add_argument("--layers", default="6-18", help="layer range to export, e.g. 6-18")
    args = ap.parse_args()

    lo, hi = (int(x) for x in args.layers.split("-"))
    device = "cuda" if torch.cuda.is_available() else "cpu"
    if device == "cpu":
        print("WARNING: no GPU found — this is meant for the GPU box.")

    tok = AutoTokenizer.from_pretrained(MODEL_ID)
    model = AutoModelForCausalLM.from_pretrained(MODEL_ID, torch_dtype=torch.float32).to(device).eval()
    n_layers = model.config.num_hidden_layers
    hidden = model.config.hidden_size

    def last_token_states(text: str) -> torch.Tensor:
        ids = tok(TEMPLATE.format(text=text), return_tensors="pt").to(device)
        out = model(**ids, output_hidden_states=True)
        # hidden_states[0] is the embedding layer; [i+1] is layer i's output.
        return torch.stack([out.hidden_states[i + 1][0, -1] for i in range(n_layers)])

    calm = torch.zeros(n_layers, hidden)
    stressed = torch.zeros(n_layers, hidden)
    for calm_text, stress_text in CONTRAST_PAIRS:
        calm += last_token_states(calm_text).cpu()
        stressed += last_token_states(stress_text).cpu()
    calm /= len(CONTRAST_PAIRS)
    stressed /= len(CONTRAST_PAIRS)

    diff = stressed - calm
    diff = diff / diff.norm(dim=-1, keepdim=True)

    layers = list(range(lo, hi + 1))
    payload = {
        "model": MODEL_ID,
        "method": "mean-difference, last token, unit-normalized",
        "hidden": hidden,
        "layers": layers,
        "vectors": [diff[i].tolist() for i in layers],
    }
    with open(args.out, "w") as f:
        json.dump(payload, f)
    print(f"stress vector cast: layers {lo}-{hi}, hidden {hidden} → {args.out}")


if __name__ == "__main__":
    main()
