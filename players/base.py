"""Abstract base class for all player types."""

from abc import ABC, abstractmethod

from game.models import GameState, RoundRecord


class Player(ABC):
    """
    Base class for King of Diamonds players.

    Each player implementation must provide a `choose` method that
    returns an integer choice for the current round.
    """

    def __init__(self, name: str) -> None:
        self._name = name

    @property
    def name(self) -> str:
        return self._name

    @abstractmethod
    def choose(self, game_state: GameState) -> int:
        """
        Choose a number for this round.

        Args:
            game_state: Complete current game state including scores,
                        active rules, and round history.

        Returns:
            An integer between game_state.config.min_choice and
            game_state.config.max_choice (inclusive).
        """
        ...

    def on_round_result(self, record: RoundRecord) -> None:
        """Called after each round with the result. Override if needed."""

    def __repr__(self) -> str:
        return f"{type(self).__name__}({self._name!r})"
