# King of Diamonds - "Beauty Contest" / "Balance Scale"

A recreation of the King of Diamonds game from **Alice in Borderland**, where LLM-powered players compete against each other in a deadly game of recursive strategic thinking.

## The Game

The King of Diamonds challenge is based on the **Keynesian Beauty Contest** - an economic thought experiment where success depends not on what *you* think is correct, but on what you think *others* think is correct... and what they think you think... and so on.

> "We devote our intelligences to anticipating what average opinion expects the average opinion to be." - John Maynard Keynes

---

## Rules

### Setup

- **Players:** 5 (can be configured, minimum 3)
- **Equipment:** Each player has a selection interface showing numbers 0-100
- **Starting points:** 0 (players accumulate negative points)
- **Elimination threshold:** -10 points = GAME OVER

### Core Mechanic (Every Round)

1. Each player **secretly picks an integer from 0 to 100**
2. The **arithmetic mean** of all chosen numbers is calculated
3. The mean is **multiplied by 0.8** - this is the **target number**
4. The player whose pick is **closest** to the target number **wins the round**
5. All **losers lose 1 point** each
6. The winner's score is unchanged

### Time Limits

- **Standard round:** 1 minute to choose
- **Rule-change round** (when new rules are introduced): 5 minutes to choose

### Tiebreaking

- If multiple players are equidistant from the target, they all tie for the win (none of them lose a point that round)

### Progressive Rules

New rules are added as players are eliminated. These increase the strategic complexity:

#### Rule 2 - Duplicate Invalidation (added after 1st elimination)

> If two or more players choose the **same number**, their selections are **invalidated**. They each lose 1 point regardless of whether their number would have won.

This rule **destroys the Nash equilibrium**. Without it, all rational players would converge on 0. With it, picking the "obvious" answer becomes a trap.

#### Rule 3 - Exact Match Bonus (added after 2nd elimination)

> If the winner's number is the **exact** target number (not just closest), all losers lose **2 points** instead of 1.

This raises the stakes and rewards precise prediction.

#### Rule 4 - Zero-Hundred Counter (added after 3rd elimination)

> If any player chooses **0**, another player can win by choosing **100**.

This is the endgame rule for the final 2-player showdown. It makes the "always pick 0" strategy exploitable and turns the game into a psychological duel.

### Victory Condition

**GAME CLEAR** for the last player standing. All other players are eliminated.

---

## Strategic Depth

### Level 0 Thinking
"The average of 0-100 is 50, so pick 50."

### Level 1 Thinking
"Everyone will think 50, so the target is 50 * 0.8 = 40. Pick 40."

### Level 2 Thinking
"Everyone will think 40, so the target is 40 * 0.8 = 32. Pick 32."

### Level N Thinking
Each additional level of recursion multiplies by 0.8 again. This converges toward 0 as depth increases. But if *everyone* converges to 0, the duplicate rule eliminates them all...

### The Chishiya Move
In the show, Chishiya breaks the recursive descent by picking **100** when everyone else trends toward 0. If 3 players pick 0 and 1 picks 100, the average is 25, target is 20 - and 0 is closer. But with the duplicate invalidation rule, the three who picked 0 are all invalidated, and 100 wins by default.

---

## Implementation Plan

### Phase 1: Core Game Engine

**`game/engine.py`** - The game state machine:
- `Game` class managing rounds, scores, active players, and rule progression
- Round lifecycle: collect choices -> compute target -> determine winner -> apply penalties -> check eliminations -> add rules if needed
- Score tracking per player
- Win/loss/elimination detection

**`game/rules.py`** - Rule system:
- Base rule (always active): compute mean * 0.8, closest wins, losers -1
- `DuplicateInvalidationRule` - activated after 1st elimination
- `ExactMatchBonusRule` - activated after 2nd elimination
- `ZeroHundredCounterRule` - activated after 3rd elimination
- Rules are stackable - all active rules apply each round

**`game/models.py`** - Data models:
- `Player` - name, score, alive status, type (LLM/human)
- `RoundResult` - choices, target, winner, penalties, eliminations
- `GameState` - full snapshot for history/replay

### Phase 2: LLM Player Integration

**`players/base.py`** - Abstract player interface:
- `choose(game_state) -> int` method
- Access to: current scores, round history, active rules, own past choices

**`players/llm_player.py`** - LLM-powered player:
- System prompt establishing the player's "personality" and strategic style
- Game state formatted as context each round
- Round history included so the LLM can reason about opponents
- Different personality presets (aggressive, cautious, analytical, unpredictable)
- Support for multiple LLM backends (OpenAI, Anthropic, local models)

**`players/human_player.py`** - Human player (terminal input):
- For playing against the LLMs yourself

**`players/strategies.py`** - Deterministic strategy players (for testing):
- `RandomPlayer` - picks randomly
- `NaivePlayer` - always picks the level-1 answer
- `ConvergentPlayer` - tracks and follows the trend

### Phase 3: Terminal UI

**`ui/terminal.py`** - Rich terminal interface using `rich` library:
- Game board showing all players, scores, and the balance scale
- Round-by-round display with dramatic reveals
- Color-coded scores (green=safe, yellow=danger, red=critical)
- Animated acid pour for eliminations
- LLM "thinking" display showing each player's reasoning
- Round history table
- Active rules sidebar

### Phase 4: Game Runner & Configuration

**`main.py`** - Entry point:
- Configure number of players and their types
- Select LLM models/personalities for each player
- Run single games or tournaments
- Save/replay game logs

**`config.py`** - Configuration:
- LLM API keys and model selection
- Time delays for dramatic effect
- Number of players
- Custom rule variations

### Future: Phase 5 - Web UI
- FastAPI backend serving game state
- React/HTML frontend with animations
- Real-time game visualization
- Spectator mode

---

## Tech Stack

- **Python 3.12+**
- **rich** - Terminal UI with colors, tables, animations
- **litellm** or direct SDKs - Unified LLM API (supports OpenAI, Anthropic, local models)
- **pydantic** - Data models and validation

---

## Project Structure

```
KingOfDiamonds/
├── README.md
├── main.py                  # Entry point
├── config.py                # Configuration
├── game/
│   ├── __init__.py
│   ├── engine.py            # Core game loop and state machine
│   ├── rules.py             # Rule system (base + progressive)
│   └── models.py            # Data models (Player, Round, GameState)
├── players/
│   ├── __init__.py
│   ├── base.py              # Abstract player interface
│   ├── llm_player.py        # LLM-powered players
│   ├── human_player.py      # Human terminal player
│   └── strategies.py        # Deterministic test strategies
├── ui/
│   ├── __init__.py
│   └── terminal.py          # Rich terminal UI
└── tests/
    ├── test_engine.py
    ├── test_rules.py
    └── test_strategies.py
```

---

## References

- [King of Diamonds - Alice in Borderland Wiki (Manga)](https://aliceinborderland.fandom.com/wiki/King_of_Diamonds)
- [King of Diamonds - Alice in Borderland Wiki (Netflix)](https://aliceinborderland.fandom.com/wiki/King_of_Diamonds_(Netflix))
- [The King of Diamonds: A Dissected Gameplay of "Balance Scales"](https://bscgipe.in/2023/09/30/the-king-of-diamonds-a-dissected-gameplay-of-balance-scales/)
- [Keynesian Beauty Contest - Wikipedia](https://en.wikipedia.org/wiki/Keynesian_beauty_contest)
