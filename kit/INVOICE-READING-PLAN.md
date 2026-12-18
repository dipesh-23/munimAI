# Invoice Reading Implementation Plan

## Overview

The invoice reading feature is marked as "Given" in the module plan, but we need to build it to complete the full system. This feature allows shop owners to upload invoice images/PDFs and extract structured data using Gemini's vision capabilities.

---

## Current Status

### ✅ Already Built (Modules 0-6)
- Gemini API integration (`call_gemini()`)
- Database schema (invoices table)
- Payment decision logic (`decide_payment()`)
- Dashboard showing invoices
- Guard + agent for chat
- Approval links for held invoices

### ❌ Missing (To Build Now)
- Invoice upload route
- Image/PDF processing
- Gemini Vision API call for OCR
- Multi-language support (Hindi, Marathi, English)
- Schema-forced JSON extraction
- Owner confirmation/correction flow
- Integration with decide_payment()

---

## Requirements

### Functional Requirements

1. **Upload Invoice**
   - Upload image (JPG, PNG) or PDF
   - Support multiple formats (photo, scan, digital PDF)
   - Maximum file size: 10 MB

2. **Extract Data**
   - Use Gemini Vision API (gemini-3.5-flash-lite with vision)
   - Extract structured fields with confidence scores
   - Support 3 languages: Hindi, Marathi, English
   - Handle mixed-language invoices

3. **Required Fields**
   ```json
   {
     "supplier_name": "ABC Traders",
     "invoice_no": "INV-123",
     "invoice_date": "2025-01-20",
     "amount": 5000.0,
     "account_no": "1234567890",
     "ifsc": "SBIN0001234",
     "upi_id": "abc@paytm",
     "language": "hindi",
     "confidence": 0.95
   }
   ```

4. **Owner Confirmation**
   - Show extracted data
   - Allow editing before submission
   - Confirm or reject extraction

5. **Auto-Processing**
   - After confirmation, run `decide_payment()`
   - Show result: PAY / HOLD / BLOCK
   - If HOLD, generate approval links
   - If PAY, execute payment

---

## Technical Design

### Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                        Web Upload                            │
│  Photo/Scan/PDF → Flask Route → Temp Storage                │
└────────────────────────┬────────────────────────────────────┘
                         ↓
┌─────────────────────────────────────────────────────────────┐
│                   Gemini Vision API                          │
│  Image + Prompt → gemini-3.5-flash-lite → JSON Response     │
└────────────────────────┬────────────────────────────────────┘
                         ↓
┌─────────────────────────────────────────────────────────────┐
│                  Confidence Check                            │
│  confidence ≥ 0.80 → Show for confirmation                   │
│  confidence < 0.80 → Flag low confidence                     │
└────────────────────────┬────────────────────────────────────┘
                         ↓
┌─────────────────────────────────────────────────────────────┐
│                  Owner Confirmation                          │
│  Show extracted fields → Owner edits if needed → Confirm     │
└────────────────────────┬────────────────────────────────────┘
                         ↓
┌─────────────────────────────────────────────────────────────┐
│                   Payment Decision                           │
│  decide_payment() → PAY / HOLD / BLOCK                       │
└────────────────────────┬────────────────────────────────────┘
                         ↓
┌─────────────────────────────────────────────────────────────┐
│                    Action Execution                          │
│  PAY → gateway.pay() → Update status                         │
│  HOLD → Generate approval links → Send to manager            │
│  BLOCK → Log reason → Show in dashboard                      │
└─────────────────────────────────────────────────────────────┘
```

### File Structure

```
src/
├── invoice_reader.py          # NEW: Core invoice reading logic
│   ├── read_invoice()         # Main function
│   ├── extract_with_vision()  # Gemini Vision API call
│   ├── parse_invoice_json()   # Parse JSON response
│   └── validate_fields()      # Validate extracted data
│
├── gemini_client.py           # MODIFY: Add vision support
│   ├── call_gemini()          # Existing text function
│   └── call_gemini_vision()   # NEW: Vision API call
│
└── payment_processor.py       # NEW: Process after confirmation
    ├── process_invoice()      # Main flow
    ├── match_supplier()       # Find supplier by name/bank
    ├── match_order()          # Find matching PO
    └── execute_decision()     # PAY/HOLD/BLOCK actions

