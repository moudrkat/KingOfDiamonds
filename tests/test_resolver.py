"""Tests for the pure round resolution logic."""

import pytest

from game.models import RuleType
from game.resolver import (
    check_exact_match,
    compute_target,
    find_closest_to_target,
    find_duplicate_players,
    find_zero_hundred_winner,
    resolve_round,
)


# --- compute_target ---


class TestComputeTarget:
    def test_uniform_choices(self):
        # mean=30, target=24
        choices = {"A": 10, "B": 20, "C": 30, "D": 40, "E": 50}
        assert compute_target(choices, 0.8) == 24.0

    def test_all_same(self):
        choices = {"A": 50, "B": 50, "C": 50}
        assert compute_target(choices, 0.8) == 40.0

    def test_all_zero(self):
        choices = {"A": 0, "B": 0, "C": 0}
        assert compute_target(choices, 0.8) == 0.0

    def test_all_max(self):
        choices = {"A": 100, "B": 100, "C": 100}
        assert compute_target(choices, 0.8) == 80.0

    def test_single_player(self):
        choices = {"A": 75}
        assert compute_target(choices, 0.8) == 60.0

    def test_custom_multiplier(self):
        choices = {"A": 50, "B": 50}
        assert compute_target(choices, 0.5) == 25.0

    def test_non_integer_result(self):
        # mean=33.33..., target=26.66...
        choices = {"A": 0, "B": 0, "C": 100}
        result = compute_target(choices, 0.8)
        assert pytest.approx(result, abs=1e-9) == 80 / 3


# --- find_duplicate_players ---


class TestFindDuplicatePlayers:
    def test_no_duplicates(self):
        choices = {"A": 10, "B": 20, "C": 30}
        assert find_duplicate_players(choices) == set()

    def test_pair(self):
        choices = {"A": 10, "B": 10, "C": 30}
        assert find_duplicate_players(choices) == {"A", "B"}

    def test_all_same(self):
        choices = {"A": 50, "B": 50, "C": 50}
        assert find_duplicate_players(choices) == {"A", "B", "C"}

    def test_multiple_groups(self):
        choices = {"A": 10, "B": 10, "C": 20, "D": 20}
        assert find_duplicate_players(choices) == {"A", "B", "C", "D"}

    def test_mixed(self):
        choices = {"A": 10, "B": 10, "C": 30, "D": 40, "E": 50}
        assert find_duplicate_players(choices) == {"A", "B"}


# --- find_zero_hundred_winner ---


class TestFindZeroHundredWinner:
    def test_no_zero_present(self):
        choices = {"A": 50, "B": 100}
        assert find_zero_hundred_winner(choices, {"A", "B"}) is None

    def test_zero_and_eligible_hundred(self):
        choices = {"A": 0, "B": 100}
        assert find_zero_hundred_winner(choices, {"A", "B"}) == "B"

    def test_zero_without_hundred(self):
        choices = {"A": 0, "B": 50}
        assert find_zero_hundred_winner(choices, {"A", "B"}) is None

    def test_hundred_picker_not_eligible(self):
        choices = {"A": 0, "B": 100}
        assert find_zero_hundred_winner(choices, {"A"}) is None

    def test_multiple_eligible_hundreds(self):
        choices = {"A": 0, "B": 100, "C": 100}
        assert find_zero_hundred_winner(choices, {"A", "B", "C"}) is None

    def test_zero_and_hundred_among_others(self):
        choices = {"A": 0, "B": 50, "C": 100}
        assert find_zero_hundred_winner(choices, {"A", "B", "C"}) == "C"

    def test_multiple_zeros_single_hundred(self):
        choices = {"A": 0, "B": 0, "C": 100}
        assert find_zero_hundred_winner(choices, {"A", "B", "C"}) == "C"


# --- find_closest_to_target ---


