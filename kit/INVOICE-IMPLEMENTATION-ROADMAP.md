# Invoice Reading - Implementation Roadmap

## ✅ Confirmed Decisions

Based on interview questions (all recommended + images+PDF):

- **File Upload:** Web form with drag-and-drop + file browser
- **Supported Formats:** JPG, PNG, WebP, PDF ✓
- **File Size Limit:** 10 MB
- **Storage:** Local filesystem (`uploads/` folder)
- **Gemini Model:** gemini-3.5-flash-lite
- **Extraction:** Single-shot with JSON schema
- **Confidence:** 85% threshold
- **Confirmation:** Always show, all fields editable
- **Language:** Auto-detect (English/Hindi/Marathi)
- **Supplier Match:** Owner selects from dropdown (first time)
- **Processing:** Auto-process after confirmation

---

## Implementation Plan

### Phase 1: Basic Upload & Extraction (Day 1)

**Goal:** Upload invoice → Extract with Gemini Vision → Save to DB

#### Files to Create:

**1. `src/invoice_reader.py`** (Core logic)
```python
def extract_invoice_data(image_path: str, mime_type: str) -> dict:
    """
    Extract invoice data using Gemini Vision API.
    Returns: {supplier_name, invoice_no, invoice_date, amount, ...}
    """
    
def validate_extraction(data: dict) -> tuple[bool, list]:
    """
    Validate extracted data.
    Returns: (is_valid, errors)
    """
    
def save_invoice_to_db(file_name: str, extracted_data: dict) -> int:
    """
    Save invoice to database.
    Returns: invoice_id
    """
```

**2. `src/gemini_client.py`** (Add vision function)
```python
def call_gemini_vision(image_path: str, prompt: str, 
                       mime_type: str = "image/jpeg") -> dict:
    """
    Call Gemini Vision API.
    Returns: {reply: "...", tokens: 123}
    """
```

**3. `app.py`** (Add routes)
```python
@app.route("/upload-invoice")
def upload_invoice_page():
    """Show upload form"""
    
@app.route("/api/upload-invoice", methods=["POST"])
def api_upload_invoice():
    """Handle file upload and extraction"""
```

**4. `templates/upload_invoice.html`** (Upload UI)
- Drag-and-drop zone
- File browser button
- Format/size validation
- Loading spinner during extraction

#### Testing:
- Unit test: `test_invoice_reader.py`
- Mock Gemini API responses
- Test field validation

**Success Criteria:**
- ✅ Upload JPG/PNG/PDF (up to 10MB)
- ✅ Call Gemini Vision API
- ✅ Extract JSON with required fields
- ✅ Save to database with confidence score

---

### Phase 2: Owner Confirmation (Day 2)

**Goal:** Show extracted data → Owner reviews/edits → Confirms

#### Files to Create:

**1. `templates/confirm_invoice.html`** (Confirmation UI)
- Show extracted fields in editable form
- Display confidence score
- Show thumbnail preview of invoice
- Highlight low-confidence fields
- Supplier dropdown (from database)
- Confirm / Cancel buttons

**2. `app.py`** (Add routes)
```python
@app.route("/confirm-invoice/<invoice_id>")
def confirm_invoice_page(invoice_id):
    """Show confirmation form"""
    
@app.route("/api/confirm-invoice", methods=["POST"])
def api_confirm_invoice():
    """Save corrections and mark as confirmed"""
```

**3. `src/supplier_matcher.py`** (Helper)
```python
def find_matching_suppliers(name: str) -> list:
    """
    Find suppliers matching name.
    Returns: list of {supplier_id, name, similarity_score}
    """
```

#### Testing:
- Test edit and save corrections
- Test supplier matching
- Test validation on confirmation

**Success Criteria:**
- ✅ Show all extracted fields
- ✅ All fields editable
- ✅ Supplier dropdown with fuzzy match
- ✅ Save corrections to DB
- ✅ Set owner_confirmed = 1

---

### Phase 3: Payment Processing (Day 3)

**Goal:** After confirmation → Run decide_payment() → Show result

#### Files to Create:

**1. `src/payment_processor.py`** (Core processor)
```python
def process_confirmed_invoice(invoice_id: int) -> dict:
    """
    Process confirmed invoice through payment decision engine.
    Returns: {decision, decided_by, reason, checks, ...}
    """
    
def match_purchase_order(supplier_id: str, amount: float) -> dict:
    """
    Find matching purchase order.
    Returns: order dict or None
    """
    
def execute_payment_decision(invoice_id: int, decision_result: dict):
    """
    Execute the decision (PAY/HOLD/BLOCK).
    - PAY: Call gateway
    - HOLD: Generate approval links
    - BLOCK: Just log
    """
```

