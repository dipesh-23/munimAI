# Invoice Reading Feature - Interview Questions

## Context
We're building the invoice upload and extraction feature that uses Gemini Vision API to read invoices in English, Hindi, and Marathi, then integrates with the payment decision engine.

---

## Questions

### 1. File Upload Method
How should users upload invoice files?

**Option A (Recommended):** Web form with drag-and-drop + file browser
- Familiar UI pattern
- Works on mobile and desktop
- Can show preview before upload

**Option B:** API endpoint only (for mobile app integration)
- More flexible
- Requires separate frontend work
- Good for future mobile app

**Option C:** Email-to-upload (send invoice to special email address)
- Convenient for users
- Requires email server setup
- Complex to implement

---

### 2. Supported File Formats
Which file types should we accept?

**Option A (Recommended):** Images (JPG, PNG, WebP) only
- Simple to handle
- Most common format (phone photos)
- Gemini Vision works well with images

**Option B:** Images + PDF
- More comprehensive
- Some suppliers send PDF invoices
- Need PDF page extraction logic

**Option C:** Images + PDF + scanned documents (TIFF, etc.)
- Most complete
- Complex format handling
- Overkill for most cases

---

### 3. File Size Limit
What maximum file size to allow?

**Option A:** 5 MB
- Covers most phone photos
- Faster upload
- Lower storage needs

**Option B (Recommended):** 10 MB
- Covers high-res photos and PDFs
- Balance between quality and speed
- Gemini API can handle this

**Option C:** 20 MB or no limit
- Very flexible
- Slower uploads
- Storage concerns

---

### 4. File Storage
Where to store uploaded files?

**Option A (Recommended):** Local filesystem (`uploads/` folder)
- Simple to implement
- No external dependencies
- Good for single-server deployment

**Option B:** Cloud storage (AWS S3, Google Cloud Storage)
- Scalable
- Requires cloud account setup
- Overkill for one shop

**Option C:** Database BLOB storage
- Everything in one place
- Database becomes very large
- Slower queries

**Option D:** Temporary storage only (delete after extraction)
- Minimal storage
- Can't re-process if needed
- Good for privacy

---

### 5. Gemini Vision Model
Which Gemini model to use?

**Option A (Recommended):** gemini-3.5-flash-lite
- Already using for chat (consistent)
- 1500 requests/day quota
- Supports vision + JSON mode
- Fast and cost-effective

**Option B:** gemini-3.5-flash
- Higher quality
- Lower quota (20/day)
- More expensive

**Option C:** gemini-2.0-flash-exp
- Latest model
- Might be unstable (experimental)
- Quota unclear

---

### 6. Extraction Strategy
How to structure the extraction prompt?

**Option A (Recommended):** Single-shot extraction with schema-forced JSON
- One API call
- Structured output guaranteed
- Use `response_mime_type="application/json"`

**Option B:** Two-step (extract text, then parse)
- More reliable for complex invoices
- Two API calls (slower, more quota)
- More flexible

**Option C:** Multi-modal with text analysis
- Extract image + OCR text separately
- Very complex
- Unnecessary for Gemini Vision

---

### 7. Confidence Threshold
What confidence score is acceptable for auto-processing?

**Option A:** 0.80 (80%) or higher
- Moderate confidence
- May need frequent owner review
- Safer

**Option B (Recommended):** 0.85 (85%) or higher
- Good balance
- Most clear invoices pass
- Fewer false positives

**Option C:** 0.90 (90%) or higher
- High confidence only
- Too strict (many manual reviews)
- Better accuracy

**Option D:** Always require owner confirmation (ignore confidence)
- Safest
- More work for owner
- Good starting point

---

### 8. Owner Confirmation Flow
When should owner confirm extracted data?

**Option A (Recommended):** Always show confirmation page
- Owner sees and verifies every field
- Can fix errors before processing
- Builds trust in system

**Option B:** Only if confidence < threshold
- Faster for high-confidence invoices
- Risk of wrong data getting through
- Owner might miss errors

**Option C:** Confirm only for high-value invoices
- Saves time on small amounts
- Risk on important payments
- Complex logic

---

### 9. Editable Fields on Confirmation
Which fields should owner be able to edit?

**Option A (Recommended):** All fields editable
- Maximum flexibility
- Owner can fix any mistake
- Simple UI (all fields same)

**Option B:** Only critical fields (supplier, amount, date)
- Prevents accidental changes
- Some fields might still be wrong
- More complex logic

**Option C:** Read-only display, re-upload if wrong
- Simplest
- Frustrating user experience
- Forces good extraction quality

