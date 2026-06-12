# OO제약 PoC — 프로젝트 종합 문서

> 최종 업데이트: 2026-04-16

---

## 1. 프로젝트 개요

AI 기반 제약 문서 자동화 PoC. 3가지 과업을 웹앱으로 통합.

| 과업 | 내용 | 상태 |
|------|------|------|
| **과업1** | 불순물 PDF → 구조식 추출 + Word 자동 작성 | 완료, 배포됨 |
| **과업2** | 공정밸리데이션 PDF → Mermaid 공정흐름도 생성 | 재설계 완료, 배포됨 |
| **과업3** | 안정성 시험 보고서 해석·고찰 | 개발 완료, 배포됨 (테스트 중) |

**배포 URL**: https://<YOUR_CLOUDFRONT_DOMAIN>

---

## 2. 시스템 아키텍처

```
사용자 브라우저
    │
    ▼
CloudFront (<YOUR_CLOUDFRONT_DOMAIN>) + WAF
    ├─ /* (default)  → S3 Frontend Bucket (React SPA, OAC)
    └─ /api/*        → ALB (CloudFront IP 제한 + X-Origin-Verify) → ECS Fargate (FastAPI)
                                                                        │
                                                                        ├─ S3 Session Bucket (세션/파일 저장)
                                                                        ├─ Bedrock Claude Sonnet (AI 추출)
                                                                        ├─ Bedrock Data Automation (BDA)
                                                                        └─ SageMaker Endpoint (Upstage Document Parse, cross-account)

Cognito User Pool ─── JWT 인증 (FastAPI 미들웨어)
```

### 보안 레이어

| 레이어 | 설명 |
|--------|------|
| **WAF** | Rate limit 500/5min, AWS CommonRuleSet (SizeRestrictions/XSS 제외), BadInputsRuleSet |
| **ALB SG** | CloudFront managed prefix list (`pl-3b927c52`) + port 80만 허용 |
| **X-Origin-Verify** | CloudFront → ALB 커스텀 헤더 (defense-in-depth) |
| **Cognito JWT** | 모든 API 엔드포인트에 JWT 인증 (FastAPI 미들웨어) |
| **CORS** | CloudFront 도메인만 허용 |

---

## 3. 과업1 — 불순물 PDF → Word 자동 작성

### 3.1 파이프라인 흐름

```
PDF 업로드 → PyMuPDF find_tables() → 구조식 컬럼 동적 감지
           → 300 DPI 이미지 크롭 → structures.json 생성
           → Bedrock Claude 4-섹션 분할 호출 (유기/용매/무기/유전독성)
           → Word 템플릿 자동 채움 (화학명 → 이미지 → 분자식/분자량/기원/기준)
           → 자동 검증 (21/21 행, 7/7 이미지)
```

### 3.2 핵심 기술

- **PyMuPDF `find_tables()`**: 테이블 구조 인식 → "구조식" 컬럼 x 범위 자동 감지 → bbox 크롭
- **섹션 분할 Bedrock 호출**: 단일 8000 토큰 프롬프트 → truncation 문제 → 4개 × 4000 토큰으로 해결
- **결과 검증**: python-docx로 생성된 Word 읽어 행/이미지 수 자동 확인

### 3.3 Webapp에서의 동작

- PDF 업로드 (presigned URL) → 페이지 뷰어 → 구조식 자동 감지
- 썸네일 목록 + 원본 팝업 미리보기 + 드래그 편집 (Enter 저장)
- JSON / ZIP 내보내기

### 3.4 주요 파일 (파이프라인 스크립트)

```
parse_and_fill.py              # 독립 실행 파이프라인
templates/impurity_template.docx
output/
  result_impurity_table.docx   # 결과 Word
  extracted_data.json          # Bedrock 추출 데이터
  structures.json / structures/ # 구조식 매핑 + 이미지
```

---

## 4. 과업2 — 공정흐름도 (재설계 완료)

### 4.1 설계 변경 요약

| 항목 | 기존 | 변경 |
|------|------|------|
| OCR | Upstage OCR (plain text) | **Upstage Document Parse (structured HTML)** |
| 추출 | Claude plain text prompt | **Claude HTML-aware prompt** + `loop_group` 필드 |
| 출력 | Word 테이블 | **Mermaid 시각적 공정흐름도** + Word 동시 생성 |

**변경 이유**: 스캔본 PDF에서 테이블 구조(rowspan/colspan) 보존 → Claude 파라미터 추출 정확도 크게 향상. Mermaid는 텍스트 기반으로 수정·버전 관리에 적합.

### 4.2 5단계 파이프라인

| Step | 처리 | 기술 |
|------|------|------|
| 1 | PDF → 구조화 HTML 추출 | Upstage Document Parse (SageMaker) |
| 2 | 참조 문서 분석 | 기존 유지 |
| 3 | HTML 기반 공정 데이터 추출 | Bedrock Claude (HTML-aware prompt, loop_group) |
| 4 | 데이터 매핑 | 기존 유지 |
| 5 | Mermaid 흐름도 + Word 생성 | Mermaid Generator + Word Generator |

### 4.3 Upstage Document Parse (`upstage_docparse.py`)

