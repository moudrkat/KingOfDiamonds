"""Tests for deterministic player strategies."""

import pytest

from game.models import (
    GameConfig,
    GamePhase,
    GameState,
    PlayerState,
    RoundOutcome,
    RoundRecord,
)
from players.strategies import FixedPlayer, NaivePlayer, RandomPlayer, TrendFollower


@pytest.fixture
def basic_state() -> GameState:
    return GameState(
        config=GameConfig(),
        phase=GamePhase.IN_PROGRESS,
        round_number=0,
        players=[
            PlayerState(name="A", score=0),
            PlayerState(name="B", score=0),
            PlayerState(name="C", score=0),
        ],
        active_rules=[],
        history=[],
    )


# --- RandomPlayer ---


class TestRandomPlayer:
    def test_returns_valid_range(self, basic_state: GameState):
        player = RandomPlayer("A", seed=42)
        for _ in range(50):
            choice = player.choose(basic_state)
            assert 0 <= choice <= 100

    def test_deterministic_with_seed(self, basic_state: GameState):
        p1 = RandomPlayer("A", seed=123)
        p2 = RandomPlayer("A", seed=123)
        choices1 = [p1.choose(basic_state) for _ in range(10)]
        choices2 = [p2.choose(basic_state) for _ in range(10)]
        assert choices1 == choices2

    def test_name(self):
        assert RandomPlayer("Test").name == "Test"

    def test_repr(self):
        assert "RandomPlayer" in repr(RandomPlayer("X"))


# --- FixedPlayer ---


class TestFixedPlayer:
    def test_always_returns_same(self, basic_state: GameState):
        player = FixedPlayer("A", 42)
        for _ in range(10):
            assert player.choose(basic_state) == 42

    def test_boundary_zero(self, basic_state: GameState):
        assert FixedPlayer("A", 0).choose(basic_state) == 0

    def test_boundary_hundred(self, basic_state: GameState):
        assert FixedPlayer("A", 100).choose(basic_state) == 100


# --- NaivePlayer ---


class TestNaivePlayer:
    def test_default_config_picks_40(self, basic_state: GameState):
        player = NaivePlayer("A")
        # midpoint = 50, * 0.8 = 40
        assert player.choose(basic_state) == 40

    def test_consistent_across_rounds(self, basic_state: GameState):
        """NaivePlayer always picks the same number regardless of history."""
        player = NaivePlayer("A")
        assert player.choose(basic_state) == player.choose(basic_state)

    def test_custom_config(self):
        state = GameState(
            config=GameConfig(min_choice=0, max_choice=200, multiplier=0.5),
            phase=GamePhase.IN_PROGRESS,
            round_number=0,
            players=[PlayerState(name="A"), PlayerState(name="B")],
            active_rules=[],
            history=[],
        )
        player = NaivePlayer("A")
        # midpoint = 100, * 0.5 = 50
        assert player.choose(state) == 50


# --- TrendFollower ---


class TestTrendFollower:
    def test_first_round_like_naive(self, basic_state: GameState):
        player = TrendFollower("A")
        assert player.choose(basic_state) == 40

    def test_follows_previous_target(self):
        outcome = RoundOutcome(
            target=24.0,
            winners=["B"],
            penalties={"A": -1, "B": 0, "C": -1},
        )
        record = RoundRecord(
            round_number=1,
            choices={"A": 10, "B": 20, "C": 30},
            outcome=outcome,
            scores_after={"A": -1, "B": 0, "C": -1},
        )
        state = GameState(
            config=GameConfig(),
            phase=GamePhase.IN_PROGRESS,
            round_number=1,
            players=[
                PlayerState(name="A", score=-1),
                PlayerState(name="B", score=0),
                PlayerState(name="C", score=-1),
            ],
            active_rules=[],
            history=[record],
        )
        player = TrendFollower("A")
        # last_target=24.0, prediction=24.0*0.8=19.2 -> 19
        assert player.choose(state) == 19

    def test_converges_toward_zero(self):
        """Over multiple rounds the prediction shrinks toward 0."""
        config = GameConfig()
        players = [PlayerState(name="A"), PlayerState(name="B")]
        history: list[RoundRecord] = []

        targets = []
        for i in range(5):
            state = GameState(
                config=config,
                phase=GamePhase.IN_PROGRESS,
                round_number=i,
                players=players,
                active_rules=[],
                history=list(history),
            )
            player = TrendFollower("A")
            choice = player.choose(state)
            targets.append(choice)

            # Simulate a round where the target equals the choice
            target = float(choice)
            outcome = RoundOutcome(
                target=target,
                winners=["A"],
                penalties={"A": 0, "B": -1},
            )
            history.append(
                RoundRecord(
                    round_number=i + 1,
                    choices={"A": choice, "B": 50},
                    outcome=outcome,
                    scores_after={"A": 0, "B": -(i + 1)},
                )
            )

        # Each value should be less than or equal to the previous
        for j in range(1, len(targets)):
            assert targets[j] <= targets[j - 1]

    def test_clamps_to_valid_range(self):
        """Result is always within [min_choice, max_choice]."""
        outcome = RoundOutcome(
            target=0.5,
            winners=["A"],
            penalties={"A": 0, "B": -1},
        )
        record = RoundRecord(
            round_number=1,
            choices={"A": 0, "B": 1},
            outcome=outcome,
            scores_after={"A": 0, "B": -1},
        )
        state = GameState(
            config=GameConfig(),
            phase=GamePhase.IN_PROGRESS,
            round_number=1,
            players=[
                PlayerState(name="A", score=0),
                PlayerState(name="B", score=-1),
            ],
            active_rules=[],
            history=[record],
        )
        player = TrendFollower("A")
        choice = player.choose(state)
        assert 0 <= choice <= 100
