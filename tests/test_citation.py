"""Test citation extraction from AI responses."""

import re

def extract_citations(text):
    """Extract rule IDs (PAY-XXX, AUTO-XXX) from text."""
    rule_pattern = r'\b(PAY-\d{3}|AUTO-\d{3})\b'
    matches = re.findall(rule_pattern, text)
    return sorted(set(matches))


def test_citation_extraction():
    """Test that citations are extracted correctly."""
    
    # Test 1: Single citation
    text1 = "According to PAY-004, the weekly budget limit is ₹5,000."
    assert extract_citations(text1) == ["PAY-004"]
    
    # Test 2: Multiple citations
    text2 = "First check PAY-001 to verify supplier, then PAY-002 for duplicates."
    assert extract_citations(text2) == ["PAY-001", "PAY-002"]
    
    # Test 3: Duplicate mentions (should return unique)
    text3 = "PAY-004 states that... As PAY-004 mentions..."
    assert extract_citations(text3) == ["PAY-004"]
    
    # Test 4: Mixed rules
    text4 = "Check PAY-003 and AUTO-001 for auto-pay eligibility."
    assert extract_citations(text4) == ["AUTO-001", "PAY-003"]  # Sorted
    
    # Test 5: No citations
    text5 = "I specialize in payment management."
    assert extract_citations(text5) == []
    
    # Test 6: Invalid patterns (should not match)
    text6 = "PAY-04 or PAY-0001 are not valid rule IDs."
    assert extract_citations(text6) == []
    
    print("✅ All citation extraction tests passed!")


if __name__ == "__main__":
    test_citation_extraction()