- **SageMaker endpoint**: `<UPSTAGE_DOCPARSE_ENDPOINT>` (marketplace 계정)
- **Cross-account**: demo 계정 → marketplace 계정 role assumption
- **SageMaker 6MB 제한**: 5페이지씩 그룹 분할, 초과 시 개별 페이지 폴백
- **응답 구조**: `{elements: [{category, content: {html}, coordinates, id, page}]}`
- `extract_tables_html()`: table/caption/paragraph/heading1 필터링

### 4.4 Mermaid 생성기 (`mermaid_generator.py`)

- `flowchart TD` (top-down) 수직 플로우차트
- **노드 타입 5종**:
  - `stepNode` (흰) — 공정 단계
  - `paramNode` (노란) — 공정 파라미터
  - `materialNode` (파란) — 투입 원료
  - `controlNode` (주황) — IPC 시험
  - `outputNode` (초록) — 산출물
- **루프 감지**: `loop_group` 필드 (Strategy 1) 또는 ①/② 패턴 매칭 (Strategy 2)
- **검증**: 노드 수, 화살표, subgraph 균형 체크

### 4.5 Mermaid Viewer (`MermaidDiagram.tsx`)

- `react-zoom-pan-pinch` 기반 (드래그 팬, 스크롤/핀치 줌, 더블클릭 리셋)
- Mermaid v11 `mermaid.render()` + `bindFunctions()`
- **PNG 내보내기**: Canvas 2x HiDPI 렌더링
- **SVG 내보내기**: Blob 직접 다운로드
- 소스 코드 토글, 화면 맞추기(centerView)

### 4.6 페이지 범위 선택

- 프론트엔드: Step2에서 process-flow 전용 입력란 (예: `7-12`)
- 백엔드: `RunRequest.page_ranges` → `_parse_page_ranges()` → 0-based 인덱스

### 4.7 다운로드

- `GET /download/{session_id}?format=docx|mmd`
- Word(.docx) + Mermaid(.mmd) 두 파일 모두 S3 저장

---

## 4.5. 과업3 — 안정성 데이터 해석·고찰

### 4.5.1 6단계 파이프라인

| Step | Progress | 처리 | 기술 | 소요시간 |
|------|----------|------|------|----------|
| 1 | 0%→30% | PDF → 구조화 HTML 추출 | Upstage Document Parse (SageMaker, pages 2-12) | ~30초 |
| 2 | 32%→55% | 안정성 데이터 JSON 추출 | Bedrock Claude **2개 병렬** 호출 (가속 / 장기+중간) | ~90초 |
| 3 | 57%→65% | Excel 통계분석 파싱 | openpyxl (Minitab 결과 파일) | <1초 |
| 4 | 67%→78% | Word 템플릿 테이블 채움 | python-docx (동적 테이블 탐색, 8개 테이블) | <1초 |
| 5 | 80%→90% | 사용기한 고찰 문단 생성 | Bedrock Claude (규정 기반 한국어 200-400자) | ~15초 |
| 6 | 92%→100% | 검증 + 최종 Word 저장 | 셀 채움율/고찰 유무 자동 확인 | <1초 |

**총 소요 시간**: 약 3분 (OCR ~30초 + Claude 2×병렬 ~90초 + Claude 고찰 ~15초 + 기타)

### 4.5.2 데이터 흐름

```
PDF (15p, 스캔)        Excel (.xlsx)        Word Template (.docx)
     │                      │                       │
  Upstage DocParse       openpyxl              (대기 중)
  (pages 2-12)              │
     │                ExcelStatsResult
  HTML (구조화)       ├ shelf_life: [150, 228, 예측불가]
     │                └ impurity_data: 3 blocks
     │
  ┌──┴──┐
  │     │
 Claude(A)  Claude(B)     ← asyncio.gather 병렬
 가속 HTML   장기+중간 HTML
  │     │
  └──┬──┘
     │
 extracted_data (JSON)
 {batches: {ST001: {가속: {0: {성상:..., 함량:...}, 3:...}}}}
     │
     ├──► fill_stability_template() → Word 8개 테이블 채움
     │
     └──► generate_shelf_life_commentary() → 사용기한 고찰 문단
                    │
              output/result.docx (테이블 + 고찰 완성)
                    │
              verify_stability_result() → {fill_rate, commentary_found, pass}
```

### 4.5.3 확장성 설계 (3가지 메커니즘)

#### 1. 스키마 파라미터화 — `STABILITY_EXTRACTION_SCHEMA`

```python
STABILITY_EXTRACTION_SCHEMA = {
    "test_types": {
        "가속": {"condition": "40±2°C, 75±5%RH", "timepoints_months": [0,3,6,9]},
        "장기보존": {"condition": "25±2°C, 60±5%RH", "timepoints_months": [0,3,6,9,12,18,24,30,36]},
        "중간조건": {"condition": "30±2°C, 65±5%RH", "timepoints_months": [0,3,6,9,12]},
    },
    "test_items": ["성상","확인시험","용출시험","순도시험-오메프라졸설폰",...],
    "batch_ids": ["ST001", "ST002", "A19001"],
}
```
→ 다른 제품: 이 dict만 교체하면 Claude 프롬프트 + Word 채움 + 검증 모두 자동 적응

#### 2. 동적 테이블 탐색 — `_discover_data_tables()`

- 테이블 인덱스 하드코딩 대신, 각 테이블 헤더에서 `Batch No. XXXX` 정규식 매칭
- 열 수로 시험조건 자동 판별: ≤6열=가속, ≥10열=장기보존, 7열=중간조건
- 이미 데이터가 채워진 테이블은 자동 skip (Table 7 등)

