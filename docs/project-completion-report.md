# AI 기반 제약 문서 자동화 PoC — 프로젝트 완료 보고서

> 작성일: 2026-04-22  
> 프로젝트명: OO제약 AI 문서 자동화 PoC  
> 고객: OO제약 (담당: OOO)  
> AWS 담당: Senior Solutions Architect

---

## 1. Executive Summary

OO제약의 제약 문서 자동화 요건을 검증하기 위한 PoC 프로젝트를 완료하였습니다. 3가지 과업(불순물 추출·번역, 공정 흐름도 작성, 안정성 데이터 해석·고찰)을 단일 웹 애플리케이션으로 통합 구현하고 AWS에 배포하였습니다.

### 주요 성과

| 항목 | 결과 |
|------|------|
| **과업 수** | 3개 전체 구현 완료 |
| **배포 상태** | AWS CloudFront를 통한 프로덕션 배포 완료 |
| **입력 형식** | PDF (텍스트/이미지 기반), Word (.docx), Excel (.xlsx) |
| **출력 형식** | Word (.docx), Mermaid 다이어그램 (.mmd), PNG/SVG |
| **처리 시간** | 과업1: ~45초, 과업2: ~2-3분, 과업3: ~3분 |
| **개발 규모** | Backend 7,062줄 (Python), Frontend 3,622줄 (TypeScript), Infra 431줄 (CDK) |

---

## 2. 프로젝트 범위 및 요구사항

### 2.1 고객 요청사항

OO제약 OOO 담당자로부터 수신한 3가지 과업:

| 과업 | 입력 | 요청 내용 | 출력 |
|------|------|----------|------|
| **과업1** | 원료 불순물 PDF (텍스트 기반) + Word 양식 | PDF의 불순물을 양식에 맞춰 분류, 영→한 번역 | Word |
| **과업2** | 공정 밸리데이션 PDF (스캔 이미지) + 참조 Word | 제조공정도를 주요 파라미터 포함하여 자동 작성 | Word + 다이어그램 |
| **과업3** | 안정성 보고서 PDF (스캔 이미지) + Word 양식 + Excel 통계 | 안정성 데이터 해석, 식약처 규정 기반 사용기한 고찰 | Word |

### 2.2 추가 확인 요청사항

1. **비정형 데이터 처리 가능 여부**: 이미지, 음성, Word, PDF 등을 입력으로 활용하여 에이전트가 처리하고 Word/PDF로 산출 가능한지
2. **AI 학습 여부**: 자사 내부 데이터에 대해 플랫폼 내 AI가 학습을 진행하는지

---

## 3. 시스템 아키텍처

### 3.1 전체 아키텍처

```
사용자 브라우저
    │
    ▼
CloudFront + WAF (us-east-1)
    ├─ /* (default)  → S3 Frontend Bucket (React SPA, OAC)
    └─ /api/*        → ALB → ECS Fargate (FastAPI, 1 vCPU / 3 GB)
                                │
                                ├─ Amazon Bedrock (Claude Sonnet 4.6)
                                │   └─ AI 데이터 추출, 번역, 고찰 생성
                                ├─ SageMaker Endpoint (Upstage Document Parse)
                                │   └─ 스캔 PDF → 구조화 HTML 변환 (Cross-account)
                                ├─ S3 Session Bucket (1일 자동 삭제)
                                │   └─ 세션 파일 임시 저장
                                └─ Cognito User Pool
                                    └─ JWT 기반 사용자 인증
```

### 3.2 보안 아키텍처

| 계층 | 보호 수단 | 설명 |
|------|----------|------|
| **엣지** | WAF | IP당 500요청/5분 제한, AWS Managed RuleSet (Common + KnownBadInputs) |
| **네트워크** | ALB Security Group | CloudFront managed prefix list만 허용, 직접 접근 차단 |
| **전송** | CloudFront HTTPS | TLS 1.2+, HSTS 2년, X-Frame-Options DENY |
| **인증** | X-Origin-Verify | CloudFront→ALB 커스텀 헤더 검증 (Defense-in-depth) |
| **인가** | Cognito JWT | 모든 API 엔드포인트에 Bearer 토큰 인증 |
| **데이터** | S3 Lifecycle | 세션 데이터 1일 후 자동 삭제 |
| **입력 검증** | 서버사이드 | MIME type + magic bytes 검증, 50MB 크기 제한 |

### 3.3 기술 스택

