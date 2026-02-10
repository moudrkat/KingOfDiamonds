"""Tests for the Rich terminal display."""

import re
from io import StringIO

from rich.console import Console

from game.models import (
    GameConfig,
    GamePhase,
    GameState,
    PlayerState,
    PlayerStatus,
    RoundOutcome,
    RoundRecord,
    RuleType,
)
from ui.terminal import TerminalDisplay, _hp_bar, _score_style


def _make_console() -> tuple[Console, StringIO]:
    """Create a console that captures output."""
    buf = StringIO()
    console = Console(file=buf, force_terminal=True, width=100)
    return console, buf


def _make_display(console: Console) -> TerminalDisplay:
    return TerminalDisplay(console=console, delay=0)


def _strip_ansi(text: str) -> str:
    """Remove ANSI escape sequences from text."""
    return re.sub(r"\x1b\[[0-9;]*m", "", text)


def _base_state(
    phase: GamePhase = GamePhase.IN_PROGRESS,
    round_number: int = 0,
    players: list[PlayerState] | None = None,
    history: list[RoundRecord] | None = None,
    active_rules: list[RuleType] | None = None,
    total_eliminations: int = 0,
) -> GameState:
    """Build a GameState with sensible defaults."""
    if players is None:
        players = [
            PlayerState(name="Alice", score=0),
            PlayerState(name="Bob", score=-2),
            PlayerState(name="Carol", score=-5),
        ]
    return GameState(
        config=GameConfig(),
        phase=phase,
        round_number=round_number,
        players=players,
        active_rules=active_rules or [],
        history=history or [],
        total_eliminations=total_eliminations,
    )


def _make_record(
    round_number: int = 1,
    choices: dict[str, int] | None = None,
    target: float = 32.0,
    winners: list[str] | None = None,
    invalidated: list[str] | None = None,
    penalties: dict[str, int] | None = None,
    is_exact_match: bool = False,
    eliminations: list[str] | None = None,
    rules_added: list[RuleType] | None = None,
    scores_after: dict[str, int] | None = None,
) -> RoundRecord:
    """Build a RoundRecord with sensible defaults."""
    choices = choices or {"Alice": 30, "Bob": 50, "Carol": 40}
    winners = winners or ["Alice"]
    penalties = penalties or {"Alice": 0, "Bob": -1, "Carol": -1}
    scores_after = scores_after or {"Alice": 0, "Bob": -3, "Carol": -6}
    return RoundRecord(
        round_number=round_number,
        choices=choices,
        outcome=RoundOutcome(
            target=target,
            winners=winners,
            invalidated_players=invalidated or [],
            penalties=penalties,
            is_exact_match=is_exact_match,
        ),
        eliminations=eliminations or [],
        rules_added=rules_added or [],
        scores_after=scores_after,
        active_rules=[],
    )


class TestShowGameStart:
    def test_contains_title(self) -> None:
        console, buf = _make_console()
        display = _make_display(console)
        state = _base_state()

        display.show_game_start(state)
        output = buf.getvalue()

        assert "KING OF DIAMONDS" in output

    def test_contains_player_names(self) -> None:
        console, buf = _make_console()
        display = _make_display(console)
        state = _base_state()

        display.show_game_start(state)
        output = buf.getvalue()

        assert "Alice" in output
        assert "Bob" in output
        assert "Carol" in output

    def test_contains_elimination_threshold(self) -> None:
        console, buf = _make_console()
        display = _make_display(console)
        state = _base_state()

        display.show_game_start(state)
        output = buf.getvalue()

        assert "-10" in output


class TestShowRoundStart:
    def test_contains_round_number(self) -> None:
        console, buf = _make_console()
        display = _make_display(console)
        state = _base_state(round_number=2)

        display.show_round_start(state)
        output = _strip_ansi(buf.getvalue())

        assert "Round 3" in output

    def test_contains_scoreboard(self) -> None:
        console, buf = _make_console()
        display = _make_display(console)
        state = _base_state()

        display.show_round_start(state)
        output = buf.getvalue()

        assert "Scoreboard" in output
        assert "Alice" in output
        assert "Bob" in output

    def test_shows_eliminated_player(self) -> None:
        console, buf = _make_console()
        display = _make_display(console)
        players = [
            PlayerState(name="Alice", score=0),
            PlayerState(name="Bob", score=-10, status=PlayerStatus.ELIMINATED),
        ]
        state = _base_state(players=players)

        display.show_round_start(state)
        output = buf.getvalue()

        assert "ELIMINATED" in output

    def test_shows_active_rules(self) -> None:
        console, buf = _make_console()
        display = _make_display(console)
        state = _base_state(
            active_rules=[RuleType.DUPLICATE_INVALIDATION],
        )

        display.show_round_start(state)
        output = buf.getvalue()

        assert "Duplicate Invalidation" in output

    def test_shows_recent_history(self) -> None:
        console, buf = _make_console()
        display = _make_display(console)
        record = _make_record(round_number=1, target=32.0, winners=["Alice"])
        state = _base_state(round_number=1, history=[record])

        display.show_round_start(state)
        output = buf.getvalue()

        assert "Recent Rounds" in output
        assert "32.0" in output


