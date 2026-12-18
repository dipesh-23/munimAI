# Test Invoice Fixtures

This folder contains sample invoice images/PDFs for testing the invoice reading feature.

## Required Test Invoices

Create or add the following sample invoices:

### English Invoices
- `english_simple.jpg` - Simple typed English invoice
- `english_handwritten.jpg` - Handwritten English invoice
- `english_pdf.pdf` - PDF invoice in English

### Hindi Invoices
- `hindi_typed.jpg` - Typed Hindi invoice with Devanagari text
- `hindi_handwritten.jpg` - Handwritten Hindi invoice
- `hindi_mixed.jpg` - Mixed English/Hindi invoice

### Marathi Invoices
- `marathi_simple.jpg` - Simple Marathi invoice
- `marathi_mixed.jpg` - Mixed English/Marathi invoice

### Edge Cases
- `low_quality.jpg` - Low resolution/blurry invoice
- `multi_page.pdf` - Multi-page PDF invoice
- `rotated.jpg` - Rotated invoice image
- `no_amount.jpg` - Invoice missing total amount

## Creating Test Invoices

You can:
1. Use real anonymized invoices (remove personal data)
2. Create mock invoices using image editing software
3. Generate invoices using online invoice generators
4. Take photos of sample invoices from the internet

## Format Requirements

- **Images:** JPG, PNG, WebP
- **PDFs:** Standard PDF files
- **Size:** Under 10 MB
- **Resolution:** At least 72 DPI for readability

## Important

- Do NOT commit real invoices with actual business data
- Remove or redact sensitive information
- These are for testing extraction logic only
