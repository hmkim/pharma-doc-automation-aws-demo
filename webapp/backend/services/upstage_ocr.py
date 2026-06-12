"""Upstage Document OCR service via SageMaker Marketplace endpoint.

Converts image-based (scanned) PDFs to text using the Upstage Document OCR
model deployed on SageMaker.  Returns structured results with word-level
bounding boxes and confidence scores.

Usage:
    from webapp.backend.services.upstage_ocr import ocr_pdf, ocr_page

    # Single page (from PNG bytes)
    page_result = ocr_page(png_bytes)

    # Full PDF (all pages)
    result = ocr_pdf("/path/to/scanned.pdf")

    # Selective pages
    result = ocr_pdf("/path/to/scanned.pdf", page_indices=[0, 5, 10])

    # From in-memory PDF bytes (for S3-based sessions)
    result = ocr_pdf_from_bytes(pdf_bytes, page_indices=[0, 1, 2])
"""

import json
import logging
import time
from dataclasses import dataclass, field
from typing import Optional

import boto3
import fitz  # PyMuPDF

from webapp.backend.config import (
    UPSTAGE_OCR_DPI,
    UPSTAGE_OCR_ENDPOINT,
    UPSTAGE_OCR_MODEL,
    UPSTAGE_OCR_REGION,
    UPSTAGE_OCR_ROLE_ARN,
)

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Lazy singleton
# ---------------------------------------------------------------------------
_runtime_client = None
_runtime_client_expiry = 0.0


def _get_runtime():
    global _runtime_client, _runtime_client_expiry
    now = time.time()
    # Re-create client if expired (cross-account tokens) or not yet created
    if _runtime_client is None or (UPSTAGE_OCR_ROLE_ARN and now >= _runtime_client_expiry):
        if UPSTAGE_OCR_ROLE_ARN:
            # Cross-account: assume role in the SageMaker endpoint account
            sts = boto3.client("sts", region_name=UPSTAGE_OCR_REGION)
            creds = sts.assume_role(
                RoleArn=UPSTAGE_OCR_ROLE_ARN,
                RoleSessionName="upstage-ocr-cross-account",
                DurationSeconds=3600,
            )["Credentials"]
            _runtime_client = boto3.client(
                "sagemaker-runtime",
                region_name=UPSTAGE_OCR_REGION,
                aws_access_key_id=creds["AccessKeyId"],
                aws_secret_access_key=creds["SecretAccessKey"],
                aws_session_token=creds["SessionToken"],
            )
            # Refresh 5 minutes before expiry
            _runtime_client_expiry = now + 3300
            logger.info("SageMaker client via cross-account role: %s", UPSTAGE_OCR_ROLE_ARN)
        else:
            _runtime_client = boto3.client(
                "sagemaker-runtime",
                region_name=UPSTAGE_OCR_REGION,
            )
    return _runtime_client


# ---------------------------------------------------------------------------
# Data classes
# ---------------------------------------------------------------------------

@dataclass
class OCRWord:
    """A single recognized word with position and confidence."""
    text: str
    confidence: float
    bounding_box: dict = field(default_factory=dict)
    # bounding_box format: {"vertices": [{"x": int, "y": int}, ...]}


@dataclass
class OCRPage:
    """OCR result for a single page."""
    page_index: int
    text: str
    words: list[OCRWord] = field(default_factory=list)
    confidence: float = 0.0
    width: int = 0
    height: int = 0


@dataclass
class OCRResult:
    """OCR result for an entire document (one or more pages)."""
    pages: list[OCRPage] = field(default_factory=list)
    full_text: str = ""
    confidence: float = 0.0
    model_version: str = ""
    total_elapsed_sec: float = 0.0

    @property
    def page_count(self) -> int:
        return len(self.pages)

    def get_page_text(self, page_index: int) -> str:
        """Get text for a specific page by its original index."""
        for p in self.pages:
            if p.page_index == page_index:
                return p.text
        return ""


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _build_multipart_body(image_bytes: bytes, model: str) -> tuple[bytes, str]:
    """Build multipart/form-data body for the SageMaker endpoint."""
    boundary = "----UpstageOCRBoundary"
    body = (
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="model"\r\n\r\n'
        f"{model}\r\n"
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="document"; filename="page.png"\r\n'
        f"Content-Type: image/png\r\n\r\n"
    ).encode("utf-8") + image_bytes + f"\r\n--{boundary}--\r\n".encode("utf-8")
    content_type = f"multipart/form-data; boundary={boundary}"
    return body, content_type


def _pdf_page_to_png(doc: fitz.Document, page_index: int, dpi: int) -> bytes:
    """Render a single PDF page to PNG bytes at the given DPI."""
    page = doc[page_index]
    mat = fitz.Matrix(dpi / 72, dpi / 72)
    pix = page.get_pixmap(matrix=mat)
    return pix.tobytes("png")


