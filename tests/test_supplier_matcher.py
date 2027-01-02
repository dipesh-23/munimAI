"""Tests for supplier matching functionality."""

import pytest
from src.supplier_matcher import calculate_similarity, find_matching_suppliers


def test_calculate_similarity_exact_match():
    """Test exact match returns 1.0."""
    score = calculate_similarity("ABC Traders", "ABC Traders")
    assert score == 1.0


def test_calculate_similarity_case_insensitive():
    """Test case-insensitive matching."""
    score = calculate_similarity("ABC Traders", "abc traders")
    assert score == 1.0


def test_calculate_similarity_partial_match():
    """Test partial match returns score between 0 and 1."""
    score = calculate_similarity("ABC Traders", "ABC Trading Company")
    assert 0.5 < score < 1.0


def test_calculate_similarity_no_match():
    """Test completely different strings."""
    score = calculate_similarity("ABC Traders", "XYZ Company")
    assert score < 0.5


def test_calculate_similarity_empty_strings():
    """Test empty strings return 0."""
    assert calculate_similarity("", "ABC") == 0.0
    assert calculate_similarity("ABC", "") == 0.0
    assert calculate_similarity("", "") == 0.0


def test_find_matching_suppliers(temp_db):
    """The whole name must match, in any mix of capital letters."""
    matches = find_matching_suppliers("sharma traders")
    
    assert [m["name"] for m in matches] == ["Sharma Traders"]
    
    # Part of a name is not a match, whatever threshold is asked for
    assert find_matching_suppliers("Sharma", threshold=0.5) == []
    
    # Check structure
    if matches:
        match = matches[0]
        assert "supplier_id" in match
        assert "name" in match
        assert "similarity" in match
        assert 0.0 <= match["similarity"] <= 1.0


def test_find_matching_suppliers_high_threshold(temp_db):
    """Test with high threshold filters results."""
    # High threshold should return fewer results
    all_matches = find_matching_suppliers("Trading", threshold=0.3)
    strict_matches = find_matching_suppliers("Trading", threshold=0.8)
    
    assert len(strict_matches) <= len(all_matches)


def test_find_matching_suppliers_no_match(temp_db):
    """Test with name that doesn't match anything."""
    matches = find_matching_suppliers("ZZZ Nonexistent Company", threshold=0.5)
    
    # Should return empty list or very low matches
    assert len(matches) == 0 or matches[0]["similarity"] < 0.5
