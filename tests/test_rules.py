"""Tests for rule definitions and progression logic."""

from game.models import RuleType
from game.rules import (
    RULE_INFO,
    RuleInfo,
    get_rule_info,
    get_rules_for_elimination_count,
)


class TestRuleProgression:
    def test_no_rules_at_zero_eliminations(self):
        assert get_rules_for_elimination_count(0) == []

    def test_first_rule_at_one(self):
        rules = get_rules_for_elimination_count(1)
        assert rules == [RuleType.DUPLICATE_INVALIDATION]

    def test_two_rules_at_two(self):
        rules = get_rules_for_elimination_count(2)
        assert rules == [
            RuleType.DUPLICATE_INVALIDATION,
            RuleType.EXACT_MATCH_BONUS,
        ]

    def test_all_rules_at_three(self):
        rules = get_rules_for_elimination_count(3)
        assert rules == [
            RuleType.DUPLICATE_INVALIDATION,
            RuleType.EXACT_MATCH_BONUS,
            RuleType.ZERO_HUNDRED_COUNTER,
        ]

    def test_all_rules_at_higher_count(self):
        """Extra eliminations beyond 3 don't add more rules."""
        rules = get_rules_for_elimination_count(10)
        assert len(rules) == 3


class TestRuleInfo:
    def test_all_rule_types_have_info(self):
        for rule_type in RuleType:
            assert rule_type in RULE_INFO

    def test_info_fields_populated(self):
        for rule_type in RuleType:
            info = get_rule_info(rule_type)
            assert isinstance(info, RuleInfo)
            assert len(info.name) > 0
            assert len(info.description) > 0
            assert len(info.short_description) > 0

    def test_get_specific_rule_info(self):
        info = get_rule_info(RuleType.DUPLICATE_INVALIDATION)
        assert info.name == "Duplicate Invalidation"
        assert "same number" in info.description.lower()