templates/
├── upload_invoice.html        # NEW: Upload form
├── confirm_invoice.html       # NEW: Confirmation page
└── invoice_result.html        # NEW: Show decision result

tests/
├── test_invoice_reader.py     # NEW: Test extraction
├── test_payment_processor.py  # NEW: Test processing
└── test_gemini_vision.py      # NEW: Test vision API
```

---

## Gemini Vision API Integration

### Model Selection

**Use:** `gemini-3.5-flash-lite` (same as chat)
- Supports vision + text
- 1500 requests/day quota
- Fast and cost-effective

### Prompt Design

```python
INVOICE_EXTRACTION_PROMPT = """
You are an invoice data extraction expert. Extract the following information from this invoice image.

The invoice may be in English, Hindi (हिंदी), or Marathi (मराठी). Extract data accurately regardless of language.

Extract these fields:
1. supplier_name: Name of the supplier/vendor (business name)
2. invoice_no: Invoice number or bill number
3. invoice_date: Date of invoice (format: YYYY-MM-DD)
4. amount: Total amount payable (number only, no currency symbols)
5. account_no: Bank account number (if shown)
6. ifsc: IFSC code (if shown, format: 4 letters + 7 digits)
7. upi_id: UPI ID (if shown, format: xxx@xxx)
8. language: Language of invoice (english/hindi/marathi)
9. items: List of items with quantities and prices (optional)

Rules:
- Extract amounts as numbers only (remove ₹, Rs., etc.)
- Convert dates to YYYY-MM-DD format
- If a field is not visible or unclear, set it to null
- For account_no, extract full number with no spaces
- For IFSC, extract in format XXXX0123456
- Detect language from text in invoice

Return ONLY valid JSON with these exact field names. No additional text.

Example:
{
  "supplier_name": "राम ट्रेडर्स",
  "invoice_no": "INV/2025/123",
  "invoice_date": "2025-01-20",
  "amount": 5000.0,
  "account_no": "1234567890123456",
  "ifsc": "SBIN0001234",
  "upi_id": "ram.traders@paytm",
  "language": "hindi",
  "items": [
    {"name": "चावल", "quantity": 25, "unit": "kg", "rate": 50, "amount": 1250}
  ]
}
"""
```

### Vision API Call

```python
def call_gemini_vision(image_path: str, prompt: str, 
                       mime_type: str = "image/jpeg") -> dict:
    """
    Call Gemini Vision API to extract data from image.
    
    Args:
        image_path: Path to image file
        prompt: Extraction prompt
        mime_type: MIME type (image/jpeg, image/png, application/pdf)
    
    Returns:
        {"reply": "...", "tokens": 123}
    """
    import google.generativeai as genai
    import PIL.Image
    
    # Configure API
    genai.configure(api_key=os.getenv("GEMINI_API_KEY"))
    model = genai.GenerativeModel("gemini-3.5-flash-lite")
    
    # Load image
    if mime_type.startswith("image"):
        image = PIL.Image.open(image_path)
        content = [prompt, image]
    else:  # PDF
        with open(image_path, "rb") as f:
            pdf_data = f.read()
        content = [
            prompt,
            {"mime_type": mime_type, "data": pdf_data}
        ]
    
    # Generate
    response = model.generate_content(
        content,
        generation_config=genai.GenerationConfig(
            temperature=0.0,  # Deterministic for extraction
            response_mime_type="application/json"  # Force JSON
        )
    )
    
    return {
        "reply": response.text,
        "tokens": response.usage_metadata.total_token_count
    }
