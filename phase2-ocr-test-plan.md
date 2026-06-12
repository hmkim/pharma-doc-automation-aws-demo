# Phase 2: Document OCR 기능 테스트 계획

> 웹 개발 전, 이미지 기반 PDF에 대한 OCR 정확도 검증
> 작성일: 2026-04-13

---

## 1. 배경 및 목적

### 문제 정의
- Phase 2 (공정밸리데이션 PDF, 47p)와 Phase 3 (안정성결과보고서 PDF, 15p)는 **완전 이미지 기반 스캔 PDF**
- PyMuPDF `page.get_text()` 결과: **0자** — 텍스트 레이어 없음
- 정확한 OCR 없이는 파이프라인 전체가 작동 불가

### 테스트 목적
1. **Upstage Document OCR** (SageMaker Marketplace)의 한국어 제약 문서 OCR 정확도 검증
2. **Amazon Textract**와 비교 테스트 (기본 제공 AWS OCR)
3. **BDA (Bedrock Data Automation)** 기존 구현과 결과 비교
4. 테이블 구조 인식 정확도 평가 (안정성 데이터 테이블이 핵심)
5. 최적 OCR 솔루션 선정 → Phase 2-3 파이프라인에 적용

---

## 2. 테스트 대상 OCR 솔루션

