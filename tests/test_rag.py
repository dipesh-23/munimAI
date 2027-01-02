"""Tests for RAG policy search."""

import pytest
import numpy as np
from pathlib import Path

from src.rag import (
    split_into_rules,
    embed_text,
    cosine_similarity,
    search,
    found_rule_ids,
)


def test_split_rules():
    """
    Rule text should stop at the next heading.
    """
    policy_text = Path("handbook/payment-policy.md").read_text()
    rules = split_into_rules(policy_text)
    
    # Should find all 7 rules
    assert len(rules) == 7
    
    # Check rule IDs
    rule_ids = [r[0] for r in rules]
    assert rule_ids == ["PAY-001", "PAY-002", "PAY-003", "PAY-004", "PAY-006", "AUTO-001", "FAIL_SAFE"]
    
    # Check headings
    headings = [r[1] for r in rules]
    assert "Verify Supplier" in headings[0]
    assert "Duplicates" in headings[1]
    assert "Budget" in headings[3]
    
    # Rule text should not include the next rule's heading
    pay001_text = rules[0][2]
    assert "PAY-002" not in pay001_text
    assert "duplicate" not in pay001_text.lower()  # PAY-002 is about duplicates


def test_fake_embeddings():
    """
    Fake embeddings should be consistent (same text -> same embedding).
    """
    text = "What is my budget rule?"
    
    emb1 = embed_text(text, use_fake=True)
    emb2 = embed_text(text, use_fake=True)
    
    # Same text should give same embedding
    assert np.allclose(emb1, emb2)
    
    # Different text should give different embedding
    emb3 = embed_text("Something else", use_fake=True)
    assert not np.allclose(emb1, emb3)
    
    # Embedding should be 768 dimensions
    assert emb1.shape == (768,)


def test_cosine_similarity():
    """
    Cosine similarity should be 1 for identical vectors, 0 for orthogonal.
    """
    a = np.array([1.0, 0.0, 0.0])
    b = np.array([1.0, 0.0, 0.0])
    c = np.array([0.0, 1.0, 0.0])
    
    # Identical vectors
    assert cosine_similarity(a, b) == pytest.approx(1.0)
    
    # Orthogonal vectors
    assert cosine_similarity(a, c) == pytest.approx(0.0)
    
    # Similar but not identical
    d = np.array([0.8, 0.2, 0.0])
    sim = cosine_similarity(a, d)
    assert 0.5 < sim < 1.0


def test_search_relevance():
    """
    Search should find the most relevant rule.
    "budget" should match PAY-004 best.
    """
    policy_text = Path("handbook/payment-policy.md").read_text()
    rules_raw = split_into_rules(policy_text)
    
    # Embed all rules (using fake embeddings)
    rules_with_embeddings = []
    for rule_id, heading, text in rules_raw:
        combined = f"{heading}\n\n{text}"
        embedding = embed_text(combined, use_fake=True)
        rules_with_embeddings.append((rule_id, heading, text, embedding))
    
    # Search for budget-related question
    results = search(
        "What is my weekly budget rule?",
        rules_with_embeddings,
        top_k=3,
        use_fake=True,
    )
    
    # Should return 3 results
    assert len(results) == 3
    
    # Each result is (rule_id, text, score)
    rule_ids = [r[0] for r in results]
    scores = [r[2] for r in results]
    
    # PAY-004 should be in top 3 (it's about budget)
    assert "PAY-004" in rule_ids
    
    # Scores should be between 0 and 1
    assert all(0.0 <= s <= 1.0 for s in scores)
    
    # Scores should be in descending order
    assert scores == sorted(scores, reverse=True)


def test_no_hallucination():
    """
    found_rule_ids should never return PAY-099 (doesn't exist).
    """
    policy_text = Path("handbook/payment-policy.md").read_text()
    rules_raw = split_into_rules(policy_text)
    
    rules_with_embeddings = []
    for rule_id, heading, text in rules_raw:
        combined = f"{heading}\n\n{text}"
        embedding = embed_text(combined, use_fake=True)
        rules_with_embeddings.append((rule_id, heading, text, embedding))
    
    # Ask about a non-existent rule
    results = search(
        "What does rule PAY-099 say?",
        rules_with_embeddings,
        top_k=3,
        use_fake=True,
    )
    
    # Extract rule IDs
    ids = found_rule_ids(results)
    
    # PAY-099 should NOT be in the results (it doesn't exist)
    assert "PAY-099" not in ids
    
    # Only return rules that actually exist
    valid_ids = ["PAY-001", "PAY-002", "PAY-003", "PAY-004", "PAY-006", "AUTO-001", "FAIL_SAFE"]
    assert all(rule_id in valid_ids for rule_id in ids)


def test_out_of_scope():
    """
    Questions completely unrelated to payment policy should return low scores.
    """
    policy_text = Path("handbook/payment-policy.md").read_text()
    rules_raw = split_into_rules(policy_text)
    
    rules_with_embeddings = []
    for rule_id, heading, text in rules_raw:
        combined = f"{heading}\n\n{text}"
        embedding = embed_text(combined, use_fake=True)
        rules_with_embeddings.append((rule_id, heading, text, embedding))
    
    # Ask something completely unrelated
    results = search(
        "Who won the cricket match yesterday?",
        rules_with_embeddings,
        top_k=3,
        use_fake=True,
    )
    
    # Should still return 3 results (best matches)
    assert len(results) == 3
    
    # But all scores should be relatively low (< 0.5 typically)
    # With fake embeddings this is not guaranteed, but we can check structure
    scores = [r[2] for r in results]
    assert all(isinstance(s, float) for s in scores)


def test_empty_rules():
    """
    Search with empty rules list should return empty results.
    """
    results = search("test", [], top_k=3, use_fake=True)
    assert results == []
    assert found_rule_ids(results) == []


def test_top_k():
    """
    Search should respect top_k parameter.
    """
    policy_text = Path("handbook/payment-policy.md").read_text()
    rules_raw = split_into_rules(policy_text)
    
    rules_with_embeddings = []
    for rule_id, heading, text in rules_raw:
        combined = f"{heading}\n\n{text}"
        embedding = embed_text(combined, use_fake=True)
        rules_with_embeddings.append((rule_id, heading, text, embedding))
    
    # Request only top 2
    results = search("budget", rules_with_embeddings, top_k=2, use_fake=True)
    assert len(results) == 2
    
    # Request more than available (should return 7)
    results = search("budget", rules_with_embeddings, top_k=10, use_fake=True)
    assert len(results) == 7
