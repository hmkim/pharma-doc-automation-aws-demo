# 시나리오 1: 의약품 연구 문서 Q&A 챗봇

## 1. 개요

### 1.1 목표
연구 문서(PDF)를 Knowledge Base에 업로드하고, AI Agent가 문서 내용에 대해 정확한 답변을 제공하는 RAG 기반 챗봇 구축

### 1.2 고객 요구사항 매핑
- 연구 데이터 활용 기반 마련
- LLM 기반 문서 검색 및 질의응답 역량 시연
- 시나리오 2, 3의 기반 인프라 구축

### 1.3 기대 효과
- 연구원이 수백 페이지 문서를 일일이 검색하지 않고 자연어로 질문
- 답변에 출처(페이지, 섹션) 포함으로 신뢰성 확보
- 신규 연구원 온보딩 시간 단축

---

## 2. 아키텍처

### 2.1 전체 구성도

```
┌─────────────────────────────────────────────────────────────────────┐
│                         사용자 인터페이스                             │
│                    (Streamlit / React Web App)                      │
└───────────────────────────────┬─────────────────────────────────────┘
                                │ HTTPS
                                ▼
┌─────────────────────────────────────────────────────────────────────┐
│                      Amazon API Gateway                             │
│                    (REST API / WebSocket)                           │
└───────────────────────────────┬─────────────────────────────────────┘
                                │
                                ▼
┌─────────────────────────────────────────────────────────────────────┐
│                        AWS Lambda                                   │
│                   (Agent 호출 핸들러)                                │
└───────────────────────────────┬─────────────────────────────────────┘
                                │
                                ▼
┌─────────────────────────────────────────────────────────────────────┐
│                    Amazon Bedrock Agent                             │
│              ┌────────────────────────────────────┐                 │
│              │  - Claude 3.5 Sonnet / Opus        │                 │
│              │  - Knowledge Base 연결             │                 │
│              │  - Prompt Template 설정            │                 │
│              └────────────────────────────────────┘                 │
└───────────────────────────────┬─────────────────────────────────────┘
                                │ RAG Query
                                ▼
┌─────────────────────────────────────────────────────────────────────┐
│                  Amazon Bedrock Knowledge Base                      │
│              ┌────────────────────────────────────┐                 │
│              │  - Data Source: S3                 │                 │
│              │  - Embedding: Titan Embeddings     │                 │
│              │  - Vector Store: OpenSearch        │                 │
│              │  - Chunking Strategy: Semantic     │                 │
│              └────────────────────────────────────┘                 │
└───────────────────────────────┬─────────────────────────────────────┘
                                │
                                ▼
┌───────────────────────────────────────┬─────────────────────────────┐
│            Amazon S3                  │   Amazon OpenSearch         │
│     (PDF 문서 원본 저장)               │   Serverless                │
│                                       │   (벡터 인덱스 저장)          │
└───────────────────────────────────────┴─────────────────────────────┘
```

### 2.2 데이터 흐름

```
[문서 업로드 흐름]
PDF 업로드 → S3 버킷 → Knowledge Base 자동 동기화 → 청킹 → 임베딩 → OpenSearch 인덱싱

[질의응답 흐름]
사용자 질문 → API Gateway → Lambda → Bedrock Agent
                                         ↓
                                   Knowledge Base 검색
                                         ↓
                                   관련 청크 반환
                                         ↓
                                   Claude가 답변 생성
                                         ↓
                                   출처 포함 응답 반환
```

---

## 3. AWS 서비스 목록

| 서비스 | 용도 | 예상 비용 (월) |
|--------|------|----------------|
| Amazon S3 | PDF 문서 저장 | $1 미만 |
| Amazon Bedrock Knowledge Base | RAG 파이프라인 | $10~50 |
| Amazon Bedrock (Claude) | LLM 추론 | $20~100 |
| Amazon Titan Embeddings | 문서 임베딩 | $5~20 |
| Amazon OpenSearch Serverless | 벡터 저장소 | $20~50 |
| AWS Lambda | API 핸들러 | $1 미만 |
| Amazon API Gateway | REST API | $1 미만 |
| Amazon CloudWatch | 로깅/모니터링 | $5 |

**예상 총 비용**: $60~230/월 (데모 규모 기준)

---

## 4. 인프라 구축 계획

### 4.1 Phase 1: 기반 인프라 (Day 1-2)

