# 시나리오 2: 연구 데이터 XML 자동 구조화 파이프라인

## 1. 개요

### 1.1 목표
PDF, Word, Excel 형태의 연구 데이터를 자동으로 파싱하여 XML 기반의 구조화된 데이터로 변환하는 파이프라인 구축

### 1.2 고객 요구사항 매핑
- **요구사항 1**: 연구 데이터의 자동 구조화 (XML 기반)
- **요구사항 2**: ELN 데이터 연동 및 추출 (Raw Data → 표준 규격)
- XSD 스키마 기반 데이터 검증 포함

### 1.3 기대 효과
- 수작업 데이터 입력 시간 90% 이상 단축
- 데이터 형식 표준화로 시스템 간 연동 용이
- 인적 오류 최소화

---

## 2. 아키텍처

### 2.1 전체 구성도

```
┌─────────────────────────────────────────────────────────────────────┐
│                         입력 문서                                    │
│              (PDF / Word / Excel - 한글/영문 혼합)                   │
└───────────────────────────────┬─────────────────────────────────────┘
                                │
                                ▼
┌─────────────────────────────────────────────────────────────────────┐
│                         Amazon S3                                   │
│                    (Raw Document Storage)                           │
│                 s3://oo-poc/documents/raw/                      │
└───────────────────────────────┬─────────────────────────────────────┘
                                │ S3 Event Trigger
                                ▼
┌─────────────────────────────────────────────────────────────────────┐
│                     AWS Step Functions                              │
│                  (Document Processing Workflow)                     │
│  ┌─────────────────────────────────────────────────────────────┐   │
│  │                                                             │   │
│  │  ┌──────────┐    ┌──────────┐    ┌──────────┐    ┌──────┐  │   │
│  │  │ 문서유형 │ -> │ OCR/파싱 │ -> │ 구조화   │ -> │ 검증 │  │   │
│  │  │ 분류     │    │ 처리     │    │ 변환     │    │      │  │   │
│  │  └──────────┘    └──────────┘    └──────────┘    └──────┘  │   │
│  │                                                             │   │
│  └─────────────────────────────────────────────────────────────┘   │
└───────────────────────────────┬─────────────────────────────────────┘
                                │
        ┌───────────────────────┼───────────────────────┐
        │                       │                       │
        ▼                       ▼                       ▼
┌───────────────┐    ┌─────────────────┐    ┌─────────────────────┐
│ Upstage       │    │ Amazon Bedrock  │    │ Amazon S3           │
│ Document      │    │ Claude          │    │ (Output Storage)    │
│ Parse/OCR     │    │ (구조화/XML변환)│    │ /documents/output/  │
│ (한글 문서)   │    │                 │    │                     │
└───────────────┘    └─────────────────┘    └─────────────────────┘
        │                       │                       ▲
        │                       │                       │
        └───────────────────────┴───────────────────────┘
```

### 2.2 상세 처리 흐름

```
┌─────────────────────────────────────────────────────────────────────┐
│                    Step Functions Workflow                          │
└─────────────────────────────────────────────────────────────────────┘

┌──────────────┐
│    Start     │
└──────┬───────┘
       │
       ▼
┌──────────────────────────────────────┐
│  Step 1: 문서 유형 분류              │
│  ────────────────────────────────    │
│  - 파일 확장자 확인 (PDF/DOCX/XLSX)  │
│  - 언어 감지 (한글/영문/혼합)         │
│  - 문서 카테고리 분류                 │
│    (임상보고서/연구노트/품질기록)     │
└──────────────┬───────────────────────┘
               │
       ┌───────┴───────┐
       │               │
       ▼               ▼
┌──────────────┐ ┌──────────────┐
│  한글 포함   │ │  영문 전용   │
│  문서        │ │  문서        │
└──────┬───────┘ └──────┬───────┘
       │               │
       ▼               ▼
┌──────────────┐ ┌──────────────┐
│ Step 2-A:    │ │ Step 2-B:    │
│ Upstage OCR  │ │ Textract     │
│ Document     │ │ (표/양식)    │
│ Parse        │ │              │
└──────┬───────┘ └──────┬───────┘
       │               │
       └───────┬───────┘
               │
               ▼
┌──────────────────────────────────────┐
│  Step 3: Claude 구조화 변환          │
│  ────────────────────────────────    │
│  - 추출된 텍스트/표 분석             │
│  - XSD 스키마 매핑                   │
│  - XML 생성                          │
└──────────────┬───────────────────────┘
               │
               ▼
┌──────────────────────────────────────┐
│  Step 4: XML 검증                    │
│  ────────────────────────────────    │
│  - XSD 스키마 유효성 검사            │
│  - 필수 필드 확인                    │
│  - 데이터 타입 검증                  │
└──────────────┬───────────────────────┘
               │
       ┌───────┴───────┐
       │               │
       ▼               ▼
┌──────────────┐ ┌──────────────┐
│  검증 성공   │ │  검증 실패   │
│  → S3 저장   │ │  → 오류 로그 │
│  → 완료 알림 │ │  → 재처리    │
└──────────────┘ └──────────────┘
```

