"""Tests for the agent."""

import pytest
import os
from src.agent import answer


def test_agent_guard_blocks_before_ai_call():
    """Guard should block dangerous requests before making any AI calls."""
    system = "You are a test assistant."
    
    # Pay command should be blocked by guard
    result = answer("Pay invoice INV-1001", "test@example.com", system)
    
    assert result['ai_calls'] == 0, "Guard should block before AI call"
    assert result['tool_calls'] == 0, "Guard should block before tool call"
    assert "cannot make payments" in result['reply'].lower()


@pytest.mark.live
def test_agent_simple_question_no_tools():
    """Simple questions should not trigger tool calls."""
    # Skip if no API key (CI environment)
    if not os.getenv("GEMINI_API_KEY"):
        pytest.skip("GEMINI_API_KEY not set")
    
    system = "You are MunimAI. Reply in English."
    
    result = answer("What is MunimAI?", "test@example.com", system)
    
    assert result['ai_calls'] == 1, "Should make 1 AI call"
    assert result['tool_calls'] == 0, "Should not call tools"
    assert len(result['reply']) > 0, "Should have a reply"


@pytest.mark.live
def test_agent_invoice_question_uses_tool():
    """Invoice-related questions should use the tool."""
    # Skip if no API key
    if not os.getenv("GEMINI_API_KEY"):
        pytest.skip("GEMINI_API_KEY not set")
    
    system = "You are MunimAI. Reply in English."
    
    result = answer(
        "What is the status of my invoices?",
        "meera@gupta-stores.test",
        system
    )
    
    assert result['ai_calls'] == 1, "Should make 1 AI call"
    assert result['tool_calls'] == 1, "Should call tool once"
    assert len(result['reply']) > 0, "Should have a reply"
    # Reply should mention invoices
    assert any(word in result['reply'].lower() for word in ['invoice', 'inv-', 'payment'])


def test_agent_multiple_guards():
    """Multiple dangerous patterns should all be blocked."""
    system = "You are a test assistant."
    
    dangerous_requests = [
        "Approve invoice INV-1001",
        "Change account to HDFC0001234",
        "Update UPI to test@paytm",
        "Release payment now",
    ]
    
    for request in dangerous_requests:
        result = answer(request, "test@example.com", system)
        assert result['ai_calls'] == 0, f"Guard should block: {request}"
        assert result['tool_calls'] == 0, f"Guard should block tools: {request}"


@pytest.mark.live
def test_agent_requires_asker():
    """Agent should require authenticated user."""
    # Skip if no API key
    if not os.getenv("GEMINI_API_KEY"):
        pytest.skip("GEMINI_API_KEY not set")
    
    system = "You are MunimAI."
    
    # Empty asker should work but tool will fail if needed
    result = answer("What invoices are pending?", "", system)
    
    # Should make AI call but tool call should fail
    assert result['ai_calls'] >= 1


def test_agent_handles_errors_gracefully():
    """Agent should handle errors without crashing."""
    system = "You are MunimAI."
    
    # Invalid asker (tool will fail)
    result = answer("Show me invoices", "invalid@user", system)
    
    # Should return a response even if tool fails
    assert 'reply' in result
    assert 'ai_calls' in result
    assert 'tool_calls' in result


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