---

### 10. Language Detection
How to detect invoice language?

**Option A (Recommended):** Auto-detect from extracted text
- Automatic, no user input needed
- Check for Devanagari characters (Hindi/Marathi)
- Fallback to English

**Option B:** Ask user before upload
- More accurate
- Extra step for user
- User might not know (mixed language)

**Option C:** Try all languages (3 API calls)
- Most accurate
- 3x API quota usage
- Very slow

---

### 11. Number Format Conversion
How to handle Devanagari numerals (०१२३...)?

**Option A (Recommended):** Convert in post-processing
- Extract as-is from Gemini
- Convert Devanagari → English in Python
- Normalize before saving to DB

**Option B:** Ask Gemini to convert
- Prompt: "Convert all numbers to English digits"
- Might not always work
- Less control

**Option C:** Accept both formats in DB
- Store original
- Convert on display
- Complex querying

---

### 12. Date Format Handling
How to standardize dates from different formats?

**Option A (Recommended):** Prompt Gemini for YYYY-MM-DD
- Use schema: `"date": {"type": "string", "format": "date"}`
- Gemini converts automatically
- Clean data in DB

**Option B:** Parse various formats in Python
- Accept any format from Gemini
- Use dateutil library to parse
- More flexible but complex

**Option C:** Ask owner to fix on confirmation
- Show extracted date
- Owner corrects if wrong
- More manual work

---

### 13. Missing Fields Handling
What if invoice doesn't have all fields (e.g., no UPI ID)?

**Option A (Recommended):** Mark as null, allow optional fields
- Not all invoices have UPI/IFSC
- Only require: supplier, invoice_no, amount, date
- Validation: required vs optional

**Option B:** Reject incomplete invoices
- Strict validation
- Owner must add missing info
- Might be too strict

**Option C:** Use default values
- E.g., UPI = empty string
- Less clear (is it missing or empty?)
- Database design issue

---

### 14. Duplicate Detection Timing
When to check for duplicate invoices?

**Option A:** After extraction, before confirmation
- Show warning on confirmation page
- Owner can decide to continue or cancel
- Early feedback

**Option B (Recommended):** After confirmation, in decide_payment()
- Part of normal payment rules (Module 4)
- Consistent with existing logic
- Result: BLOCK with "duplicate" reason

**Option C:** Before upload (by invoice number)
- Requires owner to type invoice number first
- Extra step, poor UX
- Can't detect duplicates with edited numbers

---

### 15. Supplier Matching
How to match extracted supplier name to database?

**Option A (Recommended):** Fuzzy matching by name
- Use string similarity (Levenshtein distance)
- "Ram Traders" matches "राम ट्रेडर्स"
- Show suggestions on confirmation page

**Option B:** Exact name match only
- Strict matching
- Fails on spelling variations
- Owner selects from dropdown

**Option C:** Match by bank details (account/IFSC)
- More accurate
- Requires bank details on invoice
- Not all invoices have them

**Option D:** Always ask owner to select
- Most accurate
- Manual work every time
- Good for initial implementation

---

### 16. Processing After Confirmation
What happens immediately after owner confirms?

**Option A (Recommended):** Auto-process with decide_payment()
- Immediate feedback
- Show PAY/HOLD/BLOCK result
- Owner sees decision instantly

**Option B:** Queue for batch processing
- Process multiple at once
- Delayed feedback
- More complex implementation

**Option C:** Manual trigger (owner clicks "Process Payment")
- Extra control
- More steps for owner
- Unnecessary complexity

---

### 17. Low Confidence Handling
What if confidence score is very low (<50%)?

**Option A (Recommended):** Show warning but allow confirmation
- Flag low confidence in UI
- Owner reviews carefully
- Can still proceed if data looks correct

**Option B:** Reject and ask for re-upload
- Stricter quality control
- Frustrating if photo is acceptable
- Might be too strict

**Option C:** Show raw text for manual entry
- Fallback option
- Very manual
- Defeats purpose of automation

---

### 18. Items/Line Items Extraction
Should we extract individual items from invoice?

**Option A:** No, only extract total amount
- Simpler
- Matches what decide_payment() needs
- Good starting point

**Option B (Recommended):** Extract items as optional
- Store in JSON field
- Nice to have for auditing
- Not used in payment decision (yet)

**Option C:** Extract and validate items
- Full line-item matching
- Very complex
- Out of scope for MVP

---

### 19. Error Handling Strategy
What if Gemini Vision API fails or returns invalid JSON?

**Option A (Recommended):** Retry once, then show error
- Handle transient failures (503, 504)
- Clear error message to owner
- Option to try again

