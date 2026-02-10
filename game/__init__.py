"""King of Diamonds - core game package."""

from game.engine import Game, GameError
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
from game.rules import get_rule_info, get_rules_for_elimination_count

__all__ = [
    "Game",
    "GameConfig",
    "GameError",
    "GamePhase",
    "GameState",
    "PlayerState",
    "PlayerStatus",
    "RoundOutcome",
    "RoundRecord",
    "RuleType",
    "get_rule_info",
    "get_rules_for_elimination_count",
]
