"""Game loop orchestrator — bridges game engine, players, and UI."""

from game.engine import Game
from game.models import GameConfig, GamePhase, GameState
from players.base import Player
from ui.terminal import TerminalDisplay


def run_game(
    players: list[Player],
    config: GameConfig | None = None,
    display: TerminalDisplay | None = None,
) -> Game:
    """Run a complete game from start to finish.

    Args:
        players: List of Player instances to compete.
        config: Game configuration (defaults to standard rules).
        display: Terminal display for rendering (defaults to new TerminalDisplay).

    Returns:
        The completed Game instance.
    """
    config = config or GameConfig()
    display = display or TerminalDisplay()

    player_names = [p.name for p in players]
    game = Game(player_names, config=config)
    player_map = {p.name: p for p in players}

    display.show_game_start(game.get_state())

    try:
        _game_loop(game, player_map, display)
    except KeyboardInterrupt:
        display.show_interrupted()

    display.show_game_over(game.get_state())
    return game


def _game_loop(
    game: Game,
    player_map: dict[str, Player],
    display: TerminalDisplay,
) -> None:
    """Main game loop — collect choices, play rounds, display results."""
    while game.phase == GamePhase.IN_PROGRESS:
        state = game.get_state()
        display.show_round_start(state)

        choices, reasoning, dialogue = _collect_choices(
            game.alive_player_names, player_map, state, display
        )

        record = game.play_round(choices)

        # Notify players
        for name in choices:
            player_map[name].on_round_result(record)

        display.show_round_result(record, game.get_state(), reasoning, dialogue)


def _collect_choices(
    alive_names: list[str],
    player_map: dict[str, Player],
    state: GameState,
    display: TerminalDisplay,
) -> tuple[dict[str, int], dict[str, str | None], dict[str, str | None]]:
    """Gather choices, reasoning, and dialogue from all alive players."""
    choices: dict[str, int] = {}
    reasoning: dict[str, str | None] = {}
    dialogue: dict[str, str | None] = {}

    for name in alive_names:
        display.show_player_thinking(name)
        player = player_map[name]
        choices[name] = player.choose(state)
        reasoning[name] = getattr(player, "last_reasoning", None)
        dialogue[name] = getattr(player, "last_dialogue", None)

    return choices, reasoning, dialogue
