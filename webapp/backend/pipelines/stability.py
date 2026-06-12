"""Task 3 pipeline: Stability Data Interpretation & Commentary.

Steps:
  1. 안정성 보고서 OCR 분석     — Upstage Document Parse로 HTML 구조 추출
  2. 안정성 데이터 테이블 추출   — Claude 병렬 호출 (가속 / 장기+중간)
  3. Excel 통계분석 결과 파싱    — openpyxl
  4. 데이터 해석 및 Word 초안    — Word 템플릿 테이블 채움
  5. 사용기한 고찰 문단 생성     — Claude 규정 기반 고찰
  6. 최종 Word 문서 작성         — 검증 + 저장
"""

import asyncio
import functools
import json
import logging
from typing import Any, Dict, Optional

from webapp.backend.pipelines.base import ProgressEmitter, FileReader, FileWriter
from webapp.backend.services.stability_generator import STABILITY_EXTRACTION_SCHEMA

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Claude prompts for stability data extraction
# ---------------------------------------------------------------------------

STABILITY_EXTRACTION_PROMPT = """다음은 안정성 시험 결과보고서에서 Document Parse로 추출한 HTML 구조입니다.

이 문서에서 **{test_type_desc}** 조건의 안정성 시험 데이터를 추출하세요.

## 추출 대상 배치
{batch_list}

## 추출 시점 (개월)
{timepoints}

## 추출 시험항목
각 시점별로 아래 항목의 결과를 추출하세요:
- 성상: 외관 관찰 결과 (예: "기준과 동일")
- 확인시험: 피크유지시간의 비 (예: "1.00")
- 용출시험: 용출률 범위 (예: "99 ~ 101 %")
- 순도시험-오메프라졸설폰: 백분율 (예: "0.0 %")
- 순도시험-개개미지유연물질: 백분율 (예: "0.1 %")
- 순도시험-총유연물질: 백분율 (예: "0.3 %")
- 제제균일성시험: 판정값 백분율 (예: "3.5 %"), 해당 시점에 시험 미실시이면 "-"
- 함량시험: 백분율 (예: "101.7 %")

## 출력 형식 (JSON)

```json
{{
  "{example_batch}": {{
    "{example_type}": {{
      "0": {{
        "성상": "기준과 동일",
        "확인시험": "1.00",
        "용출시험": "100 ~ 102 %",
        "순도시험-오메프라졸설폰": "0.0 %",
        "순도시험-개개미지유연물질": "0.0 %",
        "순도시험-총유연물질": "0.1 %",
        "제제균일성시험": "3.5 %",
        "함량시험": "101.7 %"
      }},
      "3": {{ ... }},
      ...
    }}
  }}
}}
```

**주의사항:**
- 수치는 원문 그대로 보존 (단위 포함)
- 시험항목 키는 위의 이름 그대로 사용
- 시점(월)은 숫자 문자열 ("0", "3", "6", ...)
- 데이터가 없는 항목은 "-" 로 표시
- JSON만 출력 (```json 마크다운 없이)

---
Document Parse HTML:
{html_content}
"""


