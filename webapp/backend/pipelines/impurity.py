"""Task 1 pipeline: Impurity extraction, translation, and Word generation.

Steps:
  1. PDF 파싱 (BDA)        — Parse uploaded PDF via Bedrock Data Automation
  2. 데이터 추출 (AI)       — Extract 4 sections in parallel via Bedrock Claude
  3. Word 문서 생성         — Fill Word template and verify
"""
import asyncio
import logging
import os
from typing import Optional

from webapp.backend.pipelines.base import ProgressEmitter, FileReader, FileWriter
from webapp.backend.config import USE_S3_SESSIONS, S3_SESSION_BUCKET

logger = logging.getLogger(__name__)


async def run_impurity_pipeline(
    session_id: str,
    emit: ProgressEmitter,
    read_file: FileReader,
    write_file: FileWriter,
) -> dict:
    """Execute the full impurity pipeline.

    Returns a result dict matching the frontend TaskResult interface:
      {summary, previewData, editableText?, downloadReady}
    """
    loop = asyncio.get_event_loop()

    # ------------------------------------------------------------------
    # Step 1: PDF Parsing via BDA
    # ------------------------------------------------------------------
    emit(1, "PDF 문서 분석", "running", 0.05, "문서를 분석하고 있습니다...")

    # Find the uploaded PDF — try slot keys that frontend might use
    pdf_key = None
    for candidate in ["uploads/source_pdf.pdf", "uploads/pdf_file.pdf", "uploads/document.pdf"]:
        try:
            pdf_bytes = read_file(session_id, candidate)
            pdf_key = candidate
            logger.info("Found PDF at key: %s", pdf_key)
            break
        except (KeyError, FileNotFoundError):
            continue
    if pdf_key is None:
        raise FileNotFoundError("PDF 파일을 찾을 수 없습니다. 업로드를 확인하세요.")

    # Task 1 uses text-based PDF — PyMuPDF text extraction works reliably.
    # BDA is reserved for image-based PDFs (Task 2, 3).
    document_text = await _extract_text_local(pdf_bytes, loop)
    logger.info("Extracted %d chars from PDF (PyMuPDF)", len(document_text))

    # If text extraction yields very little, try BDA as fallback (image PDF)
    if len(document_text.strip()) < 100 and USE_S3_SESSIONS:
        logger.info("Text too short, attempting BDA OCR...")
        emit(1, "PDF 문서 분석", "running", 0.10, "이미지 PDF 감지 — OCR 실행 중...")
        try:
            from webapp.backend.services.bda_parser import parse_document
            s3_key = f"sessions/{session_id}/{pdf_key}"
            bda_result = await loop.run_in_executor(None, parse_document, session_id, s3_key)
            document_text = bda_result.full_markdown or "\n".join(
                p.markdown or p.text for p in bda_result.pages
            )
            logger.info("BDA extracted %d chars", len(document_text))
        except Exception as e:
            logger.warning("BDA failed, using PyMuPDF result: %s", e)

    emit(1, "PDF 문서 분석", "done", 0.25, f"텍스트 {len(document_text)}자 추출 완료")

    # ------------------------------------------------------------------
    # Steps 2-5: AI Data Extraction (4 sections in parallel)
    # ------------------------------------------------------------------
    from webapp.backend.services.bedrock_llm import (
        extract_section_async,
        ORGANIC_FIELDS,
        SOLVENTS_FIELDS,
        INORGANIC_FIELDS,
        GENOTOXIC_FIELDS,
    )

    # Emit all 4 extraction steps as running
    emit(2, "유기 불순물 데이터 추출", "running", 0.28, "추출 중...")
    emit(3, "잔류용매 데이터 추출", "running", 0.28, "추출 중...")
    emit(4, "무기 불순물 데이터 추출", "running", 0.28, "추출 중...")
    emit(5, "유전독성 불순물 데이터 추출", "running", 0.28, "추출 중...")

    # Wrap each extraction to emit done when it finishes
    async def _extract_and_emit(section, fields, step, label):
        result = await extract_section_async(document_text, section, fields)
        emit(step, label, "done", 0.25 + step * 0.08, f"{len(result)}건 추출 완료")
        return result

    organic, solvents, inorganic, genotoxic = await asyncio.gather(
        _extract_and_emit("유기불순물 (Organic Impurities)", ORGANIC_FIELDS, 2, "유기 불순물 데이터 추출"),
        _extract_and_emit("잔류용매 (Residual Solvents)", SOLVENTS_FIELDS, 3, "잔류용매 데이터 추출"),
        _extract_and_emit("무기불순물 (Inorganic Impurities)", INORGANIC_FIELDS, 4, "무기 불순물 데이터 추출"),
        _extract_and_emit("유전독성 불순물 (Genotoxic Impurities)", GENOTOXIC_FIELDS, 5, "유전독성 불순물 데이터 추출"),
    )

    extracted_data = {
        "organic": organic,
        "residual_solvents": solvents,
        "inorganic": inorganic,
        "genotoxic": genotoxic,
    }

    # ------------------------------------------------------------------
    # Step 6: Structure Image Mapping
    # ------------------------------------------------------------------
    emit(6, "구조식 이미지 매핑", "running", 0.68, "PDF에서 구조식 이미지를 검출하고 있습니다...")

    structure_images = await _detect_and_crop_structures(pdf_bytes, emit, loop)

    # Save cropped images to session for preview
    structure_meta = []
    for name, png_bytes in structure_images.items():
        key = f"structures/{name}.png"
        write_file(session_id, key, png_bytes)
        structure_meta.append({"name": name, "key": key, "size": len(png_bytes)})

    emit(6, "구조식 이미지 매핑", "done", 0.72,
         f"{len(structure_images)}개 구조식 이미지 매핑 완료")

    # ------------------------------------------------------------------
    # Step 7: Word Document Generation
    # ------------------------------------------------------------------
    emit(7, "Word 문서 생성", "running", 0.74, "템플릿에 데이터를 채우고 있습니다...")

    from webapp.backend.services.word_generator import fill_impurity_template, verify_impurity_result

    # Load Word template — prefer user-uploaded template, fall back to built-in
    template_bytes = None
    for candidate_key in ["uploads/template_word.docx", "uploads/template.docx"]:
        try:
            template_bytes = read_file(session_id, candidate_key)
            logger.info("Using user-uploaded template: %s", candidate_key)
            break
        except (KeyError, FileNotFoundError):
            continue
    if template_bytes is None:
        template_bytes = _load_template()

    # Generate Word file
    docx_bytes = await loop.run_in_executor(
        None, fill_impurity_template, template_bytes, extracted_data,
        structure_images if structure_images else None
    )

    # Save output
    write_file(session_id, "output/result.docx", docx_bytes)

    emit(7, "Word 문서 생성", "done", 0.88, "문서 생성 완료")

    # ------------------------------------------------------------------
    # Step 8: Result Verification
    # ------------------------------------------------------------------
    emit(8, "결과 검증", "running", 0.90, "생성된 문서를 검증하고 있습니다...")

    # Verify
    verification = await loop.run_in_executor(None, verify_impurity_result, docx_bytes)

    emit(8, "결과 검증", "done", 1.0,
         f"완료 — {verification['filled_rows']}/{verification['total_rows']}행 작성")

    # ------------------------------------------------------------------
    # Build result
    # ------------------------------------------------------------------
    summary = {
        "유기불순물": f"{len(organic)}건",
        "잔류용매": f"{len(solvents)}건",
        "무기불순물": f"{len(inorganic)}건",
        "유전독성 불순물": f"{len(genotoxic)}건",
        "작성 행": f"{verification['filled_rows']}/{verification['total_rows']}",
        "구조 이미지": f"{verification['structure_images']}건",
    }

    if verification["issues"]:
        summary["경고"] = f"{len(verification['issues'])}건 누락"

    return {
        "summary": summary,
        "previewData": {
            "organic": organic,
            "residual_solvents": solvents,
            "inorganic": inorganic,
            "genotoxic": genotoxic,
            "verification": verification,
            "structures": structure_meta,
        },
        "downloadReady": True,
    }


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _load_template() -> bytes:
    """Load the Word template file."""
    # Check common template locations
    candidates = [
        # Inside backend package (Docker: /app/webapp/backend/templates/)
        os.path.join(os.path.dirname(__file__), "..", "templates", "impurity_template.docx"),
        # Project root templates/ (local dev)
        os.path.join(os.path.dirname(__file__), "..", "..", "templates", "impurity_template.docx"),
        os.path.join(os.path.dirname(__file__), "..", "..", "..", "templates", "impurity_template.docx"),
    ]
    for path in candidates:
        abspath = os.path.abspath(path)
        if os.path.exists(abspath):
            with open(abspath, "rb") as f:
                return f.read()

    raise FileNotFoundError(
        "Word template not found. Expected at templates/impurity_template.docx"
    )