def _parse_response(raw: dict, page_index: int) -> OCRPage:
    """Parse the Upstage OCR JSON response into an OCRPage."""
    # Top-level fields
    pages = raw.get("pages", [])
    page_data = pages[0] if pages else {}

    words = []
    for w in page_data.get("words", []):
        words.append(OCRWord(
            text=w.get("text", ""),
            confidence=w.get("confidence", 0.0),
            bounding_box=w.get("boundingBox", {}),
        ))

    return OCRPage(
        page_index=page_index,
        text=raw.get("text", page_data.get("text", "")),
        words=words,
        confidence=page_data.get("confidence", raw.get("confidence", 0.0)),
        width=page_data.get("width", 0),
        height=page_data.get("height", 0),
    )


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def ocr_page(
    image_bytes: bytes,
    page_index: int = 0,
    *,
    endpoint: Optional[str] = None,
    model: Optional[str] = None,
) -> OCRPage:
    """Run OCR on a single PNG image.

    Args:
        image_bytes: PNG image data.
        page_index: Logical page index (for tracking only).
        endpoint: Override SageMaker endpoint name.
        model: Override Upstage model name.

    Returns:
        OCRPage with text, words, confidence, dimensions.

    Raises:
        RuntimeError: If the SageMaker endpoint returns an error.
    """
    ep = endpoint or UPSTAGE_OCR_ENDPOINT
    mdl = model or UPSTAGE_OCR_MODEL

    body, content_type = _build_multipart_body(image_bytes, mdl)

    _RETRY_MAX = 3
    _RETRY_BACKOFF = [30, 60, 90]

    start = time.time()
    for attempt in range(_RETRY_MAX):
        try:
            runtime = _get_runtime()
            response = runtime.invoke_endpoint(
                EndpointName=ep,
                ContentType=content_type,
                Body=body,
            )
            break
        except Exception as e:
            err_str = str(e)
            is_retryable = "ModelError" in type(e).__name__ or "500" in err_str or "ServiceUnavailable" in err_str
            if not is_retryable or attempt == _RETRY_MAX - 1:
                raise RuntimeError(f"Upstage OCR endpoint call failed: {e}") from e
            wait = _RETRY_BACKOFF[attempt]
            logger.warning(
                "OCR endpoint error (attempt %d/%d), retrying in %ds: %s",
                attempt + 1, _RETRY_MAX, wait, e,
            )
            time.sleep(wait)

    elapsed = time.time() - start
    result = json.loads(response["Body"].read())

    page_result = _parse_response(result, page_index)
    logger.info(
        "OCR page %d: %d chars, confidence=%.3f, %.1fs",
        page_index, len(page_result.text), page_result.confidence, elapsed,
    )
    return page_result


def ocr_pdf(
    pdf_path: str,
    page_indices: Optional[list[int]] = None,
    *,
    dpi: Optional[int] = None,
    endpoint: Optional[str] = None,
    model: Optional[str] = None,
) -> OCRResult:
    """Run OCR on a PDF file (image-based / scanned).

    Args:
        pdf_path: Path to the PDF file.
        page_indices: List of 0-based page indices to process.
                      None means all pages.
        dpi: Rendering DPI (default: UPSTAGE_OCR_DPI from config).
        endpoint: Override SageMaker endpoint name.
        model: Override Upstage model name.

    Returns:
        OCRResult with per-page results and aggregated text.
    """
    render_dpi = dpi or UPSTAGE_OCR_DPI
    doc = fitz.open(pdf_path)
    try:
        return _ocr_document(doc, page_indices, render_dpi, endpoint, model)
    finally:
        doc.close()


def ocr_pdf_from_bytes(
    pdf_bytes: bytes,
    page_indices: Optional[list[int]] = None,
    *,
    dpi: Optional[int] = None,
    endpoint: Optional[str] = None,
    model: Optional[str] = None,
) -> OCRResult:
    """Run OCR on in-memory PDF bytes.

    Same as ocr_pdf() but accepts bytes instead of a file path.
    Useful for S3-based sessions where the PDF is read into memory.
    """
    render_dpi = dpi or UPSTAGE_OCR_DPI
    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    try:
        return _ocr_document(doc, page_indices, render_dpi, endpoint, model)
    finally:
        doc.close()


def _ocr_document(
    doc: fitz.Document,
    page_indices: Optional[list[int]],
    dpi: int,
    endpoint: Optional[str],
    model: Optional[str],
) -> OCRResult:
    """Internal: OCR all requested pages of an already-opened PDF."""
    if page_indices is None:
        page_indices = list(range(doc.page_count))

    total_start = time.time()
    pages: list[OCRPage] = []

    for idx in page_indices:
        if idx < 0 or idx >= doc.page_count:
            logger.warning("Skipping invalid page index %d (total pages: %d)", idx, doc.page_count)
            continue

        img_bytes = _pdf_page_to_png(doc, idx, dpi)
        page_result = ocr_page(img_bytes, page_index=idx, endpoint=endpoint, model=model)
        pages.append(page_result)

    total_elapsed = time.time() - total_start

    # Aggregate
    full_text = "\n\n".join(p.text for p in pages)
    avg_confidence = (
        sum(p.confidence for p in pages) / len(pages) if pages else 0.0
    )

    result = OCRResult(
        pages=pages,
        full_text=full_text,
        confidence=avg_confidence,
        total_elapsed_sec=round(total_elapsed, 2),
    )

    logger.info(
        "OCR document: %d pages, %d total chars, avg confidence=%.3f, %.1fs",
        len(pages), len(full_text), avg_confidence, total_elapsed,
    )
    return result