class TestFindClosestToTarget:
    def test_clear_winner(self):
        choices = {"A": 30, "B": 40, "C": 50}
        assert find_closest_to_target(choices, 32.0, {"A", "B", "C"}) == ["A"]

    def test_exact_match(self):
        choices = {"A": 24, "B": 40, "C": 50}
        assert find_closest_to_target(choices, 24.0, {"A", "B", "C"}) == ["A"]

    def test_tie_equidistant(self):
        choices = {"A": 30, "B": 34}
        result = find_closest_to_target(choices, 32.0, {"A", "B"})
        assert sorted(result) == ["A", "B"]

    def test_excludes_ineligible(self):
        # A would be closest but is excluded
        choices = {"A": 32, "B": 40, "C": 50}
        result = find_closest_to_target(choices, 32.0, {"B", "C"})
        assert result == ["B"]

    def test_empty_eligible_set(self):
        choices = {"A": 30, "B": 40}
        assert find_closest_to_target(choices, 32.0, set()) == []

    def test_single_eligible(self):
        choices = {"A": 99, "B": 1}
        assert find_closest_to_target(choices, 0.0, {"A"}) == ["A"]


# --- check_exact_match ---


class TestCheckExactMatch:
    def test_exact(self):
        assert check_exact_match(["A"], {"A": 24}, 24.0) is True

    def test_not_exact(self):
        assert check_exact_match(["A"], {"A": 25}, 24.0) is False

    def test_one_of_multiple_winners_exact(self):
        assert check_exact_match(["A", "B"], {"A": 24, "B": 25}, 24.0) is True

    def test_none_exact(self):
        assert check_exact_match(["A", "B"], {"A": 23, "B": 25}, 24.0) is False

    def test_empty_winners(self):
        assert check_exact_match([], {}, 24.0) is False


# --- resolve_round (full integration) ---


