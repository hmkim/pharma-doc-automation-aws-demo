"""
시나리오 2 전체 기능/조합 검증 테스트
모든 샘플 파일 × 모드 × 스키마 조합을 테스트
"""

import sys
import time
import json
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from pipeline import process_document
from classifier import classify_document
from parser import parse_document
from validator import validate_xml
from structurer import AVAILABLE_MODELS, DEFAULT_MODEL

PROJECT_ROOT = Path(__file__).parent.parent
INPUT_DIR = PROJECT_ROOT / "data" / "input"
SCHEMA_DIR = PROJECT_ROOT / "schemas"


def get_schema_path(category):
    return str(SCHEMA_DIR / f"{category}.xsd")

# --- 테스트 정의 ---

SAMPLE_FILES = {
    "clinical_trial_report": "clinical_trial_report_01.pdf",
    "research_note": "research_note_01.pdf",
    "quality_test": "quality_test_01.xlsx",
    "safety_report": "safety_report_01.docx",
}

SCHEMA_OPTIONS = {
    "auto": None,
    "clinical_trial_report": "clinical_trial_report",
    "research_note": "research_note",
    "quality_test": "quality_test",
    "safety_report": "safety_report",
}

MODES = ["offline", "bedrock"]

results = []


def log(msg, indent=0):
    prefix = "  " * indent
    print(f"{prefix}{msg}")


def run_test(test_name, file_key, mode, schema_override, model_name=None):
    """단일 테스트 실행"""
    file_path = str(INPUT_DIR / SAMPLE_FILES[file_key])
    start = time.time()
    try:
        result = process_document(
            file_path,
            schema_override=schema_override,
            mode=mode,
            model_name=model_name,
        )
        elapsed = time.time() - start

        has_xml = bool(result.get("xml_content"))
        is_valid = result.get("validation", {}).get("is_valid", False) if result.get("validation") else False
        error_count = result.get("validation", {}).get("error_count", -1) if result.get("validation") else -1
        classification = result.get("classification", {}).get("document_category", "N/A") if result.get("classification") else "N/A"

        step_summary = []
        for s in result.get("steps", []):
            status_icon = {"success": "OK", "warning": "WARN", "error": "FAIL"}.get(s["status"], "?")
            step_summary.append(f"{s['step']}:{status_icon}")

        test_result = {
            "test": test_name,
            "file": file_key,
            "mode": mode,
            "schema": schema_override or "auto",
            "model": model_name or "N/A",
            "classification": classification,
            "has_xml": has_xml,
            "xsd_valid": is_valid,
            "xsd_errors": error_count,
            "elapsed_s": round(elapsed, 1),
            "steps": ", ".join(step_summary),
            "status": "PASS" if has_xml and is_valid else ("PARTIAL" if has_xml else "FAIL"),
        }
    except Exception as e:
        elapsed = time.time() - start
        test_result = {
            "test": test_name,
            "file": file_key,
            "mode": mode,
            "schema": schema_override or "auto",
            "model": model_name or "N/A",
            "classification": "N/A",
            "has_xml": False,
            "xsd_valid": False,
            "xsd_errors": -1,
            "elapsed_s": round(elapsed, 1),
            "steps": f"EXCEPTION: {e}",
            "status": "ERROR",
        }
        traceback.print_exc()

    results.append(test_result)
    return test_result


def print_result(r):
    status_icon = {"PASS": "[PASS]", "PARTIAL": "[WARN]", "FAIL": "[FAIL]", "ERROR": "[ERR!]"}[r["status"]]
    log(f"{status_icon} {r['test']}", 1)
    log(f"분류={r['classification']}, XML생성={r['has_xml']}, XSD검증={r['xsd_valid']}(오류{r['xsd_errors']}건), {r['elapsed_s']}s", 2)
    log(f"단계: {r['steps']}", 2)


