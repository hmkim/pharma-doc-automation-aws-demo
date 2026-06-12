"""Stability data Word template filler, commentary generator, and verifier.

Fills empty tables in a Word template with stability test data extracted
by the pipeline, generates regulatory commentary via Claude, and verifies
the completed document.

Design principles:
  - Dynamic table discovery (match by batch ID in header, not table index)
  - Schema-parameterized (test items, timepoints driven by config dict)
  - Regulatory context as a data class (easily swapped for different guidelines)

Usage:
    from webapp.backend.services.stability_generator import (
        fill_stability_template,
        generate_shelf_life_commentary,
        verify_stability_result,
        rewrite_commentary_paragraph,
    )
"""

import io
import logging
import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

from docx import Document
from docx.oxml.ns import qn

from webapp.backend.services.excel_parser import ExcelStatsResult

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Schema & regulatory context (parameterized for extensibility)
# ---------------------------------------------------------------------------

STABILITY_EXTRACTION_SCHEMA = {
    "test_types": {
        "가속": {
            "condition": "40±2°C, 75±5%RH",
            "timepoints_months": [0, 3, 6, 9],
        },
        "장기보존": {
            "condition": "25±2°C, 60±5%RH",
            "timepoints_months": [0, 3, 6, 9, 12, 18, 24, 30, 36],
        },
        "중간조건": {
            "condition": "30±2°C, 65±5%RH",
            "timepoints_months": [0, 3, 6, 9, 12],
        },
    },
    "test_items": [
        "성상",
        "확인시험",
        "용출시험",
        "순도시험-오메프라졸설폰",
        "순도시험-개개미지유연물질",
        "순도시험-총유연물질",
        "제제균일성시험",
        "함량시험",
    ],
    "batch_ids": ["ST001", "ST002", "A19001"],
}

# Maps test item keys used in extracted_data → Word row match patterns
TEST_ITEM_PATTERNS = {
    "성상": ["성상"],
    "확인시험": ["확인시험", "확인"],
    "용출시험": ["용출시험", "용출"],
    "순도시험-오메프라졸설폰": ["오메프라졸설폰", "설폰", "sulfone"],
    "순도시험-개개미지유연물질": ["개개미지", "개개유연", "개개 미지"],
    "순도시험-총유연물질": ["총 유연", "총유연"],
    "제제균일성시험": ["제제균일성", "균일성"],
    "함량시험": ["함량시험", "함량"],
}


@dataclass
class RegulatoryContext:
    """Regulatory framework for commentary generation."""
    guideline_ref: str = "식약처 고시 제2019-132호"
    article_ref: str = "제5조(사용기간등 설정기준) 2항"
    statistical_method: str = "ICH Q1E 통계분석 (선형회귀)"
    total_impurity_limit: float = 2.0  # % limit for 총 유연물질


DEFAULT_REGULATORY_CONTEXT = RegulatoryContext()


# ---------------------------------------------------------------------------
# Table discovery and filling
# ---------------------------------------------------------------------------

def _discover_data_tables(doc: Document) -> List[Tuple[int, str, str]]:
    """Discover data tables and their batch/test-type associations.

    Scans table headers for "Batch No. XXXX" pattern and determines
    test type by column count:
      - 6 cols  → 가속 (개시, 3, 6, 9개월)
      - 11 cols → 장기보존 (개시 through 36개월)
      - 7 cols  → 중간조건 (개시 through 12개월)

    Returns:
        List of (table_index, batch_id, test_type) tuples.
    """
    results = []
    for idx, tbl in enumerate(doc.tables):
        if len(tbl.rows) < 3:
            continue

        # Check first row for "Batch No." pattern
        header_text = tbl.rows[0].cells[0].text.strip()
        match = re.search(r"Batch No\.\s*([A-Z0-9]+)", header_text)
        if not match:
            continue

        batch_id = match.group(1)

        # Check if this table has empty data cells (skip pre-filled Table 7)
        data_cell = tbl.rows[2].cells[2].text.strip() if len(tbl.rows[2].cells) > 2 else ""
        if data_cell and data_cell != "":
            # This table has pre-filled data — skip unless empty
            # Check a few more cells to be sure
            all_filled = all(
                tbl.rows[r].cells[c].text.strip() != ""
                for r in range(2, min(4, len(tbl.rows)))
                for c in range(2, min(4, len(tbl.rows[r].cells)))
            )
            if all_filled:
                logger.info("Skipping pre-filled table %d (batch %s)", idx, batch_id)
                continue

        # Determine test type by column count
        num_cols = len(tbl.rows[1].cells) if len(tbl.rows) > 1 else 0
        if num_cols <= 6:
            test_type = "가속"
        elif num_cols >= 10:
            test_type = "장기보존"
        else:
            test_type = "중간조건"

        results.append((idx, batch_id, test_type))
        logger.info("Discovered table %d: batch=%s, type=%s, cols=%d",
                     idx, batch_id, test_type, num_cols)

    return results


