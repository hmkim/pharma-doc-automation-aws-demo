"""Process flow diagram Word document generator.

Generates a Word document containing the manufacturing process flow
with parameters filled in from OCR-extracted data.  Output is a table-based
representation suitable for regulatory submissions (제조공정도).

Usage:
    from webapp.backend.services.flow_generator import generate_process_flow

    docx_bytes = generate_process_flow(process_data)
"""

import io
import logging
from typing import Optional

from docx import Document
from docx.shared import Pt, Cm, Inches, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _set_cell(cell, text: str, font_size: int = 9, bold: bool = False,
              align: str = "left"):
    """Write text into a table cell with formatting."""
    for p in cell.paragraphs:
        for run in p.runs:
            run.clear()
    cell.paragraphs[0].clear()

    lines = text.split("\n")
    for i, line in enumerate(lines):
        if i == 0:
            p = cell.paragraphs[0]
        else:
            p = cell.add_paragraph()

        run = p.add_run(line)
        run.font.size = Pt(font_size)
        run.font.name = "맑은 고딕"
        run.bold = bold

        if align == "center":
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        elif align == "right":
            p.alignment = WD_ALIGN_PARAGRAPH.RIGHT


def _shade_cell(cell, color: str):
    """Apply background shading to a cell."""
    from docx.oxml.ns import qn
    from docx.oxml import OxmlElement
    shading = OxmlElement("w:shd")
    shading.set(qn("w:fill"), color)
    shading.set(qn("w:val"), "clear")
    cell._tc.get_or_add_tcPr().append(shading)


