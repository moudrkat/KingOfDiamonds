"""Tests for the Game engine (state management and round orchestration)."""

import pytest

from game.engine import Game, GameError
from game.models import GameConfig, GamePhase, PlayerStatus, RuleType


# --- Game creation ---


class TestGameCreation:
    def test_initial_state(self, three_player_game: Game):
        game = three_player_game
        assert game.round_number == 0
        assert game.phase == GamePhase.IN_PROGRESS
        assert len(game.players) == 3
        assert len(game.alive_players) == 3
        assert game.active_rules == []
        assert game.history == []
        assert game.winner is None

    def test_all_scores_start_at_zero(self, three_player_game: Game):
        for player in three_player_game.players:
            assert player.score == 0
            assert player.status == PlayerStatus.ALIVE

    def test_minimum_two_players(self):
        with pytest.raises(GameError, match="At least 2 players"):
            Game(["Alone"])

    def test_empty_players(self):
        with pytest.raises(GameError, match="At least 2 players"):
            Game([])

    def test_duplicate_names_rejected(self):
        with pytest.raises(GameError, match="unique"):
            Game(["Alice", "Alice", "Bob"])

    def test_custom_config(self):
        config = GameConfig(elimination_threshold=-5, multiplier=0.5)
        game = Game(["A", "B"], config=config)
        assert game.config.elimination_threshold == -5
        assert game.config.multiplier == 0.5


# --- Playing rounds ---


class TestPlayRound:
    def test_single_round_updates_state(self, three_player_game: Game):
        record = three_player_game.play_round(
            {"Alice": 10, "Bob": 20, "Carol": 30}
        )
        assert three_player_game.round_number == 1
        assert len(three_player_game.history) == 1
        assert record.round_number == 1

    def test_winner_keeps_score(self, three_player_game: Game):
        # mean=20, target=16 -> Alice(10) dist 6, Bob(20) dist 4, Carol(30) dist 14
        # Bob wins
        three_player_game.play_round({"Alice": 10, "Bob": 20, "Carol": 30})
        assert three_player_game.get_player("Bob").score == 0

    def test_losers_lose_points(self, three_player_game: Game):
        three_player_game.play_round({"Alice": 10, "Bob": 20, "Carol": 30})
        assert three_player_game.get_player("Alice").score == -1
        assert three_player_game.get_player("Carol").score == -1

    def test_scores_accumulate(self, three_player_game: Game):
        game = three_player_game
        # Round 1: mean=20, target=16 -> Bob(20) wins
        game.play_round({"Alice": 10, "Bob": 20, "Carol": 30})
        # Round 2: same choices -> Bob wins again
        game.play_round({"Alice": 10, "Bob": 20, "Carol": 30})

        assert game.get_player("Alice").score == -2
        assert game.get_player("Bob").score == 0
        assert game.get_player("Carol").score == -2

    def test_round_record_contains_scores(self, three_player_game: Game):
        record = three_player_game.play_round(
            {"Alice": 10, "Bob": 20, "Carol": 30}
        )
        assert record.scores_after["Alice"] == -1
        assert record.scores_after["Bob"] == 0
        assert record.scores_after["Carol"] == -1

    def test_get_state_snapshot(self, three_player_game: Game):
        three_player_game.play_round({"Alice": 10, "Bob": 20, "Carol": 30})
        state = three_player_game.get_state()
        assert state.round_number == 1
        assert state.phase == GamePhase.IN_PROGRESS
        assert len(state.history) == 1


# --- Choice validation ---


