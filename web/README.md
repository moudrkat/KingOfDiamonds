# King of ♦ Diamonds — browser edition

Static, dependency-free web app: the Alice in Borderland beauty-contest death game,
played by the five manga characters — with the actual game theory animated live.
No server, no API key. Open `index.html` and play.

```bash
cd web && python3 -m http.server 8763   # then http://localhost:8763
```

(A server is needed only because ES modules don't load from `file://`.)

## Player brains

| Mode | What runs | Cost |
|---|---|---|
| **Math bots** | Persona policies over the math core's candidate menu | nothing, instant |
| **Tiny LLM** | WebLLM (WebGPU) — Qwen2.5 0.5B/1.5B, Llama 3.2 1B, SmolLM2 1.7B, downloaded once into browser cache | one download, then offline |
| **Remote vLLM** | Any OpenAI-compatible endpoint; optional per-request activation steering | your GPU box |

The key architectural trick: **the model never does arithmetic.** `mathcore.js` builds a
menu of 4–6 candidate numbers per turn (level-k rungs, the exact best response
mS/(n−m), the scan optimum, anti-duplicate offsets, outlier drags, primes, the 0/100
trap plays), each with a rationale and Monte-Carlo win probability. The persona — bot
or LLM — only *chooses from the menu in character*. That's why a 0.5B model plays
credibly: strategy is computed, psychology is generated.

## The math, animated

- **Convergence** — everyone's picks + the target vs the 50·0.8ⁿ prophecy curve.
- **The Contraction** — cobweb diagram of f(x) = 0.8x; theory staircase draws itself,
  actual play spirals in red toward the fixed point at 0.
- **Reasoning Depth** — k̂ = ln(pick/anchor)/ln(0.8) per player per round: a live
  gauge of how many ladder steps each mind took (∞ = picked the fixed point,
  −∞ = the 100-counter leap).
- **Where Theory Says It's Safe** — the symmetric mixed equilibrium of the *current*
  roster + rules, approximated by smoothed fictitious play and animated as it
  converges. Watch duplicate-invalidation smear the all-zeros equilibrium apart.
- **The Cycle** — with two players, lower always wins (|0.6a−0.4b| < |0.6b−0.4a| ⟺ a<b),
  so both race to 0 — until the zero-hundred counter makes the endgame
  rock-paper-scissors: 0 beats 1, 1 beats 100, 100 beats 0. No pure equilibrium.
  The triangle animates, and the fired edge flashes each duel round.

**Final Duel mode** starts you against Chishiya with all three rules live — the
fastest road to watching 100 beat 0.

## Steering IN THE BROWSER (experimental — and real)

The **Steered ONNX** brain runs a surgery-patched Qwen2.5-0.5B on raw
onnxruntime-web/WebGPU. `steering/patch_onnx.py` grafts a `steer` input
[24 layers × 896] onto the graph — added to the residual stream at every layer —
so each request injects `coefficient × vector` into the model's activations.
Verified: zero-steer is bit-identical to the original model; at high coefficients
the output visibly disintegrates. When a character is eliminated, the death line
is generated **MEGASTEERED** (2.5× the ceiling) — the model is destroyed by the
same mechanism that killed the character.

**Naming honesty**: what's injected is a *contrast-derived perturbation
direction* (calm-vs-panic mean difference, `steering/extract_stress_vector.py`,
GPU box required). The game calls it "stress" for drama; whether the direction
functions like stress rather than generic perturbation is an open empirical
question — see `steering/SCIENCE.md` for the experiment design and the
random-direction control that addresses it. **`lab.html`** is the in-browser
dose–response lab: coefficient sweep, implied-depth/regret/parse-rate curves,
JSON export.

Setup: download `onnx/model_q4f16.onnx` from onnx-community/Qwen2.5-0.5B-Instruct
into `models/`, run `python steering/patch_onnx.py --model models/model_q4f16.onnx
--out models/model_q4f16_steer.onnx --verify` (CPU, seconds), cast the vector on
your GPU box. Without a vector file the runtime uses a seeded random direction —
which doubles as the experiment's control condition.

## Stress steering (remote mode)

Each card shows a **stress meter** (score sliding toward the elimination threshold).
In remote mode with steering enabled, that stress value scales an activation-steering
coefficient sent with every request:

```json
{ "steering": { "vector": "stress", "coefficient": 6.4 } }
```

The character stays *prompted*; the stress is *steered* — the model is physically
pushed along a stress direction as the acid gets closer, and the depth gauge shows
whether its reasoning degrades. Requires a vLLM with a steering plugin (aorus setup);
pair with brainscope to watch the internals live.

## Deploy free

**Hugging Face Space (static)** — create a Space with SDK `static`, copy the
contents of `web/` into it, and add this frontmatter to the Space's `README.md`:

```yaml
---
title: King of Diamonds
emoji: ♦️
colorFrom: red
colorTo: gray
sdk: static
pinned: false
---
```

**GitHub Pages** — `git subtree push --prefix web origin gh-pages`, then enable
Pages on the `gh-pages` branch.

Both work with WebLLM (WebGPU needs no cross-origin isolation headers).

## Files

```
web/
├── index.html        # layout + setup screen
├── css/style.css     # dark cinematic theme, all animations
└── js/
    ├── engine.js     # pure port of game/{resolver,rules,engine}.py
    ├── mathcore.js   # level-k, implied depth, best-response scan, candidate
    │                 # menu, EquilibriumSim (fictitious play), endgame theorem
    ├── personas.js   # 5 characters: menu policies + dialogue banks + LLM prompts
    ├── llm.js        # TinyLLM (WebLLM), RemoteLLM (OpenAI-compatible + steering)
    ├── viz.js        # the five animated charts
    ├── ui.js         # cards, reveals, bubbles, history table
    └── main.js       # session orchestration, the cinematic round loop
```
