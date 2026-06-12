"""Generate low-res thumbnail previews of PDF pages for visual inspection."""
import fitz
import os
import unicodedata

base = '/path/to/pharma-ai-doc-automation-demo'
preview_dir = os.path.join(base, 'ocr-test', 'preview')

def find_pdf(keyword):
    for root, dirs, files in os.walk(base):
        for f in files:
            if keyword in unicodedata.normalize('NFC', f) and f.endswith('.pdf'):
                return os.path.join(root, f)
    return None

# Phase 2: pages 1-10 and a few later ones
pdf2 = find_pdf('PV-OTT')
if pdf2:
    doc = fitz.open(pdf2)
    pages_to_preview = list(range(min(15, doc.page_count))) + [19, 24, 29, 34, 39, 44]
    pages_to_preview = [p for p in pages_to_preview if p < doc.page_count]
    for p in pages_to_preview:
        page = doc[p]
        # Low res for quick preview (72 DPI)
        pix = page.get_pixmap(matrix=fitz.Matrix(0.5, 0.5))
        out_path = os.path.join(preview_dir, 'phase2_page%02d.png' % (p+1))
        pix.save(out_path)
    print("Phase 2 previews: %d pages saved" % len(pages_to_preview))
    doc.close()

# Phase 3: all 15 pages
pdf3 = find_pdf('안정성결과보고서')
if pdf3:
    doc = fitz.open(pdf3)
    for p in range(doc.page_count):
        page = doc[p]
        pix = page.get_pixmap(matrix=fitz.Matrix(0.5, 0.5))
        out_path = os.path.join(preview_dir, 'phase3_page%02d.png' % (p+1))
        pix.save(out_path)
    print("Phase 3 previews: %d pages saved" % doc.page_count)
    doc.close()