def _parse_timepoint_columns(header_row) -> Dict[int, int]:
    """Parse the header row to map column index → month number.

    Returns:
        Dict mapping column index (0-based) to month number.
        E.g. {2: 0, 3: 3, 4: 6, 5: 9} for 가속 table.
    """
    month_map = {}
    for ci, cell in enumerate(header_row.cells):
        text = cell.text.strip()
        if text == "개시":
            month_map[ci] = 0
        else:
            m = re.match(r"(\d+)\s*개월", text)
            if m:
                month_map[ci] = int(m.group(1))
    return month_map


def _match_test_item(row_label: str, criteria_text: str = "") -> Optional[str]:
    """Match a Word table row label to a test item key.

    For rows where cell[0] is ambiguous (e.g. multiple "순도시험" rows),
    the criteria_text (cell[1]) is used for disambiguation.
    """
    combined = (row_label + " " + criteria_text).replace("\n", "").replace(" ", "").strip()
    label_clean = row_label.replace("\n", "").replace(" ", "").strip()

    # For 순도시험, must use criteria to disambiguate
    if "순도" in label_clean:
        for item_key in ["순도시험-오메프라졸설폰", "순도시험-개개미지유연물질", "순도시험-총유연물질"]:
            for pat in TEST_ITEM_PATTERNS[item_key]:
                if pat.replace(" ", "") in combined:
                    return item_key
        return None

    # For non-순도 items, match on label only
    for item_key, patterns in TEST_ITEM_PATTERNS.items():
        if "순도" in item_key:
            continue
        for pat in patterns:
            if pat.replace(" ", "") in label_clean:
                return item_key
    return None


def fill_stability_template(
    template_bytes: bytes,
    extracted_data: Dict[str, Any],
    stats_result: Optional[ExcelStatsResult],
    commentary_text: str,
    *,
    schema: Optional[Dict] = None,
) -> bytes:
    """Fill a Word template with stability data.

    Args:
        template_bytes: Raw .docx bytes of the template.
        extracted_data: JSON data from Claude extraction.
            Structure: {"batches": {"ST001": {"가속": {"0": {...}, "3": {...}}}}}
        stats_result: Parsed Excel statistics (optional).
        commentary_text: Generated commentary paragraph text.
        schema: Override the default extraction schema.

    Returns:
        Filled .docx file as bytes.
    """
    doc = Document(io.BytesIO(template_bytes))
    _schema = schema or STABILITY_EXTRACTION_SCHEMA

    batches = extracted_data.get("batches", {})
    tables_found = _discover_data_tables(doc)

    filled_count = 0

    for tbl_idx, batch_id, test_type in tables_found:
        tbl = doc.tables[tbl_idx]

        # Get data for this batch and test type
        batch_data = batches.get(batch_id, {})
        type_data = batch_data.get(test_type, {})

        if not type_data or not isinstance(type_data, dict):
            logger.warning("No data (or non-dict) for batch=%s type=%s: %s",
                           batch_id, test_type, type(type_data).__name__)
            continue

        # Parse timepoint columns from header row (row 1)
        if len(tbl.rows) < 2:
            continue
        month_map = _parse_timepoint_columns(tbl.rows[1])

        # Fill each data row (rows 2-9)
        for ri in range(2, len(tbl.rows)):
            row = tbl.rows[ri]
            row_label = row.cells[0].text.strip() if row.cells else ""
            criteria_text = row.cells[1].text.strip() if len(row.cells) > 1 else ""
            item_key = _match_test_item(row_label, criteria_text)

            if item_key is None:
                logger.debug("Could not match row label: %r", row_label)
                continue

            for ci, month in month_map.items():
                if ci >= len(row.cells):
                    continue

                cell = row.cells[ci]
                # Only fill empty cells
                if cell.text.strip():
                    continue

                month_key = str(month)
                month_data = type_data.get(month_key, {})
                if not isinstance(month_data, dict):
                    # Claude sometimes returns a flat value instead of a dict
                    continue
                value = month_data.get(item_key, "")

                if value:
                    # Preserve existing paragraph formatting
                    if cell.paragraphs:
                        cell.paragraphs[0].text = str(value)
                    else:
                        cell.text = str(value)
                    filled_count += 1

    logger.info("Filled %d cells across %d tables", filled_count, len(tables_found))

    # Insert commentary paragraph
    if commentary_text:
        _insert_commentary(doc, commentary_text)

    # Save to bytes
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def _insert_commentary(doc: Document, commentary_text: str) -> bool:
    """Insert commentary text after the '사용기간' heading.

    Searches body children for a paragraph containing '사용기간',
    then writes to the next empty paragraph.
    """
    body = doc.element.body
    children = list(body)

    found_heading = False
    for i, child in enumerate(children):
        if not child.tag.endswith("}p"):
            continue

        full_text = "".join(node.text or "" for node in child.iter() if node.text)
        if "사용기간" in full_text and not found_heading:
            found_heading = True
            continue

        if found_heading and child.tag.endswith("}p"):
            text = "".join(node.text or "" for node in child.iter() if node.text).strip()
            if not text:
                # Found empty paragraph after heading — insert here
                _set_paragraph_text(child, commentary_text)
                logger.info("Inserted commentary at body child[%d]", i)
                return True

    logger.warning("Could not find commentary insertion point")
    return False