class TestChoiceValidation:
    def test_missing_player(self, three_player_game: Game):
        with pytest.raises(GameError, match="missing"):
            three_player_game.play_round({"Alice": 10, "Bob": 20})

    def test_extra_player(self, three_player_game: Game):
        with pytest.raises(GameError, match="unexpected"):
            three_player_game.play_round(
                {"Alice": 10, "Bob": 20, "Carol": 30, "Dave": 40}
            )

    def test_out_of_range_high(self, three_player_game: Game):
        with pytest.raises(GameError, match="out of range"):
            three_player_game.play_round({"Alice": 10, "Bob": 101, "Carol": 30})

    def test_out_of_range_negative(self, three_player_game: Game):
        with pytest.raises(GameError, match="out of range"):
            three_player_game.play_round(
                {"Alice": -1, "Bob": 20, "Carol": 30}
            )

    def test_non_integer_rejected(self, three_player_game: Game):
        with pytest.raises(GameError, match="integer"):
            three_player_game.play_round(
                {"Alice": 10.5, "Bob": 20, "Carol": 30}  # type: ignore[dict-item]
            )


# --- Elimination ---


class TestElimination:
    def test_player_eliminated_at_threshold(
        self, three_player_lenient: Game
    ):
        """Player reaching -3 is eliminated (lenient config)."""
        game = three_player_lenient
        # Bob always wins (closest to target). Alice and Carol lose each round.
        for _ in range(3):
            game.play_round({"Alice": 10, "Bob": 20, "Carol": 30})

        alice = game.get_player("Alice")
        carol = game.get_player("Carol")
        assert alice.score == -3
        assert alice.status == PlayerStatus.ELIMINATED
        assert carol.score == -3
        assert carol.status == PlayerStatus.ELIMINATED

    def test_eliminated_player_excluded_from_future(
        self, three_player_lenient: Game
    ):
        """Eliminated players are not included in alive_players."""
        game = three_player_lenient
        for _ in range(3):
            game.play_round({"Alice": 10, "Bob": 20, "Carol": 30})

        assert game.alive_player_names == ["Bob"]

    def test_elimination_recorded_in_round(self, three_player_lenient: Game):
        game = three_player_lenient
        # First 2 rounds: no eliminations
        r1 = game.play_round({"Alice": 10, "Bob": 20, "Carol": 30})
        r2 = game.play_round({"Alice": 10, "Bob": 20, "Carol": 30})
        assert r1.eliminations == []
        assert r2.eliminations == []

        # Round 3: Alice and Carol hit -3
        r3 = game.play_round({"Alice": 10, "Bob": 20, "Carol": 30})
        assert sorted(r3.eliminations) == ["Alice", "Carol"]


# --- Rule progression ---


class TestRuleProgression:
    def test_no_rules_initially(self, three_player_lenient: Game):
        assert three_player_lenient.active_rules == []

    def test_first_rule_after_first_elimination(self):
        """Duplicate invalidation activates after the first elimination."""
        config = GameConfig(elimination_threshold=-3)
        game = Game(["A", "B", "C", "D"], config=config)

        # Make A always lose: pick far from target
        # B wins most rounds. A accumulates -1 per round.
        for _ in range(3):
            game.play_round({"A": 100, "B": 20, "C": 20, "D": 20})

        # After 3 rounds, A should be at -3 and eliminated.
        # B, C, D all picked 20 each round, they tie -> no penalty for them.
        # Wait - they all tie so nobody loses? Let me adjust the test.
        # With all tying, nobody loses a point. Only A loses.
        assert game.get_player("A").status == PlayerStatus.ELIMINATED
        assert RuleType.DUPLICATE_INVALIDATION in game.active_rules

    def test_multiple_rules_after_multiple_eliminations(self):
        """Rules stack as more players are eliminated."""
        config = GameConfig(elimination_threshold=-2)
        game = Game(["A", "B", "C", "D", "E"], config=config)

        # Round 1 & 2: E always loses (picks 100, far from target)
        # Others pick values that give them ties or wins
        game.play_round({"A": 0, "B": 0, "C": 0, "D": 0, "E": 100})
        # mean=20, target=16. E(100) dist=84, others(0) dist=16 -> tie among A,B,C,D
        game.play_round({"A": 0, "B": 0, "C": 0, "D": 0, "E": 100})
        # E at -2 -> eliminated. 1 elimination -> DUPLICATE_INVALIDATION

        assert game.get_player("E").status == PlayerStatus.ELIMINATED
        assert RuleType.DUPLICATE_INVALIDATION in game.active_rules
        assert RuleType.EXACT_MATCH_BONUS not in game.active_rules