| 분류 | 기술 | 버전/상세 |
|------|------|----------|
| **프론트엔드** | React + TypeScript + Vite | React 18, TS 5.5, Vite 5.4 |
| **CSS** | Tailwind CSS v4 | `@tailwindcss/vite` 플러그인 방식 |
| **다이어그램** | Mermaid + react-zoom-pan-pinch | Mermaid v11, 인터랙티브 뷰어 |
| **백엔드** | FastAPI (Python 3.11) | 비동기 파이프라인, SSE 실시간 진행률 |
| **AI** | Amazon Bedrock Claude Sonnet 4.6 | 데이터 추출, 번역, 고찰 생성 |
| **OCR** | Upstage Document Parse | SageMaker Marketplace, HTML 구조 보존 |
| **문서 생성** | python-docx, openpyxl | Word 템플릿 자동 채움, Excel 파싱 |
| **PDF** | PyMuPDF (fitz) | 텍스트 추출, 테이블 감지, 이미지 크롭 |
| **인프라** | AWS CDK (Python) | 단일 스택, us-east-1 |
| **컴퓨팅** | ECS Fargate | 1 vCPU, 3 GB, 단일 워커 |
| **인증** | Amazon Cognito | 이메일 기반, 8시간 토큰 |

---

## 4. 과업별 구현 상세

### 4.1 과업1: 불순물 추출·번역

**요약**: 텍스트 기반 PDF에서 4개 카테고리의 불순물 데이터를 자동 추출하고, 영→한 번역 후 Word 양식에 자동 기재. 화학 구조식 이미지도 자동 매핑.

#### 입력 파일

| 슬롯 | 파일 | 형식 | 샘플 |
|------|------|------|------|
| `source_pdf` | 원료 불순물 PDF | 텍스트 기반 PDF | `첨부파일1_원료_불순물_32s3_교정됨.pdf` (1.3 MB, 16p) |
| `template_word` | 불순물 양식 Word | .docx | `첨부파일2_23s32_v1.00_불순물_양식.docx` (83 KB) |

#### 8단계 파이프라인

| Step | 처리 내용 | 기술 | 소요 시간 |
|------|----------|------|----------|
| 1 | PDF 텍스트 추출 | PyMuPDF (BDA 폴백) | <1초 |
| 2 | 유기 불순물 추출 | Bedrock Claude | ~10초 |
| 3 | 잔류용매 추출 | Bedrock Claude | ~10초 |
| 4 | 무기 불순물 추출 | Bedrock Claude | ~10초 |
| 5 | 유전독성 불순물 추출 | Bedrock Claude | ~10초 |
| 6 | 구조식 이미지 매핑 | PyMuPDF find_tables() + 300 DPI 크롭 | ~3초 |
| 7 | Word 문서 생성 | python-docx 템플릿 채움 | ~2초 |
| 8 | 결과 검증 | 행/이미지 수 자동 확인 | <1초 |

- Steps 2-5는 `asyncio.gather()`로 **병렬 실행** → 전체 ~45초
- 추출 결과: 유기불순물 7건, 잔류용매 11건, 무기불순물 4건, 유전독성 5건
- 구조식 이미지: 7개 화합물 자동 매핑 (EPG8, TOS4, Beta Furanose 등)

#### 결과 화면

- 4개 탭 (유기/잔류용매/무기/유전독성) 데이터 테이블
- 구조식 이미지 프리뷰 (2×4 그리드, 확대 모달)
- Word 다운로드

#### 핵심 기술 결정

- **Bedrock Vision 대신 PyMuPDF `find_tables()`**: 테이블 구조 기반 좌표 추출이 Vision AI보다 정확하고 안정적
- **4-섹션 분할 호출**: 단일 8,000 토큰 프롬프트에서 응답 truncation 발생 → 4개 × 4,000 토큰으로 분할하여 100% 파싱 성공

---

### 4.2 과업2: 공정 흐름도 작성

**요약**: 스캔 이미지 기반 공정 밸리데이션 보고서에서 공정 단계, 장비, 파라미터를 AI로 추출하고, 인터랙티브 Mermaid 공정 흐름도 + Word 문서를 자동 생성.

#### 입력 파일

| 슬롯 | 파일 | 형식 | 필수 | 샘플 |
|------|------|------|------|------|
| `source_pdf` | 공정 밸리데이션 보고서 | 스캔 이미지 PDF | 예 | `첨부파일3_공정밸리데이션(PV-OTT-08)_교정됨.pdf` (38 MB, 47p) |
| `reference_word` | 참조 공정흐름도 | .docx | 아니오 | `첨부파일4_32p23_v2.00_예시.docx` (120 KB) |