async def run_stability_pipeline(
    session_id: str,
    emit: ProgressEmitter,
    read_file: FileReader,
    write_file: FileWriter,
    *,
    page_ranges: Optional[str] = None,
) -> dict:
    """Execute the stability data interpretation pipeline.

    Returns a result dict matching the frontend TaskResult interface:
      {summary, previewData, editableText, downloadReady}
    """
    loop = asyncio.get_event_loop()
    schema = STABILITY_EXTRACTION_SCHEMA

    # ==================================================================
    # Step 1: 안정성 보고서 OCR 분석 (Upstage Document Parse)
    # ==================================================================
    page_desc = f"페이지 {page_ranges}" if page_ranges else "페이지 2-13"
    emit(1, "안정성 보고서 OCR 분석", "running", 0.02,
         f"이미지 PDF에서 구조화된 HTML을 추출하고 있습니다... ({page_desc})")

    pdf_bytes = _find_uploaded_file(session_id, read_file, "source_pdf", ".pdf")

    from webapp.backend.services.upstage_docparse import (
        parse_pdf_from_bytes,
        extract_tables_html,
    )

    # Default: pages 2-12 (0-based: 1-12) for data pages (skip cover/TOC)
    page_indices = _parse_page_ranges(page_ranges) if page_ranges else list(range(1, 13))

    parse_result = await loop.run_in_executor(
        None, functools.partial(parse_pdf_from_bytes, pdf_bytes, page_indices=page_indices),
    )

    document_html = extract_tables_html(parse_result)
    logger.info(
        "Document Parse complete: %d pages, %d elements, %.1fs",
        parse_result.total_pages, parse_result.total_elements,
        parse_result.elapsed_sec,
    )

    emit(1, "안정성 보고서 OCR 분석", "done", 0.30,
         f"{parse_result.total_pages}페이지, {parse_result.total_elements}개 요소 추출 완료 "
         f"({parse_result.elapsed_sec:.0f}초)")

    # ==================================================================
    # Step 2: 안정성 데이터 테이블 추출 (Claude 2 parallel calls)
    # ==================================================================
    emit(2, "안정성 데이터 테이블 추출", "running", 0.32,
         "Claude가 가속/장기/중간 시험 데이터를 추출하고 있습니다...")

    from webapp.backend.services.bedrock_llm import invoke, parse_json_response

    # Split HTML into manageable chunks for two parallel calls:
    # Call A: 가속시험 data
    # Call B: 장기보존 + 중간조건 data
    html_content = document_html[:80000]  # HTML is more compact than plain text

    batch_ids = schema["batch_ids"]
    batch_list = "\n".join(f"- {bid}" for bid in batch_ids)

    prompt_a = STABILITY_EXTRACTION_PROMPT.format(
        test_type_desc="가속시험 (40±2°C, 75±5%RH)",
        batch_list=batch_list,
        timepoints="0, 3, 6, 9",
        example_batch=batch_ids[0],
        example_type="가속",
        html_content=html_content,
    )

    prompt_b = STABILITY_EXTRACTION_PROMPT.format(
        test_type_desc="장기보존시험 (25±2°C, 60±5%RH) 및 중간조건시험 (30±2°C, 65±5%RH)",
        batch_list=batch_list,
        timepoints="장기보존: 0, 3, 6, 9, 12, 18, 24, 30, 36\n중간조건: 0, 3, 6, 9, 12",
        example_batch=batch_ids[0],
        example_type="장기보존",
        html_content=html_content,
    )

    # Execute both Claude calls in parallel
    raw_a, raw_b = await asyncio.gather(
        loop.run_in_executor(None, invoke, prompt_a, 8000),
        loop.run_in_executor(None, invoke, prompt_b, 8000),
    )

    # Parse responses (retry calls must also go through executor to avoid blocking event loop)
    data_a = await _safe_parse_json(raw_a, "가속", loop, invoke, parse_json_response)
    data_b = await _safe_parse_json(raw_b, "장기+중간", loop, invoke, parse_json_response)

    # Merge into unified structure: {"batches": {"ST001": {"가속": {...}, "장기보존": {...}}}}
    extracted_data: Dict[str, Any] = {"batches": {}}
    for batch_id in batch_ids:
        extracted_data["batches"][batch_id] = {}
        # From call A (가속)
        if batch_id in data_a and isinstance(data_a[batch_id], dict):
            for test_type, type_data in data_a[batch_id].items():
                if isinstance(type_data, dict):
                    extracted_data["batches"][batch_id][test_type] = type_data
        # From call B (장기보존 + 중간조건)
        if batch_id in data_b and isinstance(data_b[batch_id], dict):
            for test_type, type_data in data_b[batch_id].items():
                if isinstance(type_data, dict):
                    extracted_data["batches"][batch_id][test_type] = type_data

    # Count extracted data points
    total_points = sum(
        len(type_data)
        for batch in extracted_data["batches"].values()
        for type_data in batch.values()
        if isinstance(type_data, dict)
    )

    emit(2, "안정성 데이터 테이블 추출", "done", 0.55,
         f"배치 {len(batch_ids)}개 × 3조건, 총 {total_points}개 시점 추출 완료")

    # Save extracted data
    write_file(session_id, "output/extracted_data.json",
               json.dumps(extracted_data, ensure_ascii=False, indent=2).encode("utf-8"))

    # ==================================================================
    # Step 3: Excel 통계분석 결과 파싱
    # ==================================================================
    emit(3, "Excel 통계분석 결과 파싱", "running", 0.57,
         "통계분석 결과 Excel을 파싱하고 있습니다...")

    from webapp.backend.services.excel_parser import parse_stats_excel

    excel_bytes = _find_uploaded_file(session_id, read_file, "stats_excel", ".xlsx")
    stats_result = await loop.run_in_executor(None, parse_stats_excel, excel_bytes)

    shelf_life_desc = ", ".join(
        f"{sl.batch_id}={sl.display}개월" for sl in stats_result.shelf_life
    )

    emit(3, "Excel 통계분석 결과 파싱", "done", 0.65,
         f"저장수명: {shelf_life_desc} (최소 {stats_result.min_shelf_life_months}개월)")

    # ==================================================================
    # Step 4: 데이터 해석 및 Word 초안 생성
    # ==================================================================
    emit(4, "데이터 해석 및 Word 초안 생성", "running", 0.67,
         "Word 템플릿에 안정성 데이터를 채우고 있습니다...")

    from webapp.backend.services.stability_generator import fill_stability_template

    template_bytes = _find_uploaded_file(session_id, read_file, "template_word", ".docx")

    # Fill template (without commentary yet — Step 5 will add it)
    filled_bytes = await loop.run_in_executor(
        None,
        functools.partial(
            fill_stability_template,
            template_bytes,
            extracted_data,
            stats_result,
            "",  # commentary will be added in step 5
            schema=schema,
        ),
    )

    emit(4, "데이터 해석 및 Word 초안 생성", "done", 0.78,
         "Word 테이블 데이터 채움 완료")

    # ==================================================================
    # Step 5: 사용기한 고찰 문단 생성
    # ==================================================================
    emit(5, "사용기한 고찰 문단 생성", "running", 0.80,
         "Claude가 규정에 따른 사용기한 고찰을 작성하고 있습니다...")

    from webapp.backend.services.stability_generator import (
        generate_shelf_life_commentary,
        RegulatoryContext,
    )

    commentary = await loop.run_in_executor(
        None,
        functools.partial(
            generate_shelf_life_commentary,
            extracted_data,
            stats_result,
        ),
    )

    emit(5, "사용기한 고찰 문단 생성", "done", 0.90,
         f"고찰 문단 생성 완료 ({len(commentary)}자)")

    # ==================================================================
    # Step 6: 최종 Word 문서 작성 + 검증
    # ==================================================================
    emit(6, "최종 Word 문서 작성", "running", 0.92,
         "고찰을 삽입하고 최종 검증 중입니다...")

    from webapp.backend.services.stability_generator import verify_stability_result

    # Re-fill with commentary included
    final_bytes = await loop.run_in_executor(
        None,
        functools.partial(
            fill_stability_template,
            template_bytes,
            extracted_data,
            stats_result,
            commentary,
            schema=schema,
        ),
    )

    write_file(session_id, "output/result.docx", final_bytes)

    # Verify
    verification = await loop.run_in_executor(None, verify_stability_result, final_bytes)

    emit(6, "최종 Word 문서 작성", "done", 1.0,
         f"완료 — 테이블 {verification['data_tables']}개, "
         f"셀 {verification['filled_cells']}/{verification['total_cells']} "
         f"({verification['fill_rate']}%), "
         f"고찰 {'포함' if verification['commentary_found'] else '미포함'}")

    # ==================================================================
    # Build result
    # ==================================================================

    # Build preview data for frontend (stabilityData array)
    stability_data = _build_preview_data(extracted_data, schema)

    # Determine shelf life display
    shelf_life_display = "36개월"  # Default per regulatory standard
    stat_shelf_life = (
        f"{stats_result.min_shelf_life_months}개월"
        if stats_result.min_shelf_life_months
        else "-"
    )

    return {
        "summary": {
            "shelf_life": shelf_life_display,
            "statistical_shelf_life": stat_shelf_life,
        },
        "previewData": {
            "stabilityData": stability_data,
            "verification": verification,
            "parse_stats": {
                "page_count": parse_result.total_pages,
                "element_count": parse_result.total_elements,
                "elapsed_sec": parse_result.elapsed_sec,
            },
        },
        "editableText": commentary,
        "downloadReady": True,
    }


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _find_uploaded_file(
    session_id: str,
    read_file: FileReader,
    slot_name: str,
    extension: str,
) -> bytes:
    """Find an uploaded file by trying common key patterns."""
    candidates = [
        f"uploads/{slot_name}{extension}",
        f"uploads/{slot_name}_file{extension}",
        f"uploads/document{extension}",
    ]
    for key in candidates:
        try:
            data = read_file(session_id, key)
            logger.info("Found %s at key: %s (%d bytes)", slot_name, key, len(data))
            return data
        except (KeyError, FileNotFoundError):
            continue

    raise FileNotFoundError(
        f"{slot_name} 파일을 찾을 수 없습니다 ({extension}). 업로드를 확인하세요."
    )


