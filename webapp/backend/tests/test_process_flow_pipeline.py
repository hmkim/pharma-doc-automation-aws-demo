"""Tests for the process_flow pipeline.

Unit tests use mocks for all external services (Upstage OCR, Claude).
Integration tests use the real services.
"""
import asyncio
import json
import pytest
from unittest.mock import patch, MagicMock, AsyncMock

from webapp.backend.services.upstage_ocr import OCRResult, OCRPage


# ---------------------------------------------------------------------------
# Unit tests (fully mocked)
# ---------------------------------------------------------------------------

class TestProcessFlowPipelineMocked:
    """Test pipeline logic with mocked services."""

    @patch("webapp.backend.services.bedrock_llm.invoke")
    @patch("webapp.backend.services.bedrock_llm.parse_json_response")
    @patch("webapp.backend.services.upstage_ocr.ocr_pdf_from_bytes")
    def test_pipeline_basic_flow(self, mock_ocr, mock_parse, mock_invoke):
        """Verify the pipeline calls services in correct order."""
        from webapp.backend.pipelines.process_flow import run_process_flow_pipeline

        # Mock OCR
        mock_ocr.return_value = OCRResult(
            pages=[OCRPage(page_index=0, text="공정밸리데이션 혼합 120rpm", confidence=0.99)],
            full_text="공정밸리데이션 혼합 120rpm",
            confidence=0.99,
            total_elapsed_sec=3.0,
        )

        # Mock Claude response
        process_data = {
            "product_name": "테스트",
            "document_number": "PV-001",
            "batch_size": "100",
            "materials": [{"category": "주성분", "name": "테스트원료", "spec": "KP",
                           "amount_per_tab": "100mg", "amount_per_batch": "10kg"}],
            "steps": [
                {
                    "name": "혼합",
                    "equipment": "Mixer",
                    "parameters": {"RPM": "120"},
                    "materials_in": ["테스트원료"],
                    "materials_out": "혼합물",
                    "controls": [],
                }
            ],
        }
        mock_parse.return_value = process_data
        mock_invoke.return_value = json.dumps(process_data)

        # Mock file I/O
        import fitz
        doc = fitz.open()
        doc.new_page()
        pdf_bytes = doc.tobytes()
        doc.close()

        files = {"uploads/source_pdf.pdf": pdf_bytes}
        written = {}

        def read_file(sid, key):
            if key in files:
                return files[key]
            raise KeyError(key)

        def write_file(sid, key, data):
            written[key] = data

        events = []

        def emit(step, label, status, progress, detail=""):
            events.append({"step": step, "label": label, "status": status})

        # Run pipeline
        result = asyncio.get_event_loop().run_until_complete(
            run_process_flow_pipeline("test-session", emit, read_file, write_file)
        )

        # Verify result structure
        assert result["downloadReady"] is True
        assert "summary" in result
        assert "previewData" in result
        assert result["summary"]["공정 단계"] == "1개"

        # Verify output was written
        assert "output/result.docx" in written
        assert len(written["output/result.docx"]) > 0

        # Verify OCR was called
        mock_ocr.assert_called_once()

        # Verify steps were emitted
        step_labels = [e["label"] for e in events]
        assert "공정 보고서 OCR 분석" in step_labels
        assert "공정 파라미터 추출 (AI)" in step_labels
        assert "Word 문서 생성" in step_labels

    @patch("webapp.backend.services.upstage_ocr.ocr_pdf_from_bytes")
    def test_pipeline_missing_pdf(self, mock_ocr):
        """Pipeline should raise when PDF not found."""
        from webapp.backend.pipelines.process_flow import run_process_flow_pipeline

        def read_file(sid, key):
            raise KeyError(key)

        def write_file(sid, key, data):
            pass

        def emit(step, label, status, progress, detail=""):
            pass

        with pytest.raises(FileNotFoundError, match="source_pdf"):
            asyncio.get_event_loop().run_until_complete(
                run_process_flow_pipeline("test", emit, read_file, write_file)
            )


# ---------------------------------------------------------------------------
# Integration tests (real services)
# ---------------------------------------------------------------------------

@pytest.mark.integration
class TestProcessFlowIntegration:
    """End-to-end pipeline test with real OCR and Claude.

    Run with: pytest -m integration tests/test_process_flow_pipeline.py -v
    """

    def test_full_pipeline(self, phase2_pdf_bytes, reference_docx_bytes):
        """Run full pipeline with real PDF and reference document."""
        from webapp.backend.pipelines.process_flow import run_process_flow_pipeline

        files = {
            "uploads/source_pdf.pdf": phase2_pdf_bytes,
            "uploads/reference_word.docx": reference_docx_bytes,
        }
        written = {}
        events = []

        def read_file(sid, key):
            if key in files:
                return files[key]
            raise KeyError(key)

        def write_file(sid, key, data):
            written[key] = data

        def emit(step, label, status, progress, detail=""):
            events.append({"step": step, "label": label, "status": status, "detail": detail})
            if status == "done":
                print(f"  Step {step}: {label} — {detail}")

        result = asyncio.get_event_loop().run_until_complete(
            run_process_flow_pipeline("integ-test", emit, read_file, write_file)
        )

        assert result["downloadReady"] is True
        assert "output/result.docx" in written

        # Verify process data was extracted
        process_data = result["previewData"]["process_data"]
        assert len(process_data.get("steps", [])) > 0
        assert len(process_data.get("materials", [])) > 0

        # Save output for manual inspection
        with open("/tmp/test_process_flow_result.docx", "wb") as f:
            f.write(written["output/result.docx"])
        print(f"\n  Output saved to /tmp/test_process_flow_result.docx")
        print(f"  Steps: {len(process_data['steps'])}")
        print(f"  Materials: {len(process_data['materials'])}")
