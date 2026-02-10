"""Streamlit web app for King of Diamonds."""

from pathlib import Path

import streamlit as st

from game.engine import Game
from game.models import GamePhase, RuleType
from game.rules import RULE_INFO, get_rule_info
from players.prompts import PERSONALITIES
from streamlit_runner import (
    DEFAULT_ROSTER,
    collect_ai_choices,
    create_game,
    create_players,
)

HUMAN_NAME = "You"
_ASSETS_DIR = Path(__file__).parent / "assets" / "characters"


def _get_avatar(name: str) -> Path | None:
    """Return the path to a character's image, or None if not found."""
    stem = name.lower().replace(" ", "_")
    for ext in ("png", "jpg", "jpeg", "webp"):
        path = _ASSETS_DIR / f"{stem}.{ext}"
        if path.exists():
            return path
    return None


# Rule unlock order: (elimination threshold, rule)
_RULE_PROGRESSION: list[tuple[int, RuleType]] = [
    (1, RuleType.DUPLICATE_INVALIDATION),
    (2, RuleType.EXACT_MATCH_BONUS),
    (3, RuleType.ZERO_HUNDRED_COUNTER),
]


def _show_rules_panel(
    active_rules: list[RuleType] | None = None,
    total_eliminations: int = 0,
) -> None:
    """Display all game rules with active/locked status.

    When active_rules is None (setup screen), shows all rules as upcoming.
    During play, shows which are active vs locked.
    """
    st.markdown(
        "**Base rule:** Every round, all players choose **0-100**. "
        "Target = average x 0.8. Closest wins. "
        "Losers lose **1 point**. Eliminated at **-10**."
    )

    st.markdown("**Progressive rules** *(unlock as players are eliminated):*")

    for threshold, rule_type in _RULE_PROGRESSION:
        info = RULE_INFO[rule_type]
        is_active = active_rules is not None and rule_type in active_rules

        if active_rules is None:
            # Setup screen — show all as future
            icon = ":hourglass:"
            label = f"After elimination #{threshold}"
        elif is_active:
            icon = ":red_circle:"
            label = "ACTIVE"
        else:
            remaining = threshold - total_eliminations
            icon = ":lock:"
            label = f"{remaining} elimination{'s' if remaining != 1 else ''} away"

        st.markdown(
            f"{icon} **{info.name}** — {label}  \n"
            f"{info.description}"
        )


# ---------------------------------------------------------------------------
# Session state
# ---------------------------------------------------------------------------

def _defaults() -> dict:
    return {
        "phase": "setup",
        "include_human": False,
        "game": None,
        "players": {},
        "round_phase": "ready",
        "current_choices": {},
        "current_reasoning": {},
        "current_dialogue": {},
        "last_record": None,
        "round_history": [],
    }


def _init_state() -> None:
    for key, val in _defaults().items():
        if key not in st.session_state:
            st.session_state[key] = val


# ---------------------------------------------------------------------------
# Setup screen
# ---------------------------------------------------------------------------

def _show_setup() -> None:
    with st.sidebar:
        st.header("Configuration")

        api_key = st.text_input(
            "API Key", type="password",
            help="Your LLM provider API key (OpenAI, Anthropic, etc.)",
        )
        model = st.text_input(
            "Model", value="openai/gpt-4o-mini",
            help="litellm model identifier (e.g. openai/gpt-4o, anthropic/claude-3-haiku-20240307)",
        )
        player_count = st.slider("Total players", 2, 5, 5)
        include_human = st.checkbox("Play as human player")

        can_start = bool(api_key)
        if st.button("Start Game", type="primary", disabled=not can_start):
            _start_game(api_key, model, player_count, include_human)
            st.rerun()

    # Main area
    st.title("King of Diamonds")
    st.markdown("**A deadly game of intellect from Alice in Borderland.**")

    with st.expander("Game Rules", expanded=True):
        _show_rules_panel()

    st.divider()
    st.subheader("Characters")

    ai_count = player_count - (1 if include_human else 0)
    entries: list[tuple[str, str]] = []
    if include_human:
        entries.append(("You", "Human player"))
    for name, key in DEFAULT_ROSTER[:ai_count]:
        entries.append((name, PERSONALITIES[key].description))

    cols = st.columns(len(entries))
    for i, (name, desc) in enumerate(entries):
        with cols[i]:
            avatar = _get_avatar(name)
            if avatar:
                st.image(str(avatar), use_container_width=True)
            st.markdown(f"**{name}**")
            st.caption(desc)

    if not api_key:
        st.info("Enter your API key in the sidebar to begin.")


def _start_game(
    api_key: str, model: str, player_count: int, include_human: bool,
) -> None:
    ss = st.session_state
    ai_count = player_count - (1 if include_human else 0)

    ss.players = create_players(api_key, model, ai_count)

    names: list[str] = []
    if include_human:
        names.append(HUMAN_NAME)
    names.extend(ss.players.keys())

    ss.game = create_game(names)
    ss.include_human = include_human
    ss.phase = "playing"
    ss.round_phase = "ready"
    ss.round_history = []
    ss.last_record = None