#### Task 1.1: S3 버킷 생성
```bash
# 버킷 이름 규칙: oo-pharm-poc-{env}-{region}
aws s3 mb s3://oo-pharm-poc-dev-us-east-1

# [보안 필수] 퍼블릭 액세스 차단
aws s3api put-public-access-block \
  --bucket oo-pharm-poc-dev-us-east-1 \
  --public-access-block-configuration \
    "BlockPublicAcls=true,IgnorePublicAcls=true,BlockPublicPolicy=true,RestrictPublicBuckets=true"

# [보안 필수] 버킷 정책 - 허가된 IAM 역할만 접근 허용
aws s3api put-bucket-policy --bucket oo-pharm-poc-dev-us-east-1 --policy '{
  "Version": "2012-10-17",
  "Statement": [{
    "Effect": "Deny",
    "Principal": "*",
    "Action": "s3:*",
    "Resource": [
      "arn:aws:s3:::oo-pharm-poc-dev-us-east-1",
      "arn:aws:s3:::oo-pharm-poc-dev-us-east-1/*"
    ],
    "Condition": {
      "StringNotLike": {
        "aws:PrincipalArn": [
          "arn:aws:iam::ACCOUNT_ID:role/OOPocLambdaRole",
          "arn:aws:iam::ACCOUNT_ID:role/OOPocKnowledgeBaseRole",
          "arn:aws:iam::ACCOUNT_ID:role/OOPocBedrockAgentRole"
        ]
      }
    }
  }]
}'

# 폴더 구조
/documents/
  /raw/           # 원본 PDF
  /processed/     # 전처리된 문서
/outputs/
  /responses/     # 응답 로그
```

#### Task 1.2: IAM 역할 생성
- `OOPocBedrockAgentRole`: Bedrock Agent 실행 역할
- `OOPocLambdaRole`: Lambda 실행 역할
- `OOPocKnowledgeBaseRole`: Knowledge Base 데이터 소스 접근 역할

#### Task 1.3: VPC/네트워크 (필수)
- **[보안 필수] 모든 서비스는 VPC 내부에서만 접근 가능하도록 구성**
- VPC Endpoint 생성: Bedrock, S3, OpenSearch Serverless, SageMaker
- Lambda를 프라이빗 서브넷에 배치
- API Gateway는 `PRIVATE` 타입으로 생성하여 VPC Endpoint 경유만 허용
- NAT Gateway를 통한 아웃바운드만 허용 (인바운드 인터넷 접근 차단)
```bash
# API Gateway VPC Endpoint 생성
aws ec2 create-vpc-endpoint \
  --vpc-id vpc-XXXXXXXX \
  --service-name com.amazonaws.us-east-1.execute-api \
  --vpc-endpoint-type Interface \
  --subnet-ids subnet-XXXXXXXX \
  --security-group-ids sg-XXXXXXXX

# Bedrock VPC Endpoint
aws ec2 create-vpc-endpoint \
  --vpc-id vpc-XXXXXXXX \
  --service-name com.amazonaws.us-east-1.bedrock-runtime \
  --vpc-endpoint-type Interface \
  --subnet-ids subnet-XXXXXXXX \
  --security-group-ids sg-XXXXXXXX
```

### 4.2 Phase 2: Knowledge Base 구축 (Day 2-3)

#### Task 2.1: OpenSearch Serverless 컬렉션 생성
```json
{
  "name": "oo-pharm-kb-collection",
  "type": "VECTORSEARCH",
  "standbyReplicas": "DISABLED"
}
```

**[보안 필수] 네트워크 정책 - VPC Endpoint 전용 접근**
```bash
aws opensearchserverless create-security-policy \
  --name "oo-pharm-kb-network" \
  --type network \
  --policy '[{
    "Rules": [{"ResourceType": "collection", "Resource": ["collection/oo-pharm-kb-collection"]}],
    "AllowFromPublic": false,
    "SourceVPCEs": ["vpce-XXXXXXXX"]
  }]'
```

**[보안 필수] 데이터 액세스 정책 - Knowledge Base 역할만 허용**
```bash
aws opensearchserverless create-access-policy \
  --name "oo-pharm-kb-access" \
  --type data \
  --policy '[{
    "Rules": [
      {"ResourceType": "index", "Resource": ["index/oo-pharm-kb-collection/*"],
       "Permission": ["aoss:ReadDocument", "aoss:WriteDocument", "aoss:CreateIndex"]}
    ],
    "Principal": ["arn:aws:iam::ACCOUNT_ID:role/OOPocKnowledgeBaseRole"]
  }]'
```