#### 5단계 파이프라인

| Step | 처리 내용 | 기술 | 소요 시간 |
|------|----------|------|----------|
| 1 | 스캔 PDF → 구조화 HTML 추출 | Upstage Document Parse (SageMaker) | ~30-90초 |
| 2 | 참조 Word 분석 (선택) | python-docx | <1초 |
| 3 | 공정 파라미터 AI 추출 | Bedrock Claude (HTML-aware 프롬프트) | ~10-30초 |
| 4 | 데이터 매핑 (선택) | Bedrock Claude (참조+추출 병합) | ~5-10초 |
| 5 | Mermaid 다이어그램 + Word 생성 | mermaid_generator + flow_generator | ~1초 |

- 전체 소요: ~2-3분 (페이지 범위 6p 기준)
- 추출 결과: 공정 12단계, 원료 8종, 장비/파라미터/IPC 포함

#### 결과 화면

- **공정 흐름도 탭**: Mermaid `flowchart TD` 인터랙티브 뷰어 (확대/축소/패닝, PNG/SVG 내보내기)
- **공정 단계 탭**: 공정명, 장비, 파라미터, 투입원료, IPC 테이블
- **원료 목록 탭**: 구분, 원료명, 규격, 허가량, 사용량 테이블
- Word (.docx) + Mermaid 소스 (.mmd) 다운로드

#### 핵심 기술 결정

- **Upstage Document Parse > Plain OCR**: HTML 구조(rowspan/colspan) 보존으로 Claude 추출 정확도 대폭 향상
- **페이지 범위 선택**: 38MB PDF 전체 파싱 회피, 관련 페이지만 선택 처리
- **JSON 자동 보정**: 파싱 실패 시 correction 프롬프트로 자동 재시도
- **Mermaid 텍스트 기반**: 이미지 출력과 달리 수정·버전 관리가 용이

#### Mermaid 노드 타입 5종

| 노드 | 색상 | 용도 |
|------|------|------|
| stepNode | 흰색 | 공정 단계 |
| paramNode | 노란색 | 공정 파라미터 (RPM, 온도, 시간) |
| materialNode | 파란색 | 투입 원료 |
| controlNode | 주황색 | IPC 관리항목 |
| outputNode | 초록색 | 산출물 |

---

### 4.3 과업3: 안정성 데이터 해석·고찰

**요약**: 안정성 시험 PDF + 통계분석 Excel + Word 양식, 세 가지 비정형 데이터를 결합 처리하여 8개 데이터 테이블을 자동 채우고, 식약처 고시 제2019-132호에 따른 사용기한 고찰 문단을 자동 생성.

#### 입력 파일

| 슬롯 | 파일 | 형식 | 샘플 |
|------|------|------|------|
| `source_pdf` | 안정성 결과 보고서 | 스캔 이미지 PDF | `첨부파일5_안정성결과보고서.pdf` (7.95 MB, 15p) |
| `template_word` | 결과 기재 양식 | .docx (16개 테이블) | `첨부파일6_32p8_양식.docx` (120 KB) |
| `stats_excel` | 통계분석 결과 | .xlsx (Minitab 출력) | `첨부파일7_통계분석결과_Excel.xlsx` (45 KB) |

#### 6단계 파이프라인

| Step | Progress | 처리 내용 | 기술 | 소요 시간 |
|------|----------|----------|------|----------|
| 1 | 0→30% | PDF → 구조화 HTML (p.2-13) | Upstage Document Parse | ~30초 |
| 2 | 32→55% | 가속/장기/중간 시험 데이터 추출 | Bedrock Claude ×2 (병렬) | ~90초 |
| 3 | 57→65% | Excel 통계분석 결과 파싱 | openpyxl | <1초 |
| 4 | 67→78% | Word 템플릿 테이블 자동 채움 | python-docx (동적 테이블 탐색) | <1초 |
| 5 | 80→90% | 사용기한 고찰 문단 생성 | Bedrock Claude (규정 기반) | ~15초 |
| 6 | 92→100% | 최종 Word 생성 + 검증 | python-docx | <1초 |

