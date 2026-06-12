# 시나리오 3: 의약품 인허가 문서 초안 자동 생성

## 1. 개요

### 1.1 목표
구조화된 연구 데이터와 Knowledge Base를 활용하여 의약품 인허가 관련 문서(CTD 형식 등)의 초안을 자동으로 생성하는 AI Agent 시스템 구축

### 1.2 고객 요구사항 매핑
- **요구사항 3**: LLM 기반 문서 자동화
- 구조화된 데이터를 포함하여 의약품 인허가 관련 문서의 초안 작성 및 자동화

### 1.3 기대 효과
- 인허가 문서 초안 작성 시간 70% 이상 단축
- 문서 형식 일관성 확보
- 규제 요건 누락 방지
- 연구원이 핵심 내용 검토에 집중 가능

---

## 2. 아키텍처

### 2.1 전체 구성도

```
┌─────────────────────────────────────────────────────────────────────┐
│                      사용자 인터페이스                               │
│                   (Web App - 문서 생성 요청)                         │
└───────────────────────────────┬─────────────────────────────────────┘
                                │
                                ▼
┌─────────────────────────────────────────────────────────────────────┐
│                    Amazon API Gateway                               │
└───────────────────────────────┬─────────────────────────────────────┘
                                │
                                ▼
┌─────────────────────────────────────────────────────────────────────┐
│                  Amazon Bedrock Agent                               │
│  ┌─────────────────────────────────────────────────────────────┐   │
│  │  Agent Instructions:                                        │   │
│  │  - 인허가 문서 작성 전문가                                   │   │
│  │  - CTD 형식 준수                                            │   │
│  │  - 출처 기반 작성                                           │   │
│  └─────────────────────────────────────────────────────────────┘   │
│                                                                     │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────────────────┐  │
│  │ Knowledge    │  │ Action       │  │ Agent Flow               │  │
│  │ Base 연결   │  │ Groups       │  │ (문서 생성 워크플로우)    │  │
│  └──────────────┘  └──────────────┘  └──────────────────────────┘  │
└───────────────────────────────┬─────────────────────────────────────┘
                                │
        ┌───────────────────────┼───────────────────────┐
        │                       │                       │
        ▼                       ▼                       ▼
┌───────────────────┐  ┌───────────────────┐  ┌───────────────────┐
│  Knowledge Base   │  │  구조화 데이터    │  │  문서 템플릿      │
│  (연구 문서)      │  │  (XML from S2)   │  │  (CTD Templates)  │
│                   │  │                   │  │                   │
│  - 임상시험 결과  │  │  - 정형화된      │  │  - Module 2.5     │
│  - 연구 논문      │  │    연구 데이터   │  │  - Module 2.7     │
│  - 가이드라인     │  │  - 품질 데이터   │  │  - Module 3       │
└───────────────────┘  └───────────────────┘  └───────────────────┘
                                │
                                ▼
┌─────────────────────────────────────────────────────────────────────┐
│                      문서 생성 출력                                  │
│  ┌─────────────────────────────────────────────────────────────┐   │
│  │  - Word/Markdown 형식 문서                                  │   │
│  │  - 인용 출처 목록                                           │   │
│  │  - 검토 필요 항목 하이라이트                                 │   │
│  └─────────────────────────────────────────────────────────────┘   │
└─────────────────────────────────────────────────────────────────────┘
```

### 2.2 Agent Flow 상세

