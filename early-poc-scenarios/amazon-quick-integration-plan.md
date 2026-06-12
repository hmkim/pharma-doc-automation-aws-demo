# Amazon Quick 연동 시나리오 분석 및 계획

## 1. 기존 시나리오 요약

| # | 시나리오 | 핵심 기능 | 현재 아키텍처 |
|---|----------|-----------|--------------|
| 1 | 의약품 연구 문서 Q&A 챗봇 | PDF 기반 RAG 챗봇 | Bedrock Agent + KB + OpenSearch + Lambda + API GW |
| 2 | 연구 데이터 XML 자동 구조화 | PDF/Word/Excel → XML 변환 파이프라인 | Step Functions + Upstage OCR + Textract + Claude |
| 3 | 인허가 문서 초안 자동 생성 | CTD 형식 문서 자동 작성 | Bedrock Agent + KB + Action Groups + S3 |

---

## 2. Amazon Quick 제품 개요

- **제품 URL**: https://aws.amazon.com/quick/
- **성격**: AI 기반 디지털 워크스페이스 (엔터프라이즈 생산성 도구)

### 2.1 주요 기능

| Quick 기능 | 설명 |
|-----------|------|
| **Chat Agents** | 자연어 Q&A, 커스텀 챗 에이전트 빌드 |
| **Quick Spaces** | 팀 단위 지식 공유 환경, 파일 업로드/검색 |
| **Quick Index** | 기업 데이터 소스 연동 (S3, DB, SaaS 등) |
| **Quick Research** | 데이터 기반 종합 보고서 자동 생성 |
| **Quick Flows** | 반복 작업 자동화 (간단한 워크플로우) |
| **Quick Automate** | 복잡한 멀티스텝 엔터프라이즈 워크플로우 자동화 |
| **QuickSight 연동** | 데이터 시각화/대시보드 |

### 2.2 가격 정보

| 플랜 | 가격 | 포함 기능 |
|------|------|----------|
| **Professional** | $20/사용자/월 | Chat Agents, Spaces, QuickSight, Research, Flows / 2 agent hours + 2 research hours 포함 |
| **Enterprise** | $40/사용자/월 | Professional 전체 + Quick Automate, QuickSight 대시보드 생성 / 4 agent hours + 4 research hours 포함 |

- 에이전트 시간 초과: Quick Flows/Automate $3/시간, Quick Research $6/시간
- 30일 무료 체험 (최대 25명)

---

## 3. Amazon Quick 기능 매핑

| Quick 기능 | 설명 | 관련 시나리오 |
|-----------|------|-------------|
| **Chat Agents** | 자연어 Q&A, 커스텀 챗 에이전트 빌드 | **시나리오 1** |
| **Quick Spaces** | 팀 단위 지식 공유 환경, 파일 업로드/검색 | **시나리오 1** |
| **Quick Index** | 기업 데이터 소스 연동 (S3, DB, SaaS 등) | **시나리오 1, 3** |
| **Quick Research** | 데이터 기반 종합 보고서 자동 생성 | **시나리오 3** |
| **Quick Flows** | 반복 작업 자동화 (간단한 워크플로우) | **시나리오 2** (부분) |
| **Quick Automate** | 복잡한 멀티스텝 엔터프라이즈 워크플로우 | **시나리오 2** (부분) |
| **QuickSight 연동** | 데이터 시각화/대시보드 | 부가 기능 |

---

## 4. 시나리오별 연동 분석

### 4.1 시나리오 1: 의약품 연구 문서 Q&A 챗봇 → Quick 연동 강력 추천

Quick으로 대체 가능한 부분이 가장 많은 시나리오입니다.

| 현재 구성 요소 | Quick 대체 기능 | 연동 방향 |
|--------------|----------------|----------|
| Bedrock KB + OpenSearch (RAG) | **Quick Spaces + Quick Index** | S3에 PDF 업로드 → Quick Index가 자동 인덱싱 |
| Bedrock Agent (Q&A) | **Chat Agents** | 커스텀 챗 에이전트로 문서 Q&A 제공 |
| Lambda + API Gateway (API) | **Quick 내장 UI** | 별도 API 개발 불필요 |
| Streamlit (프론트엔드) | **Quick 웹 인터페이스** | 별도 프론트엔드 개발 불필요 |

**장점**:
- 인프라 구축 시간 **5일 → 1~2일**로 대폭 단축
- OpenSearch Serverless, Lambda, API Gateway 등 **개별 서비스 관리 불필요**
- 비용: 기존 $60~230/월 → **$20~40/사용자/월** (소규모 팀 기준 유리)
- 출처 표시, 멀티턴 대화 등 기본 제공

**주의점**:
- 한글 PDF 검색 품질은 별도 테스트 필요
- 커스텀 프롬프트 튜닝 자유도가 Bedrock Agent 대비 제한적일 수 있음
- 데모 목적으로는 충분하나, 프로덕션 시 세밀한 RAG 제어가 필요하면 Bedrock KB 병행 검토

**결론**: Quick을 **주 플랫폼**으로 사용하고, 고급 RAG 튜닝이 필요한 경우에만 Bedrock KB를 백엔드로 연동

---

### 4.2 시나리오 2: 연구 데이터 XML 자동 구조화 → Quick 연동 제한적