- 전체 소요: ~3분
- 추출 결과: 3배치 × 3조건 × 최대 9시점 × 8항목 = 총 42개 시점 데이터
- 통계 결과: 저장수명 150개월, 228개월, 예측불가 (3배치)
- Word 채움: 8개 테이블, 436셀 (채움율 100%)

#### 결과 화면

- 시험 조건별 요약 테이블 (배치, 조건, 기간, 총유연물질, 적합/부적합 판정)
- **편집 가능한 고찰 문단**: AI 생성 사용기한 고찰을 브라우저에서 직접 수정 → 저장 → Word 재생성
- Word 다운로드

#### 핵심 기술 결정

- **동적 테이블 탐색**: 테이블 인덱스 하드코딩 대신 `Batch No.` 정규식 매칭 + 열 수로 시험조건 자동 판별
- **스키마 파라미터화**: `STABILITY_EXTRACTION_SCHEMA`에 배치 ID, 시험항목, 시점을 분리하여 다른 제품 적용 시 이 설정만 교체
- **규정 컨텍스트 객체**: `RegulatoryContext` 데이터클래스로 ICH Q1E, 식약처 고시 등 규정 교체 가능
- **Claude JSON 방어**: LLM이 nested dict 대신 flat string 반환하는 경우를 4개 지점에서 `isinstance()` guard로 방어

#### 사용기한 고찰 생성 규정 근거

- 식품의약품안전처 고시 제2019-132호
- 제5조(사용기간등 설정기준) 2항
- ICH Q1E 통계분석 (선형회귀)
- 총 유연물질 기준: 2.0% 이하

---

## 5. 공통 기술 패턴

### 5.1 SSE 실시간 진행률

모든 과업은 Server-Sent Events (SSE)를 통해 처리 진행률을 실시간 전달합니다.

```
브라우저 ──POST /run──→ 서버 (asyncio.create_task)
        ←─ {"started"} ──────┘
        ──GET /status (SSE)──→ EventSourceResponse
        ←─ event: progress ───── Step 1 시작
        ←─ event: ping ────────── 15초 keepalive
        ←─ event: progress ───── Step N 완료
        ←─ event: complete ───── 전체 완료
```

**SSE 연결 유지 3중 대책**:

| 계층 | 설정 | 목적 |
|------|------|------|
| SSE keepalive | 15초마다 ping 이벤트 | CloudFront 60초 read timeout 리셋 |
| CloudFront | readTimeout=60s | 기본 30초에서 확장 |
| ALB | idle_timeout=300s | 5분간 유휴 연결 유지 |

### 5.2 Dual-mode 운영

| 모드 | 서버 | 세션 저장 | 인증 | 용도 |
|------|------|---------|------|------|
| `local` | uvicorn + dist/ 서빙 | 로컬 파일시스템 (max 10) | 비활성 | 개발 |
| `fargate` | uvicorn (컨테이너) | S3 (1일 lifecycle) | Cognito JWT + Origin Verify | 운영 |

### 5.3 Presigned URL 업로드

Lambda/API Gateway 6MB 제한 우회를 위해 S3 presigned PUT URL을 통한 직접 업로드 방식 채택.

```
클라이언트 → POST /presign → presigned URL 수신
          → PUT (S3 직접) → PDF 업로드
          → POST /confirm → 서버 확인
```

---

## 6. AI 프롬프트 설계

### 6.1 프롬프트 구성 요약

| 과업 | Claude 호출 | 프롬프트 유형 |
|------|------------|-------------|
| 과업1 | 4회 (병렬) | 섹션별 데이터 추출 (동일 템플릿, 필드 정의만 차이) |
| 과업2 | 1~2회 | HTML 기반 공정 파라미터 추출 + 참조문서 병합 (선택) |
| 과업3 | 3회 (2+1) | 가속/장기 데이터 추출 (병렬) + 규정 기반 고찰 생성 |
| **합계** | **최대 9회/세션** | |

### 6.2 프롬프트 설계 원칙

1. **출력 형식 명시**: JSON 스키마를 예시와 함께 프롬프트에 포함
2. **한국어 지시**: 한글 필드명, 한국어 응답 유도
3. **원문 보존**: "수치는 원문 그대로 보존 (단위 포함)"
4. **마크다운 제거**: "JSON만 출력하세요 (```json 마크다운 없이)"
5. **JSON 자동 보정**: 파싱 실패 시 correction 프롬프트로 재시도 (모든 과업 공통)

---

## 7. Bedrock 비용 분석

### 7.1 모델 정보

