"""Bedrock Claude Vision service for chemical structure detection and description."""
import base64
import json
import re

import boto3
from botocore.config import Config

from webapp.backend.config import (
    BEDROCK_REGION,
    BEDROCK_MODEL_ID,
    BEDROCK_READ_TIMEOUT,
    BEDROCK_MAX_TOKENS,
    BEDROCK_TEMPERATURE,
)

_client = None


def _get_client():
    global _client
    if _client is None:
        config = Config(
            read_timeout=BEDROCK_READ_TIMEOUT,
            connect_timeout=10,
            retries={"max_attempts": 2},
        )
        _client = boto3.client("bedrock-runtime", region_name=BEDROCK_REGION, config=config)
    return _client


def _invoke_vision(image_bytes: bytes, prompt: str, max_tokens: int = BEDROCK_MAX_TOKENS) -> str:
    """Send an image + text prompt to Bedrock Claude Vision."""
    client = _get_client()
    b64_image = base64.b64encode(image_bytes).decode("utf-8")

    response = client.invoke_model(
        modelId=BEDROCK_MODEL_ID,
        body=json.dumps({
            "anthropic_version": "bedrock-2023-05-31",
            "max_tokens": max_tokens,
            "temperature": BEDROCK_TEMPERATURE,
            "messages": [{
                "role": "user",
                "content": [
                    {
                        "type": "image",
                        "source": {
                            "type": "base64",
                            "media_type": "image/png",
                            "data": b64_image,
                        },
                    },
                    {
                        "type": "text",
                        "text": prompt,
                    },
                ],
            }],
        }),
        contentType="application/json",
        accept="application/json",
    )

    body = json.loads(response["body"].read())
    return body["content"][0]["text"]


def _parse_json_response(text: str):
    """Extract JSON from a response that may contain markdown fences."""
    clean = text.strip()
    if clean.startswith("```"):
        clean = clean.split("\n", 1)[1]
    if clean.endswith("```"):
        clean = clean.rsplit("```", 1)[0]
    clean = clean.strip()
    # Remove trailing commas before } or ]
    clean = re.sub(r",\s*([}\]])", r"\1", clean)
    return json.loads(clean)


def detect_structures(page_image_bytes: bytes, page_num: int):
    """Detect chemical structure regions in a PDF page image.

    Returns list of:
        {"name": str, "bbox": {"x": int, "y": int, "width": int, "height": int}}
    """
    # Get actual image dimensions for accurate bbox
    from PIL import Image
    import io
    img = Image.open(io.BytesIO(page_image_bytes))
    img_w, img_h = img.size

    prompt = f"""이 제약 문서 페이지 이미지에서 화학 구조식 그림의 위치를 찾아주세요.

중요: 이 이미지의 실제 크기는 {img_w} x {img_h} 픽셀입니다.
좌표는 반드시 이 픽셀 크기 범위 내에서 반환하세요.

각 구조식에 대해 다음 정보를 추출하세요:
- name: 구조식 옆에 적힌 불순물 코드명 (예: EPG8, TOS4 등)
- bbox: 구조식 그림 영역의 좌표 (이미지 픽셀 기준, 0,0은 왼쪽 상단)

구조식 그림만 포함되도록 bbox를 지정하세요 (텍스트나 표 테두리는 제외).
구조식 영역은 일반적으로 너비 500~900px, 높이 400~700px 정도입니다.

JSON 배열로만 반환하세요 (설명 없이):
[{{"name": "불순물명", "bbox": {{"x": 픽셀X, "y": 픽셀Y, "width": 너비, "height": 높이}}}}]

구조식이 없으면 빈 배열 []을 반환하세요."""

    try:
        result_text = _invoke_vision(page_image_bytes, prompt, max_tokens=2000)
        structures = _parse_json_response(result_text)
        # Attach page number and clamp bbox to image bounds
        for s in structures:
            s["page"] = page_num
            bbox = s.get("bbox", {})
            bbox["x"] = max(0, min(bbox.get("x", 0), img_w))
            bbox["y"] = max(0, min(bbox.get("y", 0), img_h))
            bbox["width"] = max(10, min(bbox.get("width", 100), img_w - bbox["x"]))
            bbox["height"] = max(10, min(bbox.get("height", 100), img_h - bbox["y"]))
            s["bbox"] = bbox
        return structures
    except Exception as e:
        print(f"Structure detection failed for page {page_num}: {e}")
        return []


def describe_structure(cropped_image_bytes: bytes) -> dict:
    """Describe a chemical structure from a cropped image.

    Returns:
        {"compound_name": str, "molecular_formula": str,
         "functional_groups": str, "description": str}
    """
    prompt = """이 화학 구조식 이미지를 분석하여 다음 정보를 추출하세요:

1. compound_name: 화합물 추정명 (IUPAC 명명법, 영문)
2. compound_name_ko: 화합물 추정명 (한글)
3. molecular_formula: 분자식 (예: C19H21ClO6)
4. functional_groups: 주요 작용기 (한글)
5. description: 구조적 특징 요약 (한글, 2-3문장)

JSON 객체로만 반환하세요 (설명 없이):
{"compound_name": "...", "compound_name_ko": "...", "molecular_formula": "...", "functional_groups": "...", "description": "..."}"""

    try:
        result_text = _invoke_vision(cropped_image_bytes, prompt, max_tokens=1000)
        return _parse_json_response(result_text)
    except Exception as e:
        print(f"Structure description failed: {e}")
        return {"compound_name": "", "molecular_formula": "", "functional_groups": "", "description": f"Error: {e}"}