def _set_paragraph_text(para_element, text: str):
    """Set the text of an existing paragraph XML element, preserving the first run's formatting."""
    # Find existing runs
    runs = para_element.findall(qn("w:r"))
    if runs:
        # Reuse first run's formatting, clear all runs
        first_run = runs[0]
        rpr = first_run.find(qn("w:rPr"))

        # Remove all existing runs
        for r in runs:
            para_element.remove(r)

        # Create new run with text
        from lxml import etree
        new_run = etree.SubElement(para_element, qn("w:r"))
        if rpr is not None:
            new_run.insert(0, rpr)
        t = etree.SubElement(new_run, qn("w:t"))
        t.text = text
        t.set(qn("xml:space"), "preserve")
    else:
        # No existing runs — create from scratch
        from lxml import etree
        new_run = etree.SubElement(para_element, qn("w:r"))
        t = etree.SubElement(new_run, qn("w:t"))
        t.text = text
        t.set(qn("xml:space"), "preserve")


# ---------------------------------------------------------------------------
# Commentary generation
# ---------------------------------------------------------------------------

COMMENTARY_PROMPT = """당신은 제약 품질 관리 전문가입니다. 안정성 시험 데이터와 통계분석 결과를 바탕으로
식약처 규정에 따른 사용기한 고찰 문단을 작성하세요.

## 규정 정보
- 근거 규정: {guideline_ref}
- 관련 조항: {article_ref}
- 통계 방법: {statistical_method}

## 안정성 시험 결과 요약

### 가속시험 (40±2°C, 75±5%RH)
{accelerated_summary}

### 장기보존시험 (25±2°C, 60±5%RH)
{longterm_summary}

### 중간조건시험 (30±2°C, 65±5%RH)
{intermediate_summary}

## 통계분석 결과 (ICH Q1E)
{stats_summary}

## 작성 지침
1. 200-400자 한국어 문단으로 작성
2. 가속시험 결과 → 장기보존시험 결과 → 통계분석 결과 → 사용기한 결론 순으로 구성
3. "상기 안정성시험 결과..." 또는 "이상의 시험결과에 근거하여..." 로 시작
4. 총 유연물질 기준({impurity_limit}% 이하) 충족 여부 명시
5. 통계적 저장수명과 실제 사용기한의 관계 설명
6. 최종 사용기한 결론 문장으로 마무리
7. 규정 번호를 본문에 포함

**중요**: 규정 양식에 맞는 격식체로 작성하세요. JSON이 아닌 순수 텍스트만 출력하세요.
"""