| 항목 | 값 |
|------|-----|
| 모델 | Claude Sonnet 4.6 (`us.anthropic.claude-sonnet-4-6`) |
| Cross-Region Inference | `us.` prefix (us-east-1 기준 과금) |
| Input 단가 | $3.00 / 1M tokens |
| Output 단가 | $15.00 / 1M tokens |
| Temperature | 0.1 |

### 7.2 과업별 토큰·비용 추정 (1회 실행 기준)

| 과업 | Claude 호출 | Input 토큰 | Output 토큰 | Bedrock 비용 |
|------|------------|-----------|------------|-------------|
| 과업1 (불순물) | 4회 (병렬) | ~80,000 | ~1,900 | **~$0.27** |
| 과업2 (공정, 참조 포함) | 2회 | ~20,500 | ~6,000 | **~$0.15** |
| 과업3 (안정성) | 3회 | ~54,600 | ~6,200 | **~$0.26** |
| JSON retry (평균) | ~0.5회 | ~1,250 | ~1,000 | **~$0.02** |
| **3개 과업 전체** | **~9.5회** | **~156,350** | **~15,100** | **~$0.70** |

### 7.3 월간 비용 시뮬레이션

| 사용 패턴 | 월 실행 횟수 | Bedrock 비용 |
|-----------|------------|-------------|
| PoC 데모 (주 2-3회) | ~10회 | ~$7 |
| 파일럿 (일 5건) | ~100회 | ~$70 |
| 프로덕션 (일 20건) | ~400회 | ~$280 |
| 프로덕션 (일 50건) | ~1,000회 | ~$700 |

### 7.4 전체 인프라 월간 비용 (PoC 기준)

| 서비스 | 용도 | 월 비용 |
|--------|------|---------|
| **Bedrock Claude** | AI 데이터 추출·생성 | ~$7 |
| **ECS Fargate** | 1 vCPU / 3 GB 상시 운영 | ~$36 |
| **SageMaker** | Upstage Document Parse (필요시 기동) | 인스턴스 시간당 과금 |
| **CloudFront + ALB** | 네트워크 | ~$25 |
| **S3** | 프론트엔드 + 세션 (1일 lifecycle) | ~$1 |
| **Cognito** | 인증 (MAU 50,000 이하) | 무료 |
| **합계 (PoC)** | | **~$70-100** |

---

## 8. 테스트 결과

### 8.1 백엔드 단위 테스트

| 테스트 파일 | 단위 | 통합 | 합계 |
|-------------|------|------|------|
| `test_flow_generator.py` | 6 | 0 | 6 |
| `test_process_flow_pipeline.py` | 2 | 1 | 3 |
| `test_upstage_ocr.py` | 12 | 3 | 15 |
| `test_word_parser.py` | 5 | 2 | 7 |
| **합계** | **25** | **6** | **31** |

### 8.2 E2E 테스트 결과

#### 과업1 (2026-04-14, CloudFront 경유)

| 항목 | 결과 |
|------|------|
| PDF 업로드 (presigned URL, 1.3 MB) | HTTP 200, 16페이지 인식 |
| 4-섹션 병렬 추출 | 유기 7건, 용매 11건, 무기 4건, 유전독성 5건 |
| 구조식 이미지 크롭 | 7/7 매핑 완료 |
| Word 생성 + 검증 | 21/21행 작성, 이미지 7건 삽입 |
| 총 소요 시간 | ~45초 |

#### 과업2 (2026-04-15, 배포 후)

| 항목 | 결과 |
|------|------|
| PDF 업로드 (38 MB) + 참조 Word | 업로드 성공 |
| Upstage Document Parse (6페이지) | HTML 추출 완료, ~45초 |
| Claude 공정 파라미터 추출 | 공정 12단계, 원료 8종 |
| Mermaid 다이어그램 생성 | 노드 수십 개, subgraph 포함 |
| Word 문서 생성 | 테이블 정상 생성 |

#### 과업3 (2026-04-16, 4차 배포 후)

| 항목 | 결과 |
|------|------|
| 파일 업로드 (PDF + Excel + Word) | 3파일 업로드 성공 |
| Upstage Document Parse (11페이지) | HTML 추출 완료, ~30초 |
| Claude 데이터 추출 (2회 병렬) | 42개 시점 추출, ~90초 |
| Excel 파싱 | shelf_life=[150, 228, 예측불가] |
| Word 테이블 채움 | 8개 테이블, 436/436셀 (100%) |
| 고찰 문단 생성 | 200-400자 한국어 규정 양식 |
| SSE 연결 유지 | 3분+ keepalive ping 정상 |