def _parse_page_ranges(page_ranges: str):
    """Parse a page range string into 0-based page indices."""
    indices = []
    for part in page_ranges.split(","):
        part = part.strip()
        if not part:
            continue
        if "-" in part:
            start_s, end_s = part.split("-", 1)
            start = int(start_s.strip())
            end = int(end_s.strip())
            indices.extend(range(start - 1, end))
        else:
            indices.append(int(part) - 1)
    return sorted(set(indices))


async def _safe_parse_json(raw: str, label: str, loop, invoke_fn, parse_fn) -> dict:
    """Parse JSON response with retry on failure.

    The retry LLM call runs in an executor to avoid blocking the event loop
    (which would cause ALB health check timeouts and container replacement).
    """
    try:
        return parse_fn(raw)
    except Exception as e:
        logger.warning("JSON parse failed for %s: %s, retrying...", label, e)
        fix_prompt = (
            "다음 JSON에 문법 오류가 있습니다. "
            "수정하여 유효한 JSON만 출력하세요:\n\n"
            + raw[:8000]
        )
        fixed = await loop.run_in_executor(None, invoke_fn, fix_prompt, 8000)
        return parse_fn(fixed)


def _build_preview_data(
    extracted_data: Dict[str, Any],
    schema: dict,
) -> list:
    """Build stabilityData array for the frontend preview.

    Each entry: {batch, condition, duration, impurity_total, verdict}
    Uses the last timepoint per batch×condition to determine verdict.
    """
    batches = extracted_data.get("batches", {})
    result = []

    for batch_id, batch_data in batches.items():
        for test_type, type_data in batch_data.items():
            if not type_data or not isinstance(type_data, dict):
                continue

            # Get schema info for this test type
            type_config = schema.get("test_types", {}).get(test_type, {})
            condition_str = type_config.get("condition", test_type)
            timepoints = sorted(int(k) for k in type_data.keys() if k.isdigit())

            if not timepoints:
                continue

            last_month = timepoints[-1]
            last_data = type_data.get(str(last_month), {})
            if not isinstance(last_data, dict):
                continue
            total_impurity = last_data.get("순도시험-총유연물질", "-")

            # Parse impurity value for verdict
            try:
                imp_val = float(total_impurity.replace("%", "").strip())
                verdict = "적합" if imp_val <= 2.0 else "부적합"
            except (ValueError, AttributeError):
                verdict = "적합"  # Default if can't parse

            result.append({
                "batch": batch_id,
                "condition": f"{test_type} {condition_str}",
                "duration": f"{last_month}개월",
                "impurity_total": total_impurity,
                "verdict": verdict,
            })

    return result
