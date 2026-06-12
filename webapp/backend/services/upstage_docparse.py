"""Upstage Document Parse service via SageMaker Marketplace endpoint.

Parses scanned PDFs into structured HTML elements (tables, paragraphs, etc.)
using the Upstage Document Parse model deployed on SageMaker.

Unlike Document OCR which returns plain text, Document Parse returns
rich HTML with table structure (rowspan/colspan) preserved.

Usage:
    from webapp.backend.services.upstage_docparse import parse_pdf_from_bytes
    result = parse_pdf_from_bytes(pdf_bytes)
    html = extract_tables_html(result)
"""

import json
import logging
import time
from dataclasses import dataclass, field
from typing import Optional

import boto3
import fitz  # PyMuPDF

from webapp.backend.config import (
    UPSTAGE_DOCPARSE_ENDPOINT,
    UPSTAGE_DOCPARSE_MODEL,
    UPSTAGE_DOCPARSE_REGION,
    UPSTAGE_DOCPARSE_ROLE_ARN,
)

logger = logging.getLogger(__name__)

# Max payload size for SageMaker real-time endpoint (~6MB)
_MAX_PAYLOAD_BYTES = 5 * 1024 * 1024  # 5MB to leave headroom

# Lazy singleton
_runtime_client = None
_runtime_client_expiry = 0.0


def _get_runtime():
    global _runtime_client, _runtime_client_expiry
    now = time.time()
    if _runtime_client is None or (UPSTAGE_DOCPARSE_ROLE_ARN and now >= _runtime_client_expiry):
        if UPSTAGE_DOCPARSE_ROLE_ARN:
            sts = boto3.client("sts", region_name=UPSTAGE_DOCPARSE_REGION)
            creds = sts.assume_role(
                RoleArn=UPSTAGE_DOCPARSE_ROLE_ARN,
                RoleSessionName="upstage-docparse-cross-account",
                DurationSeconds=3600,
            )["Credentials"]
            _runtime_client = boto3.client(
                "sagemaker-runtime",
                region_name=UPSTAGE_DOCPARSE_REGION,
                aws_access_key_id=creds["AccessKeyId"],
                aws_secret_access_key=creds["SecretAccessKey"],
                aws_session_token=creds["SessionToken"],
            )
            _runtime_client_expiry = now + 3300
            logger.info("DocParse SageMaker client via cross-account role: %s", UPSTAGE_DOCPARSE_ROLE_ARN)
        else:
            _runtime_client = boto3.client(
                "sagemaker-runtime",
                region_name=UPSTAGE_DOCPARSE_REGION,
            )
    return _runtime_client


# ---------------------------------------------------------------------------
# Data classes
# ---------------------------------------------------------------------------

@dataclass
class DocParseElement:
    """A single parsed element (table, paragraph, caption, etc.)."""
    id: int
    page: int
    category: str  # "table", "paragraph", "caption", "heading1", "figure", "footer"
    html: str
    coordinates: list[dict] = field(default_factory=list)


@dataclass
class DocParsePageResult:
    """Document Parse result for a single API call (may cover multiple pages)."""
    elements: list[DocParseElement] = field(default_factory=list)
    page_html: str = ""
    pages_processed: list[int] = field(default_factory=list)
    elapsed_sec: float = 0.0


@dataclass
class DocParseResult:
    """Aggregated Document Parse result for an entire document."""
    pages: list[DocParsePageResult] = field(default_factory=list)
    total_pages: int = 0
    total_elements: int = 0
    elapsed_sec: float = 0.0
    model: str = ""


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _build_multipart_body_pdf(pdf_bytes: bytes, model: str) -> tuple[bytes, str]:
    """Build multipart/form-data body for PDF input."""
    boundary = "----UpstageDocParseBoundary"
    body = (
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="model"\r\n\r\n'
        f"{model}\r\n"
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="document"; filename="document.pdf"\r\n'
        f"Content-Type: application/pdf\r\n\r\n"
    ).encode("utf-8") + pdf_bytes + f"\r\n--{boundary}--\r\n".encode("utf-8")
    content_type = f"multipart/form-data; boundary={boundary}"
    return body, content_type


def _extract_page_range_pdf(doc: fitz.Document, page_indices: list[int]) -> bytes:
    """Extract specific pages from a PDF document into a new PDF bytes."""
    new_doc = fitz.open()
    for idx in page_indices:
        new_doc.insert_pdf(doc, from_page=idx, to_page=idx)
    pdf_bytes = new_doc.tobytes()
    new_doc.close()
    return pdf_bytes


def _parse_api_response(raw: dict, original_page_indices: list[int]) -> DocParsePageResult:
    """Parse the Document Parse API response into a DocParsePageResult."""
    elements = []
    for elem in raw.get("elements", []):
        elements.append(DocParseElement(
            id=elem.get("id", 0),
            page=elem.get("page", 1),
            category=elem.get("category", ""),
            html=elem.get("content", {}).get("html", ""),
            coordinates=elem.get("coordinates", []),
        ))
    return DocParsePageResult(
        elements=elements,
        page_html=raw.get("content", {}).get("html", ""),
        pages_processed=original_page_indices,
        elapsed_sec=0.0,  # set by caller
    )


_RETRY_MAX = 3
_RETRY_BACKOFF = [30, 60, 90]  # seconds — generous waits for endpoint recovery (OOM restart ≈ 30s)


