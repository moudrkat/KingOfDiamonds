"""Rule definitions and progression logic for the King of Diamonds game."""

from dataclasses import dataclass

from game.models import RuleType


@dataclass(frozen=True)
class RuleInfo:
    """Human-readable metadata about a game rule."""

    name: str
    description: str
    short_description: str


RULE_INFO: dict[RuleType, RuleInfo] = {
    RuleType.DUPLICATE_INVALIDATION: RuleInfo(
        name="Duplicate Invalidation",
        description=(
            "If two or more players choose the same number, their selections "
            "are invalidated. They are disqualified from winning and each "
            "lose 1 point."
        ),
        short_description="Same number = invalidated",
    ),
    RuleType.EXACT_MATCH_BONUS: RuleInfo(
        name="Exact Match Bonus",
        description=(
            "If the winner's chosen number exactly matches the target number, "
            "all losers lose 2 points instead of 1."
        ),
        short_description="Exact match = double penalty",
    ),
    RuleType.ZERO_HUNDRED_COUNTER: RuleInfo(
        name="Zero-Hundred Counter",
        description=(
            "If any player chooses 0, another player can win the round "
            "by choosing 100, overriding the normal closest-to-target rule."
        ),
        short_description="100 beats 0",
    ),
}

# Ordered list: (cumulative elimination threshold, rule unlocked)
_RULE_PROGRESSION: list[tuple[int, RuleType]] = [
    (1, RuleType.DUPLICATE_INVALIDATION),
    (2, RuleType.EXACT_MATCH_BONUS),
    (3, RuleType.ZERO_HUNDRED_COUNTER),
]


def get_rules_for_elimination_count(elimination_count: int) -> list[RuleType]:
    """Return all rules that should be active for a given total elimination count."""
    return [
        rule
        for threshold, rule in _RULE_PROGRESSION
        if elimination_count >= threshold
    ]


def get_rule_info(rule_type: RuleType) -> RuleInfo:
    """Get human-readable metadata for a rule type."""
    return RULE_INFO[rule_type]