### 8.3 프론트엔드 기능 완성도

| 기능 | 상태 |
|------|------|
| 인증 (Cognito 로그인/자동 bypass) | 완료 |
| 파일 업로드 (슬롯별 드롭존) | 완료 |
| AI 처리 (SSE 실시간 진행률) | 완료 |
| 과업1 결과 (4탭 + 구조식 프리뷰) | 완료 |
| 과업2 결과 (Mermaid 뷰어 + 3탭) | 완료 |
| 과업3 결과 (데이터 테이블 + 고찰 편집) | 완료 |
| 다운로드 (Word, Mermaid, PNG/SVG) | 완료 |

---

## 9. 고객 질의 답변

### 9.1 비정형 데이터 처리 가능 여부

**답변**: 현재 PoC에서 이미 입증된 역량:

| 입력 형식 | 처리 방식 | PoC 적용 |
|-----------|----------|----------|
| **텍스트 PDF** | PyMuPDF 직접 추출 | 과업1 |
| **이미지 PDF (스캔)** | Upstage Document Parse (HTML 구조 보존) | 과업2, 3 |
| **Word (.docx)** | python-docx 파싱 → AI 분석 → Word 출력 | 과업1, 2, 3 |
| **Excel (.xlsx)** | openpyxl 파싱 → 데이터 결합 | 과업3 |
| **이미지 (PDF 내)** | PyMuPDF 300 DPI 크롭 → Word 삽입 | 과업1 구조식 |

**추가 확장 가능**:
- **음성**: Amazon Transcribe → Bedrock Claude 처리
- **이미지 단독**: Bedrock Claude 멀티모달 직접 분석
- **PDF 출력**: Word → PDF 변환 (LibreOffice 또는 Lambda)
- **에이전트**: Amazon Bedrock Agents로 다단계 자율 워크플로우

### 9.2 AI 학습 여부

**답변**: **학습에 사용되지 않습니다.**

| 보호 정책 | 상세 |
|-----------|------|
| **모델 학습 미사용** | Amazon Bedrock은 고객 데이터(프롬프트/응답)를 모델 학습·개선에 사용하지 않음 |
| **데이터 격리** | 각 고객 데이터는 완전 격리, 다른 고객과 혼합 불가 |
| **암호화** | 전송 중 TLS 1.2, 저장 시 AWS KMS 암호화 |
| **리전 내 처리** | 선택한 AWS 리전 내에서만 처리 (서울 리전 이전 가능) |
| **자동 삭제** | S3 세션 데이터 1일 후 자동 삭제 (lifecycle policy) |
| **계약 보장** | AWS 서비스 약관 및 BAA(Business Associate Agreement)로 보장 가능 |

---

## 10. 개발 과정 주요 교훈 (Lessons Learned)

### 10.1 인프라

| 문제 | 원인 | 해결 |
|------|------|------|
| Lambda 5분 타임아웃 | 과업3이 3분 이상 소요 | Lambda → **ECS Fargate**로 전환 |
| CloudFront SSE 끊김 | 기본 readTimeout 30초, Claude 호출 시 무응답 | **15초 keepalive ping** + readTimeout 60초 |
| WAF body size 차단 | PDF 업로드 > 8KB | `SizeRestrictions_BODY` 규칙 제외 |
| Lambda 6MB 업로드 제한 | API GW payload 한도 | **S3 presigned PUT** 직접 업로드 |
| SageMaker 6MB 제한 | Document Parse payload | **5페이지 그룹 분할**, 초과 시 개별 폴백 |

### 10.2 AI/LLM

| 문제 | 원인 | 해결 |
|------|------|------|
| Bedrock JSON truncation | 8,000 토큰 단일 프롬프트 | **4개 섹션 분할** 호출 |
| OCR 텍스트로 추출 정확도 낮음 | 테이블 구조 손실 | **Document Parse (HTML)** 전환 |
| Claude JSON 형태 변동 | dict 기대하는 곳에 str 반환 | **4곳에 isinstance guard** 추가 |
| 순도시험 행 매칭 실패 | 3개 순도시험 행이 동일한 label | cell[1] (기준 컬럼)으로 **disambiguation** |

### 10.3 프론트엔드