#### Task 2.2: Knowledge Base 생성
- 데이터 소스: S3 버킷 연결
- 임베딩 모델: Amazon Titan Embeddings G1 - Text
- 청킹 전략: Semantic chunking (권장)
  - Max tokens: 512
  - Overlap: 20%

#### Task 2.3: 동기화 설정
- 수동 동기화 (데모용)
- S3 이벤트 트리거 자동 동기화 (선택)

### 4.3 Phase 3: Bedrock Agent 구축 (Day 3-4)

#### Task 3.1: Agent 생성
```yaml
Agent Name: OOPharmQAAgent
Foundation Model: anthropic.claude-3-5-sonnet-20241022-v2:0
Instruction: |
  당신은 OO제약의 연구 문서 전문 어시스턴트입니다.

  역할:
  - 연구 문서에 대한 질문에 정확하게 답변
  - 답변 시 반드시 출처(문서명, 페이지)를 명시
  - 문서에 없는 내용은 "해당 정보가 문서에 없습니다"라고 답변

  답변 형식:
  1. 핵심 답변
  2. 상세 설명
  3. 출처: [문서명, 페이지 번호]
```

#### Task 3.2: Knowledge Base 연결
- Agent에 Knowledge Base 연결
- Retrieval configuration 설정
  - Number of results: 5
  - Search type: HYBRID

### 4.4 Phase 4: API 구축 (Day 4-5)

#### Task 4.1: Lambda 함수 개발
```python
# handler.py
import boto3
import json
import os
import re
import uuid

bedrock_agent_runtime = boto3.client('bedrock-agent-runtime')

# [보안] 입력값 검증 상수
MAX_QUESTION_LEN = 2000
SESSION_ID_PATTERN = re.compile(r'^[a-zA-Z0-9\-]{8,64}$')

def lambda_handler(event, context):
    # [보안] 요청 본문 파싱 및 검증
    try:
        body = json.loads(event['body'])
    except (json.JSONDecodeError, TypeError):
        return {'statusCode': 400, 'body': json.dumps({'error': 'Invalid JSON'})}

    # [보안] 질문 길이 검증
    user_question = body.get('question', '').strip()
    if not user_question or len(user_question) > MAX_QUESTION_LEN:
        return {'statusCode': 400, 'body': json.dumps({'error': 'Invalid question'})}

    # [보안] session_id 형식 검증 (외부 입력 불신)
    raw_session = body.get('session_id', '')
    if raw_session and not SESSION_ID_PATTERN.match(raw_session):
        return {'statusCode': 400, 'body': json.dumps({'error': 'Invalid session_id'})}
    session_id = raw_session or str(uuid.uuid4())

    # [보안] 리소스 ID는 환경변수에서 로드 (코드에 하드코딩 금지)
    response = bedrock_agent_runtime.invoke_agent(
        agentId=os.environ['BEDROCK_AGENT_ID'],
        agentAliasId=os.environ['BEDROCK_AGENT_ALIAS_ID'],
        sessionId=session_id,
        inputText=user_question
    )

    # 스트리밍 응답 처리
    answer = ""
    citations = []
    for evt in response['completion']:
        if 'chunk' in evt:
            answer += evt['chunk']['bytes'].decode()
        if 'attribution' in evt:
            citations.extend(evt['attribution']['citations'])

    return {
        'statusCode': 200,
        'body': json.dumps({
            'answer': answer,
            'citations': citations
        }, ensure_ascii=False)
    }
```

#### Task 4.2: API Gateway 설정
- **[보안 필수] REST API를 `PRIVATE` 타입으로 생성** (VPC Endpoint 경유만 허용)
- POST /chat 엔드포인트
- **[보안 필수] CORS AllowOrigins를 서비스 도메인으로 제한** (와일드카드 `*` 금지)
- **[보안 필수] API Key 인증 + Usage Plan (Rate Limiting) 적용**
- Resource Policy로 VPC Endpoint 외 접근 차단
```json
{
  "Version": "2012-10-17",
  "Statement": [{
    "Effect": "Deny",
    "Principal": "*",
    "Action": "execute-api:Invoke",
    "Resource": "arn:aws:execute-api:*:*:*",
    "Condition": {
      "StringNotEquals": { "aws:SourceVpce": "vpce-XXXXXXXX" }
    }
  }]
}
```

---

## 5. 데모 데이터 준비

### 5.1 데이터 소스 후보