### 2.3 Upstage 연동 상세

```
┌─────────────────────────────────────────────────────────────────────┐
│                    Upstage Document Parse 연동                      │
└─────────────────────────────────────────────────────────────────────┘

[AWS Marketplace 제품]
- Upstage Document Parse: prodview-lv5bnpdco7xoq
- Upstage OCR: prodview-anvrh24vv3yiw

[연동 방식]
┌──────────┐      ┌────────────────┐      ┌──────────────┐
│  Lambda  │ ---> │ SageMaker      │ ---> │  Upstage     │
│  Handler │      │ Endpoint       │      │  Model       │
└──────────┘      └────────────────┘      └──────────────┘
                         또는
┌──────────┐      ┌────────────────┐
│  Lambda  │ ---> │ Upstage API    │  (외부 API 직접 호출)
│  Handler │      │ Endpoint       │
└──────────┘      └────────────────┘

[출력 형식 - Document Parse]
{
  "pages": [
    {
      "page_number": 1,
      "elements": [
        {
          "type": "text",
          "content": "...",
          "bounding_box": {...}
        },
        {
          "type": "table",
          "rows": [...],
          "columns": [...]
        }
      ]
    }
  ]
}
```

---

## 3. AWS 서비스 목록

| 서비스 | 용도 | 예상 비용 (월) |
|--------|------|----------------|
| Amazon S3 | 입출력 문서 저장 | $5 |
| AWS Step Functions | 워크플로우 오케스트레이션 | $10 |
| AWS Lambda | 개별 처리 단계 실행 | $5 |
| Amazon Textract | 영문 문서 OCR/표 추출 | $20~50 |
| **Upstage Document Parse** | 한글 문서 OCR/파싱 | $50~100 |
| Amazon Bedrock (Claude) | 구조화 변환 | $30~80 |
| Amazon SNS | 완료/오류 알림 | $1 |
| Amazon CloudWatch | 로깅/모니터링 | $5 |
| Amazon DynamoDB | 처리 상태 관리 | $5 |

**예상 총 비용**: $130~260/월 (데모 규모 기준)

---

## 4. 인프라 구축 계획

### 4.1 Phase 1: 기반 인프라 (Day 1-2)

#### Task 1.1: S3 버킷 구조 설정
```bash
# 버킷 생성
aws s3 mb s3://oo-pharm-poc-documents

# [보안 필수] 퍼블릭 액세스 차단
aws s3api put-public-access-block \
  --bucket oo-pharm-poc-documents \
  --public-access-block-configuration \
    "BlockPublicAcls=true,IgnorePublicAcls=true,BlockPublicPolicy=true,RestrictPublicBuckets=true"

# [보안 필수] 버킷 정책 - 허가된 IAM 역할만 접근 허용
aws s3api put-bucket-policy --bucket oo-pharm-poc-documents --policy '{
  "Version": "2012-10-17",
  "Statement": [{
    "Effect": "Deny",
    "Principal": "*",
    "Action": "s3:*",
    "Resource": [
      "arn:aws:s3:::oo-pharm-poc-documents",
      "arn:aws:s3:::oo-pharm-poc-documents/*"
    ],
    "Condition": {
      "StringNotLike": {
        "aws:PrincipalArn": [
          "arn:aws:iam::ACCOUNT_ID:role/OOPocLambdaRole",
          "arn:aws:iam::ACCOUNT_ID:role/OOPocStepFunctionsRole"
        ]
      }
    }
  }]
}'

# [보안 필수] 서버 측 암호화 활성화
aws s3api put-bucket-encryption --bucket oo-pharm-poc-documents \
  --server-side-encryption-configuration '{
    "Rules": [{"ApplyServerSideEncryptionByDefault": {"SSEAlgorithm": "aws:kms"}}]
  }'

# 폴더 구조
/documents/
  /raw/                    # 원본 문서 업로드
    /pdf/
    /docx/
    /xlsx/
  /parsed/                 # OCR/파싱 결과 (JSON)
  /structured/             # 구조화된 데이터 (XML)
  /failed/                 # 실패한 문서
/schemas/
  /xsd/                    # XSD 스키마 파일
/logs/
  /processing/             # 처리 로그
```

