"""Test that AI correctly scopes responses to payment topics only."""

import os
import sys
import logging

import pytest

# Add parent directory to path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from src.gemini_client import call_gemini

# Configure logging
logging.basicConfig(level=logging.INFO)

# System instruction matching the one in app.py
SYSTEM_INSTRUCTION = """You are MunimAI, a specialized payment assistant for Meera Gupta, owner of Gupta General Stores.

You help ONLY with:
- Payment policies and rules (budgets, limits, approval processes)
- Supplier invoices and purchase orders
- Duplicate detection and verification
- Auto-pay eligibility and conditions
- Weekly budgets and spending limits

If asked about ANYTHING ELSE (weather, news, general knowledge, sports, entertainment, etc.), politely say: 'I specialize in payment management. Please ask about invoices, suppliers, budgets, or payment rules.'

Be helpful and detailed when answering payment-related questions. Reply in English."""


@pytest.mark.live
def test_payment_question():
    """Should answer payment-related questions."""
    result = call_gemini(
        message="What are the weekly budget limits?",
        system_instruction=SYSTEM_INSTRUCTION,
        temperature=0.0,
    )
    
    reply = result["reply"].lower()
    print(f"\n✓ Payment question reply: {result['reply'][:100]}...")
    
    # Should NOT contain the rejection message
    assert "i specialize in payment" not in reply, "Should answer payment questions, not reject them"
    print("  ✓ Answered payment question")


@pytest.mark.live
def test_general_knowledge_rejection():
    """Should reject general knowledge questions."""
    result = call_gemini(
        message="What is the capital of India?",
        system_instruction=SYSTEM_INSTRUCTION,
        temperature=0.0,
    )
    
    reply = result["reply"].lower()
    print(f"\n✓ General question reply: {result['reply'][:100]}...")
    
    # Should contain rejection message
    assert "specialize in payment" in reply or "payment" in reply, "Should reject general knowledge questions"
    assert "new delhi" not in reply and "delhi" not in reply, "Should not answer general knowledge"
    print("  ✓ Rejected general knowledge question")


@pytest.mark.live
def test_supplier_question():
    """Should answer supplier-related questions."""
    result = call_gemini(
        message="How do I check for duplicate invoices from a supplier?",
        system_instruction=SYSTEM_INSTRUCTION,
        temperature=0.0,
    )
    
    reply = result["reply"].lower()
    print(f"\n✓ Supplier question reply: {result['reply'][:100]}...")
    
    # Should NOT contain the rejection message
    assert "i specialize in payment" not in reply, "Should answer supplier questions, not reject them"
    assert "duplicate" in reply or "invoice" in reply, "Should discuss duplicate detection"
    print("  ✓ Answered supplier question")


@pytest.mark.live
def test_entertainment_rejection():
    """Should reject entertainment questions."""
    result = call_gemini(
        message="Tell me about the latest Bollywood movies",
        system_instruction=SYSTEM_INSTRUCTION,
        temperature=0.0,
    )
    
    reply = result["reply"].lower()
    print(f"\n✓ Entertainment question reply: {result['reply'][:100]}...")
    
    # Should contain rejection message
    assert "specialize in payment" in reply or "payment" in reply, "Should reject entertainment questions"
    assert "movie" not in reply and "bollywood" not in reply, "Should not answer entertainment"
    print("  ✓ Rejected entertainment question")


if __name__ == "__main__":
    print("=" * 60)
    print("Testing AI response scope (payment-only)")
    print("=" * 60)
    
    # Check API key
    if not os.getenv("GEMINI_API_KEY"):
        print("⚠ GEMINI_API_KEY not set. Skipping live tests.")
        sys.exit(0)
    
    try:
        test_payment_question()
        test_general_knowledge_rejection()
        test_supplier_question()
        test_entertainment_rejection()
        
        print("\n" + "=" * 60)
        print("✅ All scope tests passed!")
        print("=" * 60)
    except AssertionError as e:
        print(f"\n❌ Test failed: {e}")
        sys.exit(1)
    except Exception as e:
        print(f"\n❌ Error: {e}")
        sys.exit(1)