| 소스 | 설명 | 장점 | 단점 |
|------|------|------|------|
| 식약처 가이드라인 | 의약품 허가 심사 가이드 | 공개 자료, 한글 | 일반적 내용 |
| ClinicalTrials.gov | 임상시험 결과 보고서 | 실제 연구 데이터 | 영문 |
| PubMed 논문 | 의약 연구 논문 | 풍부한 내용 | 영문, 저작권 |
| OO제약 제공 | 실제 고객 데이터 | 실사용 시나리오 | 보안 검토 필요 |

### 5.2 권장 데모 데이터셋

```
/documents/raw/
├── 01_식약처_의약품_허가심사_가이드라인_2024.pdf
├── 02_식약처_임상시험_계획승인_안내서.pdf
├── 03_ICH_CTD_가이드라인_한글본.pdf
├── 04_샘플_임상시험_결과보고서.pdf
└── 05_의약품_품질관리_기준서.pdf
```

### 5.3 데이터 전처리 체크리스트

- [ ] PDF 파일 용량 확인 (Knowledge Base 제한: 50MB/파일)
- [ ] 스캔 PDF vs 텍스트 PDF 구분
- [ ] 한글 인코딩 확인
- [ ] 민감정보 마스킹 (필요시)
- [ ] 메타데이터 태깅 (문서 유형, 날짜 등)

---

## 6. 데모 서비스 개발

### 6.1 프론트엔드 옵션

#### Option A: Streamlit (권장 - 빠른 개발)
```python
# app.py
import streamlit as st
import requests

st.title("OO제약 연구문서 Q&A")

if "messages" not in st.session_state:
    st.session_state.messages = []

for message in st.session_state.messages:
    with st.chat_message(message["role"]):
        st.markdown(message["content"])

if prompt := st.chat_input("질문을 입력하세요"):
    st.session_state.messages.append({"role": "user", "content": prompt})

    with st.chat_message("assistant"):
        response = requests.post(
            API_ENDPOINT,
            json={"question": prompt}
        )
        answer = response.json()["answer"]
        st.markdown(answer)

    st.session_state.messages.append({"role": "assistant", "content": answer})
```

#### Option B: React + Tailwind (프로덕션급)
- 별도 프론트엔드 레포지토리 구성
- Amplify Hosting 배포

### 6.2 백엔드 구조

```
/lambda/
├── chat_handler/
│   ├── handler.py
│   ├── requirements.txt
│   └── __init__.py
├── document_upload/
│   ├── handler.py
│   └── requirements.txt
└── shared/
    └── utils.py
```

### 6.3 주요 기능 명세

| 기능 | 설명 | 우선순위 |
|------|------|----------|
| 기본 Q&A | 문서 기반 질의응답 | P0 |
| 출처 표시 | 답변에 문서/페이지 출처 | P0 |
| 대화 이력 | 세션 기반 멀티턴 대화 | P1 |
| 문서 업로드 | UI에서 PDF 업로드 | P1 |
| 답변 피드백 | 좋아요/싫어요 수집 | P2 |
| 문서 목록 | 등록된 문서 조회 | P2 |

---

## 7. 일정 및 마일스톤

### 7.1 전체 일정 (5일)

```
Day 1: 인프라 기반 구축
       ├── S3 버킷 생성
       ├── IAM 역할 설정
       └── 데모 데이터 수집

Day 2: Knowledge Base 구축
       ├── OpenSearch Serverless 생성
       ├── Knowledge Base 생성
       └── 데이터 소스 연결 및 동기화

Day 3: Bedrock Agent 구축
       ├── Agent 생성 및 설정
       ├── Knowledge Base 연결
       └── 프롬프트 튜닝

Day 4: API 및 프론트엔드 개발
       ├── Lambda 함수 개발
       ├── API Gateway 설정
       └── Streamlit UI 개발

Day 5: 테스트 및 데모 준비
       ├── E2E 테스트
       ├── 데모 시나리오 작성
       └── 발표 자료 준비
```

### 7.2 마일스톤 체크포인트

| 마일스톤 | 완료 기준 | 목표일 |
|----------|-----------|--------|
| M1: 인프라 준비 | S3, IAM 설정 완료 | Day 1 |
| M2: KB 동작 확인 | 콘솔에서 쿼리 테스트 성공 | Day 2 |
| M3: Agent 동작 확인 | 콘솔에서 Agent 테스트 성공 | Day 3 |
| M4: API 동작 확인 | Postman으로 API 호출 성공 | Day 4 |
| M5: 데모 준비 완료 | 전체 시나리오 리허설 완료 | Day 5 |

---

## 8. 리스크 및 고려사항

### 8.1 기술적 리스크

