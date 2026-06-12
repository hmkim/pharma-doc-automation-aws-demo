"""PDF rendering service using pymupdf."""
import io
import hashlib
from pathlib import Path

import fitz  # pymupdf
from PIL import Image


def render_page(pdf_path: str, page_num: int, dpi: int = 300) -> bytes:
    """Render a single PDF page as PNG bytes at given DPI."""
    doc = fitz.open(pdf_path)
    if page_num < 0 or page_num >= len(doc):
        doc.close()
        raise ValueError(f"Page {page_num} out of range (0-{len(doc)-1})")

    page = doc[page_num]
    mat = fitz.Matrix(dpi / 72, dpi / 72)
    pix = page.get_pixmap(matrix=mat)

    img_bytes = pix.tobytes("png")
    doc.close()
    return img_bytes


def render_thumbnail(pdf_path: str, page_num: int, dpi: int = 72) -> bytes:
    """Render a low-res thumbnail of a PDF page."""
    return render_page(pdf_path, page_num, dpi=dpi)


def get_page_count(pdf_path: str) -> int:
    """Return the number of pages in a PDF."""
    doc = fitz.open(pdf_path)
    count = len(doc)
    doc.close()
    return count


def get_page_info(pdf_path: str):
    """Return page dimensions for all pages."""
    doc = fitz.open(pdf_path)
    pages = []
    for i in range(len(doc)):
        page = doc[i]
        rect = page.rect
        pages.append({
            "page_num": i,
            "width": rect.width,
            "height": rect.height,
        })
    doc.close()
    return pages


def crop_region(image_bytes: bytes, bbox: dict) -> bytes:
    """Crop a region from a page image.

    Args:
        image_bytes: PNG image bytes (full page render)
        bbox: {"x": int, "y": int, "width": int, "height": int} in pixel coords

    Returns:
        Cropped PNG image bytes.
    """
    img = Image.open(io.BytesIO(image_bytes))
    x, y, w, h = bbox["x"], bbox["y"], bbox["width"], bbox["height"]

    # Clamp to image bounds
    x = max(0, min(x, img.width))
    y = max(0, min(y, img.height))
    w = max(1, min(w, img.width - x))
    h = max(1, min(h, img.height - y))

    cropped = img.crop((x, y, x + w, y + h))

    buf = io.BytesIO()
    cropped.save(buf, format="PNG")
    return buf.getvalue()


def pdf_file_hash(pdf_path: str) -> str:
    """Return SHA256 hash of PDF file for caching."""
    h = hashlib.sha256()
    with open(pdf_path, "rb") as f:
        for chunk in iter(lambda: f.read(8192), b""):
            h.update(chunk)
    return h.hexdigest()[:16]
