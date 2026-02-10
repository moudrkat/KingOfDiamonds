"""Tests for the game runner."""

from io import StringIO
from unittest.mock import patch

from rich.console import Console

from game.models import GameConfig, GamePhase
from players.strategies import FixedPlayer
from runner import run_game
from ui.terminal import TerminalDisplay


def _silent_display() -> TerminalDisplay:
    """Create a display that produces no visible output and has no delay."""
    buf = StringIO()
    console = Console(file=buf, force_terminal=True, width=100)
    return TerminalDisplay(console=console, delay=0)


class TestRunGame:
    def test_full_game_completes_with_winner(self) -> None:
        """A game with spread-out fixed choices should eventually finish."""
        players = [
            FixedPlayer("Alice", 30),
            FixedPlayer("Bob", 50),
            FixedPlayer("Carol", 70),
        ]
        config = GameConfig(elimination_threshold=-3)
        display = _silent_display()

        game = run_game(players, config=config, display=display)

        assert game.phase == GamePhase.FINISHED
        assert game.winner is not None

    def test_game_records_all_rounds(self) -> None:
        """Every round should be recorded in history."""
        players = [
            FixedPlayer("Alice", 30),
            FixedPlayer("Bob", 50),
            FixedPlayer("Carol", 70),
        ]
        config = GameConfig(elimination_threshold=-3)
        display = _silent_display()

        game = run_game(players, config=config, display=display)

        assert len(game.history) > 0
        # Round numbers should be sequential
        for i, record in enumerate(game.history, 1):
            assert record.round_number == i

    def test_keyboard_interrupt_returns_game(self) -> None:
        """KeyboardInterrupt during game loop should still return a Game."""
        players = [
            FixedPlayer("Alice", 30),
            FixedPlayer("Bob", 50),
            FixedPlayer("Carol", 70),
        ]
        config = GameConfig(elimination_threshold=-3)
        display = _silent_display()

        # Patch _game_loop to raise KeyboardInterrupt
        with patch("runner._game_loop", side_effect=KeyboardInterrupt):
            game = run_game(players, config=config, display=display)

        # Game should still be returned (not crashed)
        assert game is not None

    def test_winner_has_best_score(self) -> None:
        """The winner should be the last player standing."""
        # Alice always picks closest to target (30 is closest to
        # mean([30,50,70])*0.8 = 40), so Bob and Carol lose points
        players = [
            FixedPlayer("Alice", 30),
            FixedPlayer("Bob", 50),
            FixedPlayer("Carol", 70),
        ]
        config = GameConfig(elimination_threshold=-3)
        display = _silent_display()

        game = run_game(players, config=config, display=display)

        winner = game.winner
        assert winner is not None
        # Alice should win since 30 is closest to target 40
        # (mean=50, target=40, distances: Alice=10, Bob=10, Carol=30)
        # Actually Alice and Bob tie — Carol always loses
        # After Carol eliminated, Alice(30) vs Bob(50) → target = 32 → Alice wins
        assert winner.name == "Alice"