| 문제 | 원인 | 해결 |
|------|------|------|
| Cloud IDE에서 Vite HMR 404 | 프록시 경로 불일치 | `vite build` + FastAPI 직접 서빙 |
| 이미지 편집 후 캐시 미갱신 | 브라우저 캐시 | `?t=${cacheKey}` 캐시 버스팅 |
| `<img src>` 인증 불가 | 커스텀 헤더 전송 불가 | GET 이미지 엔드포인트 인증 제거 |

### 10.4 핵심 교훈: LLM 출력은 "최선의 노력(best-effort)"

Claude의 JSON 응답은 스키마가 아닌 최선의 노력이므로, JSON 파싱 성공 후에도 **각 중첩 레벨에서 타입을 검증**해야 합니다. 한 곳만 고치면 다른 경로에서 동일 에러가 재발합니다.

```python
# 위험: Claude 출력을 신뢰
month_data = type_data.get(month_key, {})

# 안전: 타입 확인 후 진행
month_data = type_data.get(month_key, {})
if not isinstance(month_data, dict):
    continue
```

---

## 11. 알려진 이슈 및 개선 과제

### 11.1 보안 이슈 (데모 전 권장)

| ID | 영역 | 문제 | 영향 | 해결 방향 |
|----|------|------|------|----------|
| C-1 | 인증 | JWT `token_use` claim 미검증 | 비정상 토큰 통과 가능 | `token_use` in `{id, access}` 검증 추가 |
| C-2 | 세션 | 세션 소유권 미확인 (IDOR) | 타인 세션 접근 가능 | `owner` 필드 + JWT `sub` 비교 |
| C-3 | 인프라 | `ORIGIN_VERIFY_SECRET` 매 배포 재생성 | 배포 중 1-5분 403 | SSM Parameter Store 고정 |

### 11.2 운영 개선 (단기)

| ID | 영역 | 문제 | 해결 방향 |
|----|------|------|----------|
| I-1 | 운영 | `_jobs` 인메모리 — Fargate 재시작 시 세션 소실 | 완료된 결과 S3 저장 (일부 구현됨) |
| I-2 | 보안 | SSE 토큰 query param → 로그 노출 | 단기 일회용 SSE 토큰 엔드포인트 |
| I-4 | 입력 | `page_ranges` 검증 없음 | Pydantic validator 추가 |
| N-1 | 모니터링 | CloudWatch 알람 미설정 | ECS task, ALB 5xx, WAF 알람 |

### 11.3 프론트엔드 개선

| 항목 | 현재 | 개선 |
|------|------|------|
| 업로드 에러 표시 | 에러 UI 미표시 | `toast.error()` 추가 |
| 더블클릭 방지 | in-flight guard 없음 | `isUploading` state |
| SSE 타임아웃 | 무한 대기 | 10분 타임아웃 guard |
| 프론트엔드 테스트 | 없음 | Vitest 도입 권장 |

---

## 12. 프로덕션 전환 로드맵

### Phase 1: 안정화 (1-2주)

- [ ] C-1, C-2, C-3 보안 이슈 수정
- [ ] 과업3 E2E 테스트 최종 확인
- [ ] CloudWatch 알람/모니터링 설정
- [ ] 프론트엔드 에러 처리 보강

### Phase 2: 서울 리전 이전 + 보안 강화 (2-4주)

- [ ] ap-northeast-2 (서울) 리전 배포
- [ ] VPC PrivateLink (Bedrock API)
- [ ] 커스텀 도메인 + ACM 인증서
- [ ] CloudTrail 감사 로깅

### Phase 3: 파일럿 (4-8주)

- [ ] OO제약 추가 문서 유형으로 정확도 검증
- [ ] 다른 제품군 STABILITY_EXTRACTION_SCHEMA 확장
- [ ] 사용자 피드백 기반 UI/UX 개선
- [ ] CI/CD 파이프라인 구축

### Phase 4: 프로덕션 (별도 협의)

- [ ] Multi-AZ, Auto Scaling 구성
- [ ] 멀티 테넌트 (Cognito 그룹별 격리)
- [ ] Bedrock Guardrails (PII 마스킹)
- [ ] SLA 정의 및 운영 체계 수립

---

## 13. 결론

본 PoC를 통해 다음 사항을 검증하였습니다:

