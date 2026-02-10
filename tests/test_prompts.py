"""Tests for prompt construction and response parsing."""

import pytest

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
from players.prompts import (
    PERSONALITIES,
    Personality,
    build_round_prompt,
    build_system_prompt,
    parse_choice,
)


# --- parse_choice ---


class TestParseChoice:
    def test_explicit_format(self):
        assert parse_choice("I think 32 is good.\n\nCHOICE: 32") == 32

    def test_explicit_with_extra_spaces(self):
        assert parse_choice("CHOICE:  42") == 42

    def test_fallback_to_last_number(self):
        assert parse_choice("I'll go with 25 as my final answer") == 25

    def test_ignores_out_of_range(self):
        assert parse_choice("CHOICE: 150") is None

    def test_custom_range(self):
        assert parse_choice("CHOICE: 150", min_val=0, max_val=200) == 150

    def test_no_valid_number(self):
        assert parse_choice("I really can't decide at all") is None

    def test_prefers_explicit_over_fallback(self):
        assert parse_choice("maybe 50? No wait, CHOICE: 32") == 32

    def test_fallback_skips_out_of_range(self):
        # 200 is out of default range, 45 is valid
        assert parse_choice("I considered 200 but settled on 45") == 45

    def test_zero_is_valid(self):
        assert parse_choice("CHOICE: 0") == 0

    def test_hundred_is_valid(self):
        assert parse_choice("CHOICE: 100") == 100

    def test_empty_string(self):
        assert parse_choice("") is None

    def test_multiline_reasoning_then_choice(self):
        response = (
            "Let me think about this carefully.\n"
            "The average might be around 30.\n"
            "So the target is 30 * 0.8 = 24.\n"
            "I should pick close to 24.\n\n"
            "CHOICE: 25"
        )
        assert parse_choice(response) == 25


# --- build_system_prompt ---


class TestBuildSystemPrompt:
    def test_contains_player_name(self):
        prompt = build_system_prompt(
            "Alice", PERSONALITIES["kuzuryu"], GameConfig()
        )
        assert "Alice" in prompt

    def test_contains_multiplier(self):
        prompt = build_system_prompt(
            "Bob", PERSONALITIES["kuzuryu"], GameConfig()
        )
        assert "0.8" in prompt

    def test_contains_threshold(self):
        prompt = build_system_prompt(
            "Bob", PERSONALITIES["kuzuryu"], GameConfig()
        )
        assert "-10" in prompt

    def test_contains_choice_instruction(self):
        prompt = build_system_prompt(
            "Bob", PERSONALITIES["kuzuryu"], GameConfig()
        )
        assert "CHOICE:" in prompt

    def test_contains_personality(self):
        prompt = build_system_prompt(
            "Chishiya", PERSONALITIES["chishiya"], GameConfig()
        )
        assert "unpredictab" in prompt.lower()

    def test_custom_config_values(self):
        config = GameConfig(multiplier=0.5, elimination_threshold=-5)
        prompt = build_system_prompt(
            "Dave", PERSONALITIES["daimon"], config
        )
        assert "0.5" in prompt
        assert "-5" in prompt


# --- build_round_prompt ---


