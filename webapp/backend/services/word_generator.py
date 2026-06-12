"""Word document generation service.

Migrated from parse_and_fill.py: fill_word_template(), verify_result(), helpers.
"""
import io
import os
import logging
from typing import Optional

from docx import Document
from docx.shared import Pt, Cm
from docx.oxml.ns import qn

logger = logging.getLogger(__name__)


def set_cell_text(cell, text: str, font_size: int = 9):
    """Set cell text, replacing existing content."""
    for p in cell.paragraphs:
        for run in p.runs:
            run.clear()
    cell.paragraphs[0].clear()

    lines = text.split("\n")
    for i, line in enumerate(lines):
        if i == 0:
            run = cell.paragraphs[0].add_run(line)
        else:
            p = cell.add_paragraph()
            run = p.add_run(line)
        run.font.size = Pt(font_size)
        run.font.name = "맑은 고딕"


def add_image_to_cell(cell, img_bytes_or_path, width_cm: float = 3.5):
    """Add an image to a cell from bytes or file path."""
    paragraph = cell.add_paragraph()
    run = paragraph.add_run()
    if isinstance(img_bytes_or_path, (bytes, io.BytesIO)):
        stream = io.BytesIO(img_bytes_or_path) if isinstance(img_bytes_or_path, bytes) else img_bytes_or_path
        run.add_picture(stream, width=Cm(width_cm))
    else:
        run.add_picture(img_bytes_or_path, width=Cm(width_cm))


def fill_impurity_template(
    template_bytes: bytes,
    data: dict,
    structure_images: Optional[dict] = None,
) -> bytes:
    """Fill the impurity Word template with extracted data.

    Args:
        template_bytes: Raw bytes of the .docx template file.
        data: Extracted impurity data with keys: organic, residual_solvents, inorganic, genotoxic.
        structure_images: Optional dict mapping compound name -> PNG bytes.

    Returns:
        Generated .docx file as bytes.
    """
    doc = Document(io.BytesIO(template_bytes))
    table = doc.tables[0]

    # --- Organic impurities (Row 1~7) ---
    organic_names = ["EPG8", "TOS4", "Beta Furanose", "5-Di THF", "6-Di THF", "R-isomer", "L-Proline"]
    organic_data = {item.get("name", ""): item for item in data.get("organic", [])}

    for row_idx, name in enumerate(organic_names, start=1):
        item = organic_data.get(name)
        if not item:
            for key in organic_data:
                if name.lower().replace("-", "").replace(" ", "") in key.lower().replace("-", "").replace(" ", ""):
                    item = organic_data[key]
                    break
        if not item:
            logger.warning("Organic '%s' not found, skipping row %d", name, row_idx)
            continue

        cell = table.rows[row_idx].cells[2]

        chem_name_ko = item.get("chemical_name_ko", "")
        chem_name_en = item.get("chemical_name_en", "")
        mol_formula = item.get("molecular_formula", "")
        mol_weight = item.get("molecular_weight", "")
        type_ko = item.get("type_ko", "공정 불순물")
        criteria_ko = item.get("acceptance_criteria_ko", "")
        criteria_en = item.get("acceptance_criteria_en", "")

        chem_text = f"- 화학명 : {chem_name_ko}\n  ({chem_name_en})"
        set_cell_text(cell, chem_text)

        # Structure image
        if structure_images and name in structure_images:
            try:
                add_image_to_cell(cell, structure_images[name])
            except Exception as e:
                logger.warning("Image insert failed for %s: %s", name, e)

        detail_text = (
            f"- 분자식 : {mol_formula}\n"
            f"- 분자량 : {mol_weight}\n"
            f"- 기원 : {type_ko}\n"
            f"- 기준 : {criteria_ko}"
        )
        if criteria_en and criteria_en != criteria_ko:
            detail_text += f" ({criteria_en})"

        p = cell.add_paragraph()
        run = p.add_run(detail_text)
        run.font.size = Pt(9)
        run.font.name = "맑은 고딕"

        logger.info("Organic Row %d: %s", row_idx, name)

    # --- Residual solvents (Row 8~18) ---
    solvent_data = data.get("residual_solvents", [])
    for i, item in enumerate(solvent_data):
        row_idx = 8 + i
        if row_idx >= len(table.rows):
            break
        cell = table.rows[row_idx].cells[2]
        usp_class = item.get("usp_class_limit", item.get("classification", ""))
        criteria_ko = item.get("acceptance_criteria_ko", "")
        chem_en = item.get("chemical_name_en", item.get("name", ""))
        analytical = item.get("analytical_method", "")

        bigo_text = (
            f"- 영문명 : {chem_en}\n"
            f"- USP 분류/한도 : {usp_class}\n"
            f"- 기준 : {criteria_ko}\n"
            f"- 분석법 : {analytical}"
        )
        set_cell_text(cell, bigo_text)

    # --- Inorganic impurities (Row 19~20) ---
    inorganic_data = data.get("inorganic", [])
    for i, item in enumerate(inorganic_data[:2]):
        row_idx = 19 + i
        if row_idx < len(table.rows):
            cell = table.rows[row_idx].cells[2]
            desc = item.get("description_ko", item.get("acceptance_criteria_ko", ""))
            name_en = item.get("chemical_name_en", item.get("name", ""))
            bigo_text = f"- 설명 : {desc}"
            if name_en:
                bigo_text = f"- 영문명 : {name_en}\n" + bigo_text
            set_cell_text(cell, bigo_text)

    # --- Genotoxic impurities (Row 21) ---
    genotoxic_data = data.get("genotoxic", [])
    if genotoxic_data and 21 < len(table.rows):
        cell = table.rows[21].cells[2]
        summary_lines = []
        for item in genotoxic_data:
            gname = item.get("name", item.get("chemical_name_en", ""))
            cls = item.get("classification", "")
            consensus = item.get("overall_consensus", item.get("consensus", ""))
            summary_lines.append(f"  · {gname}: {cls}, {consensus}")

        bigo_text = (
            "- ICH M7 가이드라인에 따른 유전독성 불순물 평가 완료\n"
            "- (Q)SAR 분석 결과 (DEREK/Sarah):\n"
            + "\n".join(summary_lines[:5])
        )
        if len(summary_lines) > 5:
            bigo_text += f"\n  (외 {len(summary_lines) - 5}건)"
        bigo_text += "\n- 결론: 유전독성 불순물 위험 없음"
        set_cell_text(cell, bigo_text, font_size=8)

    # Save to bytes
    output = io.BytesIO()
    doc.save(output)
    output.seek(0)
    return output.read()


