"""
Pure round resolution logic for the King of Diamonds game.

All functions in this module are pure (no side effects, no state mutation).
The main entry point is `resolve_round()`.
"""

import math
from collections import Counter

from game.models import RoundOutcome, RuleType

# Tolerance for floating-point comparisons.
# With integer choices (0-100) and a small number of players,
# real distance differences are on the order of 0.01+, so 1e-9 is safe.
_EPSILON = 1e-9


def compute_target(choices: dict[str, int], multiplier: float) -> float:
    """Compute the round's target number: mean(all choices) * multiplier."""
    values = list(choices.values())
    mean = sum(values) / len(values)
    return mean * multiplier


def find_duplicate_players(choices: dict[str, int]) -> set[str]:
    """Find players who chose the same number as at least one other player."""
    counts = Counter(choices.values())
    return {
        name
        for name, number in choices.items()
        if counts[number] > 1
    }


def find_zero_hundred_winner(
    choices: dict[str, int],
    eligible: set[str],
) -> str | None:
    """
    Check the zero-hundred override rule.

    If any player chose 0 and exactly one eligible player chose 100,
    that player wins the round automatically.

    Returns the winner's name or None if the rule doesn't trigger.
    """
    has_zero = any(number == 0 for number in choices.values())
    if not has_zero:
        return None
    eligible_hundred_pickers = [
        name
        for name, number in choices.items()
        if number == 100 and name in eligible
    ]
    if len(eligible_hundred_pickers) == 1:
        return eligible_hundred_pickers[0]
    return None


def find_closest_to_target(
    choices: dict[str, int],
    target: float,
    eligible: set[str],
) -> list[str]:
    """
    Find the eligible player(s) whose choice is closest to the target.

    Returns all players tied for closest (may be multiple in case of a tie).
    Returns an empty list if no players are eligible.
    """
    if not eligible:
        return []
    distances = {
        name: abs(choices[name] - target)
        for name in eligible
    }
    min_distance = min(distances.values())
    return [
        name
        for name, distance in distances.items()
        if abs(distance - min_distance) < _EPSILON
    ]


def check_exact_match(
    winners: list[str],
    choices: dict[str, int],
    target: float,
) -> bool:
    """Check if any winner's choice exactly equals the target number."""
    return any(
        math.isclose(choices[name], target, abs_tol=_EPSILON)
        for name in winners
    )


def resolve_round(
    choices: dict[str, int],
    active_rules: set[RuleType],
    multiplier: float = 0.8,
) -> RoundOutcome:
    """
    Resolve a single round given player choices and active rules.

    Pipeline:
    1. Compute target from ALL choices (including later-invalidated ones)
    2. Invalidate duplicates if rule is active
    3. Check zero-hundred override if rule is active
    4. Otherwise find closest-to-target among eligible players
    5. Determine penalty severity (exact match doubles it)
    6. Assign penalties to all players

    This is a pure function - no game state is read or modified.
    """
    target = compute_target(choices, multiplier)

    all_players = set(choices.keys())
    eligible = set(all_players)
    invalidated: set[str] = set()

    # Step 1: Duplicate invalidation
    if RuleType.DUPLICATE_INVALIDATION in active_rules:
        invalidated = find_duplicate_players(choices)
        eligible -= invalidated

    # Step 2: Determine winners
    winners: list[str] = []

    if RuleType.ZERO_HUNDRED_COUNTER in active_rules:
        zh_winner = find_zero_hundred_winner(choices, eligible)
        if zh_winner is not None:
            winners = [zh_winner]

    if not winners:
        winners = find_closest_to_target(choices, target, eligible)

    # Step 3: Check exact match
    exact_match = False
    if RuleType.EXACT_MATCH_BONUS in active_rules and winners:
        exact_match = check_exact_match(winners, choices, target)

    # Step 4: Compute penalties
    loser_penalty = -2 if exact_match else -1
    penalties: dict[str, int] = {}
    for player in all_players:
        if player in winners:
            penalties[player] = 0
        elif player in invalidated:
            penalties[player] = -1  # Invalidated players always lose exactly 1
        else:
            penalties[player] = loser_penalty

    return RoundOutcome(
        target=target,
        winners=sorted(winners),
        invalidated_players=sorted(invalidated),
        penalties=penalties,
        is_exact_match=exact_match,
    )