```
┌─────────────────────────────────────────────────────────────────────┐
│                    Document Generation Agent Flow                    │
└─────────────────────────────────────────────────────────────────────┘

┌──────────────┐
│   사용자     │
│   요청 입력  │
│              │
│ "Module 2.5  │
│  임상개요    │
│  작성해줘"   │
└──────┬───────┘
       │
       ▼
┌──────────────────────────────────────┐
│  Step 1: 요청 분석                   │
│  ────────────────────────────────    │
│  - 문서 유형 식별 (CTD Module)       │
│  - 필요 데이터 항목 파악             │
│  - 템플릿 선택                       │
└──────────────┬───────────────────────┘
               │
               ▼
┌──────────────────────────────────────┐
│  Step 2: 데이터 수집                 │
│  ────────────────────────────────    │
│                                      │
│  ┌────────────┐  ┌────────────┐     │
│  │ Knowledge  │  │ 구조화     │     │
│  │ Base 검색  │  │ XML 조회   │     │
│  └─────┬──────┘  └─────┬──────┘     │
│        │               │            │
│        └───────┬───────┘            │
│                ▼                    │
│        데이터 통합 및 정리          │
└──────────────┬───────────────────────┘
               │
               ▼
┌──────────────────────────────────────┐
│  Step 3: 섹션별 초안 작성            │
│  ────────────────────────────────    │
│                                      │
│  [병렬 처리]                         │
│  ┌──────┐ ┌──────┐ ┌──────┐        │
│  │ 2.5.1│ │ 2.5.2│ │ 2.5.3│ ...   │
│  │서론  │ │약리  │ │독성  │        │
│  └──┬───┘ └──┬───┘ └──┬───┘        │
│     └────────┼────────┘            │
│              ▼                      │
│        섹션 초안 생성               │
└──────────────┬───────────────────────┘
               │
               ▼
┌──────────────────────────────────────┐
│  Step 4: 문서 조립 및 검토           │
│  ────────────────────────────────    │
│  - 섹션 통합                         │
│  - 일관성 검토                       │
│  - 누락 항목 식별                    │
│  - 출처 정리                         │
└──────────────┬───────────────────────┘
               │
               ▼
┌──────────────────────────────────────┐
│  Step 5: 출력 생성                   │
│  ────────────────────────────────    │
│  - Word/Markdown 변환               │
│  - 검토 필요 항목 표시              │
│  - 인용 출처 목록 첨부              │
└──────────────────────────────────────┘
```

### 2.3 CTD (Common Technical Document) 구조

```
┌─────────────────────────────────────────────────────────────────────┐
│                        CTD 문서 구조                                 │
└─────────────────────────────────────────────────────────────────────┘

Module 1: 행정 정보 및 처방 정보 (지역별 상이)
    └── 1.1 목차
    └── 1.2 신청서 양식
    └── 1.3 제품 정보

Module 2: CTD 요약 (공통 기술 문서)  ← [자동화 대상]
    ├── 2.1 CTD 목차
    ├── 2.2 CTD 서론
    ├── 2.3 품질 개요 (Quality Overall Summary)
    ├── 2.4 비임상 개요 (Nonclinical Overview)
    ├── 2.5 임상 개요 (Clinical Overview)          ← [데모 초점]
    │       ├── 2.5.1 제품 개발 근거
    │       ├── 2.5.2 생물약제학 개요
    │       ├── 2.5.3 임상약리학 개요
    │       ├── 2.5.4 유효성 개요
    │       ├── 2.5.5 안전성 개요
    │       └── 2.5.6 유익성-위해성 결론
    ├── 2.6 비임상 요약서
    └── 2.7 임상 요약서 (Clinical Summary)         ← [데모 초점]
            ├── 2.7.1 생물약제학 요약
            ├── 2.7.2 임상약리학 요약
            ├── 2.7.3 임상 유효성 요약
            ├── 2.7.4 임상 안전성 요약
            └── 2.7.5 참고문헌

Module 3: 품질 (Quality)
Module 4: 비임상 시험 보고서 (Nonclinical)
Module 5: 임상 시험 보고서 (Clinical)
```

---

## 3. AWS 서비스 목록

