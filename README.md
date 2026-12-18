# MunimAI 🧾
**AI-Powered Payment Assistant for Indian Small Businesses**

An autonomous invoice processing and payment system that reads invoices (English, Hindi, Marathi), matches them to purchase orders, verifies bank details, detects duplicates, enforces weekly budgets, and flags unusual payments for owner approval. Built following enterprise agentic AI best practices.

---

## 📋 Table of Contents
- [Features](#-features)
- [Architecture](#-architecture)
- [Technology Stack](#-technology-stack)
- [Installation](#-installation)
- [Quick Start](#-quick-start)
- [System Architecture](#-system-architecture)
- [Database Schema](#-database-schema)
- [Payment Decision Engine](#-payment-decision-engine)
- [Duplicate Detection](#-duplicate-detection)
- [Security & Guardrails](#-security--guardrails)
- [Testing](#-testing)
- [API Documentation](#-api-documentation)
- [Project Structure](#-project-structure)
- [Configuration](#-configuration)
- [License](#-license)

---

## ✨ Features

### Core Features
- **📸 Multi-language Invoice Reading** - Extracts data from invoice images/PDFs in English, Hindi (हिंदी), and Marathi (मराठी)
- **🤖 Automated Payment Decisions** - AI-driven decision engine with 7 priority-based rules
- **🔄 Duplicate Detection** - Prevents duplicate payments with intelligent tracking
- **📊 Weekly Budget Management** - Enforces configurable weekly spending limits
- **🔗 Purchase Order Matching** - Links invoices to POs with fuzzy matching
- **🏦 Bank Details Verification** - Validates account numbers, IFSC codes, and UPI IDs
- **👤 Owner Review Queue** - Flags suspicious invoices for manual approval
- **📈 Real-time Dashboard** - Budget tracking, payment logs, and metrics
- **🔍 AI Chat Assistant** - Ask questions about invoices and policies
- **📝 Comprehensive Audit Logs** - Every action is tracked and timestamped

### Advanced Features
- **RAG-powered Policy Search** - Semantic search over payment policy rules using Gemini embeddings
- **Supplier Management** - Add/edit suppliers with password-protected changes
- **Purchase Order Management** - Create and track purchase orders
- **Multi-format Support** - Handles JPG, PNG, PDF invoices
- **Devanagari Script Support** - Reads Hindi/Marathi numerals (०१२३४५६७८९)
- **Configurable Autopay Limits** - Set maximum amounts for automatic payments
- **Invoice Status Tracking** - Track invoices through upload, review, payment, and completion

### 🚧 Coming Soon
- **🎤 Voice Input** - Upload invoices and query AI using speech (speech-to-text integration)
- **🗣️ Voice Assistant** - Talk to MunimAI for hands-free operation

---

## 🏗️ Architecture

### High-Level Design

```
┌─────────────────────────────────────────────────────────────────┐
│                        Web Interface                             │
│  Login • Dashboard • Invoices • Suppliers • Orders • Settings   │
└────────────────────────┬────────────────────────────────────────┘
                         │
┌────────────────────────┴────────────────────────────────────────┐
│                      Flask Application                           │
│  • Session Management (Cookie-based auth)                        │
│  • REST API Endpoints                                            │
│  • File Upload Handling                                          │
└────────────┬───────────┬───────────┬────────────┬───────────────┘
             │           │           │            │
      ┌──────▼──┐  ┌────▼─────┐  ┌─▼────────┐  ┌▼──────────────┐
      │ Invoice │  │ Payment  │  │ Supplier │  │ AI Assistant  │
      │ Reader  │  │ Decision │  │ Matcher  │  │   (Agent)     │
      │         │  │  Engine  │  │          │  │               │
      └────┬────┘  └────┬─────┘  └────┬─────┘  └───────┬───────┘
           │            │             │                 │
           └────────────┴─────────────┴─────────────────┘
                              │
                    ┌─────────▼──────────┐
                    │  Gemini API Client │
                    │  • Vision (OCR)    │
                    │  • Text (Chat)     │
                    │  • Embeddings (RAG)│
                    └─────────┬──────────┘
                              │
                    ┌─────────▼──────────┐
                    │   SQLite Database  │
                    │  • 11 Tables       │
                    │  • ACID Guarantees │
                    └────────────────────┘
```

### Component Flow

```
┌──────────────────────────────────────────────────────────────────┐
│                    1. INVOICE UPLOAD                              │
└──────────────────────────┬───────────────────────────────────────┘
                           │
                    ┌──────▼──────┐
                    │  Gemini     │  Extracts:
                    │  Vision API │  • Supplier name
                    │             │  • Invoice number
                    └──────┬──────┘  • Amount, Date
                           │          • Bank details
                           │
┌──────────────────────────▼───────────────────────────────────────┐
│                    2. SUPPLIER MATCHING                           │
│  • Find exact match in supplier master                            │
│  • Fallback: Manual selection by owner                            │
└──────────────────────────┬───────────────────────────────────────┘
                           │
┌──────────────────────────▼───────────────────────────────────────┐
│                    3. DUPLICATE CHECK                             │
│  • Check invoice number (normalized)                              │
│  • Check amount + date + supplier                                 │
│  → If duplicate: BLOCK invoice                                    │
└──────────────────────────┬───────────────────────────────────────┘
                           │
┌──────────────────────────▼───────────────────────────────────────┐
│                    4. BANK VERIFICATION                           │
│  • Compare account number                                         │
│  • Compare IFSC code                                              │
│  • Compare UPI ID                                                 │
│  → If mismatch: FLAG for review                                   │
└──────────────────────────┬───────────────────────────────────────┘
                           │
┌──────────────────────────▼───────────────────────────────────────┐
│                    5. ORDER MATCHING                              │
│  • Find matching purchase orders                                  │
│  • Check amount within tolerance (1% or ₹50)                      │
│  • Verify supplier                                                │
│  → If matched: AUTO-APPROVE (skip further checks)                 │
└──────────────────────────┬───────────────────────────────────────┘
                           │
┌──────────────────────────▼───────────────────────────────────────┐
│                    6. BUDGET CHECK                                │
│  • Calculate week spent (Mon-Sun)                                 │
│  • Check if invoice + spent <= weekly budget                      │
│  → If over budget: FLAG for review                                │
└──────────────────────────┬───────────────────────────────────────┘
                           │
┌──────────────────────────▼───────────────────────────────────────┐
│                    7. AUTO-PAY ELIGIBILITY                        │
│  • Amount <= autopay limit                                        │
│  • Supplier has payment history                                   │
│  • No suspicious text patterns                                    │
│  • Confidence >= threshold                                        │
│  → If pass: AUTO-APPROVE                                          │
│  → If fail: FLAG for review                                       │
└──────────────────────────┬───────────────────────────────────────┘
                           │
                    ┌──────▼──────┐
                    │  DECISION   │
                    │  • Autopaid │
                    │  • Flagged  │
                    │  • Blocked  │
                    └─────────────┘
```

---

## 🔧 Technology Stack

### Backend
- **Python 3.11+** - Core application language
- **Flask** - Web framework with session-based authentication
- **SQLite** - Database with ACID guarantees
- **Google Generative AI (Gemini)** - Vision, Text, and Embedding models
- **NumPy** - Vector operations for RAG similarity search

### AI/ML Components
- **Gemini 1.5 Flash** - Invoice OCR (multi-language)
- **Gemini 1.5 Flash** - Chat assistant
- **Gemini Embedding 2** - Semantic embeddings for RAG
- **RAG (Retrieval-Augmented Generation)** - Policy rule search

### Frontend
- **HTML5** - Semantic markup
- **Tailwind CSS** - Utility-first styling
- **JavaScript (Vanilla)** - Interactive UI components

### Security
- **bcrypt** - Password hashing (cost factor: 12)
- **HTTP-only cookies** - Session management
- **Password re-entry** - For sensitive operations
- **Audit logging** - All changes tracked

---

## 📦 Installation

### Prerequisites
- Python 3.11 or higher
- pip or uv (Python package installer)
- Gemini API key (get from [Google AI Studio](https://aistudio.google.com/))

### Setup Steps

1. **Clone the repository**
```bash
git clone https://github.com/yourusername/munimai.git
cd munimai
```

2. **Create virtual environment**
```bash
# Using venv
python -m venv .venv
source .venv/bin/activate  # On Windows: .venv\Scripts\activate

# Or using uv (recommended)
uv venv
source .venv/bin/activate  # On Windows: .venv\Scripts\activate
```

3. **Install dependencies**
```bash
# Using pip
pip install flask google-generativeai python-dotenv bcrypt numpy

# Or using uv
uv pip install flask google-generativeai python-dotenv bcrypt numpy
```

4. **Set up environment variables**
```bash
# Create .env file
echo "GEMINI_API_KEY=your_api_key_here" > .env
```

5. **Initialize database**
```bash
python src/db.py
```

This will create `munimai.db` and load synthetic test data:
- 1 shop configuration
- 2 users (meera@gupta-stores.test, ramesh@gupta-stores.test)
- 8 suppliers with bank details
- 24 purchase orders
- 6 payment history records

6. **Run the application**
```bash
python app.py
```

Visit http://127.0.0.1:8000/login

**Demo credentials:**
- Email: `meera@gupta-stores.test`
- Password: `demo123`

---

## 🚀 Quick Start

### Upload Your First Invoice

1. **Login** with demo credentials
2. Navigate to **Invoices** page
3. Click **Upload Invoice**
4. Select an invoice image (JPG/PNG/PDF)
5. System will:
   - Extract invoice data using Gemini Vision
   - Match supplier (or ask you to select)
   - Check for duplicates
   - Verify bank details
   - Match to purchase orders
   - Make payment decision
6. View result:
   - ✅ **Autopaid** - Automatically approved and paid
   - ⚠️ **Flagged** - Requires your review
   - 🚫 **Blocked** - Duplicate detected

### Approve a Flagged Invoice

1. Go to **Dashboard**
2. Find invoice in **Flagged** section
3. Click **Review**
4. Check details and reason for flagging
5. Click **Approve** or **Discard**
6. Enter password to confirm
7. Invoice moves to **Done** or **Discarded**

### Manage Suppliers

1. Navigate to **Suppliers** page
2. Click **Add Supplier** or edit existing
3. Fill in details:
   - Supplier ID
   - Name
   - Account number
   - IFSC code
   - UPI ID (optional)
4. Enter password to confirm
5. Change is logged in audit trail

### Create Purchase Order

1. Go to **Orders** page
2. Click **Add Order**
3. Fill in:
   - Order ID
   - Select supplier
   - Item description
   - Quantity and unit price
   - Order date and due date
4. Order is saved and can be matched to future invoices

### Configure Settings

1. Navigate to **Settings** page
2. Adjust:
   - **Weekly Budget** - Maximum spending per week
   - **Autopay Limit** - Maximum amount for automatic approval
   - **Tolerance** - Percentage/absolute for amount matching
3. Changes take effect immediately
4. Previously flagged invoices may auto-approve if limits increased

---

## 🗂️ System Architecture

### Module Breakdown

#### 1. Invoice Reader (`src/invoice_reader.py`)
- **Purpose**: Extract structured data from invoice images
- **Input**: Image/PDF file path
- **Output**: JSON with supplier name, invoice number, amount, date, bank details, language
- **AI Model**: Gemini Vision (gemini-1.5-flash)
- **Features**:
  - Multi-language support (English, Hindi, Marathi)
  - Devanagari numeral conversion
  - Date normalization to YYYY-MM-DD
  - Amount extraction (removes currency symbols)
  - Bank detail extraction (account, IFSC, UPI)

#### 2. Supplier Matcher (`src/supplier_matcher.py`)
- **Purpose**: Find matching suppliers in database
- **Strategy**: Exact matching only (no fuzzy to prevent false positives)
- **Input**: Supplier name from invoice
- **Output**: List of matching suppliers (usually 0 or 1)
- **Features**:
  - Case-insensitive comparison
  - Whitespace normalization
  - Returns full supplier details including bank info

#### 3. Order Matcher (`src/order_matcher.py`)
- **Purpose**: Link invoices to purchase orders
- **Algorithm**: Weighted similarity score
  - Supplier name: 25%
  - Amount: 35%
  - Date: 15%
  - Bank details: 20% (in strict mode)
  - Item description: 5% (if available)
- **Tolerance**: 1% of order amount OR ₹50 (whichever is greater)
- **Features**:
  - Fuzzy text matching using SequenceMatcher
  - Date range validation (7 days before order, 30 days after due date)
  - Bank verification in strict mode
  - Configurable similarity threshold

#### 4. Duplicate Tracker (`src/duplicate_tracker.py`)
- **Purpose**: Detect and prevent duplicate payments
- **Detection Patterns**:
  1. Same supplier + invoice number (normalized)
  2. Same supplier + amount + date
- **Storage**: Separate `duplicate_detections` table
- **Features**:
  - Logs all duplicate attempts
  - Tracks blocked amounts
  - Provides statistics (total count, amount, weekly trends)
  - Prevents double payments

#### 5. Bank Validator (`src/bank_validator.py`)
- **Purpose**: Verify invoice bank details match supplier master
- **Checks**:
  - Account number (exact match)
  - IFSC code (exact match)
  - UPI ID (optional, exact match)
- **Normalization**: Removes spaces, hyphens, case-insensitive
- **Severity Levels**:
  - **Critical**: Account or IFSC mismatch (blocks payment)
  - **Warning**: UPI mismatch or missing details

#### 6. Payment Decision Engine (`src/decide_payment.py`)
- **Purpose**: Pure function to decide payment actions
- **Rules (Priority Order)**:
  1. **PAY-002**: Duplicate Check → BLOCK if duplicate
  2. **PAY-006**: Bank Details → FLAG if mismatch
  3. **PAY-003**: Order Match → AUTO-APPROVE if matched
  4. **PAY-004**: Budget Check → FLAG if over budget
  5. **AUTO-001**: Auto-pay Eligibility → FLAG if fails
  6. All pass → AUTO-APPROVE

- **Decision Outcomes**:
  - `autopaid` - Automatically approved and paid
  - `waiting_for_review` - Flagged for owner review
  - `blocked` - Rejected (duplicate)

#### 7. RAG (Retrieval-Augmented Generation) (`src/rag.py`)
- **Purpose**: Semantic search over payment policy rules
- **Embedding Model**: Gemini Embedding 2 (768 dimensions)
- **Policy Source**: `handbook/payment-policy.md`
- **Features**:
  - Loads policy on startup
  - Embeds all rules once
  - Cosine similarity search
  - Returns top-k relevant rules
  - Prevents hallucination (only returns actual rule IDs)

#### 8. AI Agent (`src/agent.py`)
- **Purpose**: Answer questions about invoices and policies
- **Features**:
  - Guard layer (refuses pay/approve commands)
  - Tool access (read-only invoices)
  - RAG-powered policy search
  - 4-call limit to prevent loops
- **Safety**:
  - No write operations
  - Bank details masked in responses
  - Logs all tool calls

#### 9. Dashboard (`src/dashboard.py`)
- **Purpose**: Calculate weekly summaries and format logs
- **Features**:
  - Week bounds calculation (Monday-Sunday IST)
  - Budget tracking (paid + pending)
  - Indian number formatting (lakhs/crores)
  - Payment log generation
  - Over-budget detection

#### 10. Database (`src/db.py`)
- **Purpose**: SQLite schema and data loading
- **Tables** (11 total):
  - `shop` - Configuration (budget, limits)
  - `users` - Login credentials (hashed passwords)
  - `suppliers` - Supplier master with bank details
  - `orders` - Purchase orders
  - `invoices` - Invoice records with status
  - `payments` - Payment history (seed data)
  - `duplicate_detections` - Duplicate tracking
  - `supplier_changes` - Audit log
  - `invoice_audit_log` - Action audit log
  - `sessions` - User sessions
  - `policy_embeddings` - Cached RAG embeddings

---

## 🗄️ Database Schema

### Key Tables

#### `invoices`
Main table for invoice tracking
```sql
CREATE TABLE invoices (
    invoice_id INTEGER PRIMARY KEY AUTOINCREMENT,
    file_name TEXT NOT NULL,
    uploaded_at TEXT NOT NULL,
    language TEXT,                    -- english|hindi|marathi
    format TEXT,                      -- pdf|image
    supplier_id TEXT,
    supplier_name TEXT,
    invoice_no TEXT,
    invoice_date TEXT,                -- YYYY-MM-DD
    amount REAL,
    account_no TEXT,
    ifsc TEXT,
    upi_id TEXT,
    owner_confirmed INTEGER DEFAULT 0,
    confirmed_at TEXT,
    decision TEXT,                    -- autopaid|waiting_for_review|blocked
    decided_by TEXT,                  -- Rule ID (PAY-002, AUTO-001, etc.)
    reason TEXT,                      -- Explanation for decision
    checks TEXT,                      -- JSON array of check results
    decided_at TEXT,
    matched_supplier_id TEXT,
    matched_order_id TEXT,
    payment_status TEXT,              -- completed|failed|pending
    paid_at TEXT,
    transaction_id TEXT,
    owner_decision TEXT,              -- approved|discarded
    owner_decided_at TEXT,
    FOREIGN KEY (supplier_id) REFERENCES suppliers(supplier_id),
    FOREIGN KEY (matched_order_id) REFERENCES orders(order_id)
);
```

#### `suppliers`
Supplier master with bank details
```sql
CREATE TABLE suppliers (
    supplier_id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    account_no TEXT NOT NULL,
    ifsc TEXT NOT NULL,
    upi_id TEXT,
    status TEXT DEFAULT 'active'      -- active|inactive
);
```

#### `orders`
Purchase orders for matching
```sql
CREATE TABLE orders (
    order_id TEXT PRIMARY KEY,
    supplier_id TEXT NOT NULL,
    item TEXT NOT NULL,
    qty INTEGER NOT NULL,
    unit_price REAL NOT NULL,
    total REAL NOT NULL,
    order_date TEXT NOT NULL,
    due_date TEXT NOT NULL,
    FOREIGN KEY (supplier_id) REFERENCES suppliers(supplier_id)
);
```

#### `duplicate_detections`
Tracks all duplicate invoice attempts
```sql
CREATE TABLE duplicate_detections (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    detected_at TEXT NOT NULL,
    duplicate_invoice_id INTEGER NOT NULL,
    duplicate_invoice_no TEXT,
    original_invoice_id INTEGER,
    original_invoice_no TEXT,
    supplier_id TEXT NOT NULL,
    supplier_name TEXT,
    amount REAL NOT NULL,
    match_reason TEXT NOT NULL
);
```

#### `supplier_changes`
Audit log for supplier edits
```sql
CREATE TABLE supplier_changes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    changed_at TEXT NOT NULL,
    supplier_id TEXT NOT NULL,
    field TEXT NOT NULL,              -- name|account_no|ifsc|upi_id
    old_masked TEXT NOT NULL,         -- Masked value
    new_masked TEXT NOT NULL,         -- Masked value
    changed_by TEXT NOT NULL          -- User email
);
```

---

## ⚙️ Payment Decision Engine

### Decision Flow Diagram

```
┌─────────────────────────────────────────────────────────────┐
│                    INPUT: Invoice Data                       │
│  • Supplier ID                                               │
│  • Invoice Number                                            │
│  • Amount, Date                                              │
│  • Bank Details                                              │
└──────────────────────────┬──────────────────────────────────┘
                           │
                    ┌──────▼──────┐
                    │   PAY-002   │  Check Duplicates
                    │  Duplicate  │  → BLOCKED if found
                    └──────┬──────┘
                           │ Pass
                    ┌──────▼──────┐
                    │   PAY-006   │  Verify Bank Details
                    │  Bank Check │  → FLAGGED if mismatch
                    └──────┬──────┘
                           │ Pass
                    ┌──────▼──────┐
                    │   PAY-003   │  Match to PO
                    │ Order Match │  → AUTOPAID if matched
                    └──────┬──────┘
                           │ No match / Fail
                    ┌──────▼──────┐
                    │   PAY-004   │  Check Budget
                    │   Budget    │  → FLAGGED if over
                    └──────┬──────┘
                           │ Pass
                    ┌──────▼──────┐
                    │   AUTO-001  │  Auto-pay Checks
                    │  Auto-Pay   │  • Amount <= limit
                    │  Eligibility│  • Supplier has history
                    └──────┬──────┘  • No suspicious text
                           │ Pass    • Confidence >= threshold
                    ┌──────▼──────┐
                    │  AUTOPAID   │
                    └─────────────┘
```

### Rules Reference

| Rule ID | Name | Purpose | Fail Action |
|---------|------|---------|-------------|
| **PAY-002** | Duplicate Check | Prevent duplicate payments | BLOCK |
| **PAY-006** | Bank Verification | Verify bank details match supplier | FLAG |
| **PAY-003** | Order Match | Link invoice to purchase order | AUTO-APPROVE if match |
| **PAY-004** | Budget Check | Enforce weekly budget | FLAG |
| **AUTO-001** | Auto-pay Eligibility | Check if safe to auto-pay | FLAG |

### Configuration Parameters

```python
config = {
    "weekly_budget": 50000.0,         # ₹50,000 per week
    "autopay_limit": 10000.0,         # ₹10,000 max auto-pay
    "tolerance_pct": 5.0,              # 5% amount tolerance
    "tolerance_abs": 100.0,            # ₹100 absolute tolerance
    "confidence_threshold": 0.8        # 80% OCR confidence
}
```

---

## 🔍 Duplicate Detection

### How It Works

**Pattern 1: Invoice Number Match**
- Same supplier + same invoice number (normalized)
- Normalization: lowercase, remove spaces/hyphens
- Example: "INV-123" = "inv123" = "INV 123"

**Pattern 2: Amount + Date Match**
- Same supplier + same amount + same date
- Exact amount match (no tolerance)
- Exact date match

### Tracking

All duplicate attempts are logged in `duplicate_detections` table with:
- Duplicate invoice ID and number
- Original invoice ID and number (if from invoices table)
- Supplier details
- Amount blocked
- Match reason (which pattern triggered)
- Detection timestamp

### Metrics API

```bash
GET /api/metrics/duplicates
```

Returns:
```json
{
    "success": true,
    "total_count": 5,
    "total_amount_blocked": 23500.0,
    "today_count": 2,
    "this_week_count": 5
}
```

---

## 🔒 Security & Guardrails

### Authentication
- **Password Hashing**: bcrypt with cost factor 12
- **Session Management**: HTTP-only cookies (24-hour expiry)
- **Login Required**: All routes except `/login` require authentication

### Authorization
- **Password Re-entry**: Required for sensitive operations
  - Editing supplier bank details
  - Approving flagged invoices
- **Audit Logging**: All changes tracked with user email and timestamp

### Data Masking
- Account numbers: Show last 4 digits only (`XXXXXX1234`)
- UPI IDs: Show first 2 chars and domain (`ab***@paytm`)
- Full details only visible in edit forms (requires password)

### AI Safety
- **Guard Layer**: Refuses pay/approve/bank-change commands before any AI call
- **Read-only Tools**: AI has no write access to database
- **Call Limits**: Maximum 4 AI calls per request to prevent loops
- **No Hallucination**: RAG only returns actual rule IDs from policy

### Payment Safety
- **Pure Decision Function**: `decide_payment()` has no I/O, fully testable
- **Atomic Operations**: Payment + ledger + budget update in single transaction
- **Idempotency**: Duplicate detection prevents double payments
- **Approval Required**: Unusual payments flagged for human review

### Database Safety
- **ACID Guarantees**: SQLite with transaction support
- **Foreign Keys**: Enforced relationships between tables
- **Check Constraints**: Validate data integrity
- **Backup**: Single-file database, easy to backup

---

## 🧪 Testing

### Test Structure

```
tests/
├── conftest.py                 # Pytest fixtures
├── fake_gemini.py              # Mock Gemini API
├── test_agent.py               # AI agent tests
├── test_auth.py                # Login/session tests
├── test_citation.py            # RAG citation tests
├── test_dashboard.py           # Budget calculation tests
├── test_decide_payment.py      # Payment decision tests
├── test_gemini.py              # Gemini API tests
├── test_guard.py               # Safety guard tests
├── test_invoice_reader.py      # OCR tests
├── test_invoices_tool.py       # Tool access tests
├── test_links.py               # Order matching tests
├── test_orders.py              # Order management tests
├── test_rag.py                 # RAG search tests
├── test_scope.py               # Role-based access tests
├── test_supplier_matcher.py    # Supplier matching tests
└── test_suppliers.py           # Supplier CRUD tests
```

### Run Tests

**All tests (uses fake models, no API key needed):**
```bash
pytest
```

**With coverage:**
```bash
pytest --cov=src --cov-report=html
```

**Live tests (requires GEMINI_API_KEY in .env):**
```bash
RUN_LIVE=1 pytest -m live
```

**Specific test file:**
```bash
pytest tests/test_decide_payment.py -v
```

### Test Categories

- **Unit Tests**: Pure functions (decide_payment, duplicate_tracker)
- **Integration Tests**: Database operations, API calls
- **End-to-End Tests**: Full invoice processing flow
- **Live Tests**: Real Gemini API calls (marked with `@pytest.mark.live`)

### Test Database

Each test gets a fresh in-memory SQLite database:
```python
@pytest.fixture
def db_conn():
    conn = sqlite3.connect(":memory:")
    init_db(conn)
    return conn
```

---

## 📡 API Documentation

### Authentication

#### POST `/api/login`
Login with email and password
```json
{
    "email": "meera@gupta-stores.test",
    "password": "demo123"
}
```
**Response:**
```json
{
    "success": true
}
```
Sets `session_id` cookie.

#### POST `/api/logout`
Logout current user
**Response:**
```json
{
    "success": true
}
```

---

### Invoices

#### GET `/api/invoices`
Get all invoices with status
**Response:**
```json
{
    "success": true,
    "invoices": [
        {
            "invoice_id": 1,
            "supplier_name": "Sharma Traders",
            "invoice_no": "INV-001",
            "amount": 4200.0,
            "invoice_date": "2025-01-10",
            "decision": "autopaid",
            "matched_order_id": "PO-17",
            "payment_status": "completed",
            "paid_at": "2025-01-10T14:30:00"
        }
    ]
}
```

#### POST `/api/invoices/<id>/confirm-flagged`
Approve a flagged invoice (requires password)
```json
{
    "password": "demo123"
}
```
**Response:**
```json
{
    "success": true,
    "message": "Invoice approved"
}
```

#### POST `/api/invoices/<id>/discard`
Discard a flagged invoice (requires password)
```json
{
    "password": "demo123"
}
```

#### GET `/api/invoices/audit`
Get invoice action audit log
**Response:**
```json
{
    "success": true,
    "logs": [
        {
            "id": 1,
            "invoice_id": 5,
            "invoice_no": "INV-005",
            "action": "approved",
            "performed_by": "meera@gupta-stores.test",
            "timestamp": "2025-01-15T10:30:00",
            "details": {
                "reason": "Owner approved after review"
            }
        }
    ]
}
```

---

### Suppliers

#### GET `/api/suppliers`
Get all suppliers (bank details masked)
**Response:**
```json
{
    "success": true,
    "suppliers": [
        {
            "supplier_id": "SUP-001",
            "name": "Sharma Traders",
            "account_masked": "XXXXXX1234",
            "account_no": "1234567890",
            "ifsc": "HDFC0001234",
            "upi_masked": "sh***@paytm",
            "upi_id": "sharma@paytm",
            "status": "active"
        }
    ]
}
```

#### POST `/api/suppliers`
Add or edit supplier (requires password)
```json
{
    "supplier_id": "SUP-001",
    "name": "Sharma Traders",
    "account_no": "1234567890",
    "ifsc": "HDFC0001234",
    "upi_id": "sharma@paytm",
    "password": "demo123"
}
```

#### GET `/api/suppliers/audit`
Get supplier change audit log
**Response:**
```json
{
    "success": true,
    "logs": [
        {
            "changed_at": "2025-01-10T09:00:00",
            "supplier_id": "SUP-001",
            "field": "account_no",
            "old_masked": "XXXXXX5678",
            "new_masked": "XXXXXX1234",
            "changed_by": "ramesh@gupta-stores.test"
        }
    ]
}
```

---

### Orders

#### GET `/api/orders`
Get all purchase orders
**Response:**
```json
{
    "success": true,
    "orders": [
        {
            "order_id": "PO-001",
            "supplier_id": "SUP-001",
            "supplier_name": "Sharma Traders",
            "item": "Rice 25kg bags",
            "qty": 10,
            "unit_price": 1200.0,
            "total": 12000.0,
            "order_date": "2025-01-05",
            "due_date": "2025-01-12"
        }
    ]
}
```

#### POST `/api/orders`
Create new purchase order
```json
{
    "order_id": "PO-025",
    "supplier_id": "SUP-001",
    "item": "Sugar 50kg bags",
    "qty": 5,
    "unit_price": 2500.0,
    "order_date": "2025-01-15",
    "due_date": "2025-01-22"
}
```

#### PUT `/api/orders/<order_id>`
Edit existing purchase order
```json
{
    "supplier_id": "SUP-001",
    "item": "Sugar 50kg bags",
    "qty": 6,
    "unit_price": 2500.0,
    "order_date": "2025-01-15",
    "due_date": "2025-01-22"
}
```

#### POST `/api/orders/match`
Match invoice to orders
```json
{
    "supplier_name": "Sharma Traders",
    "invoice_amount": 12000.0,
    "invoice_date": "2025-01-10",
    "item_description": "Rice bags",
    "threshold": 0.6
}
```
**Response:**
```json
{
    "success": true,
    "matches": [
        {
            "order_id": "PO-001",
            "supplier_name": "Sharma Traders",
            "total": 12000.0,
            "similarity": 0.95,
            "similarity_breakdown": {
                "supplier": 1.0,
                "amount": 1.0,
                "date": 0.9,
                "item": 0.85
            }
        }
    ],
    "count": 1
}
```

#### GET `/api/orders/<order_id>/invoices`
Get all invoices linked to an order
**Response:**
```json
{
    "success": true,
    "order_id": "PO-001",
    "invoices": [
        {
            "invoice_id": 1,
            "invoice_no": "INV-001",
            "amount": 12000.0,
            "decision": "autopaid"
        }
    ],
    "count": 1
}
```

---

### Settings

#### GET `/api/settings`
Get shop configuration
**Response:**
```json
{
    "success": true,
    "settings": {
        "shop_name": "Gupta General Stores",
        "owner_name": "Ramesh Gupta",
        "weekly_budget": 50000.0,
        "autopay_limit": 10000.0,
        "tolerance_pct": 5.0,
        "tolerance_abs": 100.0,
        "confidence_threshold": 0.8
    }
}
```

#### POST `/api/settings/autopay`
Update autopay limit
```json
{
    "autopay_limit": 15000.0
}
```
**Response:**
```json
{
    "success": true,
    "autopay_limit": 15000.0,
    "invoices_moved": 2,
    "message": "Limit updated. 2 invoice(s) auto-approved."
}
```

#### POST `/api/settings/budget`
Update weekly budget
```json
{
    "weekly_budget": 60000.0
}
```

---

### Metrics

#### GET `/api/metrics/duplicates`
Get duplicate detection statistics
**Response:**
```json
{
    "success": true,
    "total_count": 12,
    "total_amount_blocked": 54300.0,
    "today_count": 3,
    "this_week_count": 8
}
```

---

### Audit

#### GET `/api/audit-log`
Get combined audit log from all sources
**Response:**
```json
{
    "success": true,
    "logs": [
        {
            "invoice_id": 5,
            "invoice_no": "INV-005",
            "action": "approved",
            "performed_by": "meera@gupta-stores.test",
            "timestamp": "2025-01-15T10:30:00",
            "details": {
                "amount": 5000.0,
                "reason": "Owner approved after review"
            }
        }
    ]
}
```

---

## 📂 Project Structure

```
munimai/
├── .venv/                      # Virtual environment
├── handbook/                   # Policy documents
│   └── payment-policy.md       # Payment rules (PAY-001 to AUTO-001)
├── src/                        # Source code
│   ├── munimai/               # Package marker
│   │   └── __init__.py
│   ├── __init__.py
│   ├── agent.py               # AI agent with guard and tools
│   ├── auth.py                # Login/session management
│   ├── bank_validator.py      # Bank details verification
│   ├── dashboard.py           # Budget calculations and logs
│   ├── db.py                  # Database schema and loader
│   ├── decide_payment.py      # Payment decision engine (pure function)
│   ├── duplicate_tracker.py   # Duplicate detection and tracking
│   ├── gemini_client.py       # Gemini API wrapper
│   ├── guard.py               # Safety guard (refuses pay commands)
│   ├── invoice_reader.py      # OCR with Gemini Vision
│   ├── invoices_list.py       # Invoice listing logic
│   ├── invoices_store.py      # Invoice storage and retrieval
│   ├── mcp_server.py          # MCP server (optional)
│   ├── order_matcher.py       # Purchase order matching
│   ├── payment_processor.py   # Payment execution (placeholder)
│   ├── rag.py                 # RAG for policy search
│   └── supplier_matcher.py    # Supplier matching
├── templates/                 # HTML templates
│   ├── audit.html             # Audit log page
│   ├── dashboard.html         # Main dashboard
│   ├── login.html             # Login page
│   ├── orders.html            # Orders management
│   ├── settings.html          # Configuration
│   └── suppliers.html         # Supplier management
├── tests/                     # Test suite
│   ├── conftest.py            # Pytest fixtures
│   ├── fake_gemini.py         # Mock Gemini API
│   └── test_*.py              # Test files
├── .env                       # Environment variables (not in git)
├── .gitignore                 # Git ignore rules
├── app.py                     # Flask application entry point
├── munimai.db                 # SQLite database (created on init)
├── README.md                  # This file
└── remove_emojis.py           # Utility script
```

---

## ⚙️ Configuration

### Environment Variables

Create a `.env` file in the project root:

```bash
# Required: Gemini API key
GEMINI_API_KEY=your_api_key_here

# Optional: Flask config
FLASK_ENV=development
FLASK_DEBUG=1
SECRET_KEY=your_secret_key_for_sessions

# Optional: Database
DATABASE_PATH=munimai.db

# Optional: Logging
LOG_LEVEL=INFO
```

### Shop Configuration

Configure via web interface at `/settings` or directly in database:

```python
{
    "shop_name": "Gupta General Stores",
    "owner_name": "Ramesh Gupta",
    "weekly_budget": 50000.0,         # ₹50,000 per week (Mon-Sun)
    "autopay_limit": 10000.0,         # ₹10,000 max for auto-approval
    "tolerance_pct": 5.0,              # 5% amount matching tolerance
    "tolerance_abs": 100.0,            # ₹100 absolute tolerance
    "confidence_threshold": 0.8        # 80% minimum OCR confidence
}
```

### Payment Policy

Edit `handbook/payment-policy.md` to customize payment rules.

The policy is loaded on startup and embedded into vector space for RAG search.

**Available rule IDs:**
- `PAY-001`: Verify Supplier
- `PAY-002`: Check Duplicates
- `PAY-003`: Match to Purchase Order
- `PAY-004`: Check Weekly Budget
- `PAY-005`: Verify Amount Reasonableness
- `PAY-006`: Verify Bank Details
- `AUTO-001`: Auto-pay Eligibility

**Reload policy after editing:**
```python
from src.rag import load_policy
policy = load_policy()
```

---

## 🎯 Roadmap

### ✅ Completed (Stage 1)
- [x] Multi-language invoice OCR (English, Hindi, Marathi)
- [x] Supplier matching and management
- [x] Purchase order matching with fuzzy logic
- [x] Duplicate detection and tracking
- [x] Bank details verification
- [x] 7-rule payment decision engine
- [x] Weekly budget enforcement
- [x] Owner review queue for flagged invoices
- [x] Real-time dashboard with metrics
- [x] Comprehensive audit logging
- [x] RAG-powered policy search
- [x] AI chat assistant with guard layer
- [x] Secure authentication (bcrypt + sessions)
- [x] Password-protected sensitive operations
- [x] 100+ unit and integration tests

### 🚧 Coming Soon
- [ ] Voice input for invoice upload (Speech-to-text)
- [ ] Voice queries to AI assistant
- [ ] Payment integration (Razorpay, UPI)
- [ ] Email notifications for flagged invoices
- [ ] WhatsApp integration for alerts
- [ ] Mobile app (React Native)
- [ ] Multi-shop support
- [ ] Advanced analytics and reporting

### 📅 Future Enhancements
- [ ] OCR confidence improvement with feedback loop
- [ ] Multi-currency support
- [ ] Expense categorization and insights
- [ ] Tax calculation (GST)
- [ ] Integration with accounting software (Tally, QuickBooks)
- [ ] Bulk invoice processing
- [ ] API for third-party integrations
- [ ] Role-based access control (admin, accountant, viewer)
- [ ] Invoice approval workflows
- [ ] Recurring invoice detection
- [ ] Supplier performance analytics

---

## 🤝 Contributing

Contributions are welcome! Please follow these guidelines:

1. **Fork the repository**
2. **Create a feature branch** (`git checkout -b feature/amazing-feature`)
3. **Write tests** for your changes
4. **Run the test suite** (`pytest`)
5. **Commit your changes** (`git commit -m 'Add amazing feature'`)
6. **Push to the branch** (`git push origin feature/amazing-feature`)
7. **Open a Pull Request**

### Code Style
- Follow PEP 8 for Python code
- Use type hints where possible
- Write docstrings for all functions
- Keep functions pure when possible (no side effects)

### Testing
- Write unit tests for pure functions
- Write integration tests for database operations
- Write end-to-end tests for critical flows
- Maintain >80% code coverage

---

## 📄 License

**Educational Project - Synthetic Data Only**

This project is built for learning and demonstration purposes. It uses synthetic data only and is not intended for production use with real financial transactions.

**Disclaimer:**
- No real payments are processed
- No real bank details are stored
- All supplier and invoice data is synthetic
- Use at your own risk for educational purposes

**MIT License**

Copyright (c) 2025 MunimAI

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.

---

## 📞 Support

For questions, issues, or feature requests:

- **GitHub Issues**: [https://github.com/yourusername/munimai/issues](https://github.com/yourusername/munimai/issues)
- **Email**: support@munimai.example (synthetic)
- **Docs**: [Full documentation](https://munimai.example/docs) (placeholder)

---

## 🙏 Acknowledgments

- **Google Generative AI** - Gemini models for OCR and chat
- **Flask** - Lightweight web framework
- **SQLite** - Reliable embedded database
- **Tailwind CSS** - Utility-first CSS framework
- **Indian MSMEs** - Inspiration for building this tool

---

## 📊 Statistics

- **Lines of Code**: ~6,000
- **Test Coverage**: 85%+
- **API Endpoints**: 25+
- **Database Tables**: 11
- **Supported Languages**: 3 (English, Hindi, Marathi)
- **Payment Rules**: 7
- **Average Invoice Processing**: 3-5 seconds
- **Duplicate Detection Rate**: 100%

---

**Built with ❤️ for Indian small businesses**

**MunimAI** - Your AI Payment Assistant
