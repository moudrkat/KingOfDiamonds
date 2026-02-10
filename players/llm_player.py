"""LLM-powered player using litellm for multi-provider support."""

import logging
import random
from typing import Any, Callable

from game.models import GameState
from players.base import Player
from players.prompts import (
    PERSONALITIES,
    Personality,
    build_retry_prompt,
    build_round_prompt,
    build_system_prompt,
    parse_choice,
    parse_dialogue,
)

logger = logging.getLogger(__name__)

# Type alias for the completion callable (compatible with litellm.completion).
CompletionFn = Callable[..., Any]


def _default_completion(**kwargs: Any) -> Any:
    """Default completion function using litellm (lazy import)."""
    try:
        import litellm
    except ImportError:
        raise ImportError(
            "litellm is required for LLM players. "
            "Install with: pip install 'king-of-diamonds[llm]'"
        ) from None
    return litellm.completion(**kwargs)


class LLMPlayer(Player):
    """
    Player powered by a Large Language Model.

    Uses litellm for multi-provider support (OpenAI, Anthropic,
    local models via Ollama, etc.).

    Each round the LLM receives the full game state and reasons
    step-by-step before outputting its choice.
    """

    def __init__(
        self,
        name: str,
        model: str = "gpt-4o-mini",
        personality: Personality | str = "kuzuryu",
        temperature: float = 0.7,
        max_retries: int = 3,
        completion_fn: CompletionFn | None = None,
    ) -> None:
        super().__init__(name)
        self._model = model
        self._personality = (
            PERSONALITIES[personality]
            if isinstance(personality, str)
            else personality
        )
        self._temperature = temperature
        self._max_retries = max_retries
        self._completion_fn = completion_fn or _default_completion
        self._last_reasoning: str | None = None
        self._last_dialogue: str | None = None
        self._system_prompt: str | None = None

    @property
    def personality(self) -> Personality:
        return self._personality

    @property
    def model(self) -> str:
        return self._model

    @property
    def last_reasoning(self) -> str | None:
        """The LLM's full reasoning from the most recent round."""
        return self._last_reasoning

    @property
    def last_dialogue(self) -> str | None:
        """The character's in-character dialogue from the most recent round."""
        return self._last_dialogue

    def choose(self, game_state: GameState) -> int:
        """
        Ask the LLM to choose a number for this round.

        Sends the game state formatted as a prompt, parses the response,
        and retries up to max_retries times if parsing fails.
        Falls back to a random choice if all retries are exhausted.
        """
        # Build system prompt once (config doesn't change mid-game)
        if self._system_prompt is None:
            self._system_prompt = build_system_prompt(
                self.name, self._personality, game_state.config
            )

        round_prompt = build_round_prompt(game_state, self.name)
        messages: list[dict[str, str]] = [
            {"role": "system", "content": self._system_prompt},
            {"role": "user", "content": round_prompt},
        ]

        config = game_state.config

        for attempt in range(self._max_retries):
            content = self._call_llm(messages)
            self._last_reasoning = content
            self._last_dialogue = parse_dialogue(content)

            choice = parse_choice(content, config.min_choice, config.max_choice)
            if choice is not None:
                logger.info(
                    "%s (round %d) chose %d",
                    self.name,
                    game_state.round_number + 1,
                    choice,
                )
                return choice

            logger.warning(
                "%s: failed to parse choice (attempt %d/%d): %.100s",
                self.name,
                attempt + 1,
                self._max_retries,
                content,
            )

            # Append failed exchange and retry prompt
            messages.append({"role": "assistant", "content": content})
            messages.append({
                "role": "user",
                "content": build_retry_prompt(
                    config.min_choice, config.max_choice
                ),
            })

        # Final fallback
        fallback = random.randint(config.min_choice, config.max_choice)
        logger.error(
            "%s: all retries exhausted, falling back to random choice %d",
            self.name,
            fallback,
        )
        return fallback

    def _call_llm(self, messages: list[dict[str, str]]) -> str:
        """Make an LLM API call and return the response content string."""
        response = self._completion_fn(
            model=self._model,
            messages=messages,
            temperature=self._temperature,
        )
        return response.choices[0].message.content
