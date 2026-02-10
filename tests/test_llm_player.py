"""Tests for the LLM player with mocked API calls."""

from unittest.mock import MagicMock

import pytest

from game.models import GameConfig, GamePhase, GameState, PlayerState
from players.llm_player import LLMPlayer
from players.prompts import KUZURYU


def _make_mock_completion(content: str):
    """Create a mock completion function returning fixed content."""

    def mock_fn(**kwargs):
        response = MagicMock()
        response.choices = [MagicMock()]
        response.choices[0].message.content = content
        return response

    return mock_fn


def _make_sequential_mock(*contents: str):
    """Create a mock returning different content on successive calls."""
    calls: list[str] = list(contents)
    index = {"i": 0}

    def mock_fn(**kwargs):
        idx = min(index["i"], len(calls) - 1)
        index["i"] += 1
        response = MagicMock()
        response.choices = [MagicMock()]
        response.choices[0].message.content = calls[idx]
        return response

    return mock_fn


@pytest.fixture
def basic_state() -> GameState:
    return GameState(
        config=GameConfig(),
        phase=GamePhase.IN_PROGRESS,
        round_number=0,
        players=[
            PlayerState(name="Alice", score=0),
            PlayerState(name="Bob", score=0),
        ],
        active_rules=[],
        history=[],
    )


class TestLLMPlayerChoice:
    def test_parses_explicit_choice(self, basic_state: GameState):
        mock = _make_mock_completion(
            "Let me think carefully...\n\nCHOICE: 32"
        )
        player = LLMPlayer("Alice", completion_fn=mock)
        assert player.choose(basic_state) == 32

    def test_parses_inline_number(self, basic_state: GameState):
        mock = _make_mock_completion("I'll go with 45 as my answer")
        player = LLMPlayer("Alice", completion_fn=mock)
        assert player.choose(basic_state) == 45

    def test_retries_on_invalid_then_succeeds(self, basic_state: GameState):
        mock = _make_sequential_mock(
            "Hmm, this is really hard to decide...",  # no number
            "CHOICE: 28",
        )
        player = LLMPlayer("Alice", completion_fn=mock, max_retries=3)
        assert player.choose(basic_state) == 28

    def test_falls_back_to_random_after_all_retries(
        self, basic_state: GameState
    ):
        mock = _make_mock_completion("No numbers whatsoever!")
        player = LLMPlayer("Alice", completion_fn=mock, max_retries=2)
        choice = player.choose(basic_state)
        assert 0 <= choice <= 100

    def test_choice_zero(self, basic_state: GameState):
        mock = _make_mock_completion("CHOICE: 0")
        player = LLMPlayer("Alice", completion_fn=mock)
        assert player.choose(basic_state) == 0

    def test_choice_hundred(self, basic_state: GameState):
        mock = _make_mock_completion("CHOICE: 100")
        player = LLMPlayer("Alice", completion_fn=mock)
        assert player.choose(basic_state) == 100


class TestLLMPlayerState:
    def test_stores_last_reasoning(self, basic_state: GameState):
        reasoning = (
            "The target should be around 32 based on analysis.\n\n"
            "CHOICE: 32"
        )
        mock = _make_mock_completion(reasoning)
        player = LLMPlayer("Alice", completion_fn=mock)
        player.choose(basic_state)
        assert player.last_reasoning == reasoning

    def test_last_reasoning_none_before_first_choice(self):
        mock = _make_mock_completion("CHOICE: 50")
        player = LLMPlayer("Alice", completion_fn=mock)
        assert player.last_reasoning is None

    def test_last_reasoning_updates_each_round(
        self, basic_state: GameState
    ):
        mock = _make_sequential_mock(
            "Round 1 analysis\nCHOICE: 30",
            "Round 2 analysis\nCHOICE: 25",
        )
        player = LLMPlayer("Alice", completion_fn=mock)
        player.choose(basic_state)
        assert "Round 1" in player.last_reasoning  # type: ignore[operator]
        player.choose(basic_state)
        assert "Round 2" in player.last_reasoning  # type: ignore[operator]


class TestLLMPlayerConfig:
    def test_personality_string_lookup(self, basic_state: GameState):
        mock = _make_mock_completion("CHOICE: 50")
        player = LLMPlayer("Alice", personality="chishiya", completion_fn=mock)
        assert player.personality.name == "Chishiya"
        player.choose(basic_state)

    def test_personality_object(self, basic_state: GameState):
        mock = _make_mock_completion("CHOICE: 50")
        player = LLMPlayer(
            "Alice", personality=KUZURYU, completion_fn=mock
        )
        assert player.personality.name == "Kuzuryu"

    def test_model_property(self):
        mock = _make_mock_completion("CHOICE: 50")
        player = LLMPlayer(
            "Alice", model="claude-3-haiku-20240307", completion_fn=mock
        )
        assert player.model == "claude-3-haiku-20240307"

    def test_repr(self):
        mock = _make_mock_completion("CHOICE: 50")
        player = LLMPlayer("Alice", completion_fn=mock)
        assert "LLMPlayer" in repr(player)
        assert "Alice" in repr(player)


class TestLLMPlayerAPIInteraction:
    def test_passes_model_to_completion(self, basic_state: GameState):
        calls: list[dict] = []

        def tracking_mock(**kwargs):
            calls.append(kwargs)
            response = MagicMock()
            response.choices = [MagicMock()]
            response.choices[0].message.content = "CHOICE: 40"
            return response

        player = LLMPlayer(
            "Alice",
            model="test-model",
            temperature=0.5,
            completion_fn=tracking_mock,
        )
        player.choose(basic_state)

        assert len(calls) == 1
        assert calls[0]["model"] == "test-model"
        assert calls[0]["temperature"] == 0.5
        assert len(calls[0]["messages"]) == 2
        assert calls[0]["messages"][0]["role"] == "system"
        assert calls[0]["messages"][1]["role"] == "user"

    def test_retry_appends_messages(self, basic_state: GameState):
        calls: list[dict] = []

        def tracking_mock(**kwargs):
            calls.append(kwargs)
            response = MagicMock()
            response.choices = [MagicMock()]
            # First call returns no number, second returns valid
            content = (
                "CHOICE: 35" if len(calls) > 1 else "I'm not sure..."
            )
            response.choices[0].message.content = content
            return response

        player = LLMPlayer("Alice", completion_fn=tracking_mock, max_retries=3)
        choice = player.choose(basic_state)

        assert choice == 35
        assert len(calls) == 2
        # Second call should have 4 messages: system, user, assistant (failed), user (retry)
        assert len(calls[1]["messages"]) == 4
        assert calls[1]["messages"][2]["role"] == "assistant"
        assert calls[1]["messages"][3]["role"] == "user"