class TestBuildRoundPrompt:
    @pytest.fixture
    def basic_state(self) -> GameState:
        return GameState(
            config=GameConfig(),
            phase=GamePhase.IN_PROGRESS,
            round_number=0,
            players=[
                PlayerState(name="Alice", score=0),
                PlayerState(name="Bob", score=-2),
                PlayerState(name="Carol", score=-7),
            ],
            active_rules=[],
            history=[],
        )

    def test_contains_player_name(self, basic_state: GameState):
        prompt = build_round_prompt(basic_state, "Alice")
        assert "Alice" in prompt

    def test_shows_all_scores(self, basic_state: GameState):
        prompt = build_round_prompt(basic_state, "Alice")
        assert "-2" in prompt
        assert "-7" in prompt

    def test_marks_danger(self, basic_state: GameState):
        # Carol at -7 with threshold -10 -> within 5 -> DANGER
        prompt = build_round_prompt(basic_state, "Alice")
        assert "DANGER" in prompt

    def test_marks_critical(self):
        state = GameState(
            config=GameConfig(),
            phase=GamePhase.IN_PROGRESS,
            round_number=5,
            players=[
                PlayerState(name="A", score=-9),
                PlayerState(name="B", score=0),
            ],
            active_rules=[],
            history=[],
        )
        prompt = build_round_prompt(state, "B")
        assert "CRITICAL" in prompt

    def test_shows_round_number(self, basic_state: GameState):
        prompt = build_round_prompt(basic_state, "Alice")
        assert "ROUND 1" in prompt

    def test_no_history_message(self, basic_state: GameState):
        prompt = build_round_prompt(basic_state, "Alice")
        assert "No rounds played yet" in prompt

    def test_shows_no_active_rules(self, basic_state: GameState):
        prompt = build_round_prompt(basic_state, "Alice")
        assert "None yet" in prompt

    def test_shows_active_rules(self):
        state = GameState(
            config=GameConfig(),
            phase=GamePhase.IN_PROGRESS,
            round_number=3,
            players=[
                PlayerState(name="A", score=-5),
                PlayerState(name="B", score=-3),
            ],
            active_rules=[RuleType.DUPLICATE_INVALIDATION],
            history=[],
        )
        prompt = build_round_prompt(state, "A")
        assert "Duplicate Invalidation" in prompt

    def test_shows_history(self):
        outcome = RoundOutcome(
            target=24.0,
            winners=["Bob"],
            penalties={"Alice": -1, "Bob": 0, "Carol": -1},
        )
        record = RoundRecord(
            round_number=1,
            choices={"Alice": 10, "Bob": 20, "Carol": 30},
            outcome=outcome,
            scores_after={"Alice": -1, "Bob": 0, "Carol": -1},
        )
        state = GameState(
            config=GameConfig(),
            phase=GamePhase.IN_PROGRESS,
            round_number=1,
            players=[
                PlayerState(name="Alice", score=-1),
                PlayerState(name="Bob", score=0),
                PlayerState(name="Carol", score=-1),
            ],
            active_rules=[],
            history=[record],
        )
        prompt = build_round_prompt(state, "Alice")
        assert "Round 1" in prompt
        assert "24.0" in prompt

    def test_shows_eliminated_players(self):
        state = GameState(
            config=GameConfig(),
            phase=GamePhase.IN_PROGRESS,
            round_number=5,
            players=[
                PlayerState(name="A", score=-3),
                PlayerState(name="B", score=-1),
                PlayerState(
                    name="C", score=-10, status=PlayerStatus.ELIMINATED
                ),
            ],
            active_rules=[RuleType.DUPLICATE_INVALIDATION],
            history=[],
        )
        prompt = build_round_prompt(state, "A")
        assert "ELIMINATED" in prompt

    def test_history_limit(self):
        """Only the last N rounds are shown."""
        records = []
        for i in range(1, 8):
            outcome = RoundOutcome(
                target=20.0,
                winners=["A"],
                penalties={"A": 0, "B": -1},
            )
            records.append(
                RoundRecord(
                    round_number=i,
                    choices={"A": 20, "B": 40},
                    outcome=outcome,
                    scores_after={"A": 0, "B": -i},
                )
            )
        state = GameState(
            config=GameConfig(),
            phase=GamePhase.IN_PROGRESS,
            round_number=7,
            players=[
                PlayerState(name="A", score=0),
                PlayerState(name="B", score=-7),
            ],
            active_rules=[],
            history=records,
        )
        prompt = build_round_prompt(state, "A", history_limit=3)
        # Should show rounds 5, 6, 7 but not 1, 2, 3, 4
        assert "Round 5" in prompt
        assert "Round 7" in prompt
        assert "Round 1" not in prompt


# --- Personality definitions ---


class TestPersonalities:
    def test_all_keys_present(self):
        expected = {"kuzuryu", "chishiya", "daimon", "yashige", "asuma"}
        assert set(PERSONALITIES.keys()) == expected

    def test_all_have_required_fields(self):
        for key, p in PERSONALITIES.items():
            assert isinstance(p, Personality)
            assert len(p.name) > 0
            assert len(p.description) > 0
            assert len(p.strategy_prompt) > 0

    def test_lookup_by_key(self):
        assert PERSONALITIES["kuzuryu"].name == "Kuzuryu"
        assert PERSONALITIES["chishiya"].name == "Chishiya"
        assert PERSONALITIES["daimon"].name == "Daimon"
        assert PERSONALITIES["yashige"].name == "Yashige"
        assert PERSONALITIES["asuma"].name == "Asuma"