| 서비스 | 용도 | 예상 비용 (월) |
|--------|------|----------------|
| Amazon Bedrock Agent | 문서 생성 Agent | $30~100 |
| Amazon Bedrock (Claude) | LLM 추론 | $50~150 |
| Amazon Bedrock Knowledge Base | 연구 문서 RAG | $20~50 |
| Amazon S3 | 템플릿/출력 저장 | $5 |
| AWS Lambda | Action Group 핸들러 | $5 |
| Amazon API Gateway | REST API | $5 |
| Amazon DynamoDB | 생성 이력 관리 | $5 |
| Amazon CloudWatch | 로깅/모니터링 | $5 |

**예상 총 비용**: $125~325/월 (데모 규모 기준)

---

## 4. 인프라 구축 계획

### 4.1 Phase 1: 기반 인프라 (Day 1-2)

#### Task 1.1: S3 버킷 구조
```bash
/templates/
  /ctd/
    /module_2_5/           # 임상 개요 템플릿
      section_2_5_1.md
      section_2_5_2.md
      ...
    /module_2_7/           # 임상 요약서 템플릿
      section_2_7_1.md
      ...
  /guidelines/             # 작성 가이드라인
    ctd_writing_guide.md
    regulatory_terms.json

/outputs/
  /drafts/                 # 생성된 초안
  /reviews/                # 검토 완료 문서

/data/
  /structured/             # 시나리오 2에서 생성된 XML
```

#### Task 1.2: Knowledge Base 확장
- 시나리오 1의 Knowledge Base 재사용
- 추가 데이터 소스:
  - CTD 작성 가이드라인
  - 규제 용어집
  - 샘플 인허가 문서

#### Task 1.3: DynamoDB 테이블
```json
{
  "TableName": "oo-document-generation",
  "KeySchema": [
    {"AttributeName": "generation_id", "KeyType": "HASH"}
  ],
  "AttributeDefinitions": [
    {"AttributeName": "generation_id", "AttributeType": "S"}
  ],
  "GlobalSecondaryIndexes": [
    {
      "IndexName": "user-index",
      "KeySchema": [
        {"AttributeName": "user_id", "KeyType": "HASH"},
        {"AttributeName": "created_at", "KeyType": "RANGE"}
      ]
    }
  ]
}
```

### 4.2 Phase 2: 문서 템플릿 준비 (Day 2-3)

#### Task 2.1: CTD Module 2.5 템플릿 작성
```markdown
<!-- templates/ctd/module_2_5/section_2_5_1.md -->
# 2.5.1 제품 개발 근거 (Product Development Rationale)

## 개요
{product_name}은(는) {therapeutic_area}의 치료를 위해 개발된 {drug_class}입니다.

## 개발 배경
### 의학적 미충족 수요
{unmet_need_description}

### 작용 기전
{mechanism_of_action}

### 개발 전략
{development_strategy}

## 참고문헌
{references}

---
[검토 필요] 위 내용은 Knowledge Base 및 구조화 데이터를 기반으로 자동 생성되었습니다.
실제 제출 전 전문가 검토가 필요합니다.
```

#### Task 2.2: 섹션별 프롬프트 템플릿
```python
SECTION_PROMPTS = {
    "2.5.1": """
당신은 의약품 인허가 문서 전문 작성자입니다.
CTD Module 2.5.1 "제품 개발 근거" 섹션을 작성해주세요.

## 작성 가이드라인
1. 명확하고 간결한 문체 사용
2. 과학적 근거 기반 서술
3. 규제 기관 요구사항 준수
4. 모든 주장에 출처 명시

## 참고 데이터
### 구조화 데이터 (XML)
{structured_data}

### Knowledge Base 검색 결과
{kb_results}

## 출력 형식
Markdown 형식으로 작성하되, 다음 구조를 따르세요:
- 개요 (1-2 문단)
- 의학적 미충족 수요
- 작용 기전
- 개발 전략
- 참고문헌

검토가 필요한 부분은 [검토 필요] 태그로 표시해주세요.
""",

    "2.5.4": """
당신은 의약품 인허가 문서 전문 작성자입니다.
CTD Module 2.5.4 "유효성 개요" 섹션을 작성해주세요.
...
""",
    # ... 각 섹션별 프롬프트
}
```