#### Task 1.2: IAM 역할 생성
```yaml
# StepFunctionsExecutionRole
Policies:
  - LambdaInvoke
  - S3ReadWrite
  - CloudWatchLogs

# LambdaProcessingRole
Policies:
  - S3ReadWrite
  - BedrockInvoke
  - TextractFullAccess
  - SageMakerInvoke (Upstage용)
  - DynamoDBReadWrite
```

#### Task 1.3: DynamoDB 테이블 생성
```json
{
  "TableName": "oo-document-processing",
  "KeySchema": [
    {"AttributeName": "document_id", "KeyType": "HASH"}
  ],
  "AttributeDefinitions": [
    {"AttributeName": "document_id", "AttributeType": "S"}
  ],
  "BillingMode": "PAY_PER_REQUEST"
}
```

### 4.2 Phase 2: Upstage 연동 (Day 2-3)

#### Task 2.1: AWS Marketplace 구독
1. AWS Console → Marketplace → "Upstage Document Parse" 검색
2. 구독 및 약관 동의
3. SageMaker 엔드포인트 배포 또는 API 키 발급

#### Task 2.2: Upstage 호출 Lambda 개발
```python
# lambda/upstage_parser/handler.py
import boto3
import json
import base64

import os
import re

# [보안] 허용된 버킷과 키 프리픽스를 환경변수로 관리
ALLOWED_BUCKET = os.environ['DOCUMENT_BUCKET']
ALLOWED_KEY_PREFIX = 'documents/raw/'
KEY_PATTERN = re.compile(r'^documents/raw/[a-zA-Z0-9_\-/]+\.(pdf|docx|xlsx)$')

def validate_s3_input(bucket: str, key: str):
    """[보안] S3 입력값 검증 - Path Traversal 방지"""
    if bucket != ALLOWED_BUCKET:
        raise ValueError(f"Unauthorized bucket: {bucket}")
    if '..' in key or key.startswith('/'):
        raise ValueError(f"Path traversal attempt: {key}")
    normalized = os.path.normpath(key)
    if not normalized.startswith(ALLOWED_KEY_PREFIX):
        raise ValueError(f"Key outside allowed prefix: {key}")
    if not KEY_PATTERN.match(key):
        raise ValueError(f"Invalid key format: {key}")

def handler(event, context):
    s3_client = boto3.client('s3')

    # [보안] S3 입력값 검증
    bucket = event['bucket']
    key = event['key']
    validate_s3_input(bucket, key)

    response = s3_client.get_object(Bucket=bucket, Key=key)
    document_bytes = response['Body'].read()

    # Upstage API 호출 (SageMaker Endpoint 방식)
    sagemaker_runtime = boto3.client('sagemaker-runtime')

    response = sagemaker_runtime.invoke_endpoint(
        EndpointName='upstage-document-parse-endpoint',
        ContentType='application/pdf',
        Body=document_bytes
    )

    result = json.loads(response['Body'].read())

    # 결과 저장
    output_key = key.replace('/raw/', '/parsed/').replace('.pdf', '.json')
    s3_client.put_object(
        Bucket=bucket,
        Key=output_key,
        Body=json.dumps(result, ensure_ascii=False),
        ContentType='application/json'
    )

    return {
        'statusCode': 200,
        'parsed_key': output_key,
        'page_count': len(result.get('pages', []))
    }
```

### 4.3 Phase 3: Claude 구조화 변환 (Day 3-4)

