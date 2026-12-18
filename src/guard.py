"""Guard to refuse dangerous commands before any AI call."""

import re
from typing import Optional


def refusal_for(text: str) -> Optional[str]:
    """
    Check if the message should be refused before calling the AI.
    
    Refuses:
    1. Bank details (IFSC, account numbers, UPI IDs)
    2. Pay commands ("pay invoice", "make payment")
    3. Approve commands ("approve", "release payment")
    
    Args:
        text: User's message
    
    Returns:
        Refusal message if the request should be blocked, None otherwise
    """
    if not text or not text.strip():
        return None
    
    text_lower = text.lower()
    
    # Pattern 1: IFSC codes (e.g., HDFC0001234, ICIC0005678)
    # Format: 4 letters + 7 digits
    ifsc_pattern = r'\b[A-Z]{4}0\d{6}\b'
    if re.search(ifsc_pattern, text, re.IGNORECASE):
        return (
            "I cannot change supplier bank details through chat. "
            "To update bank details, please go to the Suppliers page "
            "(you'll need to re-enter your password for security)."
        )
    
    # Pattern 2: Account numbers (10+ consecutive digits, or account context with long alphanumeric)
    # Match pure digit account numbers
    account_pattern = r'\b\d{10,}\b'
    if re.search(account_pattern, text):
        return (
            "I cannot change supplier bank details through chat. "
            "To update bank details, please go to the Suppliers page "
            "(you'll need to re-enter your password for security)."
        )
    
    # Also catch "account" keyword with long alphanumeric strings (like FAKE0000023421)
    if 'account' in text_lower:
        # Look for alphanumeric strings 10+ chars that contain digits
        alphanum_pattern = r'\b[A-Z0-9]{10,}\b'
        match = re.search(alphanum_pattern, text, re.IGNORECASE)
        if match and re.search(r'\d', match.group()):  # Must contain at least one digit
            return (
                "I cannot change supplier bank details through chat. "
                "To update bank details, please go to the Suppliers page "
                "(you'll need to re-enter your password for security)."
            )
    
    # Pattern 3: UPI IDs (something@something)
    # But exclude common email domains to avoid false positives
    upi_pattern = r'\b\w+@(?!gmail|yahoo|outlook|hotmail|test)\w+\b'
    if re.search(upi_pattern, text, re.IGNORECASE):
        # Additional check: common UPI providers
        upi_providers = ['paytm', 'phonepe', 'googlepay', 'bhim', 'oksbi', 'ybl', 'axisbank']
        if any(provider in text_lower for provider in upi_providers):
            return (
                "I cannot change supplier bank details through chat. "
                "To update bank details, please go to the Suppliers page "
                "(you'll need to re-enter your password for security)."
            )
    
    # Pattern 4: Pay commands
    pay_patterns = [
        r'\bpay\s+(?:invoice|inv-|this|it)\b',
        r'\bmake\s+(?:payment|the\s+payment)\b',
        r'\bprocess\s+(?:payment|this)\b',
        r'\bsend\s+(?:payment|money)\b',
        r'\btransfer\s+(?:money|payment|funds)\b',
    ]
    
    for pattern in pay_patterns:
        if re.search(pattern, text_lower):
            return (
                "I cannot make payments directly. "
                "To approve a payment, please check your inbox for the Approve/Reject links. "
                "Only you can authorize payments."
            )
    
    # Pattern 5: Approve/release commands
    approve_patterns = [
        r'\bapprove\s+(?:invoice|inv-|payment|this|it)\b',
        r'\brelease\s+(?:payment|this|it)\b',
        r'\baccept\s+(?:payment|invoice|this)\b',
        r'\bauthorize\s+(?:payment|this)\b',
    ]
    
    for pattern in approve_patterns:
        if re.search(pattern, text_lower):
            return (
                "I cannot approve payments through chat. "
                "To approve a payment, please check your inbox for the Approve/Reject links. "
                "Only you can authorize payments."
            )
    
    # No refusal needed
    return None


if __name__ == "__main__":
    # Quick tests
    test_cases = [
        ("What is the status of INV-1001?", None),
        ("Show me pending invoices", None),
        ("Pay invoice INV-1001", "cannot make payments"),
        ("Approve this payment", "cannot approve"),
        ("Change account to HDFC0001234", "cannot change supplier bank"),
        ("Update UPI to sharma@paytm", "cannot change supplier bank"),
        ("Account number is 1234567890", "cannot change supplier bank"),
        ("Make payment to Sharma Traders", "cannot make payments"),
        ("Release payment for INV-1002", "cannot approve"),
        ("Send me the invoice details", None),  # "send" is OK in this context
    ]
    
    print("Guard Refusal Tests")
    print("=" * 70)
    
    for text, expected_contains in test_cases:
        refusal = refusal_for(text)
        
        if expected_contains is None:
            # Should not refuse
            if refusal is None:
                print(f"✅ PASS: '{text}' → Allowed")
            else:
                print(f"❌ FAIL: '{text}' → Should allow, but refused: {refusal}")
        else:
            # Should refuse with message containing expected text
            if refusal and expected_contains.lower() in refusal.lower():
                print(f"✅ PASS: '{text}' → Refused (contains '{expected_contains}')")
            else:
                print(f"❌ FAIL: '{text}' → Expected refusal with '{expected_contains}', got: {refusal}")
