"""CLI entry point for the King of Diamonds game."""

import argparse
import sys

from dotenv import load_dotenv

from game.models import GameConfig
from players.human_player import HumanPlayer
from players.base import Player
from players.llm_player import LLMPlayer
from runner import run_game
from ui.terminal import TerminalDisplay

load_dotenv()

# Default roster — actual King of Diamonds game participants from the manga
_DEFAULT_ROSTER: list[tuple[str, str]] = [
    ("Kuzuryu", "kuzuryu"),
    ("Chishiya", "chishiya"),
    ("Daimon", "daimon"),
    ("Yashige", "yashige"),
    ("Asuma", "asuma"),
]


def _build_players(
    count: int, include_human: bool, model: str,
) -> list[Player]:
    """Build the player roster from defaults."""
    players: list[Player] = []

    if include_human:
        players.append(HumanPlayer("You"))
        count -= 1

    for i in range(min(count, len(_DEFAULT_ROSTER))):
        name, personality = _DEFAULT_ROSTER[i]
        players.append(LLMPlayer(name, model=model, personality=personality))

    return players


def main() -> None:
    """Parse arguments and run the game."""
    parser = argparse.ArgumentParser(
        description="King of Diamonds — Beauty Contest game",
    )
    parser.add_argument(
        "--players", type=int, default=5,
        help="Number of AI players (default: 5)",
    )
    parser.add_argument(
        "--human", action="store_true",
        help="Join as a human player",
    )
    parser.add_argument(
        "--speed", type=float, default=1.0,
        help="Display speed multiplier (0=instant, 1=normal)",
    )
    parser.add_argument(
        "--no-reasoning", action="store_true",
        help="Hide LLM reasoning panels",
    )
    parser.add_argument(
        "--threshold", type=int, default=-10,
        help="Elimination score threshold (default: -10)",
    )
    parser.add_argument(
        "--model", type=str, default="openai/gpt-4o-mini",
        help="LLM model to use (default: openai/gpt-4o-mini)",
    )

    args = parser.parse_args()

    players = _build_players(args.players, args.human, args.model)
    config = GameConfig(elimination_threshold=args.threshold)
    display = TerminalDisplay(
        delay=args.speed,
        show_reasoning=not args.no_reasoning,
    )

    game = run_game(players, config=config, display=display)

    winner = game.winner
    sys.exit(0 if winner else 1)


if __name__ == "__main__":
    main()