### 4.3 Phase 3: Agent 구축 (Day 3-5)

#### Task 3.1: Agent 설정
```yaml
Agent Name: OOCTDWriterAgent
Foundation Model: anthropic.claude-3-5-sonnet-20241022-v2:0
Instruction: |
  당신은 OO제약의 의약품 인허가 문서 작성 전문 AI 어시스턴트입니다.

  ## 역할
  - CTD(Common Technical Document) 형식의 인허가 문서 초안 작성
  - 연구 데이터와 Knowledge Base를 기반으로 정확한 내용 작성
  - 규제 요건에 맞는 문서 구조 및 용어 사용

  ## 작성 원칙
  1. 모든 내용은 제공된 데이터와 문서에 근거
  2. 출처가 불명확한 내용은 [검토 필요] 표시
  3. 규제 기관(식약처, FDA, EMA)의 가이드라인 준수
  4. 전문 용어는 정확하게, 설명은 명확하게

  ## 출력 형식
  - Markdown 형식
  - 섹션별 제목과 구조 명확히 구분
  - 표, 그래프 설명 포함
  - 참고문헌 목록 첨부

  ## 금지 사항
  - 데이터에 없는 수치나 결과 생성 금지
  - 과장되거나 검증되지 않은 주장 금지
  - 경쟁사 제품 비방 금지
```

#### Task 3.2: Knowledge Base 연결
```python
# Knowledge Base 설정
kb_config = {
    "knowledge_base_id": "KB_ID_FROM_SCENARIO_1",
    "retrieval_configuration": {
        "vectorSearchConfiguration": {
            "numberOfResults": 10,
            "overrideSearchType": "HYBRID"
        }
    }
}
```

#### Task 3.3: Action Groups 정의
```yaml
Action Group: DocumentDataRetrieval
Description: 구조화된 연구 데이터(XML) 조회
Functions:
  - Name: get_structured_data
    Description: S3에서 구조화된 XML 데이터 조회
    Parameters:
      - document_type: string (clinical_trial, safety, quality)
      - study_id: string (optional)
    Returns:
      - xml_content: string
      - metadata: object

Action Group: DocumentGeneration
Description: 문서 섹션 생성 및 저장
Functions:
  - Name: generate_section
    Description: 특정 CTD 섹션 초안 생성
    Parameters:
      - module: string (2.5.1, 2.5.2, etc.)
      - context_data: object
    Returns:
      - section_content: string
      - citations: array

  - Name: save_draft
    Description: 생성된 초안을 S3에 저장
    Parameters:
      - document_id: string
      - content: string
      - format: string (markdown, docx)
    Returns:
      - s3_url: string
```

