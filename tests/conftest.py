"""Shared fixtures for the King of Diamonds test suite."""

import pytest

from game.engine import Game
from game.models import GameConfig


@pytest.fixture
def default_config() -> GameConfig:
    return GameConfig()


@pytest.fixture
def lenient_config() -> GameConfig:
    """Config with a small elimination threshold for faster test games."""
    return GameConfig(elimination_threshold=-3)


@pytest.fixture
def three_player_game() -> Game:
    return Game(["Alice", "Bob", "Carol"])


@pytest.fixture
def five_player_game() -> Game:
    return Game(["Alice", "Bob", "Carol", "Dave", "Eve"])


@pytest.fixture
def three_player_lenient(lenient_config: GameConfig) -> Game:
    """3-player game where elimination happens at -3 (fast for testing)."""
    return Game(["Alice", "Bob", "Carol"], config=lenient_config)