**2. `templates/invoice_result.html`** (Result page)
- Show decision: PAY / HOLD / BLOCK
- Show reason
- If HOLD: Display approval links
- If PAY: Show "Processing payment..."
- If BLOCK: Show reason clearly
- Link to dashboard

**3. `app.py`** (Integrate)
```python
# In api_confirm_invoice():
# After saving corrections:
result = process_confirmed_invoice(invoice_id)
# Return result to show on result page
```

#### Testing:
- Test all 3 decision outcomes
- Test order matching
- Test approval link generation
- Integration test: upload → extract → confirm → decide

**Success Criteria:**
- ✅ Integrates with decide_payment() (Module 4)
- ✅ Matches supplier by ID
- ✅ Finds matching order (if exists)
- ✅ Returns PAY/HOLD/BLOCK correctly
- ✅ Generates approval links for HOLD
- ✅ Updates invoice status in DB

---

### Phase 4: Multi-Language Support (Day 4)

**Goal:** Handle Hindi, Marathi, English invoices

#### Files to Create:

**1. `src/language_utils.py`** (Language helpers)
```python
def convert_devanagari_to_english(text: str) -> str:
    """Convert Hindi/Marathi numerals to English."""
    # ० → 0, १ → 1, २ → 2, etc.
    
def detect_language(text: str) -> str:
    """
    Detect language from text.
    Returns: "english" | "hindi" | "marathi"
    """
    
def normalize_amount(amount_str: str) -> float:
    """Parse amount from any language format."""
    
def parse_date_flexible(date_str: str) -> str:
    """Parse date in various formats to YYYY-MM-DD."""
```

**2. Update Gemini prompt** (in `invoice_reader.py`)
```python
INVOICE_EXTRACTION_PROMPT = """
You are an invoice data extraction expert for Indian businesses.

Extract information from invoices in:
- English
- Hindi (हिंदी) 
- Marathi (मराठी)

The invoice may use:
- Devanagari numerals (०१२३४५६७८९)
- English numerals (0123456789)
- Mixed scripts

Required fields:
{
  "supplier_name": "string",
  "invoice_no": "string", 
  "invoice_date": "YYYY-MM-DD",
  "amount": number (without currency symbols),
  "account_no": "string or null",
  "ifsc": "string or null",
  "upi_id": "string or null",
  "language": "english|hindi|marathi",
  "confidence": number (0.0 to 1.0)
}

Important:
- Convert dates to YYYY-MM-DD format
- Extract amounts as plain numbers (remove ₹, Rs., etc.)
- If field not visible, set to null
- Detect language from invoice text

Return ONLY valid JSON.
"""
```

**3. Update confirmation page**
- Show language badge
- Display original + normalized fields if different

#### Testing:
- Create test invoices in all 3 languages
- Test number conversion
- Test date parsing
- Test language detection

**Success Criteria:**
- ✅ Extracts from Hindi invoices
- ✅ Extracts from Marathi invoices  
- ✅ Extracts from English invoices
- ✅ Handles mixed-language invoices
- ✅ Converts Devanagari numerals
- ✅ Normalizes dates

---

### Phase 5: Testing & Polish (Day 5)

**Goal:** Comprehensive testing + UI polish

#### Tasks:

**1. Create Test Fixtures**
```
tests/fixtures/invoices/
├── english_simple.jpg
├── english_pdf.pdf
├── hindi_handwritten.jpg
├── hindi_typed.jpg
├── marathi_simple.jpg
├── mixed_language.jpg
├── low_quality.jpg
└── multi_page.pdf
```

**2. Integration Tests**
```python
# test_invoice_flow.py

def test_complete_flow_english():
    """Upload English invoice → Extract → Confirm → PAY"""
    
def test_complete_flow_hindi():
    """Upload Hindi invoice → Extract → Confirm → HOLD"""
    
def test_complete_flow_low_confidence():
    """Low confidence → Show warning → Owner confirms"""
    
def test_duplicate_detection():
    """Upload same invoice twice → BLOCK on second"""
```

**3. UI Polish**
- Responsive mobile design
- Loading states
- Error messages
- Success animations
- Accessibility (ARIA labels)