# ============================================================
# 테스트 그룹 1: 개별 모듈 단위 테스트
# ============================================================
print("=" * 70)
print("TEST GROUP 1: 개별 모듈 단위 테스트")
print("=" * 70)

# 1-1. Classifier 테스트
print("\n--- 1-1. Classifier: 4종 파일 분류 ---")
for key, fname in SAMPLE_FILES.items():
    fpath = str(INPUT_DIR / fname)
    try:
        info = classify_document(fpath)
        match = info["document_category"] == key
        icon = "[PASS]" if match else "[FAIL]"
        log(f"{icon} {fname} -> category={info['document_category']}, lang={info['language']}, parser={info['parser_type']}", 1)
        if not match:
            log(f"  Expected: {key}, Got: {info['document_category']}", 2)
    except Exception as e:
        log(f"[ERR!] {fname} -> {e}", 1)

# 1-2. Parser 테스트
print("\n--- 1-2. Parser: 4종 파일 파싱 ---")
for key, fname in SAMPLE_FILES.items():
    fpath = str(INPUT_DIR / fname)
    info = classify_document(fpath)
    try:
        parsed = parse_document(fpath, info["parser_type"])
        has_content = bool(parsed.get("content") or parsed.get("pages") or parsed.get("sheets"))
        icon = "[PASS]" if has_content else "[FAIL]"
        content_keys = list(parsed.keys())
        log(f"{icon} {fname} (parser={info['parser_type']}) -> keys={content_keys}", 1)
    except Exception as e:
        log(f"[ERR!] {fname} -> {e}", 1)

# 1-3. Validator 테스트 (잘못된 XML)
print("\n--- 1-3. Validator: 유효/무효 XML 검증 ---")
for cat in ["clinical_trial_report", "research_note", "quality_test", "safety_report"]:
    schema_path = get_schema_path(cat)
    # 빈 루트 엘리먼트로 테스트 (최소 유효)
    root_map = {
        "clinical_trial_report": "ClinicalTrialReport",
        "research_note": "ResearchNote",
        "quality_test": "QualityTestReport",
        "safety_report": "SafetyReport",
    }
    minimal_xml = f'<?xml version="1.0" encoding="UTF-8"?><{root_map[cat]}/>'
    v = validate_xml(minimal_xml, schema_path)
    icon = "[PASS]" if v["is_valid"] else "[FAIL]"
    log(f"{icon} {cat}: 최소 XML 유효성={v['is_valid']}, 오류={v['error_count']}건", 1)

    bad_xml = '<?xml version="1.0" encoding="UTF-8"?><WrongRoot/>'
    v2 = validate_xml(bad_xml, schema_path)
    icon2 = "[PASS]" if not v2["is_valid"] else "[FAIL]"
    log(f"{icon2} {cat}: 잘못된 XML 거부={not v2['is_valid']}, 오류={v2['error_count']}건", 1)


# ============================================================
# 테스트 그룹 2: 오프라인 모드 - 자동 스키마 감지
# ============================================================
print("\n" + "=" * 70)
print("TEST GROUP 2: 오프라인 모드 + 자동 스키마 감지")
print("=" * 70)

for key, fname in SAMPLE_FILES.items():
    r = run_test(f"offline/auto/{key}", key, "offline", None)
    print_result(r)


# ============================================================
# 테스트 그룹 3: 오프라인 모드 - 수동 스키마 (올바른 매칭)
# ============================================================
print("\n" + "=" * 70)
print("TEST GROUP 3: 오프라인 모드 + 수동 스키마 (올바른 매칭)")
print("=" * 70)

for key, fname in SAMPLE_FILES.items():
    r = run_test(f"offline/correct_schema/{key}", key, "offline", key)
    print_result(r)


# ============================================================
# 테스트 그룹 4: 오프라인 모드 - 잘못된 스키마 (크로스 테스트)
# ============================================================
print("\n" + "=" * 70)
print("TEST GROUP 4: 오프라인 모드 + 잘못된 스키마 (크로스 검증)")
print("=" * 70)

