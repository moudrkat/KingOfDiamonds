"""Data models for the King of Diamonds game."""

from enum import Enum, auto

from pydantic import BaseModel, Field


class PlayerStatus(str, Enum):
    """Whether a player is still in the game."""

    ALIVE = "alive"
    ELIMINATED = "eliminated"


class GamePhase(str, Enum):
    """Current phase of the game lifecycle."""

    LOBBY = "lobby"
    IN_PROGRESS = "in_progress"
    FINISHED = "finished"


class RuleType(Enum):
    """Progressive rules activated as players are eliminated."""

    DUPLICATE_INVALIDATION = auto()
    EXACT_MATCH_BONUS = auto()
    ZERO_HUNDRED_COUNTER = auto()


class GameConfig(BaseModel, frozen=True):
    """Immutable configuration for a game instance."""

    min_choice: int = 0
    max_choice: int = 100
    multiplier: float = 0.8
    elimination_threshold: int = -10


class PlayerState(BaseModel):
    """Mutable state of a single player during a game."""

    name: str
    score: int = 0
    status: PlayerStatus = PlayerStatus.ALIVE

    @property
    def is_alive(self) -> bool:
        return self.status == PlayerStatus.ALIVE


class RoundOutcome(BaseModel, frozen=True):
    """
    Result of resolving a single round (pure computation output).

    Produced by the resolver. Contains no game-level state mutations,
    only the computed results of the round's choices.
    """

    target: float
    winners: list[str]
    invalidated_players: list[str] = Field(default_factory=list)
    penalties: dict[str, int] = Field(default_factory=dict)
    is_exact_match: bool = False


class RoundRecord(BaseModel, frozen=True):
    """
    Full historical record of a completed round.

    Includes both the resolver output and the engine-level consequences
    (eliminations, rule changes, score snapshots).
    """

    round_number: int
    choices: dict[str, int]
    outcome: RoundOutcome
    eliminations: list[str] = Field(default_factory=list)
    rules_added: list[RuleType] = Field(default_factory=list)
    scores_after: dict[str, int] = Field(default_factory=dict)
    active_rules: list[RuleType] = Field(default_factory=list)


class GameState(BaseModel, frozen=True):
    """Complete snapshot of game state (for passing to players/UI)."""

    config: GameConfig
    phase: GamePhase
    round_number: int
    players: list[PlayerState]
    active_rules: list[RuleType]
    history: list[RoundRecord]
    total_eliminations: int = 0