# ---------------------------------------------------------------------------
# Playing screen
# ---------------------------------------------------------------------------

def _show_playing() -> None:
    ss = st.session_state
    game: Game = ss.game

    if game.phase == GamePhase.FINISHED:
        ss.phase = "game_over"
        st.rerun()
        return

    # Sidebar status
    with st.sidebar:
        st.header("Game Status")
        st.metric("Round", game.round_number + 1)
        st.metric("Players alive", len(game.alive_players))
        st.divider()
        st.subheader("Rules")
        state = game.get_state()
        _show_rules_panel(
            active_rules=game.active_rules,
            total_eliminations=state.total_eliminations,
        )

    st.title("King of Diamonds")
    _show_scoreboard(game)
    st.divider()

    phase = ss.round_phase
    if phase == "ready":
        _phase_ready(game)
    elif phase == "waiting_human":
        _phase_human(game)
    elif phase == "thinking":
        _phase_thinking(game)
    elif phase == "results":
        _phase_results(game)


# ---------------------------------------------------------------------------
# Scoreboard
# ---------------------------------------------------------------------------

def _show_scoreboard(game: Game) -> None:
    ss = st.session_state
    record = ss.last_record

    cols = st.columns(len(game.players))
    for i, p in enumerate(game.players):
        with cols[i]:
            avatar = _get_avatar(p.name)
            if avatar:
                st.image(str(avatar), use_container_width=True)
            if p.is_alive:
                delta = None
                if record and p.name in record.outcome.penalties:
                    pen = record.outcome.penalties[p.name]
                    if pen != 0:
                        delta = pen
                st.metric(p.name, f"{p.score} HP", delta=delta)
                frac = max(0, p.score - game.config.elimination_threshold) / abs(
                    game.config.elimination_threshold
                )
                st.progress(min(1.0, frac))
            else:
                st.metric(p.name, "ELIMINATED")


# ---------------------------------------------------------------------------
# Phase: ready
# ---------------------------------------------------------------------------

def _phase_ready(game: Game) -> None:
    ss = st.session_state

    # Show active rules in the main area
    state = game.get_state()
    with st.expander("Current Rules", expanded=bool(game.active_rules)):
        _show_rules_panel(
            active_rules=game.active_rules,
            total_eliminations=state.total_eliminations,
        )

    if ss.round_history:
        st.subheader("History")
        for entry in reversed(ss.round_history):
            with st.expander(
                f"Round {entry['round']} -- Winner: {entry['winner']}",
                expanded=False,
            ):
                st.markdown(entry["summary"])

    if st.button("Play Next Round", type="primary"):
        human_alive = (
            ss.include_human
            and HUMAN_NAME in game.alive_player_names
        )
        ss.current_choices = {}
        ss.current_reasoning = {}
        ss.current_dialogue = {}
        ss.round_phase = "waiting_human" if human_alive else "thinking"
        st.rerun()


# ---------------------------------------------------------------------------
# Phase: human input
# ---------------------------------------------------------------------------

def _phase_human(game: Game) -> None:
    ss = st.session_state

    st.subheader(f"Round {game.round_number + 1} -- Your Turn")
    st.markdown("Choose a number between **0** and **100**.")

    choice = st.number_input("Your choice", 0, 100, 50, step=1)

    if st.button("Submit", type="primary"):
        ss.current_choices[HUMAN_NAME] = int(choice)
        ss.current_reasoning[HUMAN_NAME] = None
        ss.current_dialogue[HUMAN_NAME] = None
        ss.round_phase = "thinking"
        st.rerun()


# ---------------------------------------------------------------------------
# Phase: AI thinking
# ---------------------------------------------------------------------------

def _phase_thinking(game: Game) -> None:
    ss = st.session_state
    state = game.get_state()
    ai_alive = [n for n in game.alive_player_names if n in ss.players]

    error = None
    with st.status("AI players are choosing...", expanded=True) as status:
        def _on_start(name: str, idx: int, total: int) -> None:
            st.write(f"**{name}** is thinking... ({idx + 1}/{total})")

        try:
            ai_choices, ai_reasoning, ai_dialogue = collect_ai_choices(
                ss.players, state, ai_alive, on_player_start=_on_start,
            )
            status.update(label="All players have chosen!", state="complete")
        except Exception as exc:
            status.update(label="Error", state="error")
            error = exc

    if error is not None:
        st.error(f"LLM call failed: {error}")
        if st.button("Retry", type="primary"):
            st.rerun()
        return

    # Merge with human choice (if any)
    ss.current_choices.update(ai_choices)
    ss.current_reasoning.update(ai_reasoning)
    ss.current_dialogue.update(ai_dialogue)

    # Play the round
    record = game.play_round(ss.current_choices)
    ss.last_record = record

    # Notify AI players
    for name in ai_choices:
        ss.players[name].on_round_result(record)

    _append_history(record)
    ss.round_phase = "results"
    st.rerun()