cross_tests = [
    ("clinical_trial_report", "safety_report"),
    ("research_note", "quality_test"),
    ("quality_test", "clinical_trial_report"),
    ("safety_report", "research_note"),
]
for file_key, wrong_schema in cross_tests:
    r = run_test(f"offline/wrong_schema/{file_key}->{wrong_schema}", file_key, "offline", wrong_schema)
    print_result(r)
    if r["status"] == "PASS":
        log("!! 잘못된 스키마인데 PASS - 스키마 차별화 확인 필요", 2)


# ============================================================
# 테스트 그룹 5: Bedrock 모드 - Sonnet 4.6 + 자동 스키마
# ============================================================
print("\n" + "=" * 70)
print("TEST GROUP 5: Bedrock 모드 (Sonnet 4.6) + 자동 스키마")
print("=" * 70)

for key, fname in SAMPLE_FILES.items():
    r = run_test(f"bedrock/sonnet/auto/{key}", key, "bedrock", None, DEFAULT_MODEL)
    print_result(r)


# ============================================================
# 테스트 그룹 6: Bedrock 모드 - 수동 스키마 (올바른 매칭)
# ============================================================
print("\n" + "=" * 70)
print("TEST GROUP 6: Bedrock 모드 (Sonnet 4.6) + 수동 스키마")
print("=" * 70)

for key, fname in SAMPLE_FILES.items():
    r = run_test(f"bedrock/sonnet/correct_schema/{key}", key, "bedrock", key, DEFAULT_MODEL)
    print_result(r)


# ============================================================
# 결과 요약
# ============================================================
print("\n" + "=" * 70)
print("SUMMARY: 전체 테스트 결과 요약")
print("=" * 70)

total = len(results)
passed = sum(1 for r in results if r["status"] == "PASS")
partial = sum(1 for r in results if r["status"] == "PARTIAL")
failed = sum(1 for r in results if r["status"] == "FAIL")
errors = sum(1 for r in results if r["status"] == "ERROR")

print(f"\n총 {total}건 | PASS: {passed} | PARTIAL(XML생성,검증실패): {partial} | FAIL: {failed} | ERROR: {errors}")
print()

# 그룹별 요약
groups = {}
for r in results:
    group = r["test"].rsplit("/", 1)[0] if "/" in r["test"] else r["test"]
    # simplify group name
    parts = r["test"].split("/")
    if len(parts) >= 2:
        group = "/".join(parts[:2])
    else:
        group = parts[0]
    groups.setdefault(group, []).append(r)

for group, items in groups.items():
    g_pass = sum(1 for r in items if r["status"] == "PASS")
    g_total = len(items)
    icon = "[OK]" if g_pass == g_total else "[!!]"
    print(f"  {icon} {group}: {g_pass}/{g_total} PASS")

# 실패 목록
failures = [r for r in results if r["status"] in ("FAIL", "ERROR")]
if failures:
    print(f"\n--- 실패 테스트 상세 ---")
    for r in failures:
        print(f"  [{r['status']}] {r['test']}: {r['steps']}")

# 잘못된 스키마 크로스 테스트에서 PASS인 것 (의도적 확인)
cross_passes = [r for r in results if "wrong_schema" in r["test"] and r["status"] == "PASS"]
if cross_passes:
    print(f"\n--- 크로스 스키마 테스트에서 PASS (스키마 차별화 부족 가능성) ---")
    for r in cross_passes:
        print(f"  {r['test']}")

print("\n" + "=" * 70)
print("테스트 완료")
print("=" * 70)

# JSON 결과 저장
output_path = PROJECT_ROOT / "data" / "test_results.json"
with open(output_path, "w", encoding="utf-8") as f:
    json.dump(results, f, ensure_ascii=False, indent=2)
print(f"\n결과 저장: {output_path}")