```

---

## Multi-Language Support

### Language Detection

Detect language from invoice text:
- **Hindi:** Contains Devanagari script (०-९, अ-ह)
- **Marathi:** Contains Devanagari script + specific characters (ळ, ऱ)
- **English:** Latin script only
- **Mixed:** Mark as primary language

### Field Extraction by Language

**English Invoice:**
```
Supplier Name: ABC Traders
Invoice No: INV/2025/001
Date: 20-01-2025
Amount: Rs. 5,000/-
```

**Hindi Invoice:**
```
विक्रेता का नाम: राम ट्रेडर्स
बिल नंबर: INV/2025/001
तारीख: २०-०१-२०२५
राशि: ₹ ५,०००/-
```

**Marathi Invoice:**
```
पुरवठादाराचे नाव: राम ट्रेडर्स
बिल क्रमांक: INV/2025/001
दिनांक: २०-०१-२०२५
रक्कम: ₹ ५,०००/-
```

### Common Challenges

1. **Mixed languages:** "Invoice No: १२३" (English label, Hindi number)
2. **Different number formats:** 
   - English: 5,000
   - Hindi: ५,०००
   - Marathi: ५,०००
3. **Date formats:**
   - DD-MM-YYYY
   - DD/MM/YYYY
   - DD.MM.YYYY
   - Devanagari numerals

### Solution: Normalize After Extraction

```python
def normalize_amount(amount_str: str) -> float:
    """Convert Hindi/Marathi numbers to English."""
    # Hindi/Marathi to English digit mapping
    devanagari_to_english = {
        '०': '0', '१': '1', '२': '2', '३': '3', '४': '4',
        '५': '5', '६': '6', '७': '7', '८': '8', '९': '9'
    }
    
    # Replace Devanagari digits
    for deva, eng in devanagari_to_english.items():
        amount_str = amount_str.replace(deva, eng)
    
    # Remove currency symbols and commas
    amount_str = amount_str.replace('₹', '').replace('Rs.', '')
    amount_str = amount_str.replace(',', '').replace('-', '').strip()
    
    return float(amount_str)


def normalize_date(date_str: str) -> str:
    """Convert various date formats to YYYY-MM-DD."""
    # Replace Devanagari digits first
    # Then parse with dateutil or manual parsing
    # Return ISO format
    pass
