"""Adapter bridging the Game engine and LLM players into Streamlit's session model."""

from typing import Any, Callable

from game.engine import Game
from game.models import GameConfig, GameState
from players.llm_player import LLMPlayer

# Default roster — actual King of Diamonds game participants from the manga.
DEFAULT_ROSTER: list[tuple[str, str]] = [
    ("Kuzuryu", "kuzuryu"),
    ("Chishiya", "chishiya"),
    ("Daimon", "daimon"),
    ("Yashige", "yashige"),
    ("Asuma", "asuma"),
]


def make_completion_fn(api_key: str) -> Callable[..., Any]:
    """Create a litellm completion callable with an injected API key."""
    import litellm

    def _completion(**kwargs: Any) -> Any:
        return litellm.completion(api_key=api_key, **kwargs)

    return _completion


def create_players(
    api_key: str,
    model: str,
    count: int,
) -> dict[str, LLMPlayer]:
    """Create *count* LLM players drawn from the default roster.

    Returns a name -> LLMPlayer mapping.
    """
    completion_fn = make_completion_fn(api_key)
    players: dict[str, LLMPlayer] = {}

    for i in range(min(count, len(DEFAULT_ROSTER))):
        name, personality_key = DEFAULT_ROSTER[i]
        players[name] = LLMPlayer(
            name=name,
            model=model,
            personality=personality_key,
            completion_fn=completion_fn,
        )

    return players


def create_game(
    player_names: list[str],
    config: GameConfig | None = None,
) -> Game:
    """Create a new Game instance."""
    return Game(player_names, config=config)


def collect_ai_choices(
    players: dict[str, LLMPlayer],
    game_state: GameState,
    alive_names: list[str],
    on_player_start: Callable[[str, int, int], None] | None = None,
) -> tuple[dict[str, int], dict[str, str | None], dict[str, str | None]]:
    """Collect choices from all alive AI players.

    Args:
        players: Name -> LLMPlayer mapping.
        game_state: Current game state snapshot.
        alive_names: Names of alive players to query (AI only).
        on_player_start: Optional callback(name, index, total) called before
            each player's LLM call, useful for progress display.

    Returns:
        (choices, reasoning, dialogue) -- three dicts keyed by player name.
    """
    choices: dict[str, int] = {}
    reasoning: dict[str, str | None] = {}
    dialogue: dict[str, str | None] = {}

    total = len(alive_names)

    for idx, name in enumerate(alive_names):
        if name not in players:
            continue
        if on_player_start:
            on_player_start(name, idx, total)
        player = players[name]
        choices[name] = player.choose(game_state)
        reasoning[name] = player.last_reasoning
        dialogue[name] = player.last_dialogue

    return choices, reasoning, dialogue