| 리스크 | 영향 | 완화 방안 |
|--------|------|-----------|
| OpenSearch Serverless 프로비저닝 지연 | 일정 지연 | 사전 생성, AOSS 대신 Pinecone 대안 |
| Knowledge Base 동기화 실패 | 데모 불가 | 청킹 설정 조정, 문서 크기 제한 |
| 한글 문서 검색 품질 저하 | 데모 품질 | 임베딩 모델 테스트, 청킹 전략 조정 |
| Agent 응답 지연 (>10초) | UX 저하 | 스트리밍 응답 구현 |

### 8.2 비기술적 고려사항

- **데이터 보안**: 고객 제공 데이터 사용 시 NDA 및 데이터 처리 계약 확인
- **비용 관리**: 데모 후 리소스 정리 계획 수립
- **리전 선택**: us-east-1 (Bedrock 전체 기능 지원)

### 8.3 보안 요구사항 (필수)

모든 서비스는 인터넷에 직접 노출되어서는 안 되며, VPC 내부에서만 접근 가능해야 한다.

| 항목 | 요구사항 | 적용 방법 |
|------|----------|----------|
| **네트워크 격리** | Lambda, EC2 등 컴퓨팅 리소스의 인터넷 직접 노출 금지 | Lambda를 프라이빗 서브넷에 배치, NAT Gateway로 아웃바운드만 허용 |
| **API Gateway** | 퍼블릭 엔드포인트 금지 | `PRIVATE` 타입 API 생성, VPC Endpoint 경유만 허용, Resource Policy 적용 |
| **S3 버킷** | 퍼블릭 액세스 차단 | Block Public Access 활성화, IAM 역할 기반 버킷 정책 적용 |
| **OpenSearch Serverless** | 퍼블릭 네트워크 접근 차단 | 네트워크 정책에서 `AllowFromPublic: false`, VPC Endpoint 전용 |
| **입력값 검증** | 모든 외부 입력에 대한 검증 | 질문 길이 제한, session_id 형식 검증, Prompt Injection 방어 |
| **인증/인가** | 미인증 접근 차단 | API Key 필수 적용 + Usage Plan (Rate Limiting) |
| **CORS** | 와일드카드(`*`) 금지 | AllowOrigins를 서비스 도메인으로 명시적 제한 |
| **시크릿 관리** | 코드 내 리소스 ID 하드코딩 금지 | Lambda 환경변수 또는 AWS Secrets Manager/SSM Parameter Store 사용 |
| **암호화** | 저장 및 전송 데이터 암호화 | S3 SSE-KMS, API Gateway HTTPS 강제 |
| **Streamlit UI** | 미인증 접근 차단 | ALB + Cognito 인증 또는 IP 화이트리스트 적용 |

### 8.4 데모 시 예상 질문

| 질문 | 답변 |
|------|------|
| 답변 정확도는? | RAG 기반으로 문서 내용만 답변, 환각 최소화 |
| 보안은? | VPC 내 배포, IAM 역할 기반 접근 제어, 암호화 |
| 확장성은? | Serverless 아키텍처로 자동 확장 |
| 비용은? | 사용량 기반 과금, 월 $100~300 예상 |

---

## 9. 테스트 시나리오

### 9.1 기능 테스트

```yaml
TC-001:
  이름: 기본 질의응답
  입력: "이 약물의 적응증은 무엇인가요?"
  기대결과: 문서 기반 답변 + 출처 표시

TC-002:
  이름: 문서에 없는 질문
  입력: "OO제약의 매출은 얼마인가요?"
  기대결과: "해당 정보가 문서에 없습니다" 응답

TC-003:
  이름: 멀티턴 대화
  입력:
    - "임상시험 결과를 알려줘"
    - "그 중에서 부작용은?"
  기대결과: 컨텍스트 유지하여 답변

TC-004:
  이름: 한글 문서 검색
  입력: "품질관리 기준은?"
  기대결과: 한글 문서에서 정확히 검색
```

### 9.2 성능 테스트

| 메트릭 | 목표값 |
|--------|--------|
| 첫 응답 시간 (TTFB) | < 3초 |
| 전체 응답 시간 | < 15초 |
| 동시 사용자 | 10명 |

---

## 10. 참고 자료

- [Amazon Bedrock Knowledge Base 문서](https://docs.aws.amazon.com/bedrock/latest/userguide/knowledge-base.html)
- [Amazon Bedrock Agents 문서](https://docs.aws.amazon.com/bedrock/latest/userguide/agents.html)
- [OpenSearch Serverless 벡터 검색](https://docs.aws.amazon.com/opensearch-service/latest/developerguide/serverless-vector-search.html)