#### 3. 규정 컨텍스트 — `RegulatoryContext` 데이터클래스

```python
@dataclass
class RegulatoryContext:
    guideline_ref: str = "식약처 고시 제2019-132호"
    article_ref: str = "제5조(사용기간등 설정기준) 2항"
    statistical_method: str = "ICH Q1E 통계분석 (선형회귀)"
    total_impurity_limit: float = 2.0  # % limit for 총 유연물질
```
→ ICH Q1A, FDA 등 다른 규정으로 고찰 생성 시 이 객체만 교체

### 4.5.4 비동기 처리 + SSE 실시간 진행률

```
[브라우저]                              [서버 (Fargate)]
    │                                        │
    ├── POST /run ─────────────────────────→ │ asyncio.create_task(pipeline)
    │← {"status":"started"} ←────────────────┤ (즉시 반환, non-blocking)
    │                                        │
    ├── GET /status/{id} (SSE) ────────────→ │ EventSourceResponse
    │                                        │
    │← event: progress {step:1, progress:2}  │ ← Step 1 시작
    │← event: progress {step:1, progress:30} │ ← Step 1 완료
    │← event: ping                           │ ← 15초 keepalive
    │← event: progress {step:2, progress:55} │ ← Step 2 완료
    │  ...                                   │
    │← event: complete {...}                 │ ← 파이프라인 완료
    │                                        │
    ├── GET /result/{id} ──────────────────→ │ 결과 데이터 조회
    │← {summary, previewData, editableText}  │
```

**핵심 메커니즘:**
- 파이프라인 내 blocking I/O (Bedrock, SageMaker, openpyxl)는 모두 `loop.run_in_executor()`로 실행 → 이벤트 루프 차단 없음
- Step 2의 Claude 2개 호출은 `asyncio.gather()`로 별도 스레드에서 **진정한 병렬** 실행
- SSE 이벤트 루프는 0.5초마다 `job["events"]`를 폴링하여 새 이벤트 push
- **15초마다 ping 이벤트** 발송 → CloudFront 60초 read_timeout 내 응답 보장

### 4.5.5 주요 파일

```
webapp/backend/
├── pipelines/stability.py          # 6단계 파이프라인 오케스트레이터 (448줄) ★신규
├── services/
│   ├── excel_parser.py             # Minitab Excel 통계 파서 (184줄) ★신규
│   └── stability_generator.py      # Word 채움 + 고찰 생성 + 검증 (581줄) ★신규
└── routers/tasks.py                # stability 파이프라인 연결 + SSE keepalive ★수정

webapp/frontend/src/
├── config/tasks.ts                 # stability 활성화 ★수정
└── components/results/
    └── StabilityResult.tsx         # 결과 UI (테이블 + 고찰 편집) ★기존 구현

webapp/infra/
└── infra/infra_stack.py            # CloudFront readTimeout=60s ★수정
```

### 4.5.6 프론트엔드 데이터 계약

```json
{
  "summary": {
    "shelf_life": "36개월",
    "statistical_shelf_life": "150개월"
  },
  "previewData": {
    "stabilityData": [
      {"batch": "ST001", "condition": "가속 40±2°C, 75±5%RH", "duration": "9개월",
       "impurity_total": "0.5 %", "verdict": "적합"}
    ],
    "verification": {"data_tables": 8, "filled_cells": 436, "fill_rate": 100.0, "pass": true}
  },
  "editableText": "상기 안정성시험 결과...",
  "downloadReady": true
}
```

- `stabilityData[]`: 배치×조건별 최종 시점의 총 유연물질로 판정 (≤2.0% → 적합)
- `editableText`: 사용기한 고찰 문단 → 편집 → `PUT` → `rewrite_commentary_paragraph()` → Word 재생성
- `verification.pass`: 빈 셀 0개 + 고찰 포함 시 true

### 4.5.7 Claude JSON 응답 방어

Claude가 JSON 추출 시 기대하는 dict 구조 대신 flat string을 반환하는 경우를 다층 방어:

```python
# 방어 지점 (4곳)
1. stability.py:182-188    — merge 단계: data_a[batch_id]가 dict인지 확인
2. stability_generator.py:233 — fill: type_data가 dict인지 확인
3. stability_generator.py:264 — fill: month_data가 dict인지 확인
4. stability.py:412         — preview: type_data가 dict인지 확인
```

Claude의 JSON 형태 변동 예시:
```json
// 정상: {"ST001": {"가속": {"0": {"성상": "기준과 동일", ...}}}}
// 변형1: {"ST001": {"가속": {"0": "데이터 없음"}}}         ← month_data가 str
// 변형2: {"ST001": {"가속": "해당 데이터가 표에 없습니다"}}   ← type_data가 str
// 변형3: {"ST001": "배치 데이터를 찾을 수 없습니다"}          ← batch_data가 str
```

---

## 5. Webapp 기술 상세

### 5.1 Backend (FastAPI)

