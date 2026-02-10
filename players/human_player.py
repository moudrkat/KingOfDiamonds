"""Human player that reads input from the terminal."""

from game.models import GameState
from players.base import Player


class HumanPlayer(Player):
    """Interactive player that prompts for keyboard input each round."""

    def choose(self, game_state: GameState) -> int:
        config = game_state.config
        while True:
            try:
                raw = input(
                    f"\n{self.name}, choose a number "
                    f"({config.min_choice}-{config.max_choice}): "
                )
                number = int(raw.strip())
                if config.min_choice <= number <= config.max_choice:
                    return number
                print(
                    f"  Must be between "
                    f"{config.min_choice} and {config.max_choice}."
                )
            except ValueError:
                print("  Please enter a valid integer.")
            except (EOFError, KeyboardInterrupt):
                print()
                raise
