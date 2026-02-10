"""Deterministic player strategies for testing and as baseline opponents."""

import random

from game.models import GameState
from players.base import Player


class RandomPlayer(Player):
    """Picks uniformly at random from the valid range each round."""

    def __init__(self, name: str, seed: int | None = None) -> None:
        super().__init__(name)
        self._rng = random.Random(seed)

    def choose(self, game_state: GameState) -> int:
        return self._rng.randint(
            game_state.config.min_choice,
            game_state.config.max_choice,
        )


class FixedPlayer(Player):
    """Always picks the same predetermined number. Useful for testing."""

    def __init__(self, name: str, number: int) -> None:
        super().__init__(name)
        self._number = number

    def choose(self, game_state: GameState) -> int:
        return self._number


class NaivePlayer(Player):
    """
    Level-1 thinker: assumes average = midpoint of range,
    picks midpoint * multiplier.

    With default config this always picks 40 (= 50 * 0.8).
    """

    def choose(self, game_state: GameState) -> int:
        config = game_state.config
        midpoint = (config.min_choice + config.max_choice) / 2
        return round(midpoint * config.multiplier)


class TrendFollower(Player):
    """
    Adapts based on the previous round's target.

    First round: behaves like NaivePlayer.
    Subsequent rounds: predicts the group will cluster around the last
    target, so picks last_target * multiplier.
    """

    def choose(self, game_state: GameState) -> int:
        config = game_state.config

        if not game_state.history:
            midpoint = (config.min_choice + config.max_choice) / 2
            return round(midpoint * config.multiplier)

        last_target = game_state.history[-1].outcome.target
        prediction = last_target * config.multiplier
        return max(
            config.min_choice,
            min(config.max_choice, round(prediction)),
        )