```
webapp/backend/
├── main.py                    # FastAPI 앱 + Origin 검증 미들웨어
├── config.py                  # 설정 (Bedrock, BDA, Upstage, Cognito 등)
├── lambda_handler.py          # Mangum Lambda entry (레거시)
├── Dockerfile                 # Lambda 컨테이너 (레거시)
├── Dockerfile.fargate         # Fargate 컨테이너 (현재 사용)
├── auth/
│   ├── api_key.py             # API Key 인증
│   └── cognito.py             # Cognito JWT 인증
├── routers/
│   ├── pdf.py                 # PDF 업로드 (presign, confirm)
│   ├── structures.py          # 구조식 CRUD (detect, update, delete)
│   ├── export.py              # JSON/ZIP/이미지 내보내기
│   └── tasks.py               # 과업 실행/상태/다운로드 (SSE 진행률)
├── services/
│   ├── s3_session.py          # S3 세션 매니저
│   ├── pdf_renderer.py        # PDF → 이미지 렌더링
│   ├── bedrock_vision.py      # Bedrock 구조식 감지
│   ├── bedrock_llm.py         # Bedrock LLM 호출
│   ├── bda_parser.py          # Bedrock Data Automation
│   ├── upstage_ocr.py         # Upstage OCR (SageMaker)
│   ├── upstage_docparse.py    # Upstage Document Parse (SageMaker) ★과업2,3
│   ├── mermaid_generator.py   # Mermaid 흐름도 생성기 ★과업2
│   ├── excel_parser.py        # Excel 통계분석 파서 ★과업3
│   ├── stability_generator.py # Word 채움 + 고찰 생성 ★과업3
│   ├── word_generator.py      # Word 생성
│   ├── word_parser.py         # Word 파싱
│   └── flow_generator.py      # 공정흐름도 데이터 생성
├── pipelines/
│   ├── base.py                # 파이프라인 베이스
│   ├── impurity.py            # 과업1 불순물 파이프라인
│   ├── process_flow.py        # 과업2 공정흐름도 파이프라인 ★재설계
│   └── stability.py           # 과업3 안정성 해석·고찰 파이프라인 ★신규
└── tests/
    ├── conftest.py
    ├── test_flow_generator.py
    ├── test_process_flow_pipeline.py
    ├── test_upstage_ocr.py
    └── test_word_parser.py
```

#### Dual-mode 동작

```python
DEPLOYMENT_ENV = os.getenv("DEPLOYMENT_ENV", "local")  # "local" | "fargate" | "lambda"
USE_S3_SESSIONS: bool = DEPLOYMENT_ENV in ("lambda", "fargate")
```

| 모드 | 서버 | 세션 | 인증 |
|------|------|------|------|
| local | uvicorn + dist/ 서빙 | 로컬 파일시스템 | 비활성 |
| fargate | uvicorn (컨테이너) | S3 | Cognito JWT + Origin Verify |
| lambda | Mangum | S3 | Cognito JWT |

### 5.2 Frontend (React + TypeScript + Vite)

```
webapp/frontend/src/
├── App.tsx                          # 라우팅
├── api/
│   ├── client.ts                    # API 클라이언트 (presigned upload)
│   ├── sse.ts                       # SSE 연결
│   └── taskClient.ts                # 과업 API (run, status, download)
├── auth/
│   ├── AuthContext.tsx               # 인증 컨텍스트
│   └── cognito.ts                   # Cognito 설정
├── components/
│   ├── PdfUploader.tsx              # PDF DnD 업로드
│   ├── PageViewer.tsx               # 페이지 뷰어 + 드래그 crop + 편집
│   ├── StructureList.tsx            # 구조식 목록 + 팝업 + 편집
│   ├── ExportPanel.tsx              # 내보내기 패널
│   ├── results/
│   │   ├── MermaidDiagram.tsx       # Mermaid 뷰어 ★과업2
│   │   ├── ProcessFlowResult.tsx    # 흐름도/단계/원료 3탭 ★과업2
│   │   ├── ImpurityResult.tsx       # 불순물 결과
│   │   ├── StabilityResult.tsx      # 안정성 결과 (테이블+고찰+편집) ★과업3
│   │   └── StructurePreview.tsx     # 구조식 미리보기
│   ├── task/
│   │   ├── Step1Upload.tsx          # 업로드 단계
│   │   ├── Step2Processing.tsx      # 처리 단계 (페이지 범위 입력)
│   │   ├── Step3Result.tsx          # 결과 단계 (Mermaid 다운로드)
│   │   └── StepIndicator.tsx        # 단계 표시
│   ├── shared/
│   │   ├── DataTable.tsx
│   │   ├── DownloadPanel.tsx        # downloadLabel, extraButtons prop
│   │   ├── EditableText.tsx
│   │   ├── FileDropzone.tsx
│   │   ├── ProgressSteps.tsx
│   │   └── ResultSummary.tsx
│   ├── home/TaskCard.tsx
│   └── layout/ (Header, Footer)
├── pages/
│   ├── HomePage.tsx                 # 과업 선택 카드
│   ├── TaskPage.tsx                 # 과업 실행 (3단계)
│   └── LoginPage.tsx                # Cognito 로그인
├── config/tasks.ts                  # 과업 정의
└── context/TaskContext.tsx
```

#### 주요 npm 패키지 (과업2 추가분)

- `mermaid@^11.14.0` — 다이어그램 렌더링
- `react-zoom-pan-pinch@^4.0.3` — 확대/축소/패닝

### 5.3 인프라 (CDK)