#### Task 3.4: Action Group Lambda 구현
```python
# lambda/action_groups/document_data.py
import boto3
import json
import xml.etree.ElementTree as ET

s3 = boto3.client('s3')

import os
import re

# [보안] 허용된 문서 유형과 Study ID 형식 제한
ALLOWED_DOCUMENT_TYPES = frozenset(['clinical_trial', 'safety', 'quality'])
STUDY_ID_PATTERN = re.compile(r'^[A-Za-z0-9\-]{1,50}$')

def get_structured_data(document_type: str, study_id: str = None):
    """구조화된 XML 데이터 조회"""

    # [보안] 입력값 검증 - Path Traversal 방지
    if document_type not in ALLOWED_DOCUMENT_TYPES:
        return {"error": f"Invalid document_type: {document_type}"}
    if study_id and not STUDY_ID_PATTERN.match(study_id):
        return {"error": f"Invalid study_id format: {study_id}"}

    # [보안] 버킷명은 환경변수에서 로드 (코드에 하드코딩 금지)
    bucket = os.environ['DOCUMENT_BUCKET']
    prefix = f'data/structured/{document_type}/'

    if study_id:
        key = f'{prefix}{study_id}.xml'
        response = s3.get_object(Bucket=bucket, Key=key)
        xml_content = response['Body'].read().decode('utf-8')
    else:
        # 최신 문서 조회
        response = s3.list_objects_v2(Bucket=bucket, Prefix=prefix)
        if response.get('Contents'):
            latest = sorted(response['Contents'],
                          key=lambda x: x['LastModified'],
                          reverse=True)[0]
            xml_response = s3.get_object(Bucket=bucket, Key=latest['Key'])
            xml_content = xml_response['Body'].read().decode('utf-8')
        else:
            return {"error": "No structured data found"}

    # XML 파싱하여 주요 정보 추출
    root = ET.fromstring(xml_content)
    metadata = {
        "study_id": root.find('.//StudyID').text if root.find('.//StudyID') is not None else None,
        "study_title": root.find('.//StudyTitle').text if root.find('.//StudyTitle') is not None else None,
    }

    return {
        "xml_content": xml_content,
        "metadata": metadata
    }


def handler(event, context):
    """Action Group Lambda 핸들러"""

    action = event['actionGroup']
    function = event['function']
    parameters = {p['name']: p['value'] for p in event.get('parameters', [])}

    if function == 'get_structured_data':
        result = get_structured_data(
            document_type=parameters.get('document_type'),
            study_id=parameters.get('study_id')
        )
    else:
        result = {"error": f"Unknown function: {function}"}

    return {
        'actionGroup': action,
        'function': function,
        'functionResponse': {
            'responseBody': {
                'TEXT': {
                    'body': json.dumps(result, ensure_ascii=False)
                }
            }
        }
    }
```

### 4.4 Phase 4: 프론트엔드 개발 (Day 5-6)

#### Task 4.1: Streamlit 문서 생성 UI
```python
# app.py
import streamlit as st
import boto3
import json
import time

st.set_page_config(
    page_title="인허가 문서 자동 생성",
    layout="wide"
)

st.title("의약품 인허가 문서 초안 생성")

# 사이드바 - 문서 유형 선택
st.sidebar.header("문서 설정")

document_type = st.sidebar.selectbox(
    "문서 유형",
    [
        "Module 2.5 - 임상 개요",
        "Module 2.7 - 임상 요약서",
        "Module 2.3 - 품질 개요"
    ]
)

section_options = {
    "Module 2.5 - 임상 개요": [
        "2.5.1 제품 개발 근거",
        "2.5.2 생물약제학 개요",
        "2.5.3 임상약리학 개요",
        "2.5.4 유효성 개요",
        "2.5.5 안전성 개요",
        "2.5.6 유익성-위해성 결론",
        "전체 문서"
    ],
    # ... 다른 모듈 옵션
}

selected_sections = st.sidebar.multiselect(
    "생성할 섹션",
    section_options.get(document_type, []),
    default=["2.5.1 제품 개발 근거"]
)

# 데이터 소스 선택
st.sidebar.header("데이터 소스")
use_structured_data = st.sidebar.checkbox("구조화 데이터 (XML) 사용", value=True)
use_knowledge_base = st.sidebar.checkbox("Knowledge Base 사용", value=True)

# 메인 영역
col1, col2 = st.columns([1, 2])

with col1:
    st.subheader("추가 지시사항")
    additional_instructions = st.text_area(
        "Agent에게 전달할 추가 지시사항",
        placeholder="예: 안전성 데이터를 자세히 기술해주세요.",
        height=150
    )

    study_id = st.text_input(
        "Study ID (선택사항)",
        placeholder="예: OO-2024-001"
    )

    if st.button("문서 생성 시작", type="primary"):
        st.session_state.generating = True
        st.session_state.progress = 0

with col2:
    st.subheader("생성된 문서")

    if st.session_state.get('generating'):
        with st.spinner("문서 생성 중..."):
            progress_bar = st.progress(0)
            status_text = st.empty()

            # Agent 호출 시뮬레이션
            for i, section in enumerate(selected_sections):
                status_text.text(f"생성 중: {section}")
                progress_bar.progress((i + 1) / len(selected_sections))
                time.sleep(2)  # 실제로는 Agent 호출

            st.session_state.generating = False
            st.success("문서 생성 완료!")

    # 생성된 문서 표시
    if st.session_state.get('generated_content'):
        st.markdown(st.session_state.generated_content)

        # 다운로드 버튼
        col_a, col_b = st.columns(2)
        with col_a:
            st.download_button(
                "Markdown 다운로드",
                st.session_state.generated_content,
                file_name="ctd_draft.md",
                mime="text/markdown"
            )
        with col_b:
            st.download_button(
                "Word 다운로드",
                # Word 변환 로직 필요
                st.session_state.generated_content,
                file_name="ctd_draft.docx",
                mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document"
            )
```