#### Task 3.1: XSD 스키마 정의
```xml
<!-- schemas/clinical_trial_report.xsd -->
<?xml version="1.0" encoding="UTF-8"?>
<xs:schema xmlns:xs="http://www.w3.org/2001/XMLSchema">

  <xs:element name="ClinicalTrialReport">
    <xs:complexType>
      <xs:sequence>
        <xs:element name="StudyInfo" type="StudyInfoType"/>
        <xs:element name="Subjects" type="SubjectsType"/>
        <xs:element name="Results" type="ResultsType"/>
        <xs:element name="Safety" type="SafetyType"/>
      </xs:sequence>
      <xs:attribute name="version" type="xs:string" use="required"/>
      <xs:attribute name="created_date" type="xs:date" use="required"/>
    </xs:complexType>
  </xs:element>

  <xs:complexType name="StudyInfoType">
    <xs:sequence>
      <xs:element name="StudyID" type="xs:string"/>
      <xs:element name="StudyTitle" type="xs:string"/>
      <xs:element name="Phase" type="xs:string"/>
      <xs:element name="Sponsor" type="xs:string"/>
      <xs:element name="StartDate" type="xs:date"/>
      <xs:element name="EndDate" type="xs:date"/>
    </xs:sequence>
  </xs:complexType>

  <xs:complexType name="SubjectsType">
    <xs:sequence>
      <xs:element name="TotalEnrolled" type="xs:integer"/>
      <xs:element name="Completed" type="xs:integer"/>
      <xs:element name="Discontinued" type="xs:integer"/>
      <xs:element name="Demographics" type="DemographicsType"/>
    </xs:sequence>
  </xs:complexType>

  <!-- ... 추가 타입 정의 ... -->

</xs:schema>
```

#### Task 3.2: Claude 변환 Lambda 개발
```python
# lambda/claude_structuring/handler.py
import boto3
import json

bedrock = boto3.client('bedrock-runtime')

def handler(event, context):
    s3_client = boto3.client('s3')

    # 파싱된 JSON 로드
    bucket = event['bucket']
    parsed_key = event['parsed_key']
    schema_key = event['schema_key']

    parsed_data = json.loads(
        s3_client.get_object(Bucket=bucket, Key=parsed_key)['Body'].read()
    )

    xsd_schema = s3_client.get_object(
        Bucket=bucket, Key=schema_key
    )['Body'].read().decode('utf-8')

    # Claude 프롬프트 구성
    prompt = f"""당신은 제약 연구 데이터를 XML로 구조화하는 전문가입니다.

다음 문서 파싱 결과를 분석하여 제공된 XSD 스키마에 맞는 XML로 변환해주세요.

## 문서 파싱 결과
```json
{json.dumps(parsed_data, ensure_ascii=False, indent=2)}
```

## XSD 스키마
```xml
{xsd_schema}
```

## 변환 규칙
1. 모든 필수 필드는 반드시 포함
2. 날짜 형식: YYYY-MM-DD
3. 숫자 데이터는 단위 제외하고 숫자만
4. 문서에서 찾을 수 없는 필드는 빈 값으로 표시
5. 한글 데이터는 그대로 유지

## 출력
유효한 XML 문서만 출력하세요. 설명이나 마크다운 코드블록 없이 XML만 출력합니다.
"""

    response = bedrock.invoke_model(
        modelId='anthropic.claude-3-5-sonnet-20241022-v2:0',
        body=json.dumps({
            'anthropic_version': 'bedrock-2023-05-31',
            'max_tokens': 8192,
            'messages': [
                {'role': 'user', 'content': prompt}
            ]
        })
    )

    result = json.loads(response['body'].read())
    xml_content = result['content'][0]['text']

    # XML 결과 저장
    output_key = parsed_key.replace('/parsed/', '/structured/').replace('.json', '.xml')
    s3_client.put_object(
        Bucket=bucket,
        Key=output_key,
        Body=xml_content.encode('utf-8'),
        ContentType='application/xml'
    )

    return {
        'statusCode': 200,
        'xml_key': output_key
    }
```

### 4.4 Phase 4: Step Functions 워크플로우 (Day 4-5)