```
webapp/infra/
├── app.py                     # CDK App (PharmaDocAutomationStack, us-east-1)
├── infra/infra_stack.py       # 전체 스택 정의
├── requirements.txt           # aws-cdk-lib
└── cdk.json
```

#### 배포 리소스

| 리소스 | 설명 | 설정 |
|--------|------|------|
| **VPC** | ECS 네트워크 | 2 AZ, NAT GW 1개 |
| **ECS Cluster** | Fargate 클러스터 | `pharma-doc-automation` |
| **Fargate Service** | FastAPI 백엔드 | 1 vCPU, 2GB, 1 task, Dockerfile.fargate |
| **ALB** | 로드밸런서 | CloudFront IP만 허용, idle 300s (SSE) |
| **S3 Frontend** | React SPA | OAC, Block All Public |
| **S3 Session** | 세션/파일 저장 | 1일 lifecycle |
| **CloudFront** | CDN + 라우팅 | HTTPS, SPA fallback, /api/* → ALB |
| **WAF** | 방화벽 | Rate 500/5min, Common/BadInputs Rules |
| **Cognito** | 인증 | Email, 8시간 토큰 |

#### 배포 정보

| 항목 | 값 |
|------|-----|
| CloudFront URL | `https://<YOUR_CLOUDFRONT_DOMAIN>` |
| CDK Stack | `PharmaDocAutomationStack` |
| AWS Account | `<DEMO_ACCOUNT_ID>` |
| Region | `us-east-1` |
| Cognito User Pool | CDK Output 참조 |
| 배포 명령 | `cd webapp/frontend && npm run build` → `cd webapp/infra && cdk deploy` |

---

## 6. E2E 테스트 결과

### 과업1 (2026-04-14 CloudFront 경유)

| Step | 결과 |
|------|------|
| Presigned URL 발급 | session_id 생성 |
| S3 직접 업로드 (1.3MB) | HTTP 200 |
| Upload confirm | 16페이지 인식 |
| 구조식 자동 감지 (page 3) | 2개 감지 (API, EPG8) |
| Crop 이미지 조회 | 200 OK |
| JSON / ZIP export | 정상 |

### 과업2 (2026-04-15 배포 후)

배포 완료, Upstage Document Parse + Mermaid 기반 흐름도 생성 동작 확인.

### 과업3 (2026-04-16 배포 중, 테스트 진행)

| Step | 결과 |
|------|------|
| 파일 업로드 (PDF+Excel+Word) | session_id 생성, 3파일 업로드 성공 |
| Step 1: Upstage DocParse | 11페이지, ~30초, HTML 추출 완료 |
| Step 2: Claude 데이터 추출 | 2개 병렬 호출, ~90초, 42개 시점 추출 |
| Step 3: Excel 파싱 | shelf_life=[150, 228, 예측불가], 3 blocks |
| Step 4: Word 테이블 채움 | 8개 테이블, 436/436셀 채움 (100%) |
| Step 5: 고찰 생성 | 200-400자 한국어 규정 양식 |
| Step 6: 검증 | data_tables=8, fill_rate=100%, pass=true |
| SSE 진행률 | keepalive ping으로 3분+ 연결 유지 확인 |
| 결과 표시 | 테스트 중 — Claude JSON 형태 변동 이슈 수정 후 재테스트 필요 |
| Word 다운로드 | 테스트 중 |
| 고찰 편집 → Word 재생성 | 테스트 중 |

---

## 7. Lessons Learned

### 7.1 인프라

| 문제 | 원인 | 해결 |
|------|------|------|
| `public.ecr.io` Docker pull TLS 오류 | ECR Public 접근 불가 환경 | `python:3.11-slim` + `awslambdaric` 대체 |
| CloudFront → API GW/ALB 502 | Host 헤더 전달 시 거부 | `ALL_VIEWER_EXCEPT_HOST_HEADER` 정책 |
| CDK asset 경로 오류 | 상대경로 기준점 혼동 | 스택 파일 위치 기준 `../frontend/dist` |
| Lambda → Fargate 전환 | Lambda 5분 타임아웃 + cold start | ALB + Fargate (SSE, 장시간 처리 지원) |
| WAF body size 차단 | 파일 업로드 > 8KB | `SizeRestrictions_BODY` 규칙 제외 |
| WAF XSS 오탐 | multipart 업로드 | `CrossSiteScripting_BODY` 규칙 제외 |

### 7.2 백엔드

| 문제 | 원인 | 해결 |
|------|------|------|
| Lambda 6MB 업로드 제한 | API GW payload 한도 | S3 presigned PUT → confirm 2단계 |
| Bedrock JSON truncation | 8000 토큰 단일 프롬프트 | 4개 섹션 분할 호출 (각 4000 토큰) |
| SageMaker 6MB 제한 | Document Parse payload | 5페이지 그룹 분할, 초과 시 개별 폴백 |
| OCR plain text 정확도 낮음 | 테이블 구조 손실 | Document Parse (HTML) 전환 → rowspan/colspan 보존 |
| X-Origin-Verify 우회 | ALB 직접 접근 가능 | CloudFront prefix list SG + 커스텀 헤더 이중 방어 |
| Claude JSON 형태 변동 | dict 기대하는 곳에 str 반환 | 4곳에 `isinstance(..., dict)` guard 추가 (아래 7.5 상세) |
| `str` has no attribute `get` | Claude가 nested dict 대신 flat string 반환 | `type_data`, `month_data` 모두 dict 타입 체크 |
| 순도시험 행 매칭 실패 | 3개 순도시험 행이 동일한 cell[0] 텍스트 | cell[1] (기준 컬럼)으로 disambiguation |
| Batch ID 정규식 미매칭 | `[A-Z]?\d+`가 "ST001" (2글자) 미매칭 | `[A-Z0-9]+`로 확장 |

### 7.3 SSE 연결 유지 (과업3에서 발견)

| 문제 | 원인 | 해결 |
|------|------|------|
| SSE 연결 Step 2에서 끊김 | CloudFront 기본 readTimeout 30초, Claude 호출 ~90초간 무응답 | **3중 대책** 적용 |
| 새로고침 시 결과 소실 | 인메모리 `_jobs` dict, SSE 끊기면 결과 조회 불가 | keepalive로 연결 유지 |
| CloudFront readTimeout=300 거부 | CDK 오류 (최대 180), CloudFront API도 거부 (실제 최대 60) | `readTimeout=60s`로 설정 |

**SSE 3중 대책:**

| 계층 | 설정 | 효과 |
|------|------|------|
| **SSE keepalive ping** | `tasks.py` — 15초마다 `{"event":"ping"}` 발송 | CloudFront read_timeout 리셋 |
| **CloudFront origin readTimeout** | `infra_stack.py` — `read_timeout=Duration.seconds(60)` | 기본 30초 → 60초 (최대치) |
| **ALB idle timeout** | `infra_stack.py` — `idle_timeout=300s` | 5분간 유휴 연결 유지 |

### 7.4 프론트엔드

| 문제 | 원인 | 해결 |
|------|------|------|
| Vite HMR 404 | Cloud IDE 프록시 불일치 | `vite build` + FastAPI 서빙 |
| `<img src>` 인증 실패 | 커스텀 헤더 불가 | GET 이미지 엔드포인트 인증 제거 |
| 편집 후 이미지 미갱신 | 브라우저 캐시 | `?t=${cacheKey}` 캐시 버스팅 |

### 7.5 PDF 처리

| 문제 | 원인 | 해결 |
|------|------|------|
| Bedrock Vision 불안정 | 이미지 기반 영역 감지 한계 | PyMuPDF `find_tables()` 전환 |
| 고정 좌표 다른 PDF 실패 | 하드코딩 컬럼 위치 | 헤더에서 "구조식" 컬럼 동적 감지 |
| Mermaid subgraph 불균형 | 루프 감지 오류 | `loop_group` + ①/② 패턴 이중 전략 |

### 7.6 Claude JSON 응답 방어 (과업3 핵심 교훈)

**문제**: Claude가 안정성 데이터 추출 시 기대하는 nested dict 구조 대신 flat string을 간헐적으로 반환.
동일한 프롬프트·동일한 입력에도 매번 JSON 구조가 달라질 수 있음.

**근본 원인**: OCR된 HTML에서 특정 배치/조건의 데이터가 불완전하면, Claude가
`{"ST001": {"가속": "해당 데이터를 찾을 수 없습니다"}}` 식으로 설명 문자열을 반환.

**해결 원칙**: LLM 출력을 소비하는 **모든 경로**에 타입 guard를 추가. 한 곳만 고치면 다른 경로에서 동일 에러 재발.

```python
# ❌ 위험: Claude 출력을 신뢰
month_data = type_data.get(month_key, {})

# ✅ 안전: 타입 확인 후 진행
month_data = type_data.get(month_key, {})
if not isinstance(month_data, dict):
    continue
```

**적용 지점 (4곳):**

| 파일 | 변수 | 기대 타입 | 실제 가능한 타입 |
|------|------|----------|----------------|
| `stability.py:182` | `data_a[batch_id]` | `dict` (test_type→data) | `str` |
| `stability_generator.py:233` | `type_data` | `dict` (month→items) | `str` |
| `stability_generator.py:264` | `month_data` | `dict` (item→value) | `str` |
| `stability.py:412` | `type_data` (preview) | `dict` (month→items) | `str` |

**교훈**: LLM 출력은 스키마가 아니라 **최선의 노력(best-effort)**이므로,
JSON 파싱 성공 후에도 각 중첩 레벨에서 타입을 검증해야 한다.

---

## 8. 기술 스택

| 분류 | 기술 |
|------|------|
| **프론트엔드** | React 18, TypeScript, Vite, Mermaid v11, react-zoom-pan-pinch |
| **백엔드** | FastAPI, Python 3.11, python-docx |
| **AI/ML** | AWS Bedrock Claude Sonnet, Bedrock Data Automation |
| **OCR** | Upstage Document Parse (SageMaker Marketplace, cross-account) |
| **Excel** | openpyxl (Minitab 통계분석 파싱) |
| **PDF** | PyMuPDF (fitz), Pillow |
| **인프라** | AWS CDK (Python) |
| **컴퓨팅** | ECS Fargate (1 vCPU, 2GB) |
| **네트워크** | CloudFront, ALB, VPC (2 AZ, NAT GW) |
| **보안** | WAF, Cognito, X-Origin-Verify, CloudFront prefix list SG |
| **스토리지** | S3 (프론트엔드 + 세션) |

---

## 9. 과업3 배포 이력

| 차수 | 일시 | 변경 내용 | 결과 |
|------|------|----------|------|
| 1차 | 2026-04-16 03:30 UTC | 초기 배포 (3 신규 파일 + 2 수정) | Step 2 ~95초 동안 SSE 끊김 → 클라이언트 연결 해제 |
| 2차 | 2026-04-16 04:40 UTC | SSE keepalive (15초 ping) + CloudFront readTimeout=60s | SSE 연결 유지됨, Step 4에서 `'str' has no attribute 'get'` 에러 |
| 3차 | 2026-04-16 05:50 UTC | `month_data` isinstance guard 추가 | 동일 에러 재발 — `type_data` 레벨에서 발생 |
| 4차 | 2026-04-16 06:22 UTC | `type_data`, `batch_data` 포함 **4곳** 전체 isinstance guard | 테스트 대기 중 |

---

## 10. 아키텍처 점검 결과

### 10.1 Critical Issues (데모 전 필수 수정)

| ID | 영역 | 문제 | 영향 | 해결 방향 |
|----|------|------|------|----------|
| **C-1** | 인증 | JWT `token_use` claim 미검증 — `id`/`access` 외의 토큰(refresh 등)도 통과 | 비정상 토큰으로 API 접근 가능 | `cognito.py:135` — `token_use`가 `id` 또는 `access`가 아니면 401 반환 |
| **C-2** | 세션 | 세션 소유권 미확인 (IDOR) — 12자 hex ID만 알면 타인 세션 접근 | 인증된 사용자 간 데이터 유출 | `_jobs`에 `owner` 필드 추가, JWT `sub` claim과 비교 |
| **C-3** | 인프라 | `ORIGIN_VERIFY_SECRET`가 매 배포마다 재생성 → CloudFront/ECS 불일치 기간 발생 | 배포 중 1-5분간 403 | SSM Parameter Store에 저장하여 고정 |

### 10.2 Important Improvements (개선 권장)

| ID | 영역 | 문제 | 해결 방향 |
|----|------|------|----------|
| **I-1** | 운영 | `_jobs` 인메모리 dict — Fargate 재시작 시 전체 세션 소실, 메모리 무한 증가 | 완료된 결과를 S3에 저장, `_jobs`는 진행 중 상태만 유지 |
| **I-2** | 보안 | SSE 토큰이 query param으로 전달 → ALB/CloudFront 로그에 JWT 노출 | 단기 일회용 SSE 토큰 발급 엔드포인트 추가 |
| **I-3** | 보안 | WAF XSS body 체크가 전 경로에서 비활성 (업로드 경로만 필요) | WAF 규칙에 path 조건 추가 |
| **I-4** | 입력검증 | `page_ranges` 파라미터 검증 없음 → ValueError 500, 범위 무제한 | Pydantic validator 추가 (범위 1-100, 형식 체크) |
| **I-5** | CORS | `ALLOWED_ORIGINS` fallback `["*"]` 로직이 dead code (항상 truthy) | 명시적 환경변수 기반으로 단순화 |

### 10.3 Nice-to-haves (향후 고려)

| ID | 영역 | 설명 |
|----|------|------|
| N-1 | 모니터링 | CloudWatch 알람 미설정 (ECS task 0, ALB 5xx, WAF block rate) |
| N-2 | 인증 | Cognito 비밀번호에 특수문자 미요구 (`require_symbols=False`) |
| N-3 | 인프라 | User Pool에 `RemovalPolicy.DESTROY` → `cdk destroy` 시 계정 영구 삭제 |
| N-4 | 인프라 | Cross-account SageMaker role ARN 하드코딩 → SSM 파라미터화 |
| N-5 | 성능 | `run_in_executor(None, ...)` 기본 ThreadPool (5스레드) → 동시 2세션 시 고갈 가능 |
| N-6 | 보안 | 레거시 `client.ts` API (pdf, structures, export)에 인증 헤더 미포함 |

---

## 11. 프론트엔드 점검 결과

### 11.1 완료 상태

| 영역 | 상태 | 비고 |
|------|------|------|
| 과업1 결과 UI (ImpurityResult) | 완료 | 4개 불순물 탭 + 구조식 이미지 |
| 과업2 결과 UI (ProcessFlowResult) | 완료 | Mermaid 뷰어 + 3탭 (흐름도/단계/원료) |
| 과업3 결과 UI (StabilityResult) | 완료 | 데이터 테이블 + 고찰 편집 |
| 파일 업로드 (Step1Upload) | 완료 | 슬롯별 파일 선택, 필수 표시 |
| AI 처리 (Step2Processing) | 완료 | 프로그레스 바 + 단계 표시 + 경과 시간 |
| 결과/다운로드 (Step3Result) | 완료 | 과업별 분기 렌더링 + DownloadPanel |
| 인증 (LoginPage + AuthContext) | 완료 | 로컬 dev 시 자동 bypass, Cognito 로그인 |
| SSE 실시간 진행률 (sse.ts) | 완료 | progress/complete/error_event 처리 |

### 11.2 개선 포인트

| 항목 | 현재 | 개선 |
|------|------|------|
| 업로드 에러 표시 | `FILE_ERROR` slot `'_upload'` — UI에 미표시 | `toast.error()` 추가 (Toaster 이미 마운트됨) |
| 더블클릭 방지 | `handleUpload`에 in-flight guard 없음 | `isUploading` state로 버튼 비활성화 |
| SSE 타임아웃 | 무한 대기 (timeout 없음) | 10분 타임아웃 guard 추가 |
| 빈 결과 상태 | `stabilityData`가 빈 배열일 때 빈 화면 | "데이터를 처리하지 못했습니다" 메시지 |

---

## 12. E2E 테스트 체크리스트

### 12.1 P0 — 필수 테스트 (데모 전)

#### 인증
- [ ] **AUTH-01** 정상 로그인 후 과업 페이지 접근 `[수동]`
- [ ] **AUTH-02** 인증 없이 API 호출 시 401 반환 `[자동화]`

#### 과업1 (불순물)
- [ ] **IMP-01** PDF + Word 업로드 → 8단계 처리 → 결과 → Word 다운로드 `[수동+자동화]`

#### 과업2 (공정흐름도)
- [ ] **PF-01** PDF 업로드 → 5단계 처리 → Mermaid 렌더링 → Word + MMD 다운로드 `[수동+자동화]`

#### 과업3 (안정성)
- [ ] **STAB-01** PDF + Excel + Word 업로드 → 6단계 처리 → 결과 → Word 다운로드 `[수동+자동화]`
- [ ] **STAB-02** 고찰 편집 → 저장 → Word 재다운로드 → 편집 내용 반영 확인 `[수동]`

#### 파일 검증
- [ ] **FILE-01** 지원하지 않는 확장자 (.txt) 업로드 시 400 반환 `[자동화]`
- [ ] **FILE-02** 확장자 위장 (txt→pdf) 시 magic bytes 체크 400 반환 `[자동화]`
- [ ] **FILE-03** 50MB 초과 파일 업로드 시 413 반환 `[자동화]`

#### 에러 처리
- [ ] **ERR-01** 잘못된 session_id로 /run 호출 시 404 반환 `[자동화]`
- [ ] **ERR-03** 파이프라인 실패 시 SSE error_event 전달 → UI 에러 표시 `[수동]`

### 12.2 P1 — 회귀 방지 (CI 자동화 권장)

#### 인증 상세
- [ ] **AUTH-03** SSE 엔드포인트 토큰 없이 접속 시 401 `[자동화]`
- [ ] **AUTH-04** SSE query param 토큰으로 정상 스트림 수신 `[자동화]`
- [ ] **AUTH-05** 만료된 JWT → 401 `[자동화]`

#### 파이프라인 제어
- [ ] **ERR-02** 이미 실행 중인 세션 재실행 시 409 `[자동화]`
- [ ] **ERR-04** 처리 완료 전 결과 조회 시 400 `[자동화]`
- [ ] **ERR-07** 잘못된 task type → 400 `[자동화]`

#### SSE
- [ ] **SSE-03** SSE 재연결 시 이벤트 재전송 확인 `[자동화]`
- [ ] **SSE-04** 완료된 세션 SSE 접속 시 즉시 complete 수신 `[자동화]`

#### 크로스 태스크
- [ ] **CROSS-01** 다른 task type URL로 결과 조회 시 동작 확인 `[자동화]`

### 12.3 P2 — 배포 시 수동 스모크 테스트

#### 네비게이션
- [ ] **NAV-01** Step 1에서 새로고침 → 초기화 `[수동]`
- [ ] **NAV-03** 처리 중 새로고침 → beforeunload 경고 `[수동]`
- [ ] **NAV-05** 과업 간 전환 → 상태 초기화 `[수동]`

#### SSE 연결
- [ ] **SSE-01** 장시간 처리 중 15초 keepalive ping 확인 (DevTools) `[수동]`
- [ ] **SSE-02** 네트워크 끊김 시 에러 메시지 표시 `[수동]`

#### UI
- [ ] **STAB-04** 안정성 과업 규정 disclaimer 표시 확인 `[수동]`
- [ ] **EDGE-04** 2개 탭에서 동시 처리 → 각각 독립 완료 `[수동]`

---

## 13. 남은 과제

### 데모 완성 (즉시)
- [x] 과업3 (안정성 해석) 개발 — 완료
- [x] 과업3 배포 (cdk deploy) — 2026-04-16 완료 (4차 배포)
- [ ] 과업3 E2E 테스트 최종 확인
- [ ] C-1 수정: JWT `token_use` claim 검증 강화
- [ ] C-2 수정: 세션 소유권 확인 추가 (owner 바인딩)
- [ ] C-3 수정: Origin-verify secret SSM 저장

### 운영 안정화 (단기)
- [ ] I-1: 완료된 결과 S3 저장 (Fargate 재시작 대응)
- [ ] I-4: page_ranges 입력 검증
- [ ] N-1: CloudWatch 알람 설정 (ECS, ALB 5xx, WAF)
- [ ] 프론트엔드: 업로드 에러 표시, 더블클릭 방지

### 중기
- [ ] 커스텀 도메인 + ACM 인증서
- [ ] CI/CD 파이프라인 (GitHub Actions / CodePipeline)
- [ ] pdfme PoC — PDF 템플릿 편집기 통합

### 장기
- [ ] 멀티 테넌트 (Cognito 그룹별 세션 격리, I-2 포함)
- [ ] Fargate Auto Scaling + ThreadPool 최적화 (N-5)
- [ ] Mermaid 웹 편집 기능
- [ ] SSE 재연결 로직 (프론트엔드)