def _find_structure_column(tab) -> tuple:
    """Find the x-range of the 'Structure' column in a table header."""
    extracted = tab.extract()
    if not extracted:
        return None, None

    header = extracted[0]
    struct_col_idx = None
    for col_idx, cell_text in enumerate(header):
        if cell_text and ("structure" in cell_text.lower() or "구조" in cell_text.lower()):
            struct_col_idx = col_idx
            break

    if struct_col_idx is None:
        return None, None

    header_bbox = tab.rows[0].bbox
    num_cols = len(header)
    col_width = (header_bbox[2] - header_bbox[0]) / max(num_cols, 1)
    x0 = header_bbox[0] + struct_col_idx * col_width
    x1 = x0 + col_width

    # Refine from data rows
    if len(tab.rows) > 2:
        sub_bbox = tab.rows[2].bbox
        if sub_bbox[0] > header_bbox[0]:
            x0 = sub_bbox[0]
        if sub_bbox[2] < header_bbox[2]:
            x1 = sub_bbox[2]

    return x0, x1


def _extract_compound_name(row, col_start=1) -> str:
    """Extract compound name from a table row."""
    parts = []
    for col_idx in range(col_start, min(col_start + 3, len(row))):
        val = row[col_idx]
        if val and val.strip():
            parts.append(val.strip())
    name = "".join(parts).split("\n")[0].strip()
    for marker in ["Chemical", "Molecular", "Cl ", "OH\n"]:
        if marker in name:
            name = name[:name.index(marker)].strip()
    return name if name else None


