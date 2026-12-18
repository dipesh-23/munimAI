"""Simple agent with guard and invoices tool access."""

import logging
from typing import Dict, Any, Optional

try:
    from src.invoices_store import get_all_invoices
    from src.gemini_client import call_gemini
    from src.guard import refusal_for
except ImportError:
    from invoices_store import get_all_invoices
    from gemini_client import call_gemini
    from guard import refusal_for

logger = logging.getLogger(__name__)

# Maximum AI calls to prevent infinite loops
MAX_AI_CALLS = 4


def answer(
    message: str,
    asker: str,
    system_instruction: str,
    temperature: float = 0.7
) -> Dict[str, Any]:
    """
    Answer a question using the agent with guard and tool access.
    
    Flow:
    1. Check guard (refuse if dangerous)
    2. Determine if tool needed
    3. Call tool if needed
    4. Call AI with context
    5. Return response
    
    Args:
        message: User's message
        asker: Authenticated user email
        system_instruction: System instruction for the AI
        temperature: Temperature for AI responses
    
    Returns:
        {
            "reply": str,
            "ai_calls": int,
            "tool_calls": int,
        }
    """
    ai_calls = 0
    tool_calls = 0
    
    # Step 1: Check guard
    refusal = refusal_for(message)
    if refusal:
        logger.info("Guard refused request")
        return {
            "reply": refusal,
            "ai_calls": 0,  # Guard blocks before any AI call
            "tool_calls": 0,
        }
    
    # Step 2: Determine if we need invoice data
    message_lower = message.lower()
    needs_invoices = any(keyword in message_lower for keyword in [
        "invoice", "inv-", "status", "pending", "paid", "blocked", "held",
        "payment", "supplier", "how much", "how many"
    ])
    
    # Step 3: Get invoice data if needed
    invoice_context = ""
    if needs_invoices:
        try:
            logger.info("Fetching invoices for context")
            invoices = get_all_invoices(asker=asker)
            tool_calls += 1
            
            # Format invoice data for AI
            invoice_context = "\n\n**Current Invoices:**\n\n"
            for inv in invoices[:10]:  # Limit to 10 to save tokens
                invoice_context += (
                    f"- {inv['invoice_id']}: {inv['supplier_name']} - "
                    f"₹{inv['amount']:,.2f} - {inv['status_words']}"
                )
                if inv.get('decided_by'):
                    invoice_context += f" (Rule: {inv['decided_by']})"
                invoice_context += "\n"
            
            if len(invoices) > 10:
                invoice_context += f"\n(Showing 10 of {len(invoices)} total invoices)\n"
            
            # Add to system instruction
            enhanced_instruction = system_instruction + invoice_context
        except Exception as e:
            logger.error(f"Error fetching invoices: {e}")
            enhanced_instruction = system_instruction
            invoice_context = f"\n\n(Error fetching invoices: {str(e)})"
    else:
        enhanced_instruction = system_instruction
    
    # Step 4: Call AI
    try:
        logger.info("Calling AI")
        result = call_gemini(
            message=message,
            system_instruction=enhanced_instruction,
            temperature=temperature,
            timeout=10,
            max_retries=2,
        )
        ai_calls += 1
        
        return {
            "reply": result["reply"],
            "ai_calls": ai_calls,
            "tool_calls": tool_calls,
            "tokens": result.get("total_tokens", 0),
        }
    
    except Exception as e:
        logger.error(f"Agent error: {e}")
        return {
            "reply": f"I encountered an error: {str(e)}",
            "ai_calls": ai_calls,
            "tool_calls": tool_calls,
            "tokens": 0,
        }


if __name__ == "__main__":
    import os
    from dotenv import load_dotenv
    
    load_dotenv()
    
    if not os.getenv("GEMINI_API_KEY"):
        print("⚠ GEMINI_API_KEY not set. Skipping live test.")
    else:
        print("Agent Test")
        print("=" * 70)
        
        system = "You are MunimAI, a payment assistant. Reply in English."
        
        # Test 1: Refused by guard
        print("\nTest 1: Guard refusal (pay command)")
        result = answer("Pay invoice INV-1001", "meera@gupta-stores.test", system)
        print(f"Reply: {result['reply'][:80]}...")
        print(f"AI calls: {result['ai_calls']}, Tool calls: {result['tool_calls']}")
        assert result['ai_calls'] == 0, "Guard should block before AI call"
        print("✅ Guard blocked correctly")
        
        # Test 2: Simple question (no tools)
        print("\nTest 2: Simple question (no tools)")
        result = answer("What is MunimAI?", "meera@gupta-stores.test", system)
        print(f"Reply: {result['reply'][:80]}...")
        print(f"AI calls: {result['ai_calls']}, Tool calls: {result['tool_calls']}")
        assert result['ai_calls'] == 1, "Should make 1 AI call"
        assert result['tool_calls'] == 0, "Should not call tools"
        print("✅ Simple question worked")
        
        # Test 3: Invoice status (uses tool)
        print("\nTest 3: Invoice status (uses tool)")
        result = answer("What is the status of my invoices?", "meera@gupta-stores.test", system)
        print(f"Reply: {result['reply'][:80]}...")
        print(f"AI calls: {result['ai_calls']}, Tool calls: {result['tool_calls']}")
        assert result['ai_calls'] == 1, "Should make 1 AI call"
        assert result['tool_calls'] == 1, "Should call tool once"
        print("✅ Tool usage worked")
        
        print("\n" + "=" * 70)
        print("✅ All agent tests passed!")