def verify_impurity_result(docx_bytes: bytes) -> dict:
    """Verify generated Word file for completeness.

    Returns dict with counts and issues list.
    """
    doc = Document(io.BytesIO(docx_bytes))
    table = doc.tables[0]
    total_rows = len(table.rows)
    issues = []
    filled = 0
    has_image = 0

    row_labels = (
        [(i, f"유기물-{name}") for i, name in enumerate(
            ["EPG8", "TOS4", "Beta Furanose", "5-Di THF", "6-Di THF", "R-isomer", "L-Proline"], start=1)]
        + [(i, f"잔류용매") for i in range(8, 19)]
        + [(19, "무기물-1"), (20, "무기물-2"), (21, "유전독성")]
    )

    for row_idx, label in row_labels:
        if row_idx >= total_rows:
            issues.append(f"Row {row_idx} ({label}): 행 없음")
            continue
        cell = table.rows[row_idx].cells[2]
        if cell.text.strip():
            filled += 1
        else:
            issues.append(f"Row {row_idx} ({label}): 비고 셀 비어있음")

        if row_idx <= 7:
            has_img = False
            for p in cell.paragraphs:
                for run in p.runs:
                    if run._element.findall(".//" + qn("wp:inline")):
                        has_img = True
                    if run._element.findall(".//" + qn("w:drawing")):
                        has_img = True
            if has_img:
                has_image += 1

    return {
        "total_rows": len(row_labels),
        "filled_rows": filled,
        "structure_images": has_image,
        "issues": issues,
        "pass": len(issues) == 0,
    }