**4. Manual Testing Checklist**
- [ ] Upload via drag-and-drop
- [ ] Upload via file browser
- [ ] Upload from mobile camera
- [ ] Upload PDF
- [ ] Edit all fields on confirmation
- [ ] Cancel and re-upload
- [ ] Low confidence warning
- [ ] Supplier dropdown works
- [ ] All 3 languages work
- [ ] PAY result shows correctly
- [ ] HOLD shows approval links
- [ ] BLOCK shows reason

**Success Criteria:**
- ✅ All unit tests pass
- ✅ All integration tests pass
- ✅ Manual testing complete
- ✅ Mobile-friendly UI
- ✅ Error handling works
- ✅ Performance acceptable (<10 seconds)

---

## File Structure Summary

```
munimai/
├── src/
│   ├── invoice_reader.py          ✨ NEW
│   ├── payment_processor.py       ✨ NEW
│   ├── language_utils.py          ✨ NEW
│   ├── supplier_matcher.py        ✨ NEW
│   ├── gemini_client.py           📝 MODIFY (add vision)
│   └── ... (existing files)
│
├── templates/
│   ├── upload_invoice.html        ✨ NEW
│   ├── confirm_invoice.html       ✨ NEW
│   ├── invoice_result.html        ✨ NEW
│   └── ... (existing templates)
│
├── tests/
│   ├── test_invoice_reader.py     ✨ NEW
│   ├── test_payment_processor.py  ✨ NEW
│   ├── test_language_utils.py     ✨ NEW
│   ├── test_invoice_flow.py       ✨ NEW
│   ├── fixtures/
│   │   └── invoices/              ✨ NEW (sample invoices)
│   └── ... (existing tests)
│
├── uploads/                        ✨ NEW (temp invoice storage)
│
└── ... (existing files)
```

---

## Routes Summary

| Route | Method | Purpose |
|-------|--------|---------|
| `/upload-invoice` | GET | Show upload form |
| `/api/upload-invoice` | POST | Upload file, extract with Gemini |
| `/confirm-invoice/<id>` | GET | Show confirmation form |
| `/api/confirm-invoice` | POST | Save edits, process payment |
| `/invoice-result/<id>` | GET | Show PAY/HOLD/BLOCK result |

---

## Database Changes

No schema changes needed! The `invoices` table already has all required fields:
- ✅ `file_name`, `uploaded_at`
- ✅ `language`, `format`, `confidence`
- ✅ `supplier_name`, `invoice_no`, `invoice_date`, `amount`
- ✅ `account_no`, `ifsc`, `upi_id`
- ✅ `owner_confirmed`
- ✅ `decision`, `decided_by`, `reason`, `checks`, `decided_at`
- ✅ `matched_supplier_id`, `matched_order_id`
- ✅ `payment_status`, `paid_at`

---

## Dependencies to Add

```toml
# In pyproject.toml

[project.dependencies]
# ... existing ...
pillow = "^10.0.0"              # Image processing
pypdf = "^3.0.0"                # PDF handling (if needed)
python-magic = "^0.4.27"        # MIME type detection
```

---

## Quick Start Commands

```bash
# Phase 1: Setup
uv add pillow pypdf python-magic
mkdir uploads
mkdir tests/fixtures/invoices

# Phase 2: Create files
# (create all the new Python files)

# Phase 3: Test
uv run python -m pytest tests/test_invoice_reader.py -v

# Phase 4: Run
uv run python app.py
# Visit: http://127.0.0.1:8000/upload-invoice

# Phase 5: Manual test
# Upload sample invoices and verify
```

---

## Success Metrics

After completion, we should achieve:
- ✅ **Extraction accuracy:** >85% for clear invoices
- ✅ **Processing time:** <10 seconds per invoice
- ✅ **Language support:** English, Hindi, Marathi working
- ✅ **Mobile support:** Works on phone camera uploads
- ✅ **Integration:** Seamless with Modules 4, 5, 6
- ✅ **Tests:** >90% code coverage
- ✅ **UX:** Owner can upload and confirm in <2 minutes

---

## Next Step

**Let's start Phase 1!** 

Should I:
1. **Create the core files** (invoice_reader.py, gemini vision API)?
2. **Set up dependencies first** (install pillow, create uploads folder)?
3. **Create test fixtures first** (sample invoices for testing)?

Just tell me and we'll begin! 🚀
