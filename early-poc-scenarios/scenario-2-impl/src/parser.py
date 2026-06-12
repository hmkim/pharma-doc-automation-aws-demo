"""
문서 파싱 모듈
파일 유형별 텍스트/테이블 추출
- PDF(한글/혼합): Upstage or 로컬 pre-parsed JSON
- PDF(영문): Textract or 로컬 pre-parsed JSON
- XLSX: openpyxl 직접 파싱
- DOCX: python-docx 직접 파싱
"""

import json
import os
from pathlib import Path

PROJECT_ROOT = Path(__file__).parent.parent
PARSED_DIR = PROJECT_ROOT / "data" / "parsed"

DEMO_MODE = os.environ.get("DEMO_MODE", "local")
UPSTAGE_ENDPOINT = os.environ.get(
    "UPSTAGE_ENDPOINT",
    "arn:aws:sagemaker:us-east-1:123456789012:endpoint/Endpoint-Document-OCR-1",
)


def parse_document(file_path: str, parser_type: str) -> dict:
    """파일을 파싱하여 구조화된 JSON 반환"""
    if parser_type == "openpyxl":
        return _parse_xlsx(file_path)
    elif parser_type == "docx":
        return _parse_docx(file_path)
    elif parser_type in ("upstage", "textract"):
        return _parse_pdf(file_path, parser_type)
    else:
        raise ValueError(f"Unknown parser_type: {parser_type}")


def _parse_pdf(file_path: str, parser_type: str) -> dict:
    """PDF 파싱 - 로컬 모드에서는 pre-parsed JSON, AWS 모드에서는 Upstage/Textract"""
    if DEMO_MODE == "local":
        return _load_pre_parsed(file_path)

    if parser_type == "upstage":
        return _parse_pdf_upstage(file_path)
    else:
        return _parse_pdf_textract(file_path)


def _load_pre_parsed(file_path: str) -> dict:
    """로컬 데모용 pre-parsed JSON 로드"""
    stem = Path(file_path).stem
    parsed_path = PARSED_DIR / f"{stem}.json"
    if not parsed_path.exists():
        raise FileNotFoundError(f"Pre-parsed JSON not found: {parsed_path}")
    with open(parsed_path, encoding="utf-8") as f:
        return json.load(f)


def _parse_pdf_upstage(file_path: str) -> dict:
    """Upstage Document Parse API 호출 (SageMaker 엔드포인트)"""
    import base64
    import boto3

    with open(file_path, "rb") as f:
        pdf_bytes = f.read()

    endpoint_name = UPSTAGE_ENDPOINT.split("/")[-1]
    sagemaker_runtime = boto3.client(
        "sagemaker-runtime",
        region_name=os.environ.get("AWS_REGION", "us-east-1"),
    )

    payload = {
        "document": base64.b64encode(pdf_bytes).decode("utf-8"),
        "output_formats": ["text", "html"],
        "coordinates": False,
        "ocr": True,
    }

    response = sagemaker_runtime.invoke_endpoint(
        EndpointName=endpoint_name,
        ContentType="application/json",
        Body=json.dumps(payload),
    )
    result = json.loads(response["Body"].read())

    pages = []
    full_text_parts = []
    tables = []

    if "pages" in result:
        for page in result["pages"]:
            elements = []
            for elem in page.get("elements", []):
                elements.append({
                    "type": elem.get("type", "text"),
                    "content": elem.get("content", ""),
                })
                full_text_parts.append(elem.get("content", ""))
            pages.append({
                "page_number": page.get("page_number", 0),
                "elements": elements,
            })
    elif "text" in result:
        full_text_parts.append(result["text"])
        pages.append({
            "page_number": 1,
            "elements": [{"type": "text", "content": result["text"]}],
        })

    return {
        "source": "upstage",
        "file_name": Path(file_path).name,
        "pages": pages,
        "full_text": "\n".join(full_text_parts),
        "tables": tables,
    }


def _parse_pdf_textract(file_path: str) -> dict:
    """AWS Textract 호출"""
    import boto3

    with open(file_path, "rb") as f:
        pdf_bytes = f.read()

    textract = boto3.client(
        "textract",
        region_name=os.environ.get("AWS_REGION", "us-east-1"),
    )

    response = textract.detect_document_text(
        Document={"Bytes": pdf_bytes}
    )

    full_text_parts = []
    for block in response.get("Blocks", []):
        if block["BlockType"] == "LINE":
            full_text_parts.append(block["Text"])

    return {
        "source": "textract",
        "file_name": Path(file_path).name,
        "pages": [{
            "page_number": 1,
            "elements": [{"type": "text", "content": line} for line in full_text_parts],
        }],
        "full_text": "\n".join(full_text_parts),
        "tables": [],
    }


def _parse_xlsx(file_path: str) -> dict:
    """openpyxl로 XLSX 직접 파싱"""
    from openpyxl import load_workbook

    wb = load_workbook(file_path, read_only=True)
    sheets = []
    for ws in wb.worksheets:
        rows = []
        headers = []
        metadata = {}
        header_row_idx = None

        for row_idx, row in enumerate(ws.iter_rows(values_only=True)):
            str_row = [str(v) if v is not None else "" for v in row]

            if not headers and all(v == "" for v in str_row):
                continue

            if not headers:
                joined = " ".join(str_row).lower()
                if any(kw in joined for kw in ["검사항목", "원료명", "항목", "규격"]):
                    headers = str_row
                    header_row_idx = row_idx
                    continue
                else:
                    for cell_val in str_row:
                        if ":" in cell_val or "：" in cell_val:
                            key, _, val = cell_val.partition(":")
                            if not val:
                                key, _, val = cell_val.partition("：")
                            metadata[key.strip()] = val.strip()
                    continue

            if any(v != "" for v in str_row):
                rows.append(str_row)

        sheets.append({
            "name": ws.title,
            "metadata": metadata,
            "headers": headers,
            "rows": rows,
        })
    wb.close()

    return {
        "source": "openpyxl",
        "file_name": Path(file_path).name,
        "sheets": sheets,
    }


def _parse_docx(file_path: str) -> dict:
    """python-docx로 DOCX 직접 파싱"""
    from docx import Document

    doc = Document(file_path)

    paragraphs = []
    for p in doc.paragraphs:
        if p.text.strip():
            paragraphs.append({
                "style": p.style.name if p.style else "Normal",
                "text": p.text.strip(),
            })

    tables = []
    for table in doc.tables:
        rows = []
        headers = []
        for row_idx, row in enumerate(table.rows):
            cell_texts = [cell.text.strip() for cell in row.cells]
            if row_idx == 0:
                headers = cell_texts
            else:
                rows.append(cell_texts)
        tables.append({"headers": headers, "rows": rows})

    full_text = "\n".join(p["text"] for p in paragraphs)

    return {
        "source": "python-docx",
        "file_name": Path(file_path).name,
        "paragraphs": paragraphs,
        "tables": tables,
        "full_text": full_text,
    }