def _invoke_docparse(pdf_bytes: bytes, endpoint: str, model: str) -> dict:
    """Call the SageMaker endpoint with PDF bytes, retrying on transient 500s."""
    body, content_type = _build_multipart_body_pdf(pdf_bytes, model)

    if len(body) > _MAX_PAYLOAD_BYTES:
        raise ValueError(
            f"Payload size {len(body):,} bytes exceeds SageMaker limit "
            f"({_MAX_PAYLOAD_BYTES:,} bytes). Split into smaller page groups."
        )

    last_err = None
    for attempt in range(_RETRY_MAX):
        try:
            runtime = _get_runtime()
            response = runtime.invoke_endpoint(
                EndpointName=endpoint,
                ContentType=content_type,
                Body=body,
            )
            return json.loads(response["Body"].read())
        except Exception as e:
            last_err = e
            err_str = str(e)
            is_retryable = "ModelError" in type(e).__name__ or "500" in err_str or "ServiceUnavailable" in err_str
            if not is_retryable or attempt == _RETRY_MAX - 1:
                raise
            wait = _RETRY_BACKOFF[attempt]
            logger.warning(
                "DocParse endpoint error (attempt %d/%d), retrying in %ds: %s",
                attempt + 1, _RETRY_MAX, wait, e,
            )
            time.sleep(wait)

    raise last_err  # unreachable, but satisfies type checkers


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def parse_pdf_from_bytes(
    pdf_bytes: bytes,
    page_indices: Optional[list[int]] = None,
    *,
    endpoint: Optional[str] = None,
    model: Optional[str] = None,
    pages_per_group: int = 5,
) -> DocParseResult:
    """Parse a PDF using Upstage Document Parse.

    Splits large PDFs into page groups to stay within SageMaker payload limits.

    Args:
        pdf_bytes: Raw PDF file bytes.
        page_indices: 0-based page indices to process. None means all pages.
        endpoint: Override SageMaker endpoint name.
        model: Override model name.
        pages_per_group: Max pages per API call (to stay under 6MB limit).

    Returns:
        DocParseResult with all parsed elements.
    """
    ep = endpoint or UPSTAGE_DOCPARSE_ENDPOINT
    mdl = model or UPSTAGE_DOCPARSE_MODEL

    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    try:
        total_pages = doc.page_count
        if page_indices is None:
            page_indices = list(range(total_pages))

        # Filter invalid indices
        page_indices = [i for i in page_indices if 0 <= i < total_pages]

        total_start = time.time()
        all_page_results: list[DocParsePageResult] = []
        total_elements = 0

        # Split into groups
        for group_start in range(0, len(page_indices), pages_per_group):
            group = page_indices[group_start:group_start + pages_per_group]

            # Extract pages into a sub-PDF
            sub_pdf = _extract_page_range_pdf(doc, group)
            logger.info(
                "DocParse: processing pages %s (%d bytes)",
                group, len(sub_pdf),
            )

            start = time.time()
            try:
                raw = _invoke_docparse(sub_pdf, ep, mdl)
            except ValueError:
                # Payload too large — try one page at a time
                logger.warning("Group too large, falling back to single-page mode")
                for single_idx in group:
                    single_pdf = _extract_page_range_pdf(doc, [single_idx])
                    s = time.time()
                    raw_single = _invoke_docparse(single_pdf, ep, mdl)
                    elapsed_single = time.time() - s

                    # Remap page numbers to original indices
                    page_result = _parse_api_response(raw_single, [single_idx])
                    page_result.elapsed_sec = round(elapsed_single, 2)
                    for elem in page_result.elements:
                        elem.page = single_idx + 1  # 1-based

                    total_elements += len(page_result.elements)
                    all_page_results.append(page_result)
                    logger.info(
                        "  Page %d: %d elements, %.1fs",
                        single_idx + 1, len(page_result.elements), elapsed_single,
                    )
                continue

            elapsed = time.time() - start

            # Remap page numbers: API returns 1-based relative to the sub-PDF
            page_result = _parse_api_response(raw, group)
            page_result.elapsed_sec = round(elapsed, 2)
            for elem in page_result.elements:
                # elem.page is 1-based within the sub-PDF
                relative_idx = elem.page - 1
                if relative_idx < len(group):
                    elem.page = group[relative_idx] + 1  # Convert to 1-based original page

            total_elements += len(page_result.elements)
            all_page_results.append(page_result)
            logger.info(
                "  Pages %s: %d elements, %.1fs",
                [g + 1 for g in group], len(page_result.elements), elapsed,
            )

        total_elapsed = time.time() - total_start

        result = DocParseResult(
            pages=all_page_results,
            total_pages=total_pages,
            total_elements=total_elements,
            elapsed_sec=round(total_elapsed, 2),
            model=mdl,
        )

        logger.info(
            "DocParse complete: %d/%d pages, %d elements, %.1fs",
            len(page_indices), total_pages, total_elements, total_elapsed,
        )
        return result

    finally:
        doc.close()


def extract_tables_html(
    result: DocParseResult,
    categories: Optional[list[str]] = None,
) -> str:
    """Extract HTML content from parsed elements, filtered by category.

    Args:
        result: DocParseResult from parse_pdf_from_bytes().
        categories: Element categories to include.
                    Default: ["table", "caption", "paragraph", "heading1"]

    Returns:
        Combined HTML string of all matching elements, ordered by page.
    """
    if categories is None:
        categories = ["table", "caption", "paragraph", "heading1"]

    html_parts = []
    for page_result in result.pages:
        for elem in page_result.elements:
            if elem.category in categories:
                html_parts.append(elem.html)

    return "\n".join(html_parts)


def get_all_elements(result: DocParseResult) -> list[DocParseElement]:
    """Flatten all elements from all page results into a single list."""
    elements = []
    for page_result in result.pages:
        elements.extend(page_result.elements)
    return elements
