"""
Invoice reading and extraction module (Phase 1).
Uses Gemini Vision API to extract structured data from invoice images/PDFs.
"""

import json
import math
import logging
from datetime import datetime
from typing import Dict, Optional, Tuple, List
from pathlib import Path

from src.gemini_client import call_gemini_vision
from src.db import get_connection

logger = logging.getLogger(__name__)

# Extraction prompt for Gemini Vision
INVOICE_EXTRACTION_PROMPT = """
You are an invoice data extraction expert for Indian businesses.

Extract information from this invoice image. The invoice may be in:
- English
- Hindi (हिंदी) with Devanagari script
- Marathi (मराठी) with Devanagari script
- Mixed languages

The invoice may use Devanagari numerals (०१२३४५६७८९) or English numerals (0123456789).

Extract these fields in JSON format:

{
  "supplier_name": "string - Name of the supplier/vendor",
  "invoice_no": "string - Invoice or bill number",
  "invoice_date": "YYYY-MM-DD - Date of invoice",
  "amount": number - Total amount (number only, no currency symbols),
  "account_no": "string or null - Bank account number if visible",
  "ifsc": "string or null - IFSC code if visible (format: 4 letters + 7 digits)",
  "upi_id": "string or null - UPI ID if visible (format: xxx@xxx)",
  "language": "english|hindi|marathi - Detected language"
}

Important rules:
1. Convert all dates to YYYY-MM-DD format
2. Extract amounts as plain numbers only (remove ₹, Rs., commas, etc.)
3. If a field is not visible or unclear, set it to null
4. For account_no, extract full number with no spaces or hyphens
5. For IFSC, extract in format XXXX0123456
6. Detect language from the invoice text

Return ONLY valid JSON. No additional text before or after.
"""


def extract_invoice_data(image_path: str, mime_type: Optional[str] = None) -> dict:
    """
    Extract invoice data using Gemini Vision API.
    
    Args:
        image_path: Path to invoice image or PDF
        mime_type: MIME type (optional, auto-detected if None)
    
    Returns:
        {
            "reply": str (JSON response),
            "prompt_tokens": int,
            "completion_tokens": int,
            "total_tokens": int
        }
    
    Raises:
        RuntimeError: If API call fails
        FileNotFoundError: If file doesn't exist
        ValueError: If file format unsupported
    """
    logger.info(f"Extracting invoice data from: {image_path}")
    
    result = call_gemini_vision(
        image_path=image_path,
        prompt=INVOICE_EXTRACTION_PROMPT,
        mime_type=mime_type,
        temperature=0.0,  # Deterministic for extraction
        timeout=15,  # Longer timeout for vision
        max_retries=2,
    )
    
    return result


def parse_invoice_json(json_str: str) -> dict:
    """
    Parse JSON response from Gemini.
    
    Args:
        json_str: JSON string from Gemini Vision
    
    Returns:
        Parsed dict with invoice data
    
    Raises:
        ValueError: If JSON is invalid
    """
    try:
        data = json.loads(json_str)
        return data
    except json.JSONDecodeError as e:
        logger.error(f"Failed to parse JSON: {e}")
        raise ValueError(f"Invalid JSON response from AI: {e}")


def validate_extraction(data: dict) -> Tuple[bool, List[str]]:
    """
    Validate extracted invoice data.
    
    Args:
        data: Extracted invoice data dict
    
    Returns:
        (is_valid, errors) tuple
    """
    errors = []
    
    # Required fields
    required = ["supplier_name", "invoice_no", "invoice_date", "amount"]
    
    for field in required:
        if field not in data or data[field] is None or data[field] == "":
            errors.append(f"Missing required field: {field}")
    
    # Validate amount is a number
    if "amount" in data and data["amount"] is not None:
        try:
            # float() also accepts "NaN" (not a number) and "Infinity"
            if not math.isfinite(float(data["amount"])):
                raise ValueError("not a finite number")
        except (ValueError, TypeError):
            errors.append(f"Invalid amount: {data['amount']}")
    
    # Validate date format (YYYY-MM-DD)
    if "invoice_date" in data and data["invoice_date"]:
        try:
            datetime.strptime(data["invoice_date"], "%Y-%m-%d")
        except ValueError:
            errors.append(f"Invalid date format: {data['invoice_date']} (expected YYYY-MM-DD)")
    
    # Validate language
    valid_langs = ["english", "hindi", "marathi"]
    if "language" in data and data["language"]:
        if data["language"].lower() not in valid_langs:
            errors.append(f"Invalid language: {data['language']} (expected: {valid_langs})")
    
    is_valid = len(errors) == 0
    return is_valid, errors


