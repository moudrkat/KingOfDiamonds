"""Rich terminal display for the King of Diamonds game."""

import time

from rich.box import DOUBLE, HEAVY, ROUNDED
from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

from game.models import GameState, PlayerStatus, RoundRecord, RuleType
from game.rules import get_rule_info


def _hp_bar(score: int, threshold: int, width: int = 8) -> Text:
    """Render a colored HP bar based on distance from elimination threshold."""
    distance = score - threshold
    # Fraction of "life" remaining — full at 0 score, empty at threshold
    total_range = abs(threshold)
    fraction = max(0.0, min(1.0, distance / total_range)) if total_range else 0.0
    filled = round(fraction * width)
    empty = width - filled

    if distance <= 2:
        style = "bold red"
    elif distance <= 5:
        style = "bold yellow"
    else:
        style = "bold green"

    bar = Text()
    bar.append("\u2588" * filled, style=style)
    bar.append("\u2591" * empty, style="dim")
    return bar


def _score_style(score: int, threshold: int) -> str:
    """Return a Rich style string for a score value."""
    distance = score - threshold
    if distance <= 2:
        return "bold red"
    elif distance <= 5:
        return "bold yellow"
    return "bold green"


class TerminalDisplay:
    """Rich terminal display for game events."""

    def __init__(
        self,
        console: Console | None = None,
        delay: float = 1.0,
        show_reasoning: bool = True,
    ) -> None:
        self.console = console or Console()
        self.delay = delay
        self.show_reasoning = show_reasoning

    def _pause(self, multiplier: float = 1.0) -> None:
        """Sleep for delay * multiplier seconds."""
        if self.delay > 0:
            time.sleep(self.delay * multiplier)

    def show_game_start(self, state: GameState) -> None:
        """Display the game title and player roster."""
        title = Text("KING OF DIAMONDS", style="bold red on black", justify="center")
        self.console.print(Panel(title, box=DOUBLE, style="red"))

        self.console.print()
        self.console.print("[bold]Players:[/bold]")
        for player in state.players:
            self.console.print(f"  \u2666 {player.name}")

        self.console.print()
        self.console.print("[dim]Rules: Choose 0\u2013100. Target = mean \u00d7 0.8. Closest wins.[/dim]")
        self.console.print(f"[dim]Elimination at {state.config.elimination_threshold} points.[/dim]")
        self.console.print()
        self._pause()

    def show_round_start(self, state: GameState) -> None:
        """Display round header, scoreboard, active rules, and recent history."""
        # Round header
        self.console.rule(f"[bold cyan]Round {state.round_number + 1}[/bold cyan]")
        self.console.print()

        # Scoreboard
        table = Table(
            title="Scoreboard",
            box=ROUNDED,
            show_header=True,
            header_style="bold",
        )
        table.add_column("Player", style="bold")
        table.add_column("Score", justify="right")
        table.add_column("HP", justify="left")

        threshold = state.config.elimination_threshold
        for player in state.players:
            if player.status == PlayerStatus.ELIMINATED:
                table.add_row(
                    Text(player.name, style="dim strikethrough"),
                    Text(str(player.score), style="dim"),
                    Text("\u2620 ELIMINATED", style="dim red"),
                )
            else:
                style = _score_style(player.score, threshold)
                table.add_row(
                    player.name,
                    Text(str(player.score), style=style),
                    _hp_bar(player.score, threshold),
                )

        self.console.print(table)
        self.console.print()

        # Active rules
        if state.active_rules:
            self.console.print("[bold yellow]Active Rules:[/bold yellow]")
            for rule in state.active_rules:
                info = get_rule_info(rule)
                self.console.print(f"  \u26a1 {info.name}: {info.short_description}")
            self.console.print()

        # Compact round history (last 3)
        if state.history:
            recent = state.history[-3:]
            hist_table = Table(
                title="Recent Rounds",
                box=ROUNDED,
                show_header=True,
                header_style="bold dim",
            )
            hist_table.add_column("Rnd", justify="right")
            hist_table.add_column("Target", justify="right")
            hist_table.add_column("Winner")
            for record in recent:
                winners = ", ".join(record.outcome.winners) if record.outcome.winners else "none"
                hist_table.add_row(
                    str(record.round_number),
                    f"{record.outcome.target:.1f}",
                    winners,
                )
            self.console.print(hist_table)
            self.console.print()

        self._pause(0.5)

    def show_player_thinking(self, name: str) -> None:
        """Show a thinking indicator for a player."""
        self.console.print(f"  \U0001f914 {name} is thinking...")
        self._pause(0.3)

    def show_round_result(
        self,
        record: RoundRecord,
        state: GameState,
        reasoning: dict[str, str | None] | None = None,
        dialogue: dict[str, str | None] | None = None,
    ) -> None:
        """Display the full post-round results sequence."""
        threshold = state.config.elimination_threshold

        # Character dialogue
        if dialogue:
            self.console.print()
            for name, line in dialogue.items():
                if line:
                    self.console.print(
                        f"  [bold]{name}:[/bold] [italic]\"{line}\"[/italic]"
                    )
                    self._pause(0.3)
            self._pause(0.5)

        # Choices revealed
        self.console.print()
        self.console.print("[bold]Choices:[/bold]")
        for name, choice in record.choices.items():
            tag = " [red bold][INVALIDATED][/red bold]" if name in record.outcome.invalidated_players else ""
            self.console.print(f"  {name}: {choice}{tag}")

        self._pause(0.5)

        # Calculation
        self.console.print()
        values = list(record.choices.values())
        mean = sum(values) / len(values)
        self.console.print(
            f"[bold]Calculation:[/bold] Mean {mean:.1f} \u00d7 0.8 = "
            f"[bold cyan]Target {record.outcome.target:.1f}[/bold cyan]"
        )

        self._pause(0.5)

        # Winner announcement
        self.console.print()
        if record.outcome.winners:
            winner_names = ", ".join(record.outcome.winners)
            exact_tag = " [bold magenta](EXACT MATCH!)[/bold magenta]" if record.outcome.is_exact_match else ""
            self.console.print(
                Panel(
                    f"[bold green]\u2605 Winner: {winner_names}{exact_tag}[/bold green]",
                    box=DOUBLE,
                )
            )
        else:
            self.console.print("[dim]No winner this round.[/dim]")

        self._pause(0.5)

        # Score changes
        self.console.print()
        self.console.print("[bold]Score Changes:[/bold]")
        # Compute scores_before from state (before this round was applied)
        # scores_after is in the record; penalties give us the delta
        for name in record.choices:
            after = record.scores_after.get(name, 0)
            penalty = record.outcome.penalties.get(name, 0)
            before = after - penalty

            style = _score_style(after, threshold)
            change_str = f"{penalty:+d}" if penalty != 0 else " 0"

            tag = ""
            if name in record.outcome.winners:
                tag = " \u2605"
            elif after - threshold <= 2:
                tag = " \u26a0"

            self.console.print(
                f"  {name}: {before} \u2192 [{style}]{after}[/{style}] ({change_str}){tag}"
            )

        self._pause(0.5)

        # LLM reasoning panels
        if self.show_reasoning and reasoning:
            self.console.print()
            for name, reason in reasoning.items():
                if reason:
                    truncated = reason[:300] + "..." if len(reason) > 300 else reason
                    self.console.print(
                        Panel(
                            truncated,
                            title=f"[bold]{name}'s Reasoning[/bold]",
                            box=ROUNDED,
                            style="dim",
                        )
                    )

        # Eliminations
        if record.eliminations:
            self._pause(0.5)
            self.console.print()
            for name in record.eliminations:
                self.console.print(
                    Panel(
                        f"[bold red]\u2620 {name} has been eliminated![/bold red]\n"
                        "[red]The acid pours...[/red]",
                        box=HEAVY,
                        style="red",
                    )
                )
            self._pause()

        # New rules
        if record.rules_added:
            self._pause(0.5)
            self.console.print()
            for rule in record.rules_added:
                info = get_rule_info(rule)
                self.console.print(
                    Panel(
                        f"[bold yellow]\u26a1 New Rule: {info.name}[/bold yellow]\n"
                        f"{info.description}",
                        box=DOUBLE,
                        style="yellow",
                    )
                )
            self._pause()

        self.console.print()

    def show_game_over(self, state: GameState) -> None:
        """Display the game over screen with winner or no-survivors message."""
        self.console.print()

        alive = [p for p in state.players if p.is_alive]
        if alive:
            winner = alive[0]
            self.console.print(
                Panel(
                    f"[bold green]\u2605 GAME CLEAR \u2605\n\n"
                    f"Winner: {winner.name} (Score: {winner.score})[/bold green]",
                    box=DOUBLE,
                    style="green",
                )
            )
        else:
            self.console.print(
                Panel(
                    "[bold red]GAME OVER\n\nNo survivors.[/bold red]",
                    box=DOUBLE,
                    style="red",
                )
            )

        # Final standings
        self.console.print()
        table = Table(
            title="Final Standings",
            box=ROUNDED,
            show_header=True,
            header_style="bold",
        )
        table.add_column("#", justify="right")
        table.add_column("Player", style="bold")
        table.add_column("Score", justify="right")
        table.add_column("Status")

        sorted_players = sorted(
            state.players,
            key=lambda p: (p.status != PlayerStatus.ALIVE, -p.score),
        )
        for i, player in enumerate(sorted_players, 1):
            if player.is_alive:
                status_text = Text("\u2666 ALIVE", style="bold green")
            else:
                status_text = Text("\u2620 ELIMINATED", style="dim red")
            table.add_row(
                str(i),
                player.name,
                str(player.score),
                status_text,
            )

        self.console.print(table)
        self.console.print()

    def show_interrupted(self) -> None:
        """Display game interrupted message."""
        self.console.print()
        self.console.print(
            Panel(
                "[bold yellow]Game interrupted.[/bold yellow]",
                box=DOUBLE,
                style="yellow",
            )
        )