```

---

## Database Schema (Already Exists)

```sql
CREATE TABLE invoices (
    invoice_id INTEGER PRIMARY KEY AUTOINCREMENT,
    file_name TEXT NOT NULL,
    uploaded_at TEXT NOT NULL,
    
    -- Extracted fields
    language TEXT,              -- english/hindi/marathi
    format TEXT,                -- image/pdf
    supplier_name TEXT,
    invoice_no TEXT,
    invoice_date TEXT,
    amount REAL,
    account_no TEXT,
    ifsc TEXT,
    upi_id TEXT,
    confidence REAL,            -- 0.0 to 1.0
    
    -- Owner confirmation
    owner_confirmed INTEGER DEFAULT 0,  -- 0=pending, 1=confirmed
    
    -- Payment decision (from Module 4)
    decision TEXT,              -- PAY/HOLD/BLOCK
    decided_by TEXT,            -- rule that decided
    reason TEXT,
    checks TEXT,                -- JSON of all checks
    decided_at TEXT,
    
    -- Supplier/order matching
    matched_supplier_id TEXT,
    matched_order_id TEXT,
    
    -- Payment execution
    payment_status TEXT,        -- paid/failed/pending
    paid_at TEXT,
    transaction_id TEXT,
    
    -- Approval (from Module 5)
    owner_decision TEXT,        -- approve/reject
    owner_decided_at TEXT
);
```

---

## Implementation Steps

### Phase 1: Basic Image Upload & Extraction (Day 1-2)

**Files to create:**
1. `src/invoice_reader.py` - Core extraction logic
2. `src/gemini_client.py` (modify) - Add vision function
3. `templates/upload_invoice.html` - Upload form
4. `app.py` (add route) - `/upload-invoice` POST

**Functionality:**
- Upload image/PDF
- Call Gemini Vision API
- Extract JSON
- Save to database with confidence score

### Phase 2: Owner Confirmation (Day 2-3)

**Files to create:**
1. `templates/confirm_invoice.html` - Show extracted data
2. `app.py` (add route) - `/confirm-invoice` POST

**Functionality:**
- Display extracted fields
- Allow editing (fix wrong supplier name, amount, etc.)
- Confirm button saves to DB with `owner_confirmed=1`

### Phase 3: Payment Processing (Day 3-4)

**Files to create:**
1. `src/payment_processor.py` - Process confirmed invoice
2. `src/supplier_matcher.py` - Match by name/bank
3. `src/order_matcher.py` - Find matching PO

**Functionality:**
- After confirmation, call `decide_payment()`
- Match supplier by name or bank details
- Match order by supplier + amount within tolerance
- Execute decision (pay, hold, block)

### Phase 4: Multi-Language Support (Day 4-5)

**Files to create:**
1. `src/language_utils.py` - Devanagari conversion
2. `tests/test_language.py` - Test Hindi/Marathi

**Functionality:**
- Normalize Devanagari numbers to English
- Parse Hindi/Marathi dates
- Handle mixed-language invoices

### Phase 5: Integration & Testing (Day 5-6)

**Files to create:**
1. `tests/test_invoice_flow.py` - End-to-end tests
2. `tests/fixtures/` - Sample invoices (Hindi/Marathi/English)
3. `manual_test_invoice.py` - Manual testing script

**Functionality:**
- Test complete flow: upload → extract → confirm → decide → execute
- Test all 3 languages
- Test low confidence handling
- Test owner corrections

---

## Routes to Implement

### 1. Upload Invoice Page
```
GET /upload-invoice
→ Show upload form
```

### 2. Upload & Extract
```
POST /api/upload-invoice
Body: multipart/form-data with file
→ Save file
→ Call Gemini Vision
→ Extract JSON
→ Save to DB
→ Return invoice_id
→ Redirect to confirmation page
```

### 3. Confirmation Page
```
GET /confirm-invoice/<invoice_id>
→ Show extracted data
→ Allow editing fields
```

### 4. Confirm & Process
```
POST /api/confirm-invoice
Body: {invoice_id, confirmed_data}
→ Update DB with corrections
→ Set owner_confirmed=1
→ Call decide_payment()
→ Execute decision
→ Return result
```

---

## UI Mockups

### Upload Page
```
┌─────────────────────────────────────────────────┐
│  Upload Invoice                                 │
├─────────────────────────────────────────────────┤
│                                                 │
│  Drag and drop invoice image/PDF here          │
│  or click to browse                             │
│                                                 │
│  ┌─────────────────────────────────────────┐   │
│  │                                         │   │
│  │         📄 Choose File                  │   │
│  │                                         │   │
│  └─────────────────────────────────────────┘   │
│                                                 │
│  Supported: JPG, PNG, PDF (max 10 MB)          │
│  Languages: English, Hindi (हिंदी), Marathi   │
│                                                 │
│  [ Upload & Extract ]                          │
└─────────────────────────────────────────────────┘
```

### Confirmation Page
```
┌─────────────────────────────────────────────────┐
│  Confirm Invoice Details                        │
├─────────────────────────────────────────────────┤
│                                                 │
│  Extracted from invoice (confidence: 95%)       │
│                                                 │
│  Supplier Name:   [ABC Traders          ]  ✏️  │
│  Invoice Number:  [INV-123              ]  ✏️  │
│  Date:            [2025-01-20           ]  ✏️  │
│  Amount:          [₹5,000.00            ]  ✏️  │
│  Account Number:  [XXXXXX1234           ]  ✏️  │
│  IFSC Code:       [SBIN0001234          ]  ✏️  │
│  UPI ID:          [abc@paytm            ]  ✏️  │
│                                                 │
│  Language: Hindi (हिंदी)                       │
│                                                 │
│  [ Confirm & Process ]  [ Cancel ]             │
└─────────────────────────────────────────────────┘
```

### Result Page
```
┌─────────────────────────────────────────────────┐
│  Payment Decision: HOLD                         │
├─────────────────────────────────────────────────┤
│                                                 │
│  ⏳ Invoice Held for Approval                   │
│                                                 │
│  Reason: Amount exceeds auto-pay limit          │
│          (₹5,000 > ₹2,000)                      │
│                                                 │
│  Approval links sent to: meera@test.com         │
│                                                 │
│  [ View Dashboard ]  [ Upload Another ]         │
└─────────────────────────────────────────────────┘
```

---

## Testing Strategy

### Unit Tests

1. **test_invoice_reader.py**
   - Extract fields from JSON
   - Validate required fields
   - Handle missing fields
   - Confidence scoring

2. **test_gemini_vision.py**
   - Mock Gemini Vision API
   - Test prompt construction
   - Test JSON parsing
   - Test error handling

3. **test_language_utils.py**
   - Convert Devanagari to English
   - Parse Hindi dates
   - Parse Marathi dates
   - Handle mixed formats

4. **test_payment_processor.py**
   - Match supplier by name
   - Match supplier by bank
   - Match order
   - Integration with decide_payment()

### Integration Tests

1. **End-to-end flow:**
   - Upload → Extract → Confirm → Decide → Execute

2. **Multi-language:**
   - English invoice → PAY
   - Hindi invoice → HOLD
   - Marathi invoice → BLOCK

3. **Low confidence:**
   - confidence < 0.80 → Flag for review
   - Owner correction → Reprocess

### Manual Tests

Create sample invoices:
- `tests/fixtures/invoice_english.jpg`
- `tests/fixtures/invoice_hindi.jpg`
- `tests/fixtures/invoice_marathi.jpg`
- `tests/fixtures/invoice_mixed.jpg`

---

## Questions to Address

### 1. File Storage
**Q:** Where to store uploaded files?
**A:** 
- Option A: Local filesystem (`uploads/` folder) ✓ Simple
- Option B: Cloud storage (S3, GCS) - Overkill for one shop
- **Recommended:** Local folder with cleanup policy (delete after processing)

### 2. Confidence Threshold
**Q:** What confidence score is acceptable?
**A:**
- confidence ≥ 0.80 → Show for confirmation
- confidence < 0.80 → Flag low confidence, require extra review
- Always allow owner correction

### 3. PDF vs Image
**Q:** Different handling for PDF vs image?
**A:**
- Gemini Vision supports both
- PDF might need page extraction (use page 1)
- Same extraction logic for both

### 4. Duplicate Detection
**Q:** Check for duplicates during upload?
**A:**
- Extract invoice_no first
- Check DB for existing invoice with same number + supplier
- Warn owner if duplicate found
- Let owner decide to proceed or cancel

### 5. Language Auto-Detection
**Q:** Ask user for language or auto-detect?
**A:**
- Auto-detect from extracted text ✓
- Fallback to English if unclear

---

## Performance Considerations

### API Quota
- **Gemini 3.5 Flash Lite:** 1500 requests/day
- **Image tokens:** ~200-500 tokens per invoice
- **Daily capacity:** ~1000-1500 invoices (more than enough for one shop)

### Processing Time
- Upload: < 1 second
- Gemini Vision API: 2-5 seconds
- Payment decision: < 100ms
- **Total:** 3-6 seconds per invoice

### File Size Limits
- Maximum upload: 10 MB
- Typical invoice image: 500 KB - 2 MB
- Typical invoice PDF: 100 KB - 1 MB

---

## Security Considerations

1. **File Upload Validation**
   - Check MIME type
   - Scan for malicious content
   - Limit file size

2. **Path Traversal Prevention**
   - Use secure_filename() from werkzeug
   - Store in controlled directory

3. **Bank Details Masking**
   - Mask account numbers in UI
   - Mask UPI IDs
   - Full details only in DB (encrypted ideally)

4. **Owner Authentication**
   - Require login for upload
   - Tie invoice to user session
   - Audit trail for all actions

---

## Success Criteria

✅ Upload invoice (image/PDF)  
✅ Extract fields with 80%+ accuracy  
✅ Support Hindi, Marathi, English  
✅ Owner can review and correct  
✅ Integrates with decide_payment()  
✅ Shows decision result (PAY/HOLD/BLOCK)  
✅ Generates approval links for HOLD  
✅ < 10 seconds total time  
✅ Works on first invoice uploaded  

---

## Next Steps

1. **Review this plan** - Confirm approach
2. **Choose starting point** - Phase 1 (upload & extraction)?
3. **Prepare test data** - Create sample invoices
4. **Implement incrementally** - One phase at a time
5. **Test each phase** - Before moving to next

---

**Ready to start implementation?** Which phase should we begin with?
