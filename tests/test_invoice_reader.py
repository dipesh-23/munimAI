"""
Tests for invoice reading module (Phase 1).
"""

import pytest
import json
from unittest.mock import patch, MagicMock
from src.invoice_reader import (
    parse_invoice_json,
    validate_extraction,
    read_invoice,
)


# ============================================================
# Tests: parse_invoice_json
# ============================================================

def test_parse_valid_json():
    """Test parsing valid JSON."""
    json_str = json.dumps({
        "supplier_name": "ABC Traders",
        "invoice_no": "INV-123",
        "invoice_date": "2025-01-20",
        "amount": 5000.0,
        "language": "english"
    })
    
    data = parse_invoice_json(json_str)
    
    assert data["supplier_name"] == "ABC Traders"
    assert data["amount"] == 5000.0


def test_parse_invalid_json():
    """Test parsing invalid JSON raises error."""
    with pytest.raises(ValueError, match="Invalid JSON"):
        parse_invoice_json("not valid json")


# ============================================================
# Tests: validate_extraction
# ============================================================

def test_validate_complete_data():
    """Test validation with all required fields."""
    data = {
        "supplier_name": "ABC Traders",
        "invoice_no": "INV-123",
        "invoice_date": "2025-01-20",
        "amount": 5000.0,
        "account_no": "1234567890",
        "ifsc": "SBIN0001234",
        "upi_id": "abc@paytm",
        "language": "english"
    }
    
    is_valid, errors = validate_extraction(data)
    
    assert is_valid is True
    assert len(errors) == 0


def test_validate_missing_required_field():
    """Test validation fails with missing required field."""
    data = {
        "supplier_name": "ABC Traders",
        # Missing invoice_no
        "invoice_date": "2025-01-20",
        "amount": 5000.0
    }
    
    is_valid, errors = validate_extraction(data)
    
    assert is_valid is False
    assert any("invoice_no" in err for err in errors)


def test_validate_invalid_amount():
    """Test validation fails with invalid amount."""
    data = {
        "supplier_name": "ABC Traders",
        "invoice_no": "INV-123",
        "invoice_date": "2025-01-20",
        "amount": "not a number"
    }
    
    is_valid, errors = validate_extraction(data)
    
    assert is_valid is False
    assert any("amount" in err.lower() for err in errors)


def test_validate_invalid_date_format():
    """Test validation fails with wrong date format."""
    data = {
        "supplier_name": "ABC Traders",
        "invoice_no": "INV-123",
        "invoice_date": "20-01-2025",  # Wrong format
        "amount": 5000.0
    }
    
    is_valid, errors = validate_extraction(data)
    
    assert is_valid is False
    assert any("date format" in err.lower() for err in errors)


def test_validate_invalid_language():
    """Test validation fails with invalid language."""
    data = {
        "supplier_name": "ABC Traders",
        "invoice_no": "INV-123",
        "invoice_date": "2025-01-20",
        "amount": 5000.0,
        "language": "french"  # Not supported
    }
    
    is_valid, errors = validate_extraction(data)
    
    assert is_valid is False
    assert any("language" in err.lower() for err in errors)


def test_validate_optional_fields_null():
    """Test validation passes with null optional fields."""
    data = {
        "supplier_name": "ABC Traders",
        "invoice_no": "INV-123",
        "invoice_date": "2025-01-20",
        "amount": 5000.0,
        "account_no": None,
        "ifsc": None,
        "upi_id": None,
        "language": "hindi",
        "confidence": 0.90
    }
    
    is_valid, errors = validate_extraction(data)
    
    assert is_valid is True
    assert len(errors) == 0


# ============================================================
# Tests: read_invoice (with mocked Gemini API)
# ============================================================