def save_invoice_to_db(file_name: str, extracted_data: dict, tokens_used: int) -> int:
    """
    Save invoice to database.
    
    Args:
        file_name: Name of uploaded file
        extracted_data: Extracted invoice data
        tokens_used: Total tokens used in extraction
    
    Returns:
        invoice_id (newly inserted)
    
    Raises:
        RuntimeError: If database insert fails
    """
    conn = get_connection()
    cursor = conn.cursor()
    
    try:
        # Determine format from filename
        file_ext = Path(file_name).suffix.lower()
        format_type = "pdf" if file_ext == ".pdf" else "image"
        
        # Insert invoice
        cursor.execute("""
            INSERT INTO invoices (
                file_name,
                uploaded_at,
                language,
                format,
                supplier_name,
                invoice_no,
                invoice_date,
                amount,
                account_no,
                ifsc,
                upi_id,
                owner_confirmed
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0)
        """, (
            file_name,
            datetime.utcnow().isoformat(),
            extracted_data.get("language"),
            format_type,
            extracted_data.get("supplier_name"),
            extracted_data.get("invoice_no"),
            extracted_data.get("invoice_date"),
            extracted_data.get("amount"),
            extracted_data.get("account_no"),
            extracted_data.get("ifsc"),
            extracted_data.get("upi_id"),
        ))
        
        invoice_id = cursor.lastrowid
        conn.commit()
        
        logger.info(f"Saved invoice to database with ID: {invoice_id}")
        return invoice_id
    
    except Exception as e:
        conn.rollback()
        logger.error(f"Failed to save invoice to database: {e}")
        raise RuntimeError(f"Database error: {e}")
    
    finally:
        conn.close()


def read_invoice(image_path: str, save_to_db: bool = True) -> dict:
    """
    Main function: Read invoice and return extracted data.
    
    Args:
        image_path: Path to invoice image or PDF
        save_to_db: Whether to save to database (default: True)
    
    Returns:
        {
            "success": bool,
            "data": dict or None,
            "invoice_id": int or None (if save_to_db=True),
            "errors": list,
            "tokens_used": int
        }
    """
    result = {
        "success": False,
        "data": None,
        "invoice_id": None,
        "errors": [],
        "tokens_used": 0
    }
    
    try:
        # Step 1: Extract with Gemini Vision
        extraction_result = extract_invoice_data(image_path)
        result["tokens_used"] = extraction_result["total_tokens"]
        
        # Step 2: Parse JSON
        try:
            data = parse_invoice_json(extraction_result["reply"])
        except ValueError as e:
            result["errors"].append(str(e))
            return result
        
        # Step 3: Validate
        is_valid, validation_errors = validate_extraction(data)
        if not is_valid:
            result["errors"] = validation_errors
            # Still return data for owner to fix
            result["data"] = data
            return result
        
        # Step 4: Save to database if requested
        if save_to_db:
            try:
                file_name = Path(image_path).name
                invoice_id = save_invoice_to_db(file_name, data, result["tokens_used"])
                result["invoice_id"] = invoice_id
            except Exception as e:
                result["errors"].append(f"Failed to save to database: {e}")
                result["data"] = data
                return result
        
        # Success
        result["success"] = True
        result["data"] = data
        
        return result
    
    except FileNotFoundError as e:
        result["errors"].append(f"File not found: {e}")
        return result
    
    except ValueError as e:
        result["errors"].append(f"Invalid file: {e}")
        return result
    
    except RuntimeError as e:
        result["errors"].append(f"Extraction failed: {e}")
        return result
    
    except Exception as e:
        logger.error(f"Unexpected error in read_invoice: {e}", exc_info=True)
        result["errors"].append(f"Unexpected error: {type(e).__name__}")
        return result
