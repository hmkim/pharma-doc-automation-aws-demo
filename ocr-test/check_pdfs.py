"""Check PDF text layers for all attachment files."""
import fitz
import os
import unicodedata

base = '/path/to/pharma-ai-doc-automation-demo'

# Find all relevant PDFs (handle NFD/NFC normalization)
pdfs = {}
for root, dirs, files in os.walk(base):
    depth = root.replace(base, '').count(os.sep)
    if depth > 1:
        continue
    for f in files:
        if f.endswith('.pdf'):
            nfc_name = unicodedata.normalize('NFC', f)
            pdfs[nfc_name] = os.path.join(root, f)

for fname in sorted(pdfs.keys()):
    pdf_path = pdfs[fname]
    doc = fitz.open(pdf_path)
    total_chars = 0
    for i in range(doc.page_count):
        total_chars += len(doc[i].get_text().strip())

    size_mb = os.path.getsize(pdf_path) / 1024 / 1024
    print("--- %s ---" % fname)
    print("  Pages: %d, Size: %.1f MB, Total text chars: %d" % (doc.page_count, size_mb, total_chars))
    if total_chars == 0:
        print("  >> PURE IMAGE PDF (no text layer)")
    print()
    doc.close()