| 현재 구성 요소 | Quick 대체 가능? | 판단 |
|--------------|-----------------|------|
| Upstage OCR / Textract (문서 파싱) | **불가** | Quick에 OCR/문서 파싱 엔진 없음 |
| Claude 구조화 변환 (JSON→XML) | **불가** | XSD 스키마 기반 정밀 변환은 Quick 범위 밖 |
| Step Functions (워크플로우) | **부분 가능** | Quick Automate가 워크플로우 오케스트레이션 가능하나, OCR→파싱→변환→검증 같은 기술적 파이프라인에는 부적합 |
| XML 검증 (XSD validation) | **불가** | 커스텀 코드 로직 필요 |
| DynamoDB (상태 관리) | **불가** | 전용 상태 관리 필요 |

**판단**: 이 시나리오는 **기술적 데이터 처리 파이프라인**으로, Quick의 비즈니스 워크플로우 자동화와는 성격이 다름

**Quick 활용 포인트** (보조적):
- **Quick Automate로 트리거링**: 문서 업로드 → Quick Automate가 Step Functions 실행을 트리거하는 진입점 역할
- **Quick Spaces로 결과 조회**: 변환 완료된 XML 결과를 Quick Spaces에서 팀이 조회/검색

**결론**: 기존 아키텍처(Step Functions + Lambda) **유지**, Quick은 **트리거/결과 조회 UI** 역할로 보조 연동

---

### 4.3 시나리오 3: 인허가 문서 초안 자동 생성 → Quick 연동 부분 추천

| 현재 구성 요소 | Quick 대체 기능 | 판단 |
|--------------|----------------|------|
| Bedrock Agent (문서 작성) | **Chat Agents** | 기본 문서 생성 대화는 가능하나, CTD 섹션별 정밀 제어는 제한적 |
| Knowledge Base (연구 문서 RAG) | **Quick Spaces + Index** | 가이드라인/참조 문서 검색용으로 활용 가능 |
| Action Groups (XML 조회, 문서 저장) | **Quick Automate** | Bedrock 커스텀 에이전트 연동으로 부분 대체 가능 |
| **Quick Research** | **신규 활용** | 연구 데이터 기반 종합 보고서 자동 생성에 매우 적합 |
| Streamlit UI | **Quick 웹 UI** | 별도 프론트엔드 불필요 |

**하이브리드 접근 추천**:

```
┌─────────────────────────────────────────────────────┐
│                  Amazon Quick (프론트엔드)             │
│  ┌──────────────┐  ┌──────────────┐  ┌────────────┐ │
│  │ Chat Agent   │  │ Quick        │  │ Quick      │ │
│  │ (초안 요청)  │  │ Research     │  │ Spaces     │ │
│  │              │  │ (보고서생성) │  │ (문서공유) │ │
│  └──────┬───────┘  └──────┬───────┘  └────────────┘ │
└─────────┼─────────────────┼─────────────────────────┘
          │                 │
          ▼                 ▼
┌─────────────────────────────────────────────────────┐
│           Amazon Bedrock (백엔드 - 정밀 제어)          │
│  ┌──────────────┐  ┌──────────────┐                  │
│  │ Bedrock Agent│  │ Knowledge    │                  │
│  │ (CTD 전문)   │  │ Base         │                  │
│  └──────────────┘  └──────────────┘                  │
└─────────────────────────────────────────────────────┘
```

**결론**: Quick Research로 **초안 보고서 생성**, 정밀한 CTD 섹션 작성은 **Bedrock Agent** 유지. Quick을 사용자 인터페이스 및 협업 플랫폼으로 활용

---

## 5. 종합 연동 전략

| 시나리오 | Quick 연동 수준 | 전략 | 개발 기간 절감 |
|----------|---------------|------|--------------|
| **1. Q&A 챗봇** | **전면 대체** | Quick Spaces + Chat Agent로 구축 | 5일 → 1~2일 |
| **2. XML 구조화** | **보조 연동** | 기존 유지 + Quick을 트리거/결과 조회 UI로 활용 | 7일 → 6일 |
| **3. 문서 자동화** | **하이브리드** | Quick Research/UI + Bedrock Agent 백엔드 | 7일 → 4~5일 |

### 5.1 비용 비교

| 항목 | 현재 계획 (월) | Quick 연동 시 (월) |
|------|--------------|-------------------|
| 시나리오 1 | $60~230 | **$20~40/user** (Quick 구독) |
| 시나리오 2 | $130~260 | $130~260 + Quick 구독 (변동 없음) |
| 시나리오 3 | $125~325 | $80~200 + Quick 구독 (인프라 간소화) |

### 5.2 권장 실행 순서

1. **시나리오 1을 Quick으로 먼저 구축** (가장 효과적, 빠른 데모 가능)
2. **시나리오 2는 기존 아키텍처로 병행 개발** (Quick 대체 불가 영역)
3. **시나리오 3은 Quick Research 테스트 후 하이브리드 결정** (Quick Research의 CTD 문서 품질에 따라 Bedrock Agent 비중 조절)

---

## 6. 다음 단계

- [ ] Amazon Quick 30일 무료 체험 활성화 (최대 25명)
- [ ] 시나리오 1: Quick Spaces에 샘플 PDF 업로드 및 Chat Agent Q&A 테스트
- [ ] 시나리오 3: Quick Research로 샘플 CTD 보고서 생성 품질 테스트
- [ ] 한글 PDF 검색 품질 벤치마크 (Quick vs Bedrock KB 비교)
- [ ] 시나리오별 최종 아키텍처 확정 및 계획 문서 업데이트