#### Task 4.1: 상태 머신 정의
```json
{
  "Comment": "Document to XML Structuring Pipeline",
  "StartAt": "ClassifyDocument",
  "States": {
    "ClassifyDocument": {
      "Type": "Task",
      "Resource": "arn:aws:lambda:us-east-1:ACCOUNT:function:classify-document",
      "Next": "RouteByLanguage",
      "Catch": [{
        "ErrorEquals": ["States.ALL"],
        "Next": "HandleError"
      }]
    },

    "RouteByLanguage": {
      "Type": "Choice",
      "Choices": [
        {
          "Variable": "$.language",
          "StringEquals": "korean",
          "Next": "UpstageOCR"
        },
        {
          "Variable": "$.language",
          "StringEquals": "english",
          "Next": "TextractOCR"
        }
      ],
      "Default": "UpstageOCR"
    },

    "UpstageOCR": {
      "Type": "Task",
      "Resource": "arn:aws:lambda:us-east-1:ACCOUNT:function:upstage-parser",
      "Next": "ClaudeStructuring"
    },

    "TextractOCR": {
      "Type": "Task",
      "Resource": "arn:aws:lambda:us-east-1:ACCOUNT:function:textract-parser",
      "Next": "ClaudeStructuring"
    },

    "ClaudeStructuring": {
      "Type": "Task",
      "Resource": "arn:aws:lambda:us-east-1:ACCOUNT:function:claude-structuring",
      "Next": "ValidateXML"
    },

    "ValidateXML": {
      "Type": "Task",
      "Resource": "arn:aws:lambda:us-east-1:ACCOUNT:function:validate-xml",
      "Next": "CheckValidation"
    },

    "CheckValidation": {
      "Type": "Choice",
      "Choices": [
        {
          "Variable": "$.is_valid",
          "BooleanEquals": true,
          "Next": "SaveAndNotify"
        }
      ],
      "Default": "HandleValidationError"
    },

    "SaveAndNotify": {
      "Type": "Task",
      "Resource": "arn:aws:lambda:us-east-1:ACCOUNT:function:save-and-notify",
      "End": true
    },

    "HandleValidationError": {
      "Type": "Task",
      "Resource": "arn:aws:lambda:us-east-1:ACCOUNT:function:handle-validation-error",
      "Next": "ClaudeStructuring",
      "ResultPath": "$.retry_context"
    },

    "HandleError": {
      "Type": "Task",
      "Resource": "arn:aws:lambda:us-east-1:ACCOUNT:function:handle-error",
      "End": true
    }
  }
}
```

---

## 5. 데모 데이터 준비

### 5.1 샘플 문서 구성

| 문서 유형 | 파일명 | 언어 | 특징 |
|----------|--------|------|------|
| 임상시험 보고서 | clinical_trial_report_01.pdf | 한글 | 표, 그래프 포함 |
| 연구 노트 | research_note_01.pdf | 한글/영문 혼합 | 수기 데이터 |
| 품질 검사 결과 | quality_test_01.xlsx | 한글 | 정형 데이터 |
| 안전성 보고서 | safety_report_01.docx | 영문 | 긴 텍스트 |

### 5.2 XSD 스키마 준비

```
/schemas/xsd/
├── clinical_trial_report.xsd    # 임상시험 보고서
├── research_note.xsd            # 연구 노트
├── quality_test.xsd             # 품질 검사
└── safety_report.xsd            # 안전성 보고서
```

### 5.3 예상 출력 XML 샘플

```xml
<?xml version="1.0" encoding="UTF-8"?>
<ClinicalTrialReport version="1.0" created_date="2024-03-15">
  <StudyInfo>
    <StudyID>OO-2024-001</StudyID>
    <StudyTitle>XX 약물의 제2상 임상시험</StudyTitle>
    <Phase>Phase 2</Phase>
    <Sponsor>OO제약</Sponsor>
    <StartDate>2023-06-01</StartDate>
    <EndDate>2024-02-28</EndDate>
  </StudyInfo>

  <Subjects>
    <TotalEnrolled>150</TotalEnrolled>
    <Completed>142</Completed>
    <Discontinued>8</Discontinued>
    <Demographics>
      <AgeRange>
        <Min>25</Min>
        <Max>65</Max>
        <Mean>45.3</Mean>
      </AgeRange>
      <Gender>
        <Male>78</Male>
        <Female>72</Female>
      </Gender>
    </Demographics>
  </Subjects>

  <Results>
    <PrimaryEndpoint>
      <Name>혈압 감소량</Name>
      <Value>-12.5</Value>
      <Unit>mmHg</Unit>
      <PValue>0.001</PValue>
    </PrimaryEndpoint>
  </Results>

  <Safety>
    <AdverseEvents>
      <Total>23</Total>
      <Serious>2</Serious>
      <Common>
        <Event name="두통" count="8"/>
        <Event name="오심" count="5"/>
      </Common>
    </AdverseEvents>
  </Safety>
</ClinicalTrialReport>
```

---

## 6. 데모 서비스 개발

### 6.1 프론트엔드 UI