**Option B:** Retry 3 times with exponential backoff
- More resilient
- Longer wait time
- Might waste quota on bad images

**Option C:** Fallback to manual entry form
- Always works
- Defeats automation purpose
- Good as last resort

---

### 20. Mobile Optimization
Should we optimize for mobile camera uploads?

**Option A (Recommended):** Yes, mobile-first design
- Most owners will use phone camera
- Responsive upload UI
- Support camera capture directly

**Option B:** Desktop focus, mobile later
- Easier to build
- Less common workflow
- Missed opportunity

**Option C:** Separate mobile app
- Best UX
- Requires app development
- Out of scope

---

### 21. Invoice Preview
Should we show uploaded image on confirmation page?

**Option A (Recommended):** Yes, thumbnail preview
- Owner verifies correct file
- Can see what was extracted
- Builds confidence

**Option B:** No, only extracted data
- Cleaner UI
- Saves bandwidth
- Owner might want to see original

**Option C:** Full-size image with zoom
- Best for verification
- Large page, slow loading
- Nice to have, not essential

---

### 22. Multi-Page Invoices
How to handle PDF invoices with multiple pages?

**Option A (Recommended):** Extract from first page only
- Simple implementation
- Most invoices are 1 page
- Good starting point

**Option B:** Ask user which page
- More flexible
- Extra UI complexity
- Rare use case

**Option C:** Process all pages, combine results
- Most complete
- Complex logic
- Multiple API calls

---

### 23. Testing with Fake Invoices
How to test without real Gemini API calls?

**Option A (Recommended):** Use fake/mock API for tests
- Fast tests, no API quota
- Predetermined responses
- Same pattern as existing tests

**Option B:** Record/replay real API responses
- More realistic
- Requires initial API calls
- Good for integration tests

**Option C:** Use real API in tests
- Most realistic
- Uses quota
- Slow tests

---

### 24. Indian Number Formats
How to handle lakhs/crores in invoices?

**Option A (Recommended):** Gemini extracts as number, we format for display
- Extraction: "5000.0"
- Display: "₹5,000.00"
- Already have format_indian_number() from Module 6

**Option B:** Store formatted string
- Extraction: "₹5,000.00"
- Need to parse back to float
- Messy database

**Option C:** Accept both formats
- Complex validation
- Inconsistent data
- Not recommended

---

### 25. Post-Processing Actions
After decide_payment() returns PAY/HOLD/BLOCK, what next?

**Option A (Recommended):** Show result page immediately
- Instant feedback
- If PAY: Show "Payment will be processed"
- If HOLD: Show approval links
- If BLOCK: Show reason

**Option B:** Redirect to dashboard
- Less clear what happened
- Owner might miss decision
- Not recommended

**Option C:** Send email notification
- Good for manager (if HOLD)
- Not immediate feedback
- Can add later

---

## Summary of Recommended Answers

| # | Question | Recommended |
|---|----------|-------------|
| 1 | File Upload | A: Web form with drag-and-drop |
| 2 | File Formats | B: Images + PDF ✓ CONFIRMED |
| 3 | File Size | B: 10 MB |
| 4 | File Storage | A: Local filesystem (or D: Temp only) |
| 5 | Gemini Model | A: gemini-3.5-flash-lite |
| 6 | Extraction | A: Single-shot with JSON |
| 7 | Confidence | B: 85% threshold or D: Always confirm |
| 8 | Confirmation | A: Always show confirmation |
| 9 | Editable Fields | A: All fields editable |
| 10 | Language Detection | A: Auto-detect |
| 11 | Number Conversion | A: Post-processing in Python |
| 12 | Date Format | A: Prompt for YYYY-MM-DD |
| 13 | Missing Fields | A: Mark as null |
| 14 | Duplicate Check | B: In decide_payment() |
| 15 | Supplier Match | D: Owner selects (initially) |
| 16 | After Confirm | A: Auto-process |
| 17 | Low Confidence | A: Show warning, allow |
| 18 | Line Items | B: Extract as optional |
| 19 | Error Handling | A: Retry once |
| 20 | Mobile | A: Mobile-first |
| 21 | Preview | A: Yes, thumbnail |
| 22 | Multi-Page | A: First page only |
| 23 | Testing | A: Fake/mock API |
| 24 | Indian Numbers | A: Extract number, format display |
| 25 | Post-Process | A: Show result page |

---

**Please review and tell me:**
1. Which options you agree with (can say "all recommended")
2. Which you want to change (specify question number and option)
3. Any questions you want clarified

Then we'll proceed with implementation!
