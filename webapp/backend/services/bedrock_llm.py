"""Bedrock Claude LLM service for text extraction, translation, and generation.

Migrated from parse_and_fill.py: call_bedrock(), _extract_section(), _parse_bedrock_json().
"""
import json
import re
import logging
import asyncio
from typing import Any

import boto3
from botocore.config import Config as BotoConfig

from webapp.backend.config import (
    BEDROCK_REGION,
    BEDROCK_MODEL_ID,
    BEDROCK_READ_TIMEOUT,
    BEDROCK_MAX_TOKENS,
    BEDROCK_TEMPERATURE,
)

logger = logging.getLogger(__name__)

# Lazy singleton
_client = None


def _get_client():
    global _client
    if _client is None:
        config = BotoConfig(
            read_timeout=BEDROCK_READ_TIMEOUT,
            connect_timeout=10,
            retries={"max_attempts": 2},
        )
        _client = boto3.client("bedrock-runtime", region_name=BEDROCK_REGION, config=config)
    return _client


def invoke(prompt: str, max_tokens: int = BEDROCK_MAX_TOKENS) -> str:
    """Call Bedrock Claude and return the text response."""
    client = _get_client()
    response = client.invoke_model(
        modelId=BEDROCK_MODEL_ID,
        body=json.dumps({
            "anthropic_version": "bedrock-2023-05-31",
            "max_tokens": max_tokens,
            "temperature": BEDROCK_TEMPERATURE,
            "messages": [{"role": "user", "content": prompt}],
        }),
        contentType="application/json",
        accept="application/json",
    )
    body = json.loads(response["body"].read())
    return body["content"][0]["text"]


def parse_json_response(text: str) -> Any:
    """Parse JSON from Bedrock response, stripping markdown fences and fixing trailing commas."""
    clean = text.strip()
    if clean.startswith("```"):
        clean = clean.split("\n", 1)[1] if "\n" in clean else clean[3:]
    if clean.endswith("```"):
        clean = clean.rsplit("```", 1)[0]
    clean = re.sub(r",\s*([}\]])", r"\1", clean.strip())
    return json.loads(clean)


def extract_section(document_text: str, section_name: str, fields_desc: str) -> list:
    """Extract a single section's data from document text using Bedrock Claude.

    Migrated from parse_and_fill.py _extract_section().
    If JSON parsing fails, makes a second self-correction call.
    """
    prompt = f"""다음은 의약품 원료(엠파글리플로진, Empagliflozin) 불순물 관련 문서 텍스트입니다.
"{section_name}" 섹션의 데이터만 추출하세요.

## 추출 필드
{fields_desc}

JSON 배열만 출력하세요 (```json 마크다운 없이). [{{"필드": "값"}}, ...] 형태로.

---
문서 텍스트:
{document_text}
"""
    logger.info("Extracting section: %s", section_name)
    result_text = invoke(prompt)

    try:
        return parse_json_response(result_text)
    except json.JSONDecodeError as e:
        logger.warning("Section %s JSON parse failed: %s, retrying...", section_name, e)
        fix_prompt = (
            "다음 JSON 배열에 문법 오류가 있습니다. "
            "수정하여 유효한 JSON 배열만 출력하세요:\n\n"
            + result_text[:8000]
        )
        fixed = invoke(fix_prompt)
        return parse_json_response(fixed)


async def extract_section_async(document_text: str, section_name: str, fields_desc: str) -> list:
    """Async wrapper around extract_section for parallel execution."""
    loop = asyncio.get_event_loop()
    return await loop.run_in_executor(None, extract_section, document_text, section_name, fields_desc)


# --- Section field descriptions (migrated from parse_and_fill.py) ---

ORGANIC_FIELDS = """- name: 불순물 약칭 (EPG8, TOS4, Beta Furanose, 5-Di THF, 6-Di THF, R-isomer, L-Proline)
- chemical_name_en: 영문 화학명 (IUPAC명)
- chemical_name_ko: 한글 화학명 번역
- molecular_formula: 분자식
- molecular_weight: 분자량
- type_en: 불순물 유형 영문 (예: Process impurity)
- type_ko: 불순물 유형 한글 (예: 공정 불순물)
- acceptance_criteria_en: 기준 영문
- acceptance_criteria_ko: 기준 한글 (예: "0.15% 이하")
- analytical_method: 분석법"""

SOLVENTS_FIELDS = """- name: 한글명 (메탄올, 에탄올, 아세토니트릴, 디에틸에테르, 염화메틸렌, 헥산, 에틸아세테이트, 테트라히드로푸란, 시클로헥산, 톨루엔, N,N'-Dimethylformamide)
- chemical_name_en: 영문명
- usp_class_limit: USP 클래스/한도 (예: Class-2/3000 ppm)
- acceptance_criteria_ko: 한글 기준 (예: "3000 ppm 이하")
- classification: ICH 분류
- analytical_method: 분석법"""

INORGANIC_FIELDS = """- name: 항목명 (강열잔분, 금속불순물 등)
- chemical_name_en: 영문명
- description_ko: 한글 설명
- acceptance_criteria_ko: 한글 기준"""

GENOTOXIC_FIELDS = """- name: 물질명
- chemical_name_en: 영문 화학명
- classification: ICH M7 Class (Class-1 ~ Class-5)
- derek_prediction: Derek 예측 결과
- sarah_prediction: Sarah 예측 결과
- overall_consensus: 종합 결론
- source: 기원/출처"""
