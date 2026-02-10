"""
Game engine - manages game state and orchestrates rounds.

The Game class is the single source of truth for game state.
It delegates round computation to the resolver and manages
score tracking, eliminations, and rule progression.
"""

from game.models import (
    GameConfig,
    GamePhase,
    GameState,
    PlayerState,
    PlayerStatus,
    RoundRecord,
    RuleType,
)
from game.resolver import resolve_round
from game.rules import get_rules_for_elimination_count


class GameError(Exception):
    """Raised for invalid game operations."""


class Game:
    """
    King of Diamonds game state machine.

    Manages players, scores, rules, and round progression.
    Does not handle player input - receives choices externally
    and processes them through the resolver.
    """

    def __init__(
        self,
        player_names: list[str],
        config: GameConfig | None = None,
    ) -> None:
        _validate_player_names(player_names)

        self._config = config or GameConfig()
        self._players: dict[str, PlayerState] = {
            name: PlayerState(name=name) for name in player_names
        }
        self._active_rules: set[RuleType] = set()
        self._history: list[RoundRecord] = []
        self._round_number = 0
        self._total_eliminations = 0
        self._phase = GamePhase.IN_PROGRESS

    # --- Public properties ---

    @property
    def config(self) -> GameConfig:
        return self._config

    @property
    def round_number(self) -> int:
        return self._round_number

    @property
    def phase(self) -> GamePhase:
        return self._phase

    @property
    def active_rules(self) -> list[RuleType]:
        return sorted(self._active_rules, key=lambda r: r.value)

    @property
    def players(self) -> list[PlayerState]:
        return list(self._players.values())

    @property
    def alive_players(self) -> list[PlayerState]:
        return [p for p in self._players.values() if p.is_alive]

    @property
    def alive_player_names(self) -> list[str]:
        return [p.name for p in self.alive_players]

    @property
    def history(self) -> list[RoundRecord]:
        return list(self._history)

    @property
    def winner(self) -> PlayerState | None:
        """Return the winner if the game is finished with one survivor, else None."""
        if self._phase != GamePhase.FINISHED:
            return None
        alive = self.alive_players
        return alive[0] if alive else None

    # --- Public methods ---

    def get_player(self, name: str) -> PlayerState:
        """Get a player's state by name."""
        if name not in self._players:
            raise GameError(f"Unknown player: {name}")
        return self._players[name]

    def get_state(self) -> GameState:
        """Return a snapshot of the current game state."""
        return GameState(
            config=self._config,
            phase=self._phase,
            round_number=self._round_number,
            players=list(self._players.values()),
            active_rules=self.active_rules,
            history=list(self._history),
            total_eliminations=self._total_eliminations,
        )

    def play_round(self, choices: dict[str, int]) -> RoundRecord:
        """
        Play a single round with the given choices.

        Args:
            choices: Mapping of alive player name -> chosen number (0-100).
                     Must include exactly all alive players.

        Returns:
            RoundRecord with full details of what happened.

        Raises:
            GameError: If game is not in progress or choices are invalid.
        """
        self._ensure_in_progress()
        _validate_choices(choices, self.alive_player_names, self._config)

        self._round_number += 1

        # Pure computation
        outcome = resolve_round(
            choices, self._active_rules, self._config.multiplier
        )

        # State mutations
        self._apply_penalties(outcome.penalties)
        eliminations = self._process_eliminations()
        rules_added = self._activate_new_rules()

        if len(self.alive_players) <= 1:
            self._phase = GamePhase.FINISHED

        # Record history
        record = RoundRecord(
            round_number=self._round_number,
            choices=dict(choices),
            outcome=outcome,
            eliminations=eliminations,
            rules_added=rules_added,
            scores_after=self._snapshot_scores(),
            active_rules=self.active_rules,
        )
        self._history.append(record)

        return record

    # --- Private helpers ---

    def _ensure_in_progress(self) -> None:
        if self._phase != GamePhase.IN_PROGRESS:
            raise GameError("Game is not in progress")

    def _apply_penalties(self, penalties: dict[str, int]) -> None:
        for name, change in penalties.items():
            self._players[name].score += change

    def _process_eliminations(self) -> list[str]:
        eliminated: list[str] = []
        for player in self.alive_players:
            if player.score <= self._config.elimination_threshold:
                player.status = PlayerStatus.ELIMINATED
                self._total_eliminations += 1
                eliminated.append(player.name)
        return eliminated

    def _activate_new_rules(self) -> list[RuleType]:
        target_rules = get_rules_for_elimination_count(
            self._total_eliminations
        )
        added: list[RuleType] = []
        for rule in target_rules:
            if rule not in self._active_rules:
                self._active_rules.add(rule)
                added.append(rule)
        return added

    def _snapshot_scores(self) -> dict[str, int]:
        return {name: p.score for name, p in self._players.items()}


# --- Module-level validation helpers ---


def _validate_player_names(names: list[str]) -> None:
    """Validate player names at game creation."""
    if len(names) < 2:
        raise GameError("At least 2 players required")
    if len(names) != len(set(names)):
        raise GameError("Player names must be unique")


def _validate_choices(
    choices: dict[str, int],
    alive_names: list[str],
    config: GameConfig,
) -> None:
    """Validate that choices cover all alive players with legal values."""
    alive_set = set(alive_names)
    provided_set = set(choices.keys())

    if provided_set != alive_set:
        missing = alive_set - provided_set
        extra = provided_set - alive_set
        parts = []
        if missing:
            parts.append(f"missing: {sorted(missing)}")
        if extra:
            parts.append(f"unexpected: {sorted(extra)}")
        raise GameError(f"Invalid choices - {', '.join(parts)}")

    for name, number in choices.items():
        if not isinstance(number, int):
            raise GameError(
                f"Choice for {name} must be an integer, "
                f"got {type(number).__name__}"
            )
        if not (config.min_choice <= number <= config.max_choice):
            raise GameError(
                f"Choice {number} for {name} is out of range "
                f"[{config.min_choice}, {config.max_choice}]"
            )
