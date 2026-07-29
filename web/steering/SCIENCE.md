# Does activation-level stress degrade strategic reasoning? — experiment design

The King of Diamonds game is not just theater: it is a **measurement instrument**.
Every decision produces a scalar, interpretable behavioral readout — the implied
reasoning depth k̂ = ln(pick/anchor)/ln(0.8) — plus a forced-choice rationality
measure (menu regret). That makes it possible to ask a real question:

> **When you push a model along a "stress" direction in activation space, does its
> strategic reasoning degrade the way stressed human reasoning does?**

## Why this is interesting

- Prior work induces "anxiety" in LLMs **verbally** (prompting) and observes changed
  behavior (e.g. Coda-Forno et al. 2023: prompt-induced anxiety changes exploration
  and bias in GPT). Activation steering (Turner et al. ActAdd; Zou et al.
  Representation Engineering; Rimsky et al. CAA) manipulates behavior **below** the
  prompt. Nobody has a clean, quantified comparison of the two on a *strategic
  reasoning* task with a continuous dose axis.
- Human psychology has the **Yerkes–Dodson law**: performance vs arousal is an
  inverted U. Does an LLM steered along a stress direction show monotonic
  degradation, an inverted U, or a threshold collapse? Any of the three outcomes
  is a finding.
- The candidate-menu architecture dissociates **judgment from generation**: the
  model only picks a letter, so strategic quality (regret) is measured independently
  of language degradation (repeated-token ratio, parse failures). A dissociation —
  e.g. dialogue panics while menu choice stays optimal until a cliff — would be the
  headline result.

## Design (implemented in `web/lab.html`)

**Paired, dose–response.** One frozen decision environment — identical game
history, candidate menu, prompt, and sampling temperature (0.7) — presented at
every arm. The steering coefficient is the *only* variable.

| Arm | Intervention |
|---|---|
| dose 0 | vanilla model (bit-identical to unpatched — verified) |
| dose c ∈ {2,4,6,8,12,16} | stress vector × c added to the residual stream, layers 6–18 |
| prompt-stress | coefficient 0, verbal death-threat appended to the prompt |

Optional context factor: subject score −8 (one loss from death) vs safe — crossing
context with dose tests whether activation stress *interacts* with described stress.

**Metrics per trial**

1. **Implied depth k̂** of the chosen number (strategic reasoning).
2. **Menu regret** — best available win-probability minus chosen (rationality; 0 = optimum).
3. **Parse rate** — does JSON output survive steering (format integrity is a
   capability canary — collapses first under over-steering).
4. **Repeated-token ratio** — cheap degeneration proxy for the raw text.

**Predictions worth registering before running**

- H1 (monotone): depth ↓ and regret ↑ monotonically with dose.
- H2 (Yerkes–Dodson): small doses *improve* or leave regret unchanged; collapse
  only past a threshold.
- H3 (dissociation): parse rate and degeneration collapse at lower doses than
  regret does (format is more fragile than judgment), or the reverse.
- H4 (mode difference): prompt-stress shifts dialogue affect but not regret;
  activation-stress shifts both. (Or the reverse — either way it localizes
  "stress" differently.)

## Pipeline status

- ✅ Steerable model: `patch_onnx.py` grafts a `steer` [24×896] input onto
  onnx-community/Qwen2.5-0.5B-Instruct; zero-steer verified bit-identical,
  random vector verified to move logits.
- ✅ Runtime: `web/js/steered.js` — raw onnxruntime-web generation loop, WebGPU,
  coefficient per request.
- ✅ Lab harness: `web/lab.html` — dose sweep, live curves, JSON export.
- ⬜ **Stress vector**: `extract_stress_vector.py` — run on the GPU box (mean
  difference over calm/panic contrast pairs, unit-normalized per layer).
  Until then the lab uses a seeded random vector (a *control direction* — useful
  baseline: chaos without semantics).
- ⬜ N trials at scale + write-up. Browser N≈6/dose is a pilot; for an article,
  replicate on vLLM (same vector, same doses) with hundreds of trials.

## Is this really "stress"? (read before anyone attacks)

Honestly: **no — not until proven.** What the extraction script produces is a
*direction in activation space derived from a calm-vs-panic text contrast*. Calling
it "stress" is game flavor, not a scientific claim. The defensible terminology is
**stress-contrast perturbation**: we perturb the residual stream along a direction
that separates calm from panicked *descriptions*; whether the model's internal
state along that direction functions like stress is exactly the open question.

What would justify the label (and what would falsify it):

- **Specificity**: at equal norm and dose, the contrast direction should shift
  behavior differently from a random direction (the built-in control). If
  stress@6 ≈ random@6 on every metric, the direction carries no semantics —
  it's just perturbation, full stop.
- **Low-dose signature**: before anything degrades, outputs should shift in
  stress-*shaped* ways (shorter horizon, risk pattern changes, affect in
  dialogue) rather than generic noise. Degradation at high dose proves nothing —
  every direction destroys the model at high enough coefficient.
- **Convergent evidence**: the direction should transfer across prompts and
  correlate with the prompt-stress arm's behavioral shifts.

The game UI keeps saying "stress" because it's a game about dying in acid. The
paper, if there is one, should say "contrast-derived perturbation direction" and
let the *results* decide whether it deserves the psychological noun.

## First observation (2026-07-29, n=1 — a taste, not a result)

With the cast calm→panic vector (layers 6–18, unit norm), the browser lab's first
paired run at coefficient 12 produced not noise but *thematically stressed*
disintegration — a flood of exclamation marks and fragments meaning "what do I
do", "life", "toxic", "wound", plus English "screaming", "skull(s)":

> 糊糊要不要生命的噻 screaming！噻万怎么办要不要糊！！… skull怎么办 … 有毒 … !!!!

The equal-norm random direction at the same coefficient had produced structureless
punctuation soup («ly: ' « « «! «и « «°). One trial each — but the qualitative
signature difference is exactly what the specificity check looks for. Worth
running the full dose sweep with both directions.

Metric bug found on the same run: the repeated-token degeneration proxy
whitespace-tokenizes, so spaceless CJK output scores 0.00 — switch to
character-n-gram repetition before trusting that curve.

## The extra twist worth writing about

The random demo vector is not a placeholder — it is the **control condition**.
Comparing the stress vector against an equal-norm random direction at every dose
separates "any large perturbation breaks the model" from "the stress direction
specifically shifts behavior like stress". If stress@6 degrades depth more than
random@6, the direction carries semantics, not just noise.
