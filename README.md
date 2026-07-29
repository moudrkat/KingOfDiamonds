# King of Diamonds - "Beauty Contest" / "Balance Scale"

A recreation of the King of Diamonds game from **Alice in Borderland**, where LLM-powered players compete against each other in a deadly game of recursive strategic thinking.

**Try it live:** [kingofdiamonds.streamlit.app](https://kingofdiamonds.streamlit.app) (bring your own API key)

![the live app: game rules and the five character diamonds](assets/app-screenshot.png)

Each player is an LLM roleplaying as one of the actual characters from the manga — Kuzuryu, Chishiya, Daimon, Yashige, and Asuma — complete with in-character dialogue every round.

<p>
  <img src="assets/characters/kuzuryu.png" alt="Kuzuryu" width="90"/>
  <img src="assets/characters/chishiya.png" alt="Chishiya" width="90"/>
  <img src="assets/characters/daimon.png" alt="Daimon" width="90"/>
  <img src="assets/characters/yashige.png" alt="Yashige" width="90"/>
  <img src="assets/characters/asuma.png" alt="Asuma" width="90"/>
  <img src="assets/characters/you.png" alt="You" width="90"/>
</p>

> "We devote our intelligences to anticipating what average opinion expects the average opinion to be." - John Maynard Keynes

---

## ♦ Browser edition (new)

**Play it now: [unt1l1f1nd-king-of-diamonds.static.hf.space](https://unt1l1f1nd-king-of-diamonds.static.hf.space)** — no install, no API key.

`web/` contains a zero-dependency static web app: the same game played by tiny
in-browser models (WebLLM/WebGPU, no API key) or instant math bots, with the game
theory **animated live** — the 0.8x cobweb contraction, per-player implied reasoning
depth (k̂ = ln(pick/anchor)/ln(0.8)), a fictitious-play mixed equilibrium strip, and
the endgame rock-paper-scissors cycle where 100 beats 0. Includes a **Final Duel vs
Chishiya** mode with all rules live:

![Final Duel: Chishiya counters 0 with 100](assets/web-duel.jpg)

It also does **activation steering in the browser**: `web/steering/patch_onnx.py`
grafts a steering input onto an ONNX export of Qwen2.5-0.5B (zero input verified
bit-identical), `web/js/steered.js` runs it on WebGPU and injects a contrast-derived
"stress" direction whose strength is wired to the game state — characters get
pushed harder as they approach elimination, and final words on elimination are
generated far past the coefficient where coherent output survives. `web/lab.html`
is a dose–response harness for the honest version of that question (is it stress,
or just a perturbation? there's an equal-norm random control). See
[`web/steering/SCIENCE.md`](web/steering/SCIENCE.md).

```bash
cd web && python3 -m http.server 8763   # → http://localhost:8763
```

See [`web/README.md`](web/README.md) for architecture and free hosting (HF static
Space / GitHub Pages).

---

## Quick Start

```bash
# Install
pip install -e ".[llm,dev]"

# Set your OpenAI API key
echo "OPENAI_API_KEY=sk-your-key-here" > .env

# Play
python main.py
```

---

## The Characters

The default roster matches the actual King of Diamonds game participants from the manga:

| Character | Background | Play Style |
|---|---|---|
| **Kuzuryu** | Former lawyer, the King of Diamonds himself | Cold, taciturn, methodical. Designed this game to be fair. |
| **Chishiya** | Pediatric cardiovascular surgeon | Sardonic genius. Uses unpredictable numbers to break rational convergence. |
| **Daimon** | Logical analyst | Systematic recursive thinker. Analyzes all number combinations. |
| **Yashige** | Eccentric old mathematician | Sees number theory everywhere. Rambles about primes while choosing. |
| **Asuma** | Stock broker | Recognized this as a Keynesian Beauty Contest. Reads crowd psychology. |

Each character speaks in-character every round — Kuzuryu's cold philosophy, Chishiya's taunts, Yashige's mathematical tangents.

---

## CLI Options

```
python main.py [OPTIONS]
```

| Flag | Description | Default |
|---|---|---|
| `--human` | Join as a human player | off |
| `--players N` | Number of AI players | 5 |
| `--model MODEL` | LLM model to use | `openai/gpt-4o-mini` |
| `--speed X` | Display speed (0=instant, 1=normal) | 1.0 |
| `--no-reasoning` | Hide LLM reasoning panels | off |
| `--threshold N` | Elimination score | -10 |

Examples:

```bash
python main.py --human                          # play against the characters
python main.py --model openai/gpt-4o            # use a stronger model
python main.py --players 3 --speed 0            # quick 3-player sim
```

---

## Game Rules

### Core Mechanic

1. Each player **secretly picks an integer from 0 to 100**
2. The **arithmetic mean** of all chosen numbers is calculated
3. The mean is **multiplied by 0.8** — this is the **target number**
4. The player whose pick is **closest** to the target **wins the round**
5. All **losers lose 1 point** each
6. At **-10 points**, a player is **eliminated** (the acid pours...)
7. **Last player standing wins**

### Progressive Rules

New rules activate as players are eliminated, destroying simple strategies:

| Rule | Trigger | Effect |
|---|---|---|
| **Duplicate Invalidation** | 1st elimination | Same number = both invalidated and lose a point |
| **Exact Match Bonus** | 2nd elimination | Perfect target hit = losers lose 2 points |
| **Zero-Hundred Counter** | 3rd elimination | If someone picks 0, picking 100 wins automatically |

### Strategic Depth

- **Level 0:** "Average of 0-100 is 50, pick 50."
- **Level 1:** "Everyone thinks 50, target = 40. Pick 40."
- **Level 2:** "Everyone thinks 40, target = 32. Pick 32."
- **Level N:** Converges toward 0... but the duplicate rule punishes convergence.

As Chishiya figured out: **perfect rationality = perfect predictability = death.**

---

## Project Structure

```
KingOfDiamonds/
├── main.py                  # CLI entry point
├── runner.py                # Game loop orchestrator
├── game/
│   ├── engine.py            # Game state machine
│   ├── resolver.py          # Pure round resolution (no side effects)
│   ├── rules.py             # Rule definitions and progression
│   └── models.py            # Pydantic data models
├── players/
│   ├── base.py              # Abstract player interface
│   ├── llm_player.py        # LLM-powered players (via litellm)
│   ├── human_player.py      # Human terminal input
│   ├── prompts.py           # Character personalities & prompt construction
│   └── strategies.py        # Deterministic bots (for testing)
├── ui/
│   └── terminal.py          # Rich terminal UI
└── tests/                   # full pytest suite
```

## Tech Stack

- **Python 3.12+**
- **pydantic v2** — data models and validation
- **rich** — terminal UI with colors, HP bars, and dramatic panels
- **litellm** — unified LLM API (OpenAI, Anthropic, Ollama, etc.)
- **pytest** — test suite

## Running Tests

```bash
pytest          # or pytest -v for verbose
```

---

## References

- [King of Diamonds - Alice in Borderland Wiki (Manga)](https://aliceinborderland.fandom.com/wiki/King_of_Diamonds)
- [King of Diamonds - Alice in Borderland Wiki (Netflix)](https://aliceinborderland.fandom.com/wiki/King_of_Diamonds_(Netflix))
- [The King of Diamonds: A Dissected Gameplay of "Balance Scales"](https://bscgipe.in/2023/09/30/the-king-of-diamonds-a-dissected-gameplay-of-balance-scales/)
- [Keynesian Beauty Contest - Wikipedia](https://en.wikipedia.org/wiki/Keynesian_beauty_contest)