---

## 5. 데모 데이터 준비

### 5.1 Knowledge Base 콘텐츠

| 문서 유형 | 파일명 | 용도 |
|----------|--------|------|
| CTD 가이드라인 | ICH_M4_CTD_Guideline_KR.pdf | 문서 형식 참조 |
| 작성 가이드 | MFDS_CTD_작성가이드.pdf | 국내 규제 요건 |
| 샘플 문서 | Sample_Module_2_5.pdf | 작성 스타일 참조 |
| 규제 용어집 | Regulatory_Terms_KR_EN.json | 용어 일관성 |

### 5.2 구조화 데이터 (시나리오 2 연계)

```
/data/structured/
├── clinical_trial/
│   ├── OO-2024-001.xml      # 임상시험 결과
│   └── OO-2024-002.xml
├── safety/
│   └── OO-2024-001_safety.xml
└── quality/
    └── OO-2024-001_quality.xml
```

### 5.3 문서 템플릿

```
/templates/ctd/
├── module_2_5/
│   ├── 2_5_template.md      # 전체 템플릿
│   ├── 2_5_1_template.md    # 섹션별 템플릿
│   ├── 2_5_2_template.md
│   └── ...
└── module_2_7/
    ├── 2_7_template.md
    └── ...
```

---

## 6. 데모 서비스 개발

### 6.1 핵심 기능 명세

| 기능 | 설명 | 우선순위 |
|------|------|----------|
| 섹션 단위 생성 | 개별 CTD 섹션 초안 생성 | P0 |
| 출처 인용 | 답변에 데이터 출처 명시 | P0 |
| 검토 표시 | 확인 필요 항목 하이라이트 | P0 |
| 전체 문서 생성 | 여러 섹션 통합 생성 | P1 |
| Word 내보내기 | Markdown → DOCX 변환 | P1 |
| 버전 관리 | 생성 이력 및 비교 | P2 |
| 협업 검토 | 코멘트 및 수정 추적 | P2 |

### 6.2 Agent 대화 예시

```
[사용자]
Module 2.5.4 유효성 개요를 작성해줘. Study ID는 OO-2024-001이야.

[Agent]
Module 2.5.4 유효성 개요를 작성하겠습니다.

먼저 OO-2024-001 임상시험 데이터를 조회하겠습니다.

[Action: get_structured_data]
- document_type: clinical_trial
- study_id: OO-2024-001

데이터 조회 완료. Knowledge Base에서 관련 문서를 검색하겠습니다.

[Knowledge Base Query]
"OO-2024-001 유효성 결과 1차 평가변수"

---

# 2.5.4 유효성 개요 (Overview of Efficacy)

## 2.5.4.1 서론

본 개요는 [제품명]의 [적응증] 치료에 대한 유효성을 요약합니다.
총 1건의 피벗 임상시험(OO-2024-001)이 수행되었습니다.

## 2.5.4.2 주요 유효성 결과

### 1차 평가변수
- **평가변수**: 혈압 감소량 (mmHg)
- **결과**: -12.5 mmHg (95% CI: -15.2 ~ -9.8)
- **p-value**: <0.001
- **출처**: OO-2024-001 임상시험 보고서, Table 14.2.1

[검토 필요] 위약 대비 우월성 검정 결과 확인 필요

### 2차 평가변수
...

## 2.5.4.3 결론

OO-2024-001 임상시험 결과, [제품명]은 [적응증]에 대해
통계적으로 유의한 유효성을 입증하였습니다.

---

## 참고문헌
1. OO-2024-001 임상시험 보고서 (2024)
2. 식약처 의약품 허가 가이드라인 (2023)

---
[검토 필요 항목: 1개]
```