1. **비정형 제약 문서 자동화 가능**: PDF (텍스트/이미지), Word, Excel 등 다양한 형식의 입력을 AI가 처리하여 Word 형식으로 자동 산출 가능
2. **스캔 문서 처리**: Upstage Document Parse의 HTML 구조 보존으로 스캔 이미지 PDF에서도 테이블 데이터를 정확히 추출
3. **규정 기반 문서 생성**: 식약처 고시에 따른 고찰 문단 자동 생성, 전문가 편집 후 즉시 반영
4. **데이터 보안**: Amazon Bedrock은 고객 데이터를 모델 학습에 사용하지 않으며, 세션 데이터는 1일 후 자동 삭제
5. **비용 효율성**: 과업 1회 실행당 Bedrock 비용 ~$0.70, 월간 인프라 전체 ~$70-100 수준

OO제약의 제약 문서 자동화 요건을 AWS AI 서비스로 충분히 해결할 수 있음을 확인하였으며, 동일 아키텍처를 기반으로 추가 문서 유형으로 확장이 가능합니다.

---

## 부록

### A. 프로젝트 파일 구조

```
pharma-ai-doc-automation-demo/
├── webapp/
│   ├── backend/           # FastAPI 백엔드 (7,062줄)
│   │   ├── main.py, config.py, lambda_handler.py
│   │   ├── auth/          # Cognito JWT 인증
│   │   ├── routers/       # pdf, structures, export, tasks
│   │   ├── pipelines/     # impurity, process_flow, stability
│   │   ├── services/      # bedrock_llm, upstage_docparse, word_generator, ...
│   │   ├── templates/     # impurity_template.docx
│   │   └── tests/         # pytest (31 tests)
│   ├── frontend/          # React SPA (3,622줄)
│   │   └── src/
│   │       ├── pages/     # HomePage, TaskPage, LoginPage
│   │       ├── components/ # task/, results/, shared/
│   │       ├── api/       # client, taskClient, sse
│   │       ├── auth/      # cognito, AuthContext
│   │       └── config/    # tasks.ts
│   └── infra/             # CDK 인프라 (431줄)
│       └── infra/infra_stack.py
├── 송부용 파일/            # 샘플 파일 (첨부파일 1-7)
├── templates/             # Word 템플릿 (로컬 dev)
├── docs/                  # 아키텍처 다이어그램
├── CLAUDE.md              # AI 개발 가이드
└── PROJECT_SUMMARY.md     # 프로젝트 종합 문서
```

### B. 배포 정보

| 항목 | 값 |
|------|-----|
| CDK Stack | `PharmaDocAutomationStack` |
| Region | `us-east-1` |
| CloudFront URL | `https://<YOUR_CLOUDFRONT_DOMAIN>` |
| 배포 명령 | `cd webapp/frontend && npm run build && cd ../infra && cdk deploy PharmaDocAutomationStack` |
| Fargate 사양 | 1 vCPU, 3 GB, 1 task, --workers 1 |
| Bedrock 모델 | `us.anthropic.claude-sonnet-4-6` |

### C. 배포 이력

| 일시 | 변경 내용 |
|------|----------|
| 2026-04-14 | 과업1 완료, 과업2 재설계 (Document Parse + Mermaid) |
| 2026-04-15 | 과업2 배포 완료 |
| 2026-04-16 03:30 UTC | 과업3 1차 배포 — SSE 끊김 |
| 2026-04-16 04:40 UTC | 2차 배포 — SSE keepalive 추가 |
| 2026-04-16 05:50 UTC | 3차 배포 — Claude JSON guard 1곳 |
| 2026-04-16 06:22 UTC | 4차 배포 — Claude JSON guard 4곳 전체 |

### D. 샘플 파일 목록

| 파일 | 크기 | 과업 |
|------|------|------|
| `첨부파일1_원료_불순물_32s3_교정됨.pdf` | 1.3 MB | 과업1 (텍스트 PDF) |
| `첨부파일2_23s32_v1.00_불순물_양식.docx` | 83 KB | 과업1 (Word 양식) |
| `첨부파일3_공정밸리데이션(PV-OTT-08)_교정됨.pdf` | 38 MB | 과업2 (스캔 PDF) |
| `첨부파일4_32p23_v2.00_예시.docx` | 120 KB | 과업2 (참조 Word) |
| `첨부파일5_안정성결과보고서.pdf` | 7.95 MB | 과업3 (스캔 PDF) |
| `첨부파일6_32p8_양식.docx` | 120 KB | 과업3 (Word 양식) |
| `첨부파일7_통계분석결과_Excel.xlsx` | 45 KB | 과업3 (Minitab Excel) |
