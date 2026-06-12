# 과업 1 — PDF 파싱 검증 계획 (Bedrock 통합)

## 목표
`첨부파일1_원료_불순물_32s3_교정됨.pdf` 에서 화학기호, 분자식(Molecular Formula), 분자량(Molecular Weight) 등 원료 불순물 표를 정확히 파싱하고, 화학 구조식 이미지가 있을 경우 Bedrock Claude로 설명을 추출한다.

## PDF 사전 분석 결과
- `pdftotext` 로 텍스트 추출 가능 → 텍스트 레이어 존재 확인
- `Name & Structure` 컬럼에 화학 구조식이 포함되어 있으며, 해당 구조식은 **이미지로 삽입되어 있을 가능성 높음**
- Docling 파싱 후 `Picture` 요소 수를 확인하여 Bedrock 플러그인 필요 여부 최종 결정

---

## 기술 스택

| 역할 | 도구 |
|------|------|
| PDF 표 파싱 | **Docling** |
| 화학 구조식 이미지 인식 | **docling-bedrock-plugin** (Claude 3.5 Sonnet) |
| 데이터 정제 | **pandas** |
| 영→한 번역 | **Claude** (파싱과 동시 처리) |
| Word 양식 채우기 | **python-docx** (파싱 검증 후 다음 단계) |

---

## 환경 세팅

```bash
python -m venv .venv
source .venv/bin/activate
pip install docling pandas python-docx boto3
pip install -e docling-bedrock-plugin/
```

AWS 인증: IAM Role (EC2/ECS) 또는 로컬 개발 시 `~/.aws/credentials`

---

## 단계별 계획

### Step 1. Docling으로 PDF 파싱

```python
# parse_pdf.py
from docling.document_converter import DocumentConverter

converter = DocumentConverter()
result = converter.convert("송부용 파일/첨부파일1_원료_불순물_32s3_교정됨.pdf")

with open("output/parsed.md", "w") as f:
    f.write(result.document.export_to_markdown())
```

### Step 2. 파싱 결과 검증

- [ ] 표(Table) 구조 유지 여부
- [ ] 화학기호 (`Cl`, `Na` 등) 정상 인식
- [ ] 분자식 (`C₆H₁₂O₆`) 특수문자 깨짐 없음
- [ ] 분자량 수치 컬럼 정확성
- [ ] 불순물 항목명 (영문) 정상 추출

### Step 3. 화학 구조식 이미지 여부 확인

Docling 파싱 결과에서 `Picture` 타입 요소 존재 여부 확인:

```python
pictures = [el for el in result.document.body.children if el.label == "picture"]
print(f"구조식 이미지 수: {len(pictures)}")
```

- **이미지 없음** → Step 4 건너뛰고 Step 5로
- **이미지 있음** → Step 4 진행

### Step 4. (이미지 있을 경우) Bedrock으로 구조식 설명 추출

```python
from docling.datamodel.pipeline_options import PdfPipelineOptions
from docling_bedrock_plugin.pipeline_options import PictureDescriptionBedrockApiOptions

bedrock_options = PictureDescriptionBedrockApiOptions(
    model_id="anthropic.claude-sonnet-4-6",
    region_name="us-east-1",
    prompt="이 화학 구조식 이미지에서 화합물명, 분자식, 구조적 특징을 설명하세요.",
    max_tokens=300,
    temperature=0.2,
)

pipeline_options = PdfPipelineOptions()
pipeline_options.enable_remote_services = True
pipeline_options.picture_description_options = bedrock_options

converter = DocumentConverter(pipeline_options=pipeline_options)
result = converter.convert("송부용 파일/첨부파일1_원료_불순물_32s3_교정됨.pdf")
```

### Step 5. 불순물 데이터 추출 + 번역 (Claude 일괄 처리)

텍스트 파싱 결과를 Claude에게 전달하여 파싱 + 영→한 번역을 한 번에 처리:

```python
import boto3, json

bedrock = boto3.client("bedrock-runtime", region_name="us-east-1")

parsed_md = open("output/parsed.md").read()

prompt = f"""다음은 의약품 원료 불순물 PDF를 파싱한 결과입니다.
불순물 항목을 추출하여 아래 JSON 형식으로 반환하세요. 항목명은 영문→한글 번역 포함.

파싱 결과:
{parsed_md}

출력 형식:
[{{"name_en": "...", "name_ko": "...", "molecular_formula": "...", "molecular_weight": "..."}}]
"""

response = bedrock.invoke_model(
    modelId="anthropic.claude-sonnet-4-6",
    body=json.dumps({
        "anthropic_version": "bedrock-2023-05-31",
        "max_tokens": 2000,
        "temperature": 0.1,
        "messages": [{"role": "user", "content": prompt}]
    }),
    contentType="application/json",
    accept="application/json",
)

data = json.loads(json.loads(response["body"].read())["content"][0]["text"])
```

### Step 6. Word 양식 자동 채우기

```python
import pandas as pd
from docx import Document

df = pd.DataFrame(data)
doc = Document("송부용 파일/첨부파일2_23s32_v1.00_불순물_양식.docx")
# 양식 구조 확인 후 테이블 매핑 (다음 단계에서 구체화)
```

---

## 성공 기준

- 불순물 표 전체가 pandas DataFrame으로 변환 가능한 수준으로 파싱
- 화학식·분자량 컬럼 데이터 손실 없음
- 영→한 번역 결과가 Word 양식 컬럼과 1:1 매핑 가능

---

## AWS 환경 고려사항

| 항목 | 설정 |
|------|------|
| 인증 | IAM Role (EC2/ECS Task Role) — 코드에 키 하드코딩 금지 |
| Bedrock 모델 | `anthropic.claude-sonnet-4-6` (Sonnet) / `anthropic.claude-opus-4-6-v1` (Opus) |
| 리전 | `us-east-1` (Bedrock Claude 3.5 지원) |
| `enable_remote_services` | `True` 필수 (플러그인 요구사항) |