---

## 7. 일정 및 마일스톤

### 7.1 전체 일정 (7일)

```
Day 1: 기반 인프라 구축
       ├── S3 템플릿 구조 설정
       ├── DynamoDB 테이블 생성
       └── IAM 역할 설정

Day 2: 템플릿 및 데이터 준비
       ├── CTD 템플릿 작성 (Module 2.5, 2.7)
       ├── 가이드라인 문서 수집
       └── Knowledge Base 데이터 추가

Day 3: Agent 기본 설정
       ├── Bedrock Agent 생성
       ├── Knowledge Base 연결
       └── 기본 프롬프트 테스트

Day 4: Action Groups 개발
       ├── 데이터 조회 Lambda
       ├── 문서 저장 Lambda
       └── Action Group 연결

Day 5: Agent Flow 구현
       ├── 멀티스텝 워크플로우
       ├── 섹션별 생성 로직
       └── 통합 테스트

Day 6: 프론트엔드 개발
       ├── Streamlit UI 개발
       ├── API Gateway 연결
       └── Word 내보내기 기능

Day 7: 데모 준비
       ├── E2E 테스트
       ├── 데모 시나리오 작성
       └── 발표 자료 준비
```

### 7.2 마일스톤 체크포인트

| 마일스톤 | 완료 기준 | 목표일 |
|----------|-----------|--------|
| M1: 인프라 준비 | S3, DynamoDB, IAM 완료 | Day 1 |
| M2: 템플릿 준비 | CTD 템플릿 2개 모듈 완료 | Day 2 |
| M3: Agent 기본 동작 | 콘솔에서 간단한 문서 생성 | Day 3 |
| M4: Action Groups 동작 | 데이터 조회 및 저장 성공 | Day 4 |
| M5: 전체 흐름 동작 | 멀티섹션 문서 생성 성공 | Day 5 |
| M6: UI 완성 | 웹에서 문서 생성 및 다운로드 | Day 6 |
| M7: 데모 준비 | 리허설 완료 | Day 7 |

---

## 8. 리스크 및 고려사항

### 8.1 기술적 리스크

| 리스크 | 영향 | 완화 방안 |
|--------|------|-----------|
| Agent 응답 일관성 | 문서 품질 저하 | Few-shot 예시, 상세 프롬프트 |
| 긴 문서 생성 시 토큰 제한 | 문서 잘림 | 섹션별 분할 생성, 후처리 병합 |
| Knowledge Base 검색 정확도 | 관련 없는 내용 인용 | 검색 필터, 메타데이터 활용 |
| 할루시네이션 | 허위 데이터 생성 | 구조화 데이터 우선 사용, 출처 검증 |

### 8.2 규제 고려사항

| 항목 | 고려사항 |
|------|----------|
| 문서 정확성 | AI 생성 문서는 반드시 전문가 검토 필요 명시 |
| 데이터 추적성 | 모든 인용 출처 명확히 기록 |
| 버전 관리 | 생성 이력 및 수정 내역 보존 |
| 규제 기관 수용성 | AI 보조 작성 문서에 대한 규제 동향 모니터링 |

### 8.3 법적 고려사항

- AI 생성 문서에 대한 책임 소재 명확화
- 데이터 사용 동의 및 라이선스 확인
- 의약품 허가 신청 시 AI 사용 공개 여부 검토

### 8.4 보안 요구사항 (필수)

모든 서비스는 인터넷에 직접 노출되어서는 안 되며, VPC 내부에서만 접근 가능해야 한다.