class TestShowRoundResult:
    def test_contains_choices(self) -> None:
        console, buf = _make_console()
        display = _make_display(console)
        record = _make_record()
        state = _base_state()

        display.show_round_result(record, state)
        output = _strip_ansi(buf.getvalue())

        assert "Alice: 30" in output
        assert "Bob: 50" in output
        assert "Carol: 40" in output

    def test_contains_target(self) -> None:
        console, buf = _make_console()
        display = _make_display(console)
        record = _make_record(target=32.0)
        state = _base_state()

        display.show_round_result(record, state)
        output = _strip_ansi(buf.getvalue())

        assert "Target 32.0" in output

    def test_contains_winner(self) -> None:
        console, buf = _make_console()
        display = _make_display(console)
        record = _make_record(winners=["Alice"])
        state = _base_state()

        display.show_round_result(record, state)
        output = buf.getvalue()

        assert "Winner" in output
        assert "Alice" in output

    def test_contains_score_changes(self) -> None:
        console, buf = _make_console()
        display = _make_display(console)
        record = _make_record(
            penalties={"Alice": 0, "Bob": -1, "Carol": -1},
            scores_after={"Alice": 0, "Bob": -3, "Carol": -6},
        )
        state = _base_state()

        display.show_round_result(record, state)
        output = buf.getvalue()

        assert "-1" in output

    def test_shows_invalidated(self) -> None:
        console, buf = _make_console()
        display = _make_display(console)
        record = _make_record(
            invalidated=["Bob", "Carol"],
            penalties={"Alice": 0, "Bob": -1, "Carol": -1},
        )
        state = _base_state()

        display.show_round_result(record, state)
        output = buf.getvalue()

        assert "INVALIDATED" in output

    def test_shows_exact_match(self) -> None:
        console, buf = _make_console()
        display = _make_display(console)
        record = _make_record(is_exact_match=True)
        state = _base_state()

        display.show_round_result(record, state)
        output = buf.getvalue()

        assert "EXACT MATCH" in output

    def test_shows_elimination(self) -> None:
        console, buf = _make_console()
        display = _make_display(console)
        record = _make_record(eliminations=["Carol"])
        state = _base_state()

        display.show_round_result(record, state)
        output = buf.getvalue()

        assert "\u2620" in output
        assert "Carol" in output

    def test_shows_new_rule(self) -> None:
        console, buf = _make_console()
        display = _make_display(console)
        record = _make_record(
            rules_added=[RuleType.DUPLICATE_INVALIDATION],
        )
        state = _base_state()

        display.show_round_result(record, state)
        output = buf.getvalue()

        assert "Duplicate Invalidation" in output

    def test_shows_reasoning(self) -> None:
        console, buf = _make_console()
        display = _make_display(console)
        record = _make_record()
        state = _base_state()
        reasoning = {"Alice": "I chose 30 because it's close to the target."}

        display.show_round_result(record, state, reasoning=reasoning)
        output = buf.getvalue()

        assert "Reasoning" in output
        assert "close to the target" in output

    def test_hides_reasoning_when_disabled(self) -> None:
        console, buf = _make_console()
        display = TerminalDisplay(console=console, delay=0, show_reasoning=False)
        record = _make_record()
        state = _base_state()
        reasoning = {"Alice": "I chose 30 because it's close to the target."}

        display.show_round_result(record, state, reasoning=reasoning)
        output = buf.getvalue()

        assert "close to the target" not in output


class TestShowGameOver:
    def test_with_winner(self) -> None:
        console, buf = _make_console()
        display = _make_display(console)
        players = [
            PlayerState(name="Alice", score=-5),
            PlayerState(name="Bob", score=-10, status=PlayerStatus.ELIMINATED),
        ]
        state = _base_state(phase=GamePhase.FINISHED, players=players)

        display.show_game_over(state)
        output = buf.getvalue()

        assert "GAME CLEAR" in output
        assert "Alice" in output

    def test_no_survivors(self) -> None:
        console, buf = _make_console()
        display = _make_display(console)
        players = [
            PlayerState(name="Alice", score=-10, status=PlayerStatus.ELIMINATED),
            PlayerState(name="Bob", score=-10, status=PlayerStatus.ELIMINATED),
        ]
        state = _base_state(phase=GamePhase.FINISHED, players=players)

        display.show_game_over(state)
        output = buf.getvalue()

        assert "No survivors" in output

    def test_final_standings(self) -> None:
        console, buf = _make_console()
        display = _make_display(console)
        players = [
            PlayerState(name="Alice", score=-5),
            PlayerState(name="Bob", score=-10, status=PlayerStatus.ELIMINATED),
        ]
        state = _base_state(phase=GamePhase.FINISHED, players=players)

        display.show_game_over(state)
        output = buf.getvalue()

        assert "Final Standings" in output
        assert "Alice" in output
        assert "Bob" in output


class TestShowInterrupted:
    def test_shows_message(self) -> None:
        console, buf = _make_console()
        display = _make_display(console)

        display.show_interrupted()
        output = buf.getvalue()

        assert "interrupted" in output.lower()


class TestHpBar:
    def test_full_health(self) -> None:
        bar = _hp_bar(0, -10)
        plain = bar.plain
        assert "\u2588" in plain
        # Full bar should have no empty blocks
        assert "\u2591" not in plain

    def test_half_health(self) -> None:
        bar = _hp_bar(-5, -10)
        plain = bar.plain
        assert "\u2588" in plain
        assert "\u2591" in plain

    def test_critical_health(self) -> None:
        bar = _hp_bar(-9, -10)
        plain = bar.plain
        # Should be mostly empty
        assert "\u2591" in plain

    def test_at_threshold(self) -> None:
        bar = _hp_bar(-10, -10)
        plain = bar.plain
        # All empty
        assert "\u2588" not in plain


class TestScoreStyle:
    def test_safe_score(self) -> None:
        assert "green" in _score_style(0, -10)

    def test_danger_score(self) -> None:
        assert "yellow" in _score_style(-6, -10)

    def test_critical_score(self) -> None:
        assert "red" in _score_style(-9, -10)
