"""Task 2 pipeline: Process Flow Diagram generation.

Steps:
  1. 공정 보고서 문서 파싱     — Upstage Document Parse로 HTML 구조 추출
  2. 참조 문서 분석             — python-docx로 Word 템플릿 구조 파악
  3. 공정 파라미터 추출 (AI)    — Claude로 HTML에서 파라미터 JSON 추출
  4. 데이터 매핑               — 참조 구조 + 추출 파라미터 결합
  5. 제조공정도 생성           — Mermaid 다이어그램 + Word 문서 생성
"""

import asyncio
import json
import logging
from typing import List, Optional

from webapp.backend.pipelines.base import ProgressEmitter, FileReader, FileWriter

logger = logging.getLogger(__name__)

# --- Claude prompt for process parameter extraction (HTML-aware) ---

PROCESS_EXTRACTION_PROMPT = """다음은 공정 밸리데이션 보고서(Process Validation Protocol)에서 Document Parse로 추출한 HTML 구조입니다.

이 문서에서 제조공정 관련 정보를 모두 추출하세요.

## 추출 대상

1. **제품 정보**: 제품명, 문서번호, 배치크기
2. **원료 목록**: 각 원료의 구분(주성분/첨가제), 이름, 규격코드, 규격(KP/JP 등), 허가량(/Tab.), 사용량(/Batch)
3. **공정 단계**: 각 공정의 이름, 장비명, 공정 파라미터(RPM, 시간, 온도 등), 투입원료, 산출물, 관리항목(IPC)

## HTML 구조 특징

- `<table>` 태그: 공정 흐름도, 원료 목록, 파라미터 상세 등이 포함
- `<caption>`, `<heading1>` 태그: 섹션 구분
- 테이블 내 긴 텍스트: 공정 흐름도의 경우 모든 공정 단계가 하나의 셀에 순차적으로 나열됨
- rowspan/colspan: 원료 테이블의 구조

## 출력 형식 (JSON)

```json
{{
  "product_name": "제품명",
  "document_number": "PV-XXX-XX",
  "batch_size": "200,000 Tab",
  "materials": [
    {{
      "category": "주성분",
      "name": "원료명",
      "code": "51000256",
      "spec": "KP",
      "amount_per_tab": "600.0 mg",
      "amount_per_batch": "120,000 g"
    }}
  ],
  "steps": [
    {{
      "name": "혼합-①",
      "equipment": "High Speed Mixer (PTMX16)",
      "parameters": {{
        "Agitator": "120 rpm",
        "Chopper": "1,000 rpm",
        "혼합시간": "5분"
      }},
      "materials_in": ["티옥트산: 120,000g", "저치환HPC: 31,400g"],
      "materials_out": "혼합물",
      "controls": ["IPC: 혼합균일성"],
      "loop_group": "1"
    }}
  ]
}}
```

## 공정 단계 추출 세부 지침

- 공정 흐름도 표에서 각 공정을 분리하여 추출하세요
- 같은 공정이 반복되면 (예: 혼합(1), 혼합(2)) `loop_group` 필드에 같은 그룹번호를 부여하세요
- "N회반복"이라는 표현이 있으면 해당 반복 범위의 공정들에 같은 `loop_group` 번호를 부여하세요
- 공정 조건 상세 테이블이 별도로 있으면 해당 파라미터도 반드시 포함하세요
- 코팅 공정의 경우 세부 단계(예열, 분무, 건조 등)는 하위 파라미터로 포함하세요

**주의사항:**
- 수치는 원문 그대로 보존하세요 (단위 포함)
- 공정 순서대로 나열하세요
- 파라미터가 없는 공정도 포함하세요
- JSON만 출력하세요 (```json 마크다운 없이)

---
Document Parse HTML:
{html_content}
"""

# Reference document analysis prompt (optional, when reference provides structure)
REFERENCE_MERGE_PROMPT = """다음은 두 가지 정보를 결합하여 최종 제조공정 데이터를 완성하는 작업입니다.

## 1. OCR에서 추출한 공정 파라미터 (JSON)
{extracted_json}

## 2. 참조 문서의 공정 흐름도 구조
공정 단계: {template_steps}

## 작업
- 두 정보를 결합하여 완성된 공정 데이터 JSON을 출력하세요
- 참조 문서의 공정 단계명을 기준으로 파라미터를 매핑하세요
- 누락된 정보가 있으면 OCR 데이터 기준으로 보완하세요
- JSON만 출력하세요 (동일한 형식 유지)
"""