def _add_arrow_row(table, col_count: int):
    """Add a row with a downward arrow (↓) in the center column."""
    row = table.add_row()
    mid = col_count // 2
    _set_cell(row.cells[mid], "↓", font_size=14, bold=True, align="center")
    return row


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def generate_process_flow(
    process_data: dict,
    *,
    template_bytes: Optional[bytes] = None,
) -> bytes:
    """Generate the process flow Word document.

    Args:
        process_data: Extracted process data with structure:
            {
                "product_name": str,
                "document_number": str,
                "batch_size": str,
                "steps": [
                    {
                        "name": "혼합(1)",
                        "equipment": "V-Mixer",
                        "parameters": {
                            "RPM": "21rpm",
                            "혼합시간": "25분",
                            ...
                        },
                        "materials_in": ["원료A: 4,480g", "원료B: 2,000g"],
                        "materials_out": "혼합물",
                        "controls": ["IPC: 함량균일성"],
                    },
                    ...
                ],
                "materials": [
                    {"name": "티옥트산", "code": "51000256", "spec": "KP",
                     "amount_per_tab": "600.0 mg", "amount_per_batch": "120,000 g"},
                    ...
                ],
            }
        template_bytes: Optional template .docx to use as base.
                        If None, generates from scratch.

    Returns:
        Generated .docx file as bytes.
    """
    if template_bytes:
        doc = Document(io.BytesIO(template_bytes))
    else:
        doc = Document()

    product = process_data.get("product_name", "")
    doc_num = process_data.get("document_number", "")
    batch_size = process_data.get("batch_size", "")
    steps = process_data.get("steps", [])
    materials = process_data.get("materials", [])

    # Title
    title = doc.add_paragraph()
    run = title.add_run("제조공정도 (Process Flow Diagram)")
    run.font.size = Pt(16)
    run.font.name = "맑은 고딕"
    run.bold = True
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER

    # Document info
    if product or doc_num or batch_size:
        info_table = doc.add_table(rows=1, cols=3)
        info_table.alignment = WD_TABLE_ALIGNMENT.CENTER
        info_table.style = "Table Grid"
        row = info_table.rows[0]
        if product:
            _set_cell(row.cells[0], f"제품명: {product}", font_size=10, bold=True)
        if doc_num:
            _set_cell(row.cells[1], f"문서번호: {doc_num}", font_size=10)
        if batch_size:
            _set_cell(row.cells[2], f"배치크기: {batch_size}", font_size=10)

    doc.add_paragraph()  # spacing

    # --- Materials table ---
    if materials:
        mat_heading = doc.add_paragraph()
        run = mat_heading.add_run("원료의약품 및 그 분량")
        run.font.size = Pt(12)
        run.font.name = "맑은 고딕"
        run.bold = True

        mat_cols = ["No.", "구분", "원료명", "규격", "허가량(/Tab.)", "사용량(/Batch)"]
        mat_table = doc.add_table(rows=1, cols=len(mat_cols))
        mat_table.style = "Table Grid"
        mat_table.alignment = WD_TABLE_ALIGNMENT.CENTER

        # Header
        for i, h in enumerate(mat_cols):
            _set_cell(mat_table.rows[0].cells[i], h, font_size=9, bold=True, align="center")
            _shade_cell(mat_table.rows[0].cells[i], "D9E2F3")

        # Rows
        for idx, mat in enumerate(materials, 1):
            row = mat_table.add_row()
            _set_cell(row.cells[0], str(idx), font_size=9, align="center")
            _set_cell(row.cells[1], mat.get("category", ""), font_size=9)
            _set_cell(row.cells[2], mat.get("name", ""), font_size=9)
            _set_cell(row.cells[3], mat.get("spec", ""), font_size=9, align="center")
            _set_cell(row.cells[4], mat.get("amount_per_tab", ""), font_size=9, align="center")
            _set_cell(row.cells[5], mat.get("amount_per_batch", ""), font_size=9, align="center")

        doc.add_paragraph()

    # --- Process flow table ---
    if steps:
        flow_heading = doc.add_paragraph()
        run = flow_heading.add_run("공정 흐름도")
        run.font.size = Pt(12)
        run.font.name = "맑은 고딕"
        run.bold = True

        # Build flow table: 4 columns — [투입원료 | 공정단계 | 공정조건 | 관리항목]
        flow_cols = ["투입원료", "공정단계", "공정조건(파라미터)", "관리항목(IPC)"]
        flow_table = doc.add_table(rows=1, cols=len(flow_cols))
        flow_table.style = "Table Grid"
        flow_table.alignment = WD_TABLE_ALIGNMENT.CENTER

        # Header
        for i, h in enumerate(flow_cols):
            _set_cell(flow_table.rows[0].cells[i], h, font_size=9, bold=True, align="center")
            _shade_cell(flow_table.rows[0].cells[i], "E2EFDA")

        for step_idx, step in enumerate(steps):
            # Arrow between steps
            if step_idx > 0:
                _add_arrow_row(flow_table, len(flow_cols))

            row = flow_table.add_row()

            # Column 0: Input materials
            materials_in = step.get("materials_in", [])
            if isinstance(materials_in, list):
                mat_text = "\n".join(materials_in)
            else:
                mat_text = str(materials_in)
            _set_cell(row.cells[0], mat_text, font_size=8)

            # Column 1: Process step name
            step_name = step.get("name", f"Step {step_idx + 1}")
            equipment = step.get("equipment", "")
            step_text = step_name
            if equipment:
                step_text += f"\n({equipment})"
            _set_cell(row.cells[1], step_text, font_size=10, bold=True, align="center")
            _shade_cell(row.cells[1], "FFF2CC")

            # Column 2: Parameters
            params = step.get("parameters", {})
            if isinstance(params, dict):
                param_lines = [f"· {k}: {v}" for k, v in params.items()]
            elif isinstance(params, list):
                param_lines = [f"· {p}" for p in params]
            else:
                param_lines = [str(params)]
            _set_cell(row.cells[2], "\n".join(param_lines), font_size=8)

            # Column 3: Controls / IPC
            controls = step.get("controls", [])
            if isinstance(controls, list):
                ctrl_text = "\n".join(controls)
            else:
                ctrl_text = str(controls)
            _set_cell(row.cells[3], ctrl_text, font_size=8)

        # Output row
        last_step = steps[-1] if steps else {}
        out_row = flow_table.add_row()
        _add_arrow_row(flow_table, len(flow_cols))
        final_row = flow_table.add_row()
        output_text = last_step.get("materials_out", "완제품")
        _set_cell(final_row.cells[1], f"▶ {output_text}", font_size=10, bold=True, align="center")
        _shade_cell(final_row.cells[1], "D5E8D4")

    # --- Set column widths ---
    for table in doc.tables:
        for row in table.rows:
            for cell in row.cells:
                for paragraph in cell.paragraphs:
                    for run in paragraph.runs:
                        if not run.font.name:
                            run.font.name = "맑은 고딕"

    # Save
    output = io.BytesIO()
    doc.save(output)
    output.seek(0)
    result = output.read()
    logger.info("Generated process flow document: %d bytes", len(result))
    return result


def verify_process_flow(docx_bytes: bytes) -> dict:
    """Verify a generated process flow document.

    Returns:
        {
            "table_count": int,
            "has_materials_table": bool,
            "has_flow_table": bool,
            "step_count": int,
            "issues": list[str],
            "pass": bool,
        }
    """
    doc = Document(io.BytesIO(docx_bytes))
    issues = []
    has_materials = False
    has_flow = False
    step_count = 0

    for tbl in doc.tables:
        headers = [cell.text.strip() for cell in tbl.rows[0].cells] if tbl.rows else []
        header_text = " ".join(headers)

        if "원료명" in header_text or "원료" in header_text:
            has_materials = True

        if "공정단계" in header_text or "공정" in header_text:
            has_flow = True
            # Count non-arrow rows (process steps)
            for row in tbl.rows[1:]:
                cell_text = row.cells[1].text.strip()
                if cell_text and cell_text not in ("↓", ""):
                    if not cell_text.startswith("▶"):
                        step_count += 1

    if not has_flow:
        issues.append("공정 흐름도 테이블 없음")
    if step_count == 0:
        issues.append("공정 단계가 0개")

    return {
        "table_count": len(doc.tables),
        "has_materials_table": has_materials,
        "has_flow_table": has_flow,
        "step_count": step_count,
        "issues": issues,
        "pass": len(issues) == 0,
    }
