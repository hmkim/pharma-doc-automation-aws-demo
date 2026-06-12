"""Tests for Upstage Document OCR service.

Separated into:
  - Unit tests (no AWS calls, use mocks)
  - Integration tests (require SageMaker endpoint, marked with @pytest.mark.integration)
"""
import json
import pytest
from unittest.mock import patch, MagicMock

from webapp.backend.services.upstage_ocr import (
    OCRWord,
    OCRPage,
    OCRResult,
    ocr_page,
    ocr_pdf,
    ocr_pdf_from_bytes,
    _build_multipart_body,
    _parse_response,
)


# ---------------------------------------------------------------------------
# Unit tests (no AWS calls)
# ---------------------------------------------------------------------------

class TestDataClasses:
    def test_ocr_word(self):
        w = OCRWord(text="테스트", confidence=0.99, bounding_box={"vertices": []})
        assert w.text == "테스트"
        assert w.confidence == 0.99

    def test_ocr_page(self):
        p = OCRPage(page_index=0, text="Hello", confidence=0.95, width=100, height=200)
        assert p.page_index == 0
        assert p.text == "Hello"
        assert p.width == 100

    def test_ocr_result_page_count(self):
        r = OCRResult(pages=[
            OCRPage(page_index=0, text="p0"),
            OCRPage(page_index=1, text="p1"),
        ])
        assert r.page_count == 2

    def test_ocr_result_get_page_text(self):
        r = OCRResult(pages=[
            OCRPage(page_index=0, text="page zero"),
            OCRPage(page_index=5, text="page five"),
        ])
        assert r.get_page_text(5) == "page five"
        assert r.get_page_text(99) == ""

    def test_ocr_result_full_text(self):
        r = OCRResult(
            pages=[
                OCRPage(page_index=0, text="line1"),
                OCRPage(page_index=1, text="line2"),
            ],
            full_text="line1\n\nline2",
        )
        assert "line1" in r.full_text
        assert "line2" in r.full_text


class TestMultipartBody:
    def test_build_multipart(self):
        body, ct = _build_multipart_body(b"PNG_DATA", "ocr")
        assert b"PNG_DATA" in body
        assert "multipart/form-data" in ct
        assert "boundary=" in ct
        assert b'name="model"' in body
        assert b"ocr" in body
        assert b'name="document"' in body


class TestParseResponse:
    def test_parse_standard_response(self):
        raw = {
            "text": "Hello World",
            "confidence": 0.99,
            "pages": [{
                "id": 0,
                "text": "Hello World",
                "confidence": 0.99,
                "width": 2480,
                "height": 3509,
                "words": [
                    {
                        "text": "Hello",
                        "confidence": 0.98,
                        "boundingBox": {"vertices": [{"x": 0, "y": 0}]},
                    },
                    {
                        "text": "World",
                        "confidence": 0.99,
                        "boundingBox": {"vertices": [{"x": 100, "y": 0}]},
                    },
                ],
            }],
        }
        page = _parse_response(raw, page_index=3)
        assert page.page_index == 3
        assert page.text == "Hello World"
        assert page.confidence == 0.99
        assert page.width == 2480
        assert len(page.words) == 2
        assert page.words[0].text == "Hello"

    def test_parse_empty_response(self):
        page = _parse_response({"text": "", "pages": []}, page_index=0)
        assert page.text == ""
        assert len(page.words) == 0


class TestOcrPageMocked:
    """Test ocr_page() with mocked SageMaker endpoint."""

    @patch("webapp.backend.services.upstage_ocr._get_runtime")
    def test_ocr_page_success(self, mock_get_runtime):
        mock_runtime = MagicMock()
        mock_get_runtime.return_value = mock_runtime

        mock_response_body = MagicMock()
        mock_response_body.read.return_value = json.dumps({
            "text": "OCR결과",
            "confidence": 0.95,
            "pages": [{
                "text": "OCR결과",
                "confidence": 0.95,
                "width": 2480,
                "height": 3508,
                "words": [{"text": "OCR결과", "confidence": 0.95, "boundingBox": {}}],
            }],
        }).encode()
        mock_runtime.invoke_endpoint.return_value = {"Body": mock_response_body}

        result = ocr_page(b"FAKE_PNG", page_index=5, endpoint="test-ep", model="ocr")

        assert result.page_index == 5
        assert result.text == "OCR결과"
        assert result.confidence == 0.95
        assert len(result.words) == 1
        mock_runtime.invoke_endpoint.assert_called_once()

    @patch("webapp.backend.services.upstage_ocr._get_runtime")
    def test_ocr_page_error(self, mock_get_runtime):
        mock_runtime = MagicMock()
        mock_get_runtime.return_value = mock_runtime
        mock_runtime.invoke_endpoint.side_effect = Exception("Endpoint error")

        with pytest.raises(RuntimeError, match="Upstage OCR endpoint call failed"):
            ocr_page(b"FAKE_PNG")