async def run_process_flow_pipeline(
    session_id: str,
    emit: ProgressEmitter,
    read_file: FileReader,
    write_file: FileWriter,
    *,
    page_ranges: Optional[str] = None,
) -> dict:
    """Execute the process flow diagram pipeline.

    Args:
        page_ranges: Optional page range string (e.g. "7-12" or "1-5,7-12").
                     If None, all pages are processed.

    Returns a result dict matching the frontend TaskResult interface:
      {summary, previewData, downloadReady}
    """
    loop = asyncio.get_event_loop()

    # Parse page_ranges into 0-based indices
    page_indices = _parse_page_ranges(page_ranges) if page_ranges else None

    # ==================================================================
    # Step 1: 공정 보고서 문서 파싱 (Upstage Document Parse)
    # ==================================================================
    page_desc = f"페이지 {page_ranges}" if page_ranges else "전체 페이지"
    emit(1, "공정 보고서 문서 파싱", "running", 0.02,
         f"이미지 PDF에서 구조화된 HTML을 추출하고 있습니다... ({page_desc})")

    pdf_bytes = _find_uploaded_file(session_id, read_file, "source_pdf", ".pdf")

    from webapp.backend.services.upstage_docparse import (
        parse_pdf_from_bytes,
        extract_tables_html,
    )

    import functools
    parse_result = await loop.run_in_executor(
        None, functools.partial(parse_pdf_from_bytes, pdf_bytes, page_indices=page_indices),
    )

    document_html = extract_tables_html(parse_result)
    logger.info(
        "Document Parse complete: %d pages, %d elements, %.1fs",
        parse_result.total_pages, parse_result.total_elements,
        parse_result.elapsed_sec,
    )

    emit(1, "공정 보고서 문서 파싱", "done", 0.30,
         f"{parse_result.total_pages}페이지, {parse_result.total_elements}개 요소 추출 완료 "
         f"({parse_result.elapsed_sec:.0f}초)")

    # ==================================================================
    # Step 2: 참조 문서 분석 (Word)
    # ==================================================================
    emit(2, "참조 문서 분석", "running", 0.32,
         "참조 Word 문서의 공정흐름도 구조를 분석하고 있습니다...")

    template_structure = None
    try:
        ref_bytes = _find_uploaded_file(
            session_id, read_file, "reference_word", ".docx",
        )
        from webapp.backend.services.word_parser import (
            parse_word_from_bytes,
            extract_process_template,
        )
        doc_info = await loop.run_in_executor(None, parse_word_from_bytes, ref_bytes)
        template_structure = extract_process_template(doc_info)
        step_names = [s["name"] for s in template_structure.get("steps", [])]
        logger.info("Reference doc: %d steps, fields=%s",
                     len(step_names), template_structure.get("parameter_fields"))
        emit(2, "참조 문서 분석", "done", 0.38,
             f"공정 {len(step_names)}단계 구조 파악 완료: {', '.join(step_names)}")
    except (KeyError, FileNotFoundError):
        logger.info("No reference Word document uploaded, skipping Step 2")
        emit(2, "참조 문서 분석", "done", 0.38,
             "참조 문서 미업로드 — Document Parse 데이터만으로 진행")

    # ==================================================================
    # Step 3: 공정 파라미터 추출 (AI)
    # ==================================================================
    emit(3, "공정 파라미터 추출 (AI)", "running", 0.40,
         "Claude가 HTML에서 공정 파라미터를 추출하고 있습니다...")

    from webapp.backend.services.bedrock_llm import invoke, parse_json_response

    prompt = PROCESS_EXTRACTION_PROMPT.format(
        html_content=document_html[:50000]  # HTML is more compact than plain text
    )

    raw_response = await loop.run_in_executor(None, invoke, prompt, 8000)

    try:
        process_data = parse_json_response(raw_response)
    except Exception as e:
        logger.warning("JSON parse failed, retrying with fix prompt: %s", e)
        fix_prompt = (
            "다음 JSON에 문법 오류가 있습니다. "
            "수정하여 유효한 JSON만 출력하세요:\n\n"
            + raw_response[:8000]
        )
        fixed = await loop.run_in_executor(None, invoke, fix_prompt, 8000)
        process_data = parse_json_response(fixed)

    steps = process_data.get("steps", [])
    materials = process_data.get("materials", [])

    emit(3, "공정 파라미터 추출 (AI)", "done", 0.60,
         f"공정 {len(steps)}단계, 원료 {len(materials)}종 추출 완료")

    # ==================================================================
    # Step 4: 데이터 매핑 (참조 문서 + 추출 데이터 결합)
    # ==================================================================
    emit(4, "데이터 매핑", "running", 0.62,
         "추출 데이터와 참조 구조를 결합하고 있습니다...")

    if template_structure and template_structure.get("steps"):
        # Use Claude to merge reference structure with extracted parameters
        merge_prompt = REFERENCE_MERGE_PROMPT.format(
            extracted_json=json.dumps(process_data, ensure_ascii=False, indent=2)[:15000],
            template_steps=json.dumps(
                template_structure["steps"], ensure_ascii=False
            ),
        )
        merged_response = await loop.run_in_executor(None, invoke, merge_prompt, 8000)
        try:
            process_data = parse_json_response(merged_response)
            steps = process_data.get("steps", [])
            materials = process_data.get("materials", [])
            logger.info("Merged with reference: %d steps", len(steps))
        except Exception as e:
            logger.warning("Merge failed, using Document Parse-only data: %s", e)

    emit(4, "데이터 매핑", "done", 0.72,
         f"최종 공정 {len(steps)}단계 매핑 완료")

    # ==================================================================
    # Step 5: 제조공정도 생성 (Mermaid + Word)
    # ==================================================================
    emit(5, "제조공정도 생성", "running", 0.75,
         "Mermaid 다이어그램 및 Word 문서를 생성하고 있습니다...")

    # Generate Mermaid diagram
    from webapp.backend.services.mermaid_generator import (
        generate_mermaid,
        verify_mermaid,
    )

    mermaid_text = generate_mermaid(process_data)
    mermaid_verification = verify_mermaid(mermaid_text)
    logger.info(
        "Mermaid generated: %d nodes, %d arrows, subgraphs=%s, valid=%s",
        mermaid_verification["node_count"],
        mermaid_verification["arrow_count"],
        mermaid_verification["has_subgraphs"],
        mermaid_verification["valid"],
    )

    # Save Mermaid text file
    write_file(session_id, "output/result.mmd", mermaid_text.encode("utf-8"))

    # Generate Word document (kept for backwards compatibility)
    from webapp.backend.services.flow_generator import (
        generate_process_flow,
        verify_process_flow,
    )

    docx_bytes = await loop.run_in_executor(
        None, generate_process_flow, process_data,
    )
    write_file(session_id, "output/result.docx", docx_bytes)

    # Verify Word
    word_verification = await loop.run_in_executor(None, verify_process_flow, docx_bytes)

    emit(5, "제조공정도 생성", "done", 1.0,
         f"완료 — Mermaid 노드 {mermaid_verification['node_count']}개, "
         f"Word 테이블 {word_verification['table_count']}개")

    # ==================================================================
    # Build result
    # ==================================================================
    summary = {
        "공정 단계": f"{len(steps)}개",
        "원료 목록": f"{len(materials)}종",
        "Document Parse": f"{parse_result.total_pages}p / {parse_result.total_elements}요소",
        "소요시간": f"{parse_result.elapsed_sec:.0f}초",
    }

    if mermaid_verification["issues"]:
        summary["Mermaid 경고"] = f"{len(mermaid_verification['issues'])}건"
    if word_verification["issues"]:
        summary["Word 경고"] = f"{len(word_verification['issues'])}건"

    return {
        "summary": summary,
        "previewData": {
            "process_data": process_data,
            "mermaid_diagram": mermaid_text,
            "parse_stats": {
                "page_count": parse_result.total_pages,
                "element_count": parse_result.total_elements,
                "elapsed_sec": parse_result.elapsed_sec,
            },
            "template_structure": template_structure,
            "verification": word_verification,
            "mermaid_verification": mermaid_verification,
        },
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
    """Find an uploaded file by trying common key patterns.

    The frontend may upload files with different key conventions:
      uploads/{slot_name}{ext}, uploads/{slot_name}.pdf, uploads/document.pdf
    """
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


def _parse_page_ranges(page_ranges: str) -> List[int]:
    """Parse a page range string into 0-based page indices.

    Examples:
        "7-12"       -> [6, 7, 8, 9, 10, 11]
        "1-5,7-12"   -> [0, 1, 2, 3, 4, 6, 7, 8, 9, 10, 11]
        "3"          -> [2]
        "1,3,5"      -> [0, 2, 4]
    """
    indices: List[int] = []
    for part in page_ranges.split(","):
        part = part.strip()
        if not part:
            continue
        if "-" in part:
            start_s, end_s = part.split("-", 1)
            start = int(start_s.strip())
            end = int(end_s.strip())
            indices.extend(range(start - 1, end))  # convert to 0-based
        else:
            indices.append(int(part) - 1)  # convert to 0-based
    return sorted(set(indices))