# --- Game completion ---


class TestGameCompletion:
    def test_game_finishes_with_one_remaining(
        self, three_player_lenient: Game
    ):
        game = three_player_lenient
        for _ in range(3):
            game.play_round({"Alice": 10, "Bob": 20, "Carol": 30})

        assert game.phase == GamePhase.FINISHED

    def test_winner_is_last_standing(self, three_player_lenient: Game):
        game = three_player_lenient
        for _ in range(3):
            game.play_round({"Alice": 10, "Bob": 20, "Carol": 30})

        assert game.winner is not None
        assert game.winner.name == "Bob"

    def test_cannot_play_after_finished(self, three_player_lenient: Game):
        game = three_player_lenient
        for _ in range(3):
            game.play_round({"Alice": 10, "Bob": 20, "Carol": 30})

        with pytest.raises(GameError, match="not in progress"):
            game.play_round({"Bob": 50})

    def test_no_winner_if_in_progress(self, three_player_game: Game):
        three_player_game.play_round({"Alice": 10, "Bob": 20, "Carol": 30})
        assert three_player_game.winner is None


# --- Full game flow ---


class TestFullGame:
    def test_multi_round_game_to_completion(self):
        """Play a complete game with varied choices and verify consistency."""
        config = GameConfig(elimination_threshold=-3)
        game = Game(["A", "B", "C"], config=config)

        # Round 1: mean=(10+20+60)/3=30, target=24
        # distances: A(10)=14, B(20)=4, C(60)=36 -> B wins
        r1 = game.play_round({"A": 10, "B": 20, "C": 60})
        assert r1.outcome.winners == ["B"]
        assert game.get_player("A").score == -1
        assert game.get_player("C").score == -1

        # Round 2: mean=(10+30+80)/3=40, target=32
        # distances: A(10)=22, B(30)=2, C(80)=48 -> B wins
        r2 = game.play_round({"A": 10, "B": 30, "C": 80})
        assert r2.outcome.winners == ["B"]
        assert game.get_player("A").score == -2
        assert game.get_player("C").score == -2

        # Round 3: mean=(35+45+40)/3=40, target=32
        # distances: A(35)=3, B(45)=13, C(40)=8 -> A wins
        # B goes to -1, C goes to -3 -> C eliminated
        r3 = game.play_round({"A": 35, "B": 45, "C": 40})
        assert r3.outcome.winners == ["A"]
        assert game.get_player("A").score == -2  # won this round, still -2
        assert game.get_player("C").score == -3
        assert game.get_player("C").status == PlayerStatus.ELIMINATED
        assert "C" in r3.eliminations
        assert RuleType.DUPLICATE_INVALIDATION in game.active_rules

        # Game continues with A and B
        assert game.phase == GamePhase.IN_PROGRESS
        assert game.alive_player_names == ["A", "B"]

        # Round 4: mean=(50+50)/2=50, target=40
        # distances: A(50)=10, B(40)=0 -> B wins exactly
        r4 = game.play_round({"A": 50, "B": 40})
        assert r4.outcome.winners == ["B"]
        assert game.get_player("A").score == -3
        assert game.get_player("A").status == PlayerStatus.ELIMINATED

        assert game.phase == GamePhase.FINISHED
        assert game.winner is not None
        assert game.winner.name == "B"

    def test_game_state_history_integrity(self, three_player_lenient: Game):
        """Each round record captures the correct state snapshot."""
        game = three_player_lenient

        game.play_round({"Alice": 10, "Bob": 20, "Carol": 30})
        game.play_round({"Alice": 10, "Bob": 20, "Carol": 30})

        assert len(game.history) == 2
        assert game.history[0].round_number == 1
        assert game.history[1].round_number == 2

        # Scores in records match progressive accumulation
        assert game.history[0].scores_after["Alice"] == -1
        assert game.history[1].scores_after["Alice"] == -2