| 항목 | 요구사항 | 적용 방법 |
|------|----------|----------|
| **네트워크 격리** | Lambda, EC2 등 컴퓨팅 리소스의 인터넷 직접 노출 금지 | Lambda를 프라이빗 서브넷에 배치, NAT Gateway로 아웃바운드만 허용 |
| **S3 버킷** | 퍼블릭 액세스 차단 | Block Public Access 활성화, IAM 역할 기반 버킷 정책, SSE-KMS 암호화 |
| **입력값 검증** | Action Group Lambda에서 document_type/study_id 검증 필수 | 허용 목록 화이트리스트 (`clinical_trial`, `safety`, `quality`), 정규식 패턴 검증 |
| **시크릿 관리** | 코드 내 버킷명/Agent ID 하드코딩 금지 | Lambda 환경변수 또는 SSM Parameter Store 사용 |
| **암호화** | 저장 및 전송 데이터 암호화 | S3 SSE-KMS, Bedrock API HTTPS |
| **Streamlit UI** | 미인증 접근 차단 | ALB + Cognito 인증 또는 Security Group IP 화이트리스트 |
| **Bedrock Agent** | Action Group Lambda 최소 권한 | S3 GetObject 권한을 특정 프리픽스(`data/structured/`)로 제한 |

---

## 9. 테스트 시나리오

### 9.1 기능 테스트

```yaml
TC-001:
  이름: 단일 섹션 생성
  입력: "2.5.1 제품 개발 근거 작성"
  기대결과:
    - Markdown 형식 문서 생성
    - 출처 인용 포함
    - [검토 필요] 태그 포함

TC-002:
  이름: 구조화 데이터 활용
  입력: "OO-2024-001 데이터로 2.5.4 작성"
  기대결과:
    - XML 데이터에서 수치 정확히 인용
    - 표 형식 데이터 포함

TC-003:
  이름: 전체 모듈 생성
  입력: "Module 2.5 전체 작성"
  기대결과:
    - 6개 섹션 순차 생성
    - 섹션 간 일관성 유지

TC-004:
  이름: Word 내보내기
  입력: 생성된 Markdown → DOCX 변환
  기대결과:
    - 서식 유지
    - 한글 깨짐 없음
```

### 9.2 품질 테스트

| 항목 | 평가 기준 |
|------|-----------|
| 정확성 | 인용된 수치가 원본 데이터와 일치 |
| 일관성 | 용어, 약어 사용 일관성 |
| 완성도 | 필수 섹션 누락 없음 |
| 형식 준수 | CTD 가이드라인 형식 준수 |

---

## 10. 향후 확장 계획

### 10.1 Phase 2 기능

- 다국어 지원 (영문 CTD 생성)
- 규제 기관별 템플릿 (FDA, EMA, PMDA)
- 자동 교차 참조 생성
- 문서 간 일관성 검사

### 10.2 통합 계획

```
┌─────────────────────────────────────────────────────────────────────┐
│                      통합 인허가 문서 플랫폼                          │
└─────────────────────────────────────────────────────────────────────┘

시나리오 1          시나리오 2          시나리오 3
(Q&A 챗봇)    →    (XML 구조화)    →   (문서 자동화)
    ↓                   ↓                   ↓
Knowledge Base  →  구조화 데이터  →   CTD 문서 초안
    │                   │                   │
    └───────────────────┴───────────────────┘
                        ↓
              통합 인허가 문서 관리 시스템
```

---

## 11. 참고 자료

- [ICH M4 CTD 가이드라인](https://www.ich.org/page/ctd)
- [식약처 의약품 허가 심사 가이드라인](https://www.mfds.go.kr)
- [Amazon Bedrock Agents 문서](https://docs.aws.amazon.com/bedrock/latest/userguide/agents.html)
- [Amazon Bedrock Agent Flows](https://docs.aws.amazon.com/bedrock/latest/userguide/flows.html)