class TestOcrPdfMocked:
    """Test ocr_pdf_from_bytes() with mocked SageMaker."""

    @patch("webapp.backend.services.upstage_ocr.ocr_page")
    def test_ocr_pdf_from_bytes(self, mock_ocr_page):
        mock_ocr_page.return_value = OCRPage(
            page_index=0, text="Page text", confidence=0.97, width=100, height=200,
        )

        # Minimal valid PDF with 1 page
        import fitz
        doc = fitz.open()
        page = doc.new_page()
        pdf_bytes = doc.tobytes()
        doc.close()

        result = ocr_pdf_from_bytes(pdf_bytes, page_indices=[0])
        assert result.page_count == 1
        assert result.full_text == "Page text"
        assert result.confidence == 0.97
        mock_ocr_page.assert_called_once()

    @patch("webapp.backend.services.upstage_ocr.ocr_page")
    def test_ocr_pdf_all_pages(self, mock_ocr_page):
        mock_ocr_page.side_effect = [
            OCRPage(page_index=i, text=f"Page {i}", confidence=0.95)
            for i in range(3)
        ]

        import fitz
        doc = fitz.open()
        for _ in range(3):
            doc.new_page()
        pdf_bytes = doc.tobytes()
        doc.close()

        result = ocr_pdf_from_bytes(pdf_bytes)
        assert result.page_count == 3
        assert "Page 0" in result.full_text
        assert "Page 2" in result.full_text

    @patch("webapp.backend.services.upstage_ocr.ocr_page")
    def test_ocr_pdf_skip_invalid_index(self, mock_ocr_page):
        mock_ocr_page.return_value = OCRPage(
            page_index=0, text="ok", confidence=0.99,
        )
        import fitz
        doc = fitz.open()
        doc.new_page()
        pdf_bytes = doc.tobytes()
        doc.close()

        result = ocr_pdf_from_bytes(pdf_bytes, page_indices=[0, 99])
        assert result.page_count == 1  # index 99 skipped


# ---------------------------------------------------------------------------
# Integration tests (require SageMaker endpoint)
# ---------------------------------------------------------------------------

@pytest.mark.integration
class TestOcrIntegration:
    """These tests call the real SageMaker endpoint.

    Run with: pytest -m integration tests/test_upstage_ocr.py
    """

    def test_ocr_single_page(self, phase3_pdf_path):
        """OCR a single page from Phase 3 PDF and verify key values."""
        result = ocr_pdf(phase3_pdf_path, page_indices=[5])  # Page 6 = 가속시험 총괄표

        assert result.page_count == 1
        page = result.pages[0]

        # Check confidence
        assert page.confidence > 0.95, f"Low confidence: {page.confidence}"

        # Check key values that must be in the text
        assert "ST001" in page.text
        assert "HDPE" in page.text
        assert "40" in page.text  # 40°C
        assert "75" in page.text  # 75% RH
        assert "0.98" in page.text  # 확인시험 기준

        # Check words have bounding boxes
        assert len(page.words) > 50
        for w in page.words[:10]:
            assert w.confidence > 0.5
            assert w.bounding_box

    def test_ocr_multiple_pages(self, phase2_pdf_path):
        """OCR multiple pages from Phase 2 PDF."""
        result = ocr_pdf(phase2_pdf_path, page_indices=[6, 8])  # Pages 7, 9

        assert result.page_count == 2
        assert result.confidence > 0.95

        # Page 7 should have process flow content
        p7_text = result.get_page_text(6)
        assert "공정" in p7_text or "Process" in p7_text

        # Page 9 should have materials table
        p9_text = result.get_page_text(8)
        assert "원료" in p9_text or "KP" in p9_text

    def test_ocr_from_bytes(self, phase3_pdf_bytes):
        """Test ocr_pdf_from_bytes works the same as ocr_pdf."""
        result = ocr_pdf_from_bytes(phase3_pdf_bytes, page_indices=[5])
        assert result.page_count == 1
        assert "ST001" in result.full_text