class TestResolveRound:
    def test_basic_no_rules(self):
        """Standard round with no progressive rules active."""
        choices = {"A": 10, "B": 20, "C": 30, "D": 40, "E": 50}
        result = resolve_round(choices, set())

        # mean=30, target=24
        assert result.target == 24.0
        # distances: A=14, B=4, C=6, D=16, E=26 -> B wins
        assert result.winners == ["B"]
        assert result.invalidated_players == []
        assert result.is_exact_match is False
        assert result.penalties == {
            "A": -1, "B": 0, "C": -1, "D": -1, "E": -1,
        }

    def test_tie_no_rules(self):
        """Two players equidistant from target both win."""
        # mean=35, target=28.0
        choices = {"A": 26, "B": 30, "C": 49}
        result = resolve_round(choices, set())

        assert result.target == 28.0
        # distances: A=2, B=2, C=21 -> A and B tie
        assert result.winners == ["A", "B"]
        assert result.penalties["A"] == 0
        assert result.penalties["B"] == 0
        assert result.penalties["C"] == -1

    def test_all_same_no_rules(self):
        """All players pick the same number - everyone ties as winner."""
        choices = {"A": 40, "B": 40, "C": 40}
        result = resolve_round(choices, set())

        # mean=40, target=32. All at distance 8, all tie
        assert result.target == 32.0
        assert sorted(result.winners) == ["A", "B", "C"]
        assert all(v == 0 for v in result.penalties.values())

    def test_duplicate_invalidation(self):
        """Duplicate rule invalidates players who chose the same number."""
        rules = {RuleType.DUPLICATE_INVALIDATION}
        choices = {"A": 30, "B": 30, "C": 20, "D": 40, "E": 50}

        result = resolve_round(choices, rules)

        # mean=34, target=27.2
        assert result.target == pytest.approx(27.2)
        # A and B invalidated (both picked 30)
        assert result.invalidated_players == ["A", "B"]
        # Eligible: C(20), D(40), E(50)
        # Distances: C=7.2, D=12.8, E=22.8 -> C wins
        assert result.winners == ["C"]
        assert result.penalties["A"] == -1  # invalidated
        assert result.penalties["B"] == -1  # invalidated
        assert result.penalties["C"] == 0   # winner
        assert result.penalties["D"] == -1  # loser
        assert result.penalties["E"] == -1  # loser

    def test_all_duplicated(self):
        """All players pick the same number with duplicate rule - no winner."""
        rules = {RuleType.DUPLICATE_INVALIDATION}
        choices = {"A": 50, "B": 50, "C": 50}

        result = resolve_round(choices, rules)

        assert result.invalidated_players == ["A", "B", "C"]
        assert result.winners == []
        assert all(v == -1 for v in result.penalties.values())

    def test_exact_match_bonus(self):
        """Exact match doubles the penalty for losers."""
        rules = {RuleType.EXACT_MATCH_BONUS}
        # Need target to be an integer someone chose
        # A=16, B=20, C=24 -> mean=20, target=16.0 -> A matches exactly
        choices = {"A": 16, "B": 20, "C": 24}

        result = resolve_round(choices, rules)

        assert result.target == 16.0
        assert result.winners == ["A"]
        assert result.is_exact_match is True
        assert result.penalties["A"] == 0
        assert result.penalties["B"] == -2
        assert result.penalties["C"] == -2

    def test_exact_match_not_triggered(self):
        """Exact match rule active but no one hits exact target."""
        rules = {RuleType.EXACT_MATCH_BONUS}
        choices = {"A": 10, "B": 20, "C": 30}
        # mean=20, target=16.0, no one picked 16

        result = resolve_round(choices, rules)

        assert result.target == 16.0
        assert result.is_exact_match is False
        assert result.penalties["A"] == -1  # normal penalty

    def test_zero_hundred_counter(self):
        """100 beats 0 when the zero-hundred rule is active."""
        rules = {RuleType.ZERO_HUNDRED_COUNTER}
        choices = {"A": 0, "B": 100, "C": 50}

        result = resolve_round(choices, rules)

        # mean=50, target=40. Under normal rules C would win (dist 10).
        # But zero-hundred override gives B the win.
        assert result.winners == ["B"]
        assert result.penalties["B"] == 0
        assert result.penalties["A"] == -1
        assert result.penalties["C"] == -1

    def test_zero_hundred_no_trigger_without_zero(self):
        """Zero-hundred rule active but no one picked 0 - normal resolution."""
        rules = {RuleType.ZERO_HUNDRED_COUNTER}
        choices = {"A": 10, "B": 100, "C": 50}

        result = resolve_round(choices, rules)

        # mean≈53.33, target≈42.67 -> C(50) is closest
        assert result.winners == ["C"]

    def test_all_rules_zero_hundred_with_duplicates(self):
        """All rules active: two pick 0 (duplicated), one picks 100 wins."""
        all_rules = {
            RuleType.DUPLICATE_INVALIDATION,
            RuleType.EXACT_MATCH_BONUS,
            RuleType.ZERO_HUNDRED_COUNTER,
        }
        choices = {"A": 0, "B": 0, "C": 100}

        result = resolve_round(choices, all_rules)

        # A and B duplicated (both 0)
        assert result.invalidated_players == ["A", "B"]
        # C eligible, has_zero=True, C picks 100 -> zero-hundred wins
        assert result.winners == ["C"]
        assert result.penalties["A"] == -1  # invalidated
        assert result.penalties["B"] == -1  # invalidated
        assert result.penalties["C"] == 0   # winner

    def test_all_rules_no_overrides(self):
        """All rules active but none of the special conditions trigger."""
        all_rules = {
            RuleType.DUPLICATE_INVALIDATION,
            RuleType.EXACT_MATCH_BONUS,
            RuleType.ZERO_HUNDRED_COUNTER,
        }
        choices = {"A": 10, "B": 30, "C": 50}

        result = resolve_round(choices, all_rules)

        # No duplicates, no zeros, normal resolution
        # mean=30, target=24 -> A(10) dist 14, B(30) dist 6, C(50) dist 26
        assert result.target == 24.0
        assert result.winners == ["B"]
        assert result.invalidated_players == []
        assert result.is_exact_match is False