async def _detect_and_crop_structures(
    pdf_bytes: bytes,
    emit,
    loop,
) -> dict[str, bytes]:
    """Extract structure images using table-based cell cropping (from parse_and_fill.py).

    Uses fitz.find_tables() to locate the Structure column, then clips each
    compound row's structure cell at 300 DPI. No LLM calls needed.

    Returns dict mapping compound name -> PNG bytes.
    """
    import fitz

    def _extract_sync():
        structure_images: dict[str, bytes] = {}
        seen_names: set[str] = set()

        doc = fitz.open(stream=pdf_bytes, filetype="pdf")

        for page_num in range(len(doc)):
            page = doc[page_num]
            tabs = page.find_tables()
            if not tabs.tables:
                continue

            tab = tabs.tables[0]
            extracted = tab.extract()
            if not extracted:
                continue

            # Only process tables with a "Structure" column
            header_text = " ".join(str(c) for c in extracted[0] if c)
            if "structure" not in header_text.lower() and "구조" not in header_text.lower():
                continue

            struct_x0, struct_x1 = _find_structure_column(tab)
            if struct_x0 is None:
                continue

            # Find compound rows (col[0] has a digit = new compound)
            compound_rows = []
            for r_idx, row in enumerate(extracted):
                if row[0] and row[0].strip().rstrip('.').isdigit():
                    compound_rows.append(r_idx)

            if not compound_rows:
                continue

            logger.info("Page %d: found %d compounds in structure table", page_num, len(compound_rows))

            for i, start_r in enumerate(compound_rows):
                end_r = compound_rows[i + 1] - 1 if i + 1 < len(compound_rows) else len(tab.rows) - 1

                name = _extract_compound_name(extracted[start_r])
                if not name or name in seen_names:
                    continue
                seen_names.add(name)

                y0 = tab.rows[start_r].bbox[1]
                y1 = tab.rows[end_r].bbox[3]

                crop_rect = fitz.Rect(struct_x0, y0, struct_x1, y1)
                mat = fitz.Matrix(300 / 72, 300 / 72)
                pix = page.get_pixmap(matrix=mat, clip=crop_rect)
                png_bytes = pix.tobytes("png")

                structure_images[name] = png_bytes
                logger.info("Cropped structure '%s' from page %d (%d bytes)", name, page_num, len(png_bytes))

        doc.close()
        return structure_images

    try:
        return await loop.run_in_executor(None, _extract_sync)
    except Exception as e:
        logger.warning("Structure detection failed, continuing without images: %s", e)
        return {}


async def _extract_text_local(pdf_bytes: bytes, loop) -> str:
    """Extract text from PDF using PyMuPDF (local mode fallback when BDA not available)."""
    import fitz  # PyMuPDF

    def _extract():
        doc = fitz.open(stream=pdf_bytes, filetype="pdf")
        pages_text = []
        for page in doc:
            pages_text.append(page.get_text())
        doc.close()
        return "\n\n".join(pages_text)

    return await loop.run_in_executor(None, _extract)