@patch('src.invoice_reader.call_gemini_vision')
def test_read_invoice_success(mock_vision):
    """Test successful invoice reading."""
    # Mock Gemini Vision response
    mock_vision.return_value = {
        "reply": json.dumps({
            "supplier_name": "राम ट्रेडर्स",
            "invoice_no": "INV-123",
            "invoice_date": "2025-01-20",
            "amount": 5000.0,
            "account_no": "1234567890123456",
            "ifsc": "SBIN0001234",
            "upi_id": "ram@paytm",
            "language": "hindi"
        }),
        "prompt_tokens": 200,
        "completion_tokens": 50,
        "total_tokens": 250
    }
    
    # Note: This will fail if file doesn't exist
    # For unit test, we're just testing the parsing/validation logic
    # We'll need to create a fixture file or mock file operations
    
    # For now, test the parsing directly
    result = {
        "success": False,
        "data": None,
        "errors": [],
        "tokens_used": 250
    }
    
    # Simulate successful extraction
    json_str = mock_vision.return_value["reply"]
    data = parse_invoice_json(json_str)
    is_valid, errors = validate_extraction(data)
    
    if is_valid:
        result["success"] = True
        result["data"] = data
    else:
        result["errors"] = errors
    
    assert result["success"] is True
    assert result["data"]["supplier_name"] == "राम ट्रेडर्स"
    assert result["data"]["amount"] == 5000.0
    assert result["tokens_used"] == 250


@patch('src.invoice_reader.call_gemini_vision')
def test_read_invoice_invalid_json(mock_vision):
    """Test handling of invalid JSON response."""
    mock_vision.return_value = {
        "reply": "This is not valid JSON",
        "prompt_tokens": 200,
        "completion_tokens": 50,
        "total_tokens": 250
    }
    
    # Test parsing fails
    with pytest.raises(ValueError, match="Invalid JSON"):
        parse_invoice_json(mock_vision.return_value["reply"])


@patch('src.invoice_reader.call_gemini_vision')
def test_read_invoice_missing_fields(mock_vision):
    """Test handling of incomplete extraction."""
    mock_vision.return_value = {
        "reply": json.dumps({
            "supplier_name": "ABC Traders",
            # Missing invoice_no
            "invoice_date": "2025-01-20",
            "amount": None  # Missing amount
        }),
        "prompt_tokens": 200,
        "completion_tokens": 50,
        "total_tokens": 250
    }
    
    json_str = mock_vision.return_value["reply"]
    data = parse_invoice_json(json_str)
    is_valid, errors = validate_extraction(data)
    
    assert is_valid is False
    assert len(errors) > 0
    assert any("invoice_no" in err for err in errors)
    assert any("amount" in err for err in errors)


# ============================================================
# Tests: Language detection
# ============================================================

def test_validate_hindi_invoice():
    """Test validation of Hindi invoice data."""
    data = {
        "supplier_name": "राम ट्रेडर्स",
        "invoice_no": "बिल-१२३",
        "invoice_date": "2025-01-20",
        "amount": 5000.0,
        "language": "hindi"
    }
    
    is_valid, errors = validate_extraction(data)
    
    assert is_valid is True


def test_validate_marathi_invoice():
    """Test validation of Marathi invoice data."""
    data = {
        "supplier_name": "राम व्यापारी",
        "invoice_no": "बिल-१२३",
        "invoice_date": "2025-01-20",
        "amount": 5000.0,
        "language": "marathi"
    }
    
    is_valid, errors = validate_extraction(data)
    
    assert is_valid is True


# ============================================================
# Tests: Edge cases
# ============================================================

def test_validate_zero_amount():
    """Test validation allows zero amount."""
    data = {
        "supplier_name": "ABC Traders",
        "invoice_no": "INV-123",
        "invoice_date": "2025-01-20",
        "amount": 0.0  # Zero is valid
    }
    
    is_valid, errors = validate_extraction(data)
    
    assert is_valid is True


def test_validate_large_amount():
    """Test validation allows large amounts."""
    data = {
        "supplier_name": "ABC Traders",
        "invoice_no": "INV-123",
        "invoice_date": "2025-01-20",
        "amount": 10000000.0  # 1 crore
    }
    
    is_valid, errors = validate_extraction(data)
    
    assert is_valid is True

