"""
문서 분류 모듈
파일 유형, 언어, 문서 카테고리를 자동 감지
"""

import os
import re
from pathlib import Path

PROJECT_ROOT = Path(__file__).parent.parent
SCHEMA_DIR = PROJECT_ROOT / "schemas"

CATEGORY_KEYWORDS = {
    "clinical_trial_report": [
        "임상시험", "clinical trial", "무작위배정", "randomized",
        "유효성", "efficacy", "phase 3", "제3상", "피험자",
    ],
    "research_note": [
        "연구 노트", "research note", "실험 목적", "experiment",
        "실험 결과", "용출", "dissolution", "코팅",
    ],
    "quality_test": [
        "품질검사", "quality test", "검사항목", "규격", "판정",
        "적합", "시험결과", "성적서",
    ],
    "safety_report": [
        "safety report", "adverse event", "serious adverse",
        "안전성 보고", "이상반응", "vital signs", "laboratory findings",
    ],
}


def _detect_language(text: str) -> str:
    """텍스트 내 한글 비율로 언어 감지"""
    if not text:
        return "unknown"
    korean_chars = len(re.findall(r"[\uAC00-\uD7A3]", text))
    total_alpha = len(re.findall(r"[a-zA-Z\uAC00-\uD7A3]", text))
    if total_alpha == 0:
        return "unknown"
    ratio = korean_chars / total_alpha
    if ratio > 0.3:
        return "korean" if ratio > 0.7 else "mixed"
    return "english"


def _detect_category(text: str, filename: str) -> str:
    """키워드 매칭으로 문서 카테고리 감지"""
    fname = filename.lower()
    for category in CATEGORY_KEYWORDS:
        if category.replace("_", "") in fname.replace("_", ""):
            return category

    text_lower = text.lower()
    scores = {}
    for category, keywords in CATEGORY_KEYWORDS.items():
        scores[category] = sum(1 for kw in keywords if kw.lower() in text_lower)
    best = max(scores, key=scores.get)
    return best if scores[best] > 0 else "unknown"


def _extract_text_sample(file_path: str, file_type: str) -> str:
    """파일에서 텍스트 샘플 추출 (분류용)"""
    if file_type == "xlsx":
        try:
            from openpyxl import load_workbook
            wb = load_workbook(file_path, read_only=True)
            texts = []
            for ws in wb.worksheets:
                for row in ws.iter_rows(max_row=10, values_only=True):
                    texts.extend(str(v) for v in row if v is not None)
            wb.close()
            return " ".join(texts[:200])
        except Exception:
            return ""
    elif file_type == "docx":
        try:
            from docx import Document
            doc = Document(file_path)
            return " ".join(p.text for p in doc.paragraphs[:20])
        except Exception:
            return ""
    elif file_type == "pdf":
        parsed_path = _find_parsed_json(file_path)
        if parsed_path and os.path.exists(parsed_path):
            import json
            with open(parsed_path, encoding="utf-8") as f:
                data = json.load(f)
            return data.get("full_text", "")[:2000]
        return ""
    return ""


def _find_parsed_json(file_path: str) -> str:
    """대응하는 parsed JSON 경로 반환"""
    stem = Path(file_path).stem
    parsed_path = PROJECT_ROOT / "data" / "parsed" / f"{stem}.json"
    return str(parsed_path)


def classify_document(file_path: str) -> dict:
    """문서를 분류하여 메타정보 반환"""
    ext = Path(file_path).suffix.lower().lstrip(".")
    file_type_map = {"pdf": "pdf", "docx": "docx", "xlsx": "xlsx", "xls": "xlsx"}
    file_type = file_type_map.get(ext, ext)

    text_sample = _extract_text_sample(file_path, file_type)
    language = _detect_language(text_sample)
    category = _detect_category(text_sample, Path(file_path).name)

    parser_map = {
        ("pdf", "korean"): "upstage",
        ("pdf", "mixed"): "upstage",
        ("pdf", "english"): "textract",
        ("xlsx", "korean"): "openpyxl",
        ("xlsx", "english"): "openpyxl",
        ("docx", "english"): "docx",
        ("docx", "korean"): "docx",
        ("docx", "mixed"): "docx",
    }
    parser_type = parser_map.get((file_type, language), "upstage")

    return {
        "file_path": file_path,
        "file_type": file_type,
        "language": language,
        "document_category": category,
        "schema_file": str(SCHEMA_DIR / f"{category}.xsd"),
        "parser_type": parser_type,
    }