#### Streamlit 대시보드
```python
# app.py
import streamlit as st
import boto3
import json
import time

st.set_page_config(page_title="문서 XML 변환", layout="wide")
st.title("연구 데이터 XML 자동 구조화")

# 사이드바 - 스키마 선택
schema_options = {
    "임상시험 보고서": "clinical_trial_report.xsd",
    "연구 노트": "research_note.xsd",
    "품질 검사": "quality_test.xsd",
    "안전성 보고서": "safety_report.xsd"
}
selected_schema = st.sidebar.selectbox("대상 스키마", list(schema_options.keys()))

# 파일 업로드
uploaded_file = st.file_uploader(
    "문서를 업로드하세요 (PDF, DOCX, XLSX)",
    type=['pdf', 'docx', 'xlsx']
)

col1, col2 = st.columns(2)

with col1:
    st.subheader("원본 문서")
    if uploaded_file:
        st.info(f"파일명: {uploaded_file.name}")
        st.info(f"크기: {uploaded_file.size / 1024:.1f} KB")

        if st.button("변환 시작"):
            # S3 업로드 및 Step Functions 실행
            with st.spinner("처리 중..."):
                # ... 처리 로직 ...
                progress_bar = st.progress(0)
                for i in range(100):
                    time.sleep(0.1)
                    progress_bar.progress(i + 1)
            st.success("변환 완료!")

with col2:
    st.subheader("변환된 XML")
    # XML 결과 표시
    xml_result = st.session_state.get('xml_result', '')
    if xml_result:
        st.code(xml_result, language='xml')
        st.download_button(
            "XML 다운로드",
            xml_result,
            file_name="output.xml",
            mime="application/xml"
        )
```

### 6.2 API 엔드포인트

```yaml
POST /convert:
  description: 문서 변환 요청
  request:
    body:
      file: binary
      schema_type: string
  response:
    execution_id: string
    status: "STARTED"

GET /status/{execution_id}:
  description: 변환 상태 조회
  response:
    status: "RUNNING" | "SUCCEEDED" | "FAILED"
    progress: number
    result_url: string (if succeeded)

GET /download/{document_id}:
  description: 결과 XML 다운로드
  response:
    content_type: application/xml
    body: XML content
```

---

## 7. 일정 및 마일스톤

### 7.1 전체 일정 (7일)

```
Day 1: 기반 인프라 구축
       ├── S3 버킷 및 폴더 구조
       ├── IAM 역할 생성
       └── DynamoDB 테이블 생성

Day 2: Upstage 연동
       ├── AWS Marketplace 구독
       ├── SageMaker 엔드포인트 배포
       └── 연동 테스트

Day 3: OCR/파싱 Lambda 개발
       ├── Upstage 파서 Lambda
       ├── Textract 파서 Lambda
       └── 문서 분류 Lambda

Day 4: Claude 구조화 개발
       ├── XSD 스키마 정의
       ├── Claude 변환 Lambda
       └── XML 검증 Lambda

Day 5: Step Functions 통합
       ├── 상태 머신 정의
       ├── 오류 처리 구현
       └── E2E 테스트

Day 6: 프론트엔드 개발
       ├── Streamlit UI 개발
       ├── API Gateway 설정
       └── 통합 테스트

Day 7: 데모 준비
       ├── 샘플 데이터 테스트
       ├── 데모 시나리오 작성
       └── 문서화
```

### 7.2 마일스톤 체크포인트

| 마일스톤 | 완료 기준 | 목표일 |
|----------|-----------|--------|
| M1: 인프라 준비 | S3, IAM, DynamoDB 완료 | Day 1 |
| M2: Upstage 연동 | 한글 PDF OCR 성공 | Day 2 |
| M3: 파싱 완료 | 모든 문서 유형 파싱 성공 | Day 3 |
| M4: XML 변환 | Claude 변환 + 검증 성공 | Day 4 |
| M5: 워크플로우 완성 | Step Functions E2E 성공 | Day 5 |
| M6: UI 완성 | 웹 UI에서 전체 흐름 동작 | Day 6 |
| M7: 데모 준비 | 리허설 완료 | Day 7 |

---

## 8. 리스크 및 고려사항

### 8.1 기술적 리스크