def generate_shelf_life_commentary(
    extracted_data: Dict[str, Any],
    stats_result: Optional[ExcelStatsResult],
    regulatory_ctx: Optional[RegulatoryContext] = None,
) -> str:
    """Generate regulatory commentary text using Claude.

    Args:
        extracted_data: Full stability data.
        stats_result: Excel statistics result.
        regulatory_ctx: Regulatory context for commentary.

    Returns:
        Commentary text string.
    """
    ctx = regulatory_ctx or DEFAULT_REGULATORY_CONTEXT

    # Build summaries from extracted data
    batches = extracted_data.get("batches", {})

    def _summarize_type(test_type: str) -> str:
        lines = []
        for batch_id, batch_data in batches.items():
            type_data = batch_data.get(test_type, {})
            if not type_data or not isinstance(type_data, dict):
                continue
            # Get last timepoint's total impurity
            months = sorted(int(k) for k in type_data.keys() if k.isdigit())
            if months:
                last = str(months[-1])
                last_data = type_data.get(last, {})
                if isinstance(last_data, dict):
                    total = last_data.get("순도시험-총유연물질", "-")
                else:
                    total = str(last_data)
                lines.append(f"  배치 {batch_id}: {months[-1]}개월 시점 총 유연물질 = {total}")
        return "\n".join(lines) if lines else "  데이터 없음"

    # Stats summary
    stats_lines = []
    if stats_result:
        for sl in stats_result.shelf_life:
            if sl.months is not None:
                stats_lines.append(f"  배치 {sl.batch_id}: 통계적 저장수명 {sl.months}개월")
            else:
                stats_lines.append(f"  배치 {sl.batch_id}: {sl.display}")
        if stats_result.min_shelf_life_months:
            stats_lines.append(f"  최소 통계적 저장수명: {stats_result.min_shelf_life_months}개월")

    prompt = COMMENTARY_PROMPT.format(
        guideline_ref=ctx.guideline_ref,
        article_ref=ctx.article_ref,
        statistical_method=ctx.statistical_method,
        accelerated_summary=_summarize_type("가속"),
        longterm_summary=_summarize_type("장기보존"),
        intermediate_summary=_summarize_type("중간조건"),
        stats_summary="\n".join(stats_lines) if stats_lines else "  통계분석 데이터 없음",
        impurity_limit=ctx.total_impurity_limit,
    )

    from webapp.backend.services.bedrock_llm import invoke
    commentary = invoke(prompt, max_tokens=1000)

    # Strip any markdown formatting
    commentary = commentary.strip()
    if commentary.startswith('"') and commentary.endswith('"'):
        commentary = commentary[1:-1]

    logger.info("Generated commentary: %d chars", len(commentary))
    return commentary


# ---------------------------------------------------------------------------
# Verification
# ---------------------------------------------------------------------------

def verify_stability_result(docx_bytes: bytes) -> Dict[str, Any]:
    """Verify a completed stability document.

    Returns:
        Dict with verification metrics.
    """
    doc = Document(io.BytesIO(docx_bytes))

    filled_cells = 0
    empty_cells = 0
    total_data_tables = 0

    tables_found = _discover_data_tables(doc)
    # Since discover skips pre-filled, we need to also count pre-filled
    # Actually for verification, count ALL Batch No. tables
    for idx, tbl in enumerate(doc.tables):
        if len(tbl.rows) < 3:
            continue
        header_text = tbl.rows[0].cells[0].text.strip()
        if "Batch No." not in header_text:
            continue

        total_data_tables += 1
        for ri in range(2, len(tbl.rows)):
            for ci in range(2, len(tbl.rows[ri].cells)):
                text = tbl.rows[ri].cells[ci].text.strip()
                if text:
                    filled_cells += 1
                else:
                    empty_cells += 1

    # Check commentary
    commentary_found = False
    body = doc.element.body
    found_heading = False
    for child in body:
        if not child.tag.endswith("}p"):
            continue
        full_text = "".join(node.text or "" for node in child.iter() if node.text)
        if "사용기간" in full_text:
            found_heading = True
            continue
        if found_heading:
            text = full_text.strip()
            if text and len(text) > 50:
                commentary_found = True
                break

    total_expected = filled_cells + empty_cells
    result = {
        "data_tables": total_data_tables,
        "filled_cells": filled_cells,
        "empty_cells": empty_cells,
        "total_cells": total_expected,
        "fill_rate": round(filled_cells / total_expected * 100, 1) if total_expected > 0 else 0,
        "commentary_found": commentary_found,
        "pass": empty_cells == 0 and commentary_found,
    }

    logger.info(
        "Verification: %d/%d cells filled (%.1f%%), commentary=%s, pass=%s",
        filled_cells, total_expected, result["fill_rate"],
        commentary_found, result["pass"],
    )
    return result


# ---------------------------------------------------------------------------
# Commentary rewrite (for PUT endpoint)
# ---------------------------------------------------------------------------

def rewrite_commentary_paragraph(docx_bytes: bytes, new_commentary: str) -> bytes:
    """Replace the commentary paragraph in a completed Word document.

    Args:
        docx_bytes: The current .docx file bytes.
        new_commentary: New commentary text.

    Returns:
        Updated .docx file bytes.
    """
    doc = Document(io.BytesIO(docx_bytes))

    body = doc.element.body
    found_heading = False
    replaced = False

    for child in body:
        if not child.tag.endswith("}p"):
            continue

        full_text = "".join(node.text or "" for node in child.iter() if node.text)
        if "사용기간" in full_text and not found_heading:
            found_heading = True
            continue

        if found_heading and not replaced:
            text = full_text.strip()
            # Find the first non-empty paragraph after the heading (existing commentary)
            # or the first empty paragraph
            if text and len(text) > 20:
                _set_paragraph_text(child, new_commentary)
                replaced = True
                break
            elif not text:
                _set_paragraph_text(child, new_commentary)
                replaced = True
                break

    if not replaced:
        logger.warning("Could not find commentary paragraph to replace")

    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()
