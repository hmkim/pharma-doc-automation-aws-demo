"""
파이프라인 오케스트레이터
문서 분류 → 파싱 → XML 구조화 → XSD 검증 전체 흐름 통합
"""

import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

PROJECT_ROOT = Path(__file__).parent.parent
OUTPUT_DIR = PROJECT_ROOT / "data" / "output"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)


def process_document(
    file_path: str,
    schema_override: str = None,
    mode: str = "offline",
    model_name: str = None,
) -> dict:
    """
    전체 파이프라인 실행

    Args:
        file_path: 입력 문서 경로
        schema_override: 스키마 카테고리 수동 지정 (None이면 자동 감지)
        mode: "offline" (템플릿) 또는 "bedrock" (Claude API)
        model_name: Bedrock 모드일 때 사용할 모델명

    Returns:
        dict with classification, parsed, xml_content, validation, status, steps
    """
    from classifier import classify_document
    from parser import parse_document
    from structurer import (
        structure_document_offline,
        structure_document_with_retry,
    )
    from validator import validate_xml

    result = {
        "file_path": file_path,
        "file_name": Path(file_path).name,
        "classification": None,
        "parsed": None,
        "xml_content": None,
        "xml_output_path": None,
        "validation": None,
        "status": "processing",
        "steps": [],
        "mode": mode,
    }

    # Step 1: 분류
    t0 = time.time()
    try:
        classification = classify_document(file_path)
        if schema_override:
            classification["document_category"] = schema_override
            classification["schema_file"] = str(
                PROJECT_ROOT / "schemas" / f"{schema_override}.xsd"
            )
        result["classification"] = classification
        result["steps"].append({
            "step": "classify",
            "status": "success",
            "duration_ms": int((time.time() - t0) * 1000),
            "detail": f"{classification['document_category']} / {classification['language']}",
        })
    except Exception as e:
        result["steps"].append({"step": "classify", "status": "error", "error": str(e)})
        result["status"] = "failed"
        return result

    # Step 2: 파싱
    t0 = time.time()
    try:
        parsed = parse_document(file_path, classification["parser_type"])
        result["parsed"] = parsed
        result["steps"].append({
            "step": "parse",
            "status": "success",
            "duration_ms": int((time.time() - t0) * 1000),
            "detail": f"parser={classification['parser_type']}",
        })
    except Exception as e:
        result["steps"].append({"step": "parse", "status": "error", "error": str(e)})
        result["status"] = "failed"
        return result

    # Step 3: XML 구조화
    t0 = time.time()
    try:
        category = classification["document_category"]
        xsd_path = classification["schema_file"]

        if mode == "offline":
            struct_result = structure_document_offline(parsed, category)
        else:
            struct_result = structure_document_with_retry(
                parsed, xsd_path, category, model_name=model_name
            )

        result["xml_content"] = struct_result["xml_content"]
        result["steps"].append({
            "step": "structure",
            "status": "success",
            "duration_ms": int((time.time() - t0) * 1000),
            "detail": f"mode={struct_result['mode']}, retries={struct_result.get('retries', 0)}",
        })
    except Exception as e:
        result["steps"].append({"step": "structure", "status": "error", "error": str(e)})
        result["status"] = "failed"
        return result

    # Step 4: XSD 검증
    t0 = time.time()
    try:
        validation = validate_xml(result["xml_content"], xsd_path)
        result["validation"] = validation
        status = "success" if validation["is_valid"] else "validated_with_warnings"
        result["steps"].append({
            "step": "validate",
            "status": "success" if validation["is_valid"] else "warning",
            "duration_ms": int((time.time() - t0) * 1000),
            "detail": f"valid={validation['is_valid']}, errors={validation['error_count']}",
        })
    except Exception as e:
        result["steps"].append({"step": "validate", "status": "error", "error": str(e)})
        status = "validated_with_warnings"
        result["validation"] = {"is_valid": False, "errors": [{"message": str(e)}], "error_count": 1}

    # Step 5: 저장
    stem = Path(file_path).stem
    output_path = OUTPUT_DIR / f"{stem}.xml"
    with open(output_path, "w", encoding="utf-8") as f:
        f.write(result["xml_content"])
    result["xml_output_path"] = str(output_path)
    result["status"] = status

    return result


if __name__ == "__main__":
    import json

    input_dir = PROJECT_ROOT / "data" / "input"
    files = [
        "clinical_trial_report_01.pdf",
        "research_note_01.pdf",
        "quality_test_01.xlsx",
        "safety_report_01.docx",
    ]

    print("=== Pipeline E2E Test (offline mode) ===\n")
    for fname in files:
        fpath = str(input_dir / fname)
        if not Path(fpath).exists():
            print(f"SKIP: {fname} not found")
            continue
        r = process_document(fpath, mode="offline")
        valid = r["validation"]["is_valid"] if r["validation"] else False
        total_ms = sum(s.get("duration_ms", 0) for s in r["steps"])
        print(f"{fname}")
        print(f"  category: {r['classification']['document_category']}")
        print(f"  language: {r['classification']['language']}")
        print(f"  status:   {r['status']}")
        print(f"  valid:    {valid}")
        print(f"  time:     {total_ms}ms")
        for step in r["steps"]:
            print(f"    [{step['step']}] {step['status']} - {step.get('detail', step.get('error', ''))}")
        print()