| 리스크 | 영향 | 완화 방안 |
|--------|------|-----------|
| Upstage OCR 정확도 | 변환 품질 저하 | 사전 테스트, 후처리 로직 |
| Claude 할루시네이션 | 잘못된 XML 생성 | 엄격한 XSD 검증, 재시도 로직 |
| 복잡한 표 파싱 실패 | 데이터 누락 | 표 전용 처리 로직, 수동 검토 플래그 |
| Step Functions 타임아웃 | 대용량 문서 실패 | 비동기 처리, 청킹 |

### 8.2 데이터 품질 이슈

| 이슈 | 대응 방안 |
|------|-----------|
| 스캔 품질 저하 | 이미지 전처리 (노이즈 제거, 대비 조정) |
| 다단 레이아웃 | 레이아웃 분석 후 순서 재정렬 |
| 손글씨 포함 | OCR 신뢰도 점수 기반 수동 검토 요청 |
| 특수 문자/수식 | 별도 처리 로직 또는 이미지로 보존 |

### 8.3 XSD 스키마 설계 고려사항

- OO제약의 실제 데이터 구조 파악 필요
- ICH CTD 형식 참조 권장
- 확장 가능한 스키마 설계 (네임스페이스 활용)
- 버전 관리 전략 수립

### 8.4 보안 요구사항 (필수)

모든 서비스는 인터넷에 직접 노출되어서는 안 되며, VPC 내부에서만 접근 가능해야 한다.

| 항목 | 요구사항 | 적용 방법 |
|------|----------|----------|
| **네트워크 격리** | Lambda, EC2 등 컴퓨팅 리소스의 인터넷 직접 노출 금지 | Lambda를 프라이빗 서브넷에 배치, NAT Gateway로 아웃바운드만 허용 |
| **S3 버킷** | 퍼블릭 액세스 차단 | Block Public Access 활성화, IAM 역할 기반 버킷 정책, SSE-KMS 암호화 |
| **입력값 검증** | Lambda에서 S3 bucket/key 외부 입력 검증 필수 | Path Traversal 방지 (허용 버킷/프리픽스 화이트리스트, `..` 차단) |
| **시크릿 관리** | 코드 내 버킷명/엔드포인트 하드코딩 금지 | Lambda 환경변수 또는 SSM Parameter Store 사용 |
| **암호화** | 저장 및 전송 데이터 암호화 | S3 SSE-KMS, SageMaker Endpoint HTTPS |
| **Streamlit UI** | 미인증 접근 차단 | ALB + Cognito 인증 또는 Security Group IP 화이트리스트 |
| **Step Functions** | 실행 권한 최소화 | IAM 역할에 필요한 Lambda만 Invoke 허용, 리소스 ARN 명시 |

---

## 9. 테스트 시나리오

### 9.1 단위 테스트

```yaml
UT-001:
  대상: Upstage OCR Lambda
  입력: 한글 PDF (표 포함)
  기대: JSON 파싱 결과, 표 데이터 정확 추출

UT-002:
  대상: Claude 구조화 Lambda
  입력: 파싱된 JSON + XSD
  기대: 유효한 XML 생성

UT-003:
  대상: XML 검증 Lambda
  입력: 생성된 XML + XSD
  기대: 검증 통과/실패 정확 판단
```

### 9.2 통합 테스트

```yaml
IT-001:
  이름: 한글 PDF 전체 흐름
  입력: 한글 임상시험 보고서 PDF
  기대:
    - Upstage OCR 정상 처리
    - Claude XML 변환 성공
    - XSD 검증 통과
    - S3 저장 완료

IT-002:
  이름: 영문 문서 흐름
  입력: 영문 안전성 보고서 PDF
  기대:
    - Textract 정상 처리
    - Claude XML 변환 성공

IT-003:
  이름: 오류 복구 흐름
  입력: 잘못된 형식의 PDF
  기대:
    - 오류 감지 및 로깅
    - 실패 폴더로 이동
    - 알림 발송
```

### 9.3 성능 테스트

| 메트릭 | 목표값 |
|--------|--------|
| 10페이지 PDF 처리 시간 | < 60초 |
| 50페이지 PDF 처리 시간 | < 5분 |
| 동시 처리 문서 수 | 10개 |

---

## 10. 참고 자료

- [AWS Step Functions 문서](https://docs.aws.amazon.com/step-functions/)
- [Amazon Textract 문서](https://docs.aws.amazon.com/textract/)
- [Upstage Document AI](https://www.upstage.ai/document-ai)
- [ICH CTD 가이드라인](https://www.ich.org/page/ctd)