def _append_history(record) -> None:
    ss = st.session_state
    outcome = record.outcome
    winners = ", ".join(outcome.winners) if outcome.winners else "No winner"

    parts: list[str] = [
        "**Choices:** " + ", ".join(
            f"{n}: {v}" for n, v in sorted(record.choices.items())
        ),
        f"**Target:** {outcome.target:.2f}",
        f"**Winner:** {winners}",
    ]
    if outcome.invalidated_players:
        parts.append(
            f"**Invalidated:** {', '.join(outcome.invalidated_players)}"
        )
    if outcome.is_exact_match:
        parts.append("**EXACT MATCH** -- double penalty!")
    if record.eliminations:
        parts.append(
            f"**Eliminated:** {', '.join(record.eliminations)}"
        )
    if record.rules_added:
        for r in record.rules_added:
            info = get_rule_info(r)
            parts.append(f"**New rule -- {info.name}:** {info.description}")

    ss.round_history.append({
        "round": record.round_number,
        "winner": winners,
        "summary": "\n\n".join(parts),
    })


# ---------------------------------------------------------------------------
# Phase: results
# ---------------------------------------------------------------------------

def _phase_results(game: Game) -> None:
    ss = st.session_state
    record = ss.last_record

    if record is None:
        ss.round_phase = "ready"
        st.rerun()
        return

    outcome = record.outcome
    winners = ", ".join(outcome.winners) if outcome.winners else "No winner"

    st.subheader(f"Round {record.round_number} -- Winner: {winners}")

    # Dialogue
    dialogues = {n: d for n, d in ss.current_dialogue.items() if d}
    if dialogues:
        for name, line in dialogues.items():
            avatar = _get_avatar(name)
            if avatar:
                img_col, txt_col = st.columns([1, 11])
                with img_col:
                    st.image(str(avatar), width=48)
                with txt_col:
                    st.markdown(f"**{name}:** *\"{line}\"*")
            else:
                st.markdown(f"**{name}:** *\"{line}\"*")
        st.divider()

    # Choices
    choice_cols = st.columns(len(record.choices))
    for i, (name, val) in enumerate(sorted(record.choices.items())):
        with choice_cols[i]:
            if name in outcome.winners:
                st.success(f"**{name}**\n\n{val}")
            elif name in outcome.invalidated_players:
                st.warning(f"**{name}**\n\n{val} *(dup)*")
            else:
                st.error(f"**{name}**\n\n{val}")

    st.metric("Target", f"{outcome.target:.2f}")

    if outcome.is_exact_match:
        st.warning("EXACT MATCH -- losers lose 2 points!")

    # Score changes
    st.markdown("#### Score changes")
    sc_cols = st.columns(len(outcome.penalties))
    for i, (name, pen) in enumerate(sorted(outcome.penalties.items())):
        with sc_cols[i]:
            st.metric(
                name,
                record.scores_after.get(name, 0),
                delta=pen if pen != 0 else None,
            )

    # Eliminations
    if record.eliminations:
        for name in record.eliminations:
            st.error(f"**{name}** has been eliminated!")

    # New rules
    if record.rules_added:
        for rule in record.rules_added:
            info = get_rule_info(rule)
            st.warning(f"**New rule: {info.name}** -- {info.description}")

    # AI reasoning
    reasons = {n: r for n, r in ss.current_reasoning.items() if r}
    if reasons:
        st.markdown("#### AI Reasoning")
        for name, text in reasons.items():
            with st.expander(name):
                st.text(text)

    # Next action
    if game.phase == GamePhase.FINISHED:
        if st.button("See Final Results", type="primary"):
            ss.phase = "game_over"
            st.rerun()
    else:
        if st.button("Continue", type="primary"):
            ss.round_phase = "ready"
            st.rerun()


# ---------------------------------------------------------------------------
# Game over screen
# ---------------------------------------------------------------------------

def _show_game_over() -> None:
    ss = st.session_state
    game: Game = ss.game

    st.title("Game Over")

    winner = game.winner
    if winner:
        st.balloons()
        avatar = _get_avatar(winner.name)
        if avatar:
            _, center, _ = st.columns([1, 2, 1])
            with center:
                st.image(str(avatar), use_container_width=True)
        st.success(f"**{winner.name}** is the last player standing!")
    else:
        st.error("No survivors. Everyone has been eliminated.")

    st.subheader("Final Standings")
    rows = []
    for p in sorted(game.players, key=lambda x: x.score, reverse=True):
        rows.append({
            "Player": p.name,
            "Score": p.score,
            "Status": "Alive" if p.is_alive else "Eliminated",
        })
    st.table(rows)

    if ss.round_history:
        st.subheader("Game History")
        for entry in ss.round_history:
            with st.expander(f"Round {entry['round']} -- {entry['winner']}"):
                st.markdown(entry["summary"])

    if st.button("Play Again", type="primary"):
        for key in list(st.session_state.keys()):
            del st.session_state[key]
        st.rerun()


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

def main() -> None:
    st.set_page_config(
        page_title="King of Diamonds",
        page_icon=":diamonds:",
        layout="wide",
    )
    _init_state()

    phase = st.session_state.phase
    if phase == "setup":
        _show_setup()
    elif phase == "playing":
        _show_playing()
    elif phase == "game_over":
        _show_game_over()


if __name__ == "__main__":
    main()