| # | 솔루션 | 유형 | 비용 모델 | 비고 |
|---|--------|------|-----------|------|
| A | **Upstage Document OCR** | SageMaker Marketplace | 시간당 $1.50 (GPU 인스턴스) | [Marketplace](https://aws.amazon.com/marketplace/pp/prodview-anvrh24vv3yiw) |
| B | **Amazon Textract** | AWS 네이티브 서비스 | 페이지당 과금 | AnalyzeDocument API (TABLES, FORMS 기능) |
| C | **BDA (Bedrock Data Automation)** | AWS 네이티브 서비스 | 페이지당 과금 | 현재 프로젝트에 이미 구현됨 (`bda_parser.py`) |

> 참고: 기존 코드의 `bedrock_vision.py`는 **Claude 멀티모달 (이미지→텍스트)**이며,
> 화학 구조식 탐지 전용으로 구현됨. 범용 OCR 서비스가 아님.

---

## 3. 테스트 데이터셋

### 3.1 Phase 2 데이터 (공정 밸리데이션)

| 파일 | 경로 | 특성 |
|------|------|------|
| **첨부파일3** | `송부용 파일/첨부파일3_공정밸리데이션(PV-OTT-08)_교정됨.pdf` | 47페이지, 38MB, 완전 이미지 PDF |

**추출 대상 데이터:**
- 공정 단계명 (혼합, 활택혼합, 충전 등)
- 공정 파라미터: 장비명, RPM, 혼합시간, 온도, 투입량
- 원료 목록 및 배합량
- 수율 데이터
- 테이블 형식 데이터 (공정 조건표 등)

**테스트 페이지 선정 (권장):**
| 페이지 | 예상 내용 | 테스트 포인트 |
|--------|-----------|---------------|
| 1-3p | 표지, 목차 | 기본 텍스트 인식 |
| 공정 조건 테이블 페이지 | 공정별 파라미터 표 | **테이블 구조 인식** (핵심) |
| 공정 흐름도 페이지 | 다이어그램 + 텍스트 | 도형 내 텍스트 인식 |
| 결과 요약 페이지 | 수율, 판정 결과 | 수치 정확도 |

### 3.2 Phase 3 데이터 (안정성 결과)

| 파일 | 경로 | 특성 |
|------|------|------|
| **첨부파일5** | `송부용 파일/첨부파일5_안정성결과보고서.pdf` | 15페이지, 7.9MB, 완전 이미지 PDF |

**추출 대상 데이터:**
- 시험 조건 (가속 40±2℃/75±5%RH, 중간조건, 장기보존)
- 시험 항목별 결과 (성상, 확인시험, 용출, 순도, 함량 등)
- 기간별 측정값 (개시, 3, 6, 9, 12, 18, 24, 30, 36개월)
- 판정 (적합/부적합)
- 유연물질 수치 (0.2% 기준 초과 여부가 핵심)

**테스트 페이지 선정 (권장):**
| 페이지 | 예상 내용 | 테스트 포인트 |
|--------|-----------|---------------|
| 안정성 데이터 테이블 | 조건별 시험 결과표 | **복잡한 테이블 인식** (가장 중요) |
| 결과 판정 페이지 | 적합/부적합 판정 | 한글 텍스트 + 수치 혼합 |
| 유연물질 상세 | 0.25% 등 소수점 수치 | **소수점 수치 정확도** |

### 3.3 비교용 Ground Truth 데이터

> 수동 확인이 필요한 핵심 데이터 포인트

**Phase 2 Ground Truth (첨부파일4 참조문서에서 확인 가능):**
```
공정 A (혼합1): V-Mixer, 21rpm, 25min
  - Fluoxetine HCl: 4,480g
  - L-HPC: 2,000g
  - Lactose Monohydrate: 20,000g
  - Corn starch: 19,120g
공정 B (활택혼합): V-Mixer, 21rpm, 5min
  - + Magnesium stearate: 400g
공정 C (충전): 자동캡슐충전기, No.4, 155mg ± 7.5%
```

**Phase 3 Ground Truth (과업 분석 문서에서 확인 가능):**
```
가속시험 6개월: 유연물질 합계 > 0.2% (기준 초과)
중간조건 12개월: 전 항목 적합
장기보존 36개월: 유의적 변화 없음
통계분석 저장수명: 150개월 (배치 21001)
```

---

## 4. Upstage Document OCR 테스트 절차

### 4.1 사전 준비

```
1. AWS Marketplace에서 Upstage Document OCR 구독
   URL: https://aws.amazon.com/marketplace/pp/prodview-anvrh24vv3yiw

2. SageMaker 엔드포인트 생성
   - 인스턴스 타입: ml.g5.xlarge (또는 권장 인스턴스)
   - 엔드포인트 이름: upstage-document-ocr-test

3. 테스트 데이터 S3 업로드
   - 버킷: {테스트계정 S3 버킷}
   - 경로: s3://{bucket}/ocr-test/phase2/첨부파일3.pdf
   - 경로: s3://{bucket}/ocr-test/phase3/첨부파일5.pdf
```

### 4.2 테스트 스크립트 (Python)

```python
"""
Upstage Document OCR 테스트 스크립트
사전 요구: pip install boto3 pymupdf Pillow
"""
import boto3
import json
import fitz  # PyMuPDF
import io
from PIL import Image

# ── 설정 ──
ENDPOINT_NAME = "upstage-document-ocr-test"  # SageMaker 엔드포인트명
runtime = boto3.client("sagemaker-runtime", region_name="us-east-1")

def pdf_page_to_image(pdf_path: str, page_num: int) -> bytes:
    """PDF 페이지를 PNG 이미지로 변환"""
    doc = fitz.open(pdf_path)
    page = doc[page_num]
    # 300 DPI로 렌더링
    mat = fitz.Matrix(300/72, 300/72)
    pix = page.get_pixmap(matrix=mat)
    img_bytes = pix.tobytes("png")
    doc.close()
    return img_bytes

def call_upstage_ocr(image_bytes: bytes) -> dict:
    """Upstage Document OCR 호출"""
    response = runtime.invoke_endpoint(
        EndpointName=ENDPOINT_NAME,
        ContentType="application/octet-stream",  # 또는 multipart/form-data
        Body=image_bytes,
    )
    result = json.loads(response["Body"].read())
    return result

def test_single_page(pdf_path: str, page_num: int):
    """단일 페이지 OCR 테스트"""
    print(f"\n{'='*60}")
    print(f"Testing page {page_num} of {pdf_path}")
    print(f"{'='*60}")

    img_bytes = pdf_page_to_image(pdf_path, page_num)
    print(f"Image size: {len(img_bytes):,} bytes")

    result = call_upstage_ocr(img_bytes)

    # 결과 출력
    if "text" in result:
        print(f"\n[추출된 텍스트] ({len(result['text'])} chars)")
        print(result["text"][:500])

    if "words" in result:
        print(f"\n[단어 수]: {len(result['words'])}")
        # 상위 20개 단어 + 신뢰도
        for w in result["words"][:20]:
            print(f"  '{w.get('text', '')}' (confidence: {w.get('confidence', 'N/A')})")

    return result

# ── 실행 ──
if __name__ == "__main__":
    # Phase 2: 공정밸리데이션 (47p)
    PDF_PHASE2 = "첨부파일3_공정밸리데이션(PV-OTT-08)_교정됨.pdf"
    # Phase 3: 안정성결과보고서 (15p)
    PDF_PHASE3 = "첨부파일5_안정성결과보고서.pdf"

    # 주요 페이지만 선택 테스트 (전체 테스트 전 검증)
    for page in [0, 1, 5, 10]:  # 페이지 번호는 실제 내용 확인 후 조정
        test_single_page(PDF_PHASE2, page)

    for page in [0, 1, 5]:
        test_single_page(PDF_PHASE3, page)
```

### 4.3 Amazon Textract 비교 테스트 스크립트

```python
"""
Amazon Textract 비교 테스트
사전 요구: pip install boto3 pymupdf
"""
import boto3
import json
import fitz

textract = boto3.client("textract", region_name="us-east-1")

def call_textract(image_bytes: bytes, feature_types=None) -> dict:
    """Textract AnalyzeDocument 호출"""
    params = {
        "Document": {"Bytes": image_bytes},
    }
    if feature_types:
        # TABLES, FORMS, SIGNATURES 등
        params["FeatureTypes"] = feature_types
        response = textract.analyze_document(**params)
    else:
        response = textract.detect_document_text(**params)
    return response

def extract_text_from_textract(response: dict) -> str:
    """Textract 응답에서 텍스트 추출"""
    lines = []
    for block in response.get("Blocks", []):
        if block["BlockType"] == "LINE":
            lines.append(block["Text"])
    return "\n".join(lines)

def extract_tables_from_textract(response: dict) -> list:
    """Textract 응답에서 테이블 추출"""
    tables = []
    blocks_map = {b["Id"]: b for b in response.get("Blocks", [])}

    for block in response.get("Blocks", []):
        if block["BlockType"] == "TABLE":
            table = {"rows": []}
            for rel in block.get("Relationships", []):
                if rel["Type"] == "CHILD":
                    for cell_id in rel["Ids"]:
                        cell = blocks_map.get(cell_id, {})
                        if cell.get("BlockType") == "CELL":
                            row_idx = cell.get("RowIndex", 0)
                            col_idx = cell.get("ColumnIndex", 0)
                            # 셀 텍스트 추출
                            cell_text = ""
                            for cr in cell.get("Relationships", []):
                                if cr["Type"] == "CHILD":
                                    for word_id in cr["Ids"]:
                                        word = blocks_map.get(word_id, {})
                                        if word.get("BlockType") == "WORD":
                                            cell_text += word.get("Text", "") + " "
                            table["rows"].append({
                                "row": row_idx,
                                "col": col_idx,
                                "text": cell_text.strip(),
                            })
            tables.append(table)
    return tables

def test_textract(pdf_path: str, page_num: int):
    """Textract 단일 페이지 테스트"""
    print(f"\n{'='*60}")
    print(f"[Textract] page {page_num} of {pdf_path}")
    print(f"{'='*60}")

    doc = fitz.open(pdf_path)
    page = doc[page_num]
    mat = fitz.Matrix(300/72, 300/72)
    pix = page.get_pixmap(matrix=mat)
    img_bytes = pix.tobytes("png")
    doc.close()

    # 1) 텍스트만 추출
    text_result = call_textract(img_bytes)
    text = extract_text_from_textract(text_result)
    print(f"\n[텍스트] ({len(text)} chars)")
    print(text[:500])

    # 2) 테이블 포함 분석
    table_result = call_textract(img_bytes, feature_types=["TABLES"])
    tables = extract_tables_from_textract(table_result)
    print(f"\n[테이블]: {len(tables)}개 감지")
    for i, t in enumerate(tables):
        print(f"  Table {i+1}: {len(t['rows'])}개 셀")

    return {"text": text, "tables": tables}

# ── 실행 ──
if __name__ == "__main__":
    PDF_PHASE2 = "첨부파일3_공정밸리데이션(PV-OTT-08)_교정됨.pdf"
    PDF_PHASE3 = "첨부파일5_안정성결과보고서.pdf"

    for page in [0, 1, 5, 10]:
        test_textract(PDF_PHASE2, page)

    for page in [0, 1, 5]:
        test_textract(PDF_PHASE3, page)
```

---

## 5. 평가 기준

### 5.1 정량적 평가

| 평가 항목 | 가중치 | 측정 방법 |
|-----------|--------|-----------|
| **텍스트 정확도** | 30% | Ground Truth 대비 문자 일치율 (CER) |
| **테이블 구조 인식** | 30% | 행/열 구조 정확도, 셀 값 정확도 |
| **한글 인식률** | 20% | 한글 텍스트 정확도 (특히 전문 용어) |
| **수치 정확도** | 20% | 소수점 수치 (0.25%, 150개월 등) 정확 추출 여부 |

### 5.2 정성적 평가

| 평가 항목 | 확인 사항 |
|-----------|-----------|
| 응답 시간 | 페이지당 처리 시간 (초) |
| 비용 효율 | 페이지당 비용 비교 |
| 통합 용이성 | 기존 파이프라인에 연동하기 쉬운가? |
| 테이블 → JSON 변환 | 후처리 없이 구조화된 데이터를 얻을 수 있는가? |

### 5.3 Pass/Fail 기준

```
[MUST] 한글 텍스트 인식률 > 95%
[MUST] 소수점 수치 정확도 100% (0.25% → "0.25%" 정확 추출)
[MUST] 테이블 행/열 구조 인식 성공
[WANT] 페이지당 처리 시간 < 10초
[WANT] 전문 용어 인식 (유연물질, 붕해도, 활택혼합 등)
```

---

## 6. 테스트 실행 순서

```
Step 1: 환경 준비 (별도 테스트 계정)
  ├─ SageMaker 엔드포인트 생성 (Upstage Document OCR)
  ├─ Textract 접근 권한 확인
  └─ 테스트 PDF 2개 S3 업로드

Step 2: 개별 페이지 샘플 테스트 (Quick)
  ├─ 첨부파일3에서 3-4페이지 선택 → Upstage OCR + Textract 비교
  ├─ 첨부파일5에서 2-3페이지 선택 → Upstage OCR + Textract 비교
  └─ 결과를 results/ 폴더에 JSON으로 저장

Step 3: 테이블 집중 테스트 (Critical)
  ├─ 안정성 데이터 테이블 페이지 선택
  ├─ Textract TABLES 기능 vs Upstage OCR 테이블 인식 비교
  └─ Ground Truth 대비 셀 값 정확도 비교

Step 4: 전체 문서 테스트
  ├─ 첨부파일3 (47p) 전체 OCR
  ├─ 첨부파일5 (15p) 전체 OCR
  └─ 총 처리 시간 및 비용 기록

Step 5: 결과 정리 및 솔루션 선정
  ├─ 평가 기준 대비 점수표 작성
  ├─ 비용/정확도 트레이드오프 분석
  └─ Phase 2-3 파이프라인에 적용할 OCR 솔루션 확정
```

---

## 7. 예상 결과 및 의사결정 포인트

| 시나리오 | OCR 솔루션 선택 | 후속 조치 |
|----------|-----------------|-----------|
| Upstage OCR이 테이블 인식까지 우수 | Upstage OCR 단독 | SageMaker 엔드포인트를 프로덕션에 연동 |
| Textract의 테이블 인식이 더 우수 | Textract (TABLES) | `services/textract_parser.py` 신규 구현 |
| BDA 기존 구현이 충분 | BDA 유지 | 추가 구현 불필요, 바로 Phase 2 개발 |
| 모두 부족 — 후처리 필요 | OCR + Claude 후처리 | OCR 텍스트 → Claude로 구조화 (2단계 파이프라인) |

---

## 8. Phase 3 관련 메모 (별도 진행)

> Phase 3 (안정성 데이터 해석)은 이 OCR 테스트 결과를 반영하여 별도 진행 예정

### Phase 3 추가 발견 사항 (파일 분석 결과)

1. **첨부파일7 (Excel 통계분석)**
   - 저장수명 값 직접 읽기 가능: 21001=150개월, 21002=228개월, 21003=예측불가
   - Minitab 통계 출력(R², p-value, CI)은 **WMF 이미지로 매립** → openpyxl로 접근 불가
   - **대안**: 원시 데이터(F/G/H 컬럼, 0~18개월 × 3종 순도 × 3배치)로 `scipy.stats.linregress` 재계산 가능

2. **첨부파일6 (양식 Word)**
   - 16개 테이블 중 15개가 빈 셀 (결과 기재용)
   - 기준값은 Table 4에 있음: 용출 85%↑, 함량 90~110%, 총유연 2.0%↓
   - 사용기간 필드: 자유 텍스트 (Para 083-084)

3. **첨부파일5 (안정성 PDF) OCR 핵심**
   - 15페이지 전체 이미지 → 안정성 데이터 테이블이 핵심
   - 조건별(가속/중간/장기) × 기간별(개시~36개월) × 항목별 복잡한 표 구조
   - **테이블 OCR 정확도가 Phase 3 성패를 결정**
