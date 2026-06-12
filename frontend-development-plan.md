# OO제약 AI 문서 자동화 — 통합 웹앱 개발 계획 (v3)

> 작성일: 2026-04-14  
> 기반: `ai-document-automation-task-analysis-20260331.md`  
> 이전 버전: v2 (2026-04-14) — BDA 중심 설계  
> v3 변경: 현재 구현 상태 반영, 과업2 Upstage OCR 확정, 과업3 보류

---

## 0. 현재 구현 상태 (v3 기준 실사)

### 0.1 Backend — 구현 완료된 모듈

```
webapp/backend/
├── main.py                          ✅ FastAPI 앱 (기존 + task 라우터 마운트)
├── config.py                        ✅ Upstage OCR 설정 포함
├── lambda_handler.py                ✅ Mangum
├── routers/
│   ├── pdf.py                       ✅ PDF 업로드/렌더링 (기존 구조식 도구)
│   ├── structures.py                ✅ 구조식 감지/크롭 (기존)
│   ├── export.py                    ✅ ZIP 내보내기 (기존)
│   └── tasks.py                     ✅ /api/task/{type}/* 통합 라우터
├── pipelines/
│   ├── base.py                      ✅ ProgressEmitter, FileReader, FileWriter 인터페이스
│   ├── impurity.py                  ✅ 과업1: PyMuPDF 텍스트 + 4섹션 병렬 추출 + Word
│   └── process_flow.py              ✅ 과업2: Upstage OCR + Claude 추출 + Word (5단계)
├── services/
│   ├── s3_session.py                ✅ 세션 관리 (local/S3 dual-mode)
│   ├── pdf_renderer.py              ✅ PyMuPDF 렌더링
│   ├── bedrock_vision.py            ✅ 구조식 감지/설명 (기존)
│   ├── bedrock_llm.py               ✅ Claude 호출 공통 (invoke, parse_json, 섹션 추출)
│   ├── upstage_ocr.py               ✅ Upstage OCR (SageMaker, cross-account role)
│   ├── word_parser.py               ✅ Word 참조문서 파싱
│   ├── flow_generator.py            ✅ 과업2 Word 생성 + 검증
│   └── word_generator.py            ✅ 과업1 Word 생성
└── tests/
    ├── test_upstage_ocr.py          ✅ 31/31 passed
    └── test_process_flow_pipeline.py ✅ E2E 검증 (247초, 47페이지)
```

### 0.2 Frontend — 구현 완료된 컴포넌트

```
webapp/frontend/src/
├── App.tsx                          ✅ 라우터 (HomePage, TaskPage, LoginPage)
├── main.tsx                         ✅ BrowserRouter
├── auth/AuthContext.tsx              ✅ Cognito 인증
├── config/tasks.ts                  ✅ 3과업 설정 객체 (수정 필요 — 아래 참조)
├── types/index.ts                   ✅ TaskResult, ProcessingState 등
├── api/
│   ├── client.ts                    ✅ 기존 구조식 API
│   ├── taskClient.ts                ✅ task upload/run/result/download
│   └── sse.ts                       ✅ SSE subscribe
├── context/TaskContext.tsx           ✅ 상태 관리 (reducer)
├── pages/
│   ├── HomePage.tsx                 ✅ 3개 과업 카드 대시보드
│   ├── TaskPage.tsx                 ✅ 공통 3-Step 셸
│   └── LoginPage.tsx                ✅ Cognito 로그인
├── components/
│   ├── layout/Header.tsx            ✅
│   ├── layout/Footer.tsx            ✅
│   ├── home/TaskCard.tsx            ✅
│   ├── task/StepIndicator.tsx       ✅
│   ├── task/Step1Upload.tsx         ✅
│   ├── task/Step2Processing.tsx     ✅ (SSE 연동)
│   ├── task/Step3Result.tsx         ✅ (과업 타입별 분기)
│   ├── results/ImpurityResult.tsx   ✅ 과업1 결과
│   ├── results/ProcessFlowResult.tsx ⚠️ placeholder — 백엔드 스키마 불일치
│   ├── results/StabilityResult.tsx  ⚠️ 과업3 보류
│   ├── results/StructurePreview.tsx ✅ 구조식 이미지 미리보기
│   └── shared/
│       ├── FileDropzone.tsx         ✅
│       ├── ProgressSteps.tsx        ✅
│       ├── DownloadPanel.tsx        ✅
│       ├── ResultSummary.tsx        ✅
│       ├── DataTable.tsx            ✅
│       └── EditableText.tsx         ✅
└── (기존 구조식 도구 컴포넌트 보존)
    ├── PdfUploader.tsx              ✅
    ├── PageViewer.tsx               ✅
    ├── StructureList.tsx            ✅
    └── ExportPanel.tsx              ✅
```

### 0.3 인프라 & 테스트

| 항목 | 상태 |
|------|------|
| CloudFront + S3 + Lambda + API Gateway | ✅ 배포 완료 |
| WAF | ✅ 설정 완료 |
| Cognito User Pool | ✅ 프로비저닝 (JWT authorizer 미연결) |
| SageMaker Upstage OCR 엔드포인트 | ✅ InService |
| OCR 비교 테스트 | ✅ 완료 — Upstage 99%+ / Textract 20% |
| 과업2 E2E 테스트 | ✅ 47페이지 PDF, 247초, 7+ 공정단계 추출 |
| 과업1 파이프라인 | ✅ 4섹션 병렬 추출, 구조식 크롭, Word 생성 |

---

## 1. OCR 전략 결정

### 1.1 Upstage Document OCR (확정 — 과업2)

OCR 비교 테스트(`ocr-test/OCR_TEST_REPORT.md`) 결과에 따라 **Upstage Document OCR**을 이미지 PDF 파싱에 사용한다.

| 평가 항목 | Upstage OCR | Amazon Textract |
|-----------|-------------|-----------------|
| 한글 인식률 | **99%+** | ~20% (대부분 깨짐) |
| 소수점 수치 정확도 | **100%** | 부분 인식 |
| 평균 신뢰도 | **98.7~99.7%** | 54~72% |
| 처리 시간 | **2.8초/페이지** | 5.5초/페이지 |
| 전문 용어 (유연물질, 붕해도 등) | **완벽** | 인식 불가 |

### 1.2 아키텍처: Upstage OCR + Claude 구조화 (2단계)

```
이미지 PDF
    │
    ├─ PyMuPDF: PDF → 300DPI PNG (페이지별)
    │
    ├─ SageMaker: Upstage OCR 호출 (model='ocr')
    │       └─ 고정확도 텍스트 + word-level bounding box
    │
    └─ Bedrock Claude: OCR 텍스트 → 구조화 JSON
            └─ 테이블/파라미터를 프롬프트로 구조화
```

Upstage OCR는 텍스트만 반환하고 테이블 구조를 인식하지 않으므로, Claude 후처리로 구조화한다.

### 1.3 과업별 PDF 파싱 방식

| 과업 | PDF 유형 | 파싱 방식 | 상태 |
|------|----------|----------|------|
| 과업 1 | 텍스트 PDF | PyMuPDF `page.get_text()` + BDA fallback | ✅ 구현 완료 |
| 과업 2 | 이미지 PDF | **Upstage OCR** (SageMaker) + Claude 구조화 | ✅ 구현 완료 |
| 과업 3 | 이미지 PDF | 별도 테스트 후 결정 (보류) | ⏸️ 보류 |

---

## 2. 과업별 진행 상태 및 남은 작업

### 2.1 과업 1: 불순물 추출·번역 — ✅ 백엔드 완료 / ⚠️ 프론트엔드 검증 필요

**백엔드 파이프라인** (`pipelines/impurity.py`):
```
Step 1: PDF 텍스트 추출 (PyMuPDF, BDA fallback)
Step 2: 유기불순물 추출 (Bedrock Claude)     ─┐
Step 3: 잔류용매 추출                          ├─ 4섹션 병렬 실행
Step 4: 무기불순물 추출                        │
Step 5: 유전독성불순물 추출                   ─┘
Step 6: 구조식 이미지 크롭 (PyMuPDF find_tables)
Step 7: Word 문서 생성 (python-docx)
Step 8: 결과 검증
```

**남은 프론트엔드 작업:**
- [ ] `ImpurityResult.tsx`가 실제 백엔드 응답 스키마와 일치하는지 검증
- [ ] 구조식 이미지 미리보기 (`StructurePreview.tsx`) 연동 확인
- [ ] E2E 테스트: 첨부파일1 + 첨부파일2 → 웹앱에서 Word 다운로드

### 2.2 과업 2: 공정 흐름도 — ✅ 백엔드 완료 / ⚠️ 프론트엔드 수정 필요

**백엔드 파이프라인** (`pipelines/process_flow.py`):
```
Step 1: 공정 보고서 OCR (Upstage OCR)  ← 전체 시간의 ~90% (47p ≈ 4분)
Step 2: 참조 문서 분석 (python-docx)
Step 3: 공정 파라미터 추출 (Bedrock Claude)
Step 4: 데이터 매핑 (참조 + 추출 결합)
Step 5: Word 문서 생성 + 검증
```

**E2E 결과 (검증됨):**
- 입력: PV-OTT-08.pdf (47p), 첨부파일4.docx
- 소요: 247초 (4분 7초)
- 출력: 공정 7단계, 원료 12종, OCR 신뢰도 98%+

**남은 프론트엔드 작업:**

1. **`ProcessFlowResult.tsx` 수정** (docs/phase2-integration-guide.md 섹션 4.2 참조):
   - 현재: placeholder 스키마 (`data.parameters`, `data.flowDiagramUrl`)
   - 변경: 실제 백엔드 응답 스키마 (`data.process_data.steps[]`, `data.process_data.materials[]`)
   - 요약 섹션: `summary["공정 단계"]`, `summary["원료 목록"]`, `summary["OCR 신뢰도"]`
   - 원료 테이블: `process_data.materials[]` → DataTable
   - 공정 단계 테이블: `process_data.steps[]` → DataTable
   - 검증 결과: `verification.pass`, `verification.issues[]`

2. **`config/tasks.ts` processingSteps 수정**:
   ```
   현재:  '공정 보고서 OCR 분석 (Bedrock Data Automation)'
   수정:  '공정 보고서 OCR 분석'   ← Upstage OCR 사용
   ```

3. **`reference_word` 슬롯 optional 처리** — 백엔드는 참조문서 없이도 동작

4. **SSE 연결 시간 확인** — Step 1 OCR이 ~200초 소요, SSE idle timeout 300초 이상 필요

### 2.3 과업 3: 안정성 해석·고찰 — ⏸️ 보류

**보류 사유:** OCR 정확도 별도 테스트 후 진행 예정

**현재 구현된 부분:**
- `StabilityResult.tsx` — UI 컴포넌트 (placeholder)
- `EditableText.tsx` — 고찰 문단 편집 컴포넌트 (공통)
- `config/tasks.ts` — stability 설정 객체

**보류 시 필요한 조치:**
- [ ] 프론트엔드에서 과업3 카드를 "준비 중" 상태로 비활성화
- [ ] 또는 카드는 보이되 클릭 시 "별도 테스트 진행 중입니다" 안내

**향후 과업3 진행 시 추가 필요 사항 (참고):**
- `pipelines/stability.py` 신규 구현
- `openpyxl` 의존성 추가 (Excel 파싱)
- 첨부파일7의 WMF 이미지 매립 문제 대응 (scipy linregress 재계산 또는 원시 데이터 사용)
- 식약처 고시 제2019-132호 기반 고찰 프롬프트 설계

---

## 3. 남은 프론트엔드 작업 목록

### 3.1 과업 2 결과 화면 수정 (핵심)

`ProcessFlowResult.tsx`를 실제 백엔드 `TaskResult` 스키마에 맞게 수정:

```typescript
// 실제 백엔드 응답 (docs/phase2-integration-guide.md 섹션 3.1)
interface TaskResult {
  summary: {
    "공정 단계": string;    // "7개"
    "원료 목록": string;    // "12종"
    "OCR 페이지": string;   // "47p"
    "OCR 신뢰도": string;   // "98.5%"
    "경고"?: string;
  };
  previewData: {
    process_data: {
      product_name: string;
      document_number: string;
      batch_size: string;
      materials: Material[];
      steps: ProcessStep[];
    };
    ocr_stats: { page_count: number; total_chars: number; confidence: number; elapsed_sec: number };
    template_structure: { steps: { name: string; description: string }[] } | null;
    verification: { table_count: number; has_materials_table: boolean; step_count: number; issues: string[]; pass: boolean };
  };
  downloadReady: boolean;
}
```

**표시할 UI 섹션:**
1. 요약 카드 (ResultSummary) — 공정 단계 수, 원료 수, OCR 신뢰도
2. 원료 테이블 (DataTable) — 구분, 원료명, 규격, 허가량, 사용량
3. 공정 단계 테이블 (DataTable) — 공정명, 장비, 파라미터, 관리항목
4. 검증 결과 — pass/fail + issues 표시
5. DownloadPanel — Word 다운로드

### 3.2 과업 설정 수정

`config/tasks.ts` 변경 사항:

```typescript
// process-flow 설정 수정
processingSteps: [
  '공정 보고서 OCR 분석',               // BDA 아님, Upstage OCR
  '참조 문서 분석',
  '공정 파라미터 추출 (AI)',
  '데이터 매핑',                         // '제조공정도 생성' → '데이터 매핑'
  'Word 문서 생성',                      // 'Word 문서 작성' → 'Word 문서 생성'
],

// stability 설정: 비활성 또는 "준비 중" 표시
// → enabled: false 또는 별도 UI 처리
```

### 3.3 과업3 비활성화 처리

HomePage의 TaskCard에서 과업3을 비활성 상태로 표시:
- 카드 opacity 낮추기 또는 "준비 중" 배지
- 클릭 시 안내 메시지
- 라우팅은 유지 (코드 삭제 불필요)

### 3.4 E2E 검증

| 테스트 | 입력 | 예상 결과 |
|--------|------|----------|
| 과업1 E2E | 첨부파일1 PDF + 첨부파일2 DOCX | Word 다운로드, 유기불순물 7건, 구조식 이미지 포함 |
| 과업2 E2E | 첨부파일3 PDF + 첨부파일4 DOCX | Word 다운로드, 공정 7단계, 원료 12종 |
| SSE 안정성 | 과업2 실행 (4분+) | SSE 연결 유지, 프로그레스 갱신 |

---

## 4. 아키텍처 요약

```
┌──────────────────────────────────────────────────────────────────┐
│  Frontend (React + Vite + TypeScript + Tailwind)                  │
│  ├─ HomePage: 과업1 ✅ / 과업2 ✅ / 과업3 ⏸️                     │
│  ├─ TaskPage: Step1(Upload) → Step2(SSE Progress) → Step3(Result) │
│  └─ 기존 구조식 도구: /structures (별도 접근 가능)                 │
└──────┬───────────────────────────────────────────────────────────┘
       │ HTTPS (CloudFront)
┌──────▼───────────────────────────────────────────────────────────┐
│  Backend (FastAPI on Lambda)                                      │
│                                                                    │
│  과업 라우터: /api/task/{type}/upload|run|status|result|download   │
│                                                                    │
│  과업1 파이프라인:                                                  │
│    PyMuPDF 텍스트 → Bedrock Claude ×4 (병렬) → Word               │
│    + PyMuPDF find_tables() 구조식 크롭                             │
│                                                                    │
│  과업2 파이프라인:                                                  │
│    Upstage OCR (SageMaker) → Bedrock Claude → Word                │
│    + 참조 Word 파싱 (optional)                                     │
│                                                                    │
│  기존 구조식 도구: /api/pdf/*, /api/structures/*, /api/export/*    │
└──────────────────────────────────────────────────────────────────┘
       │
┌──────▼───────────────────────────────────────────────────────────┐
│  AWS Services                                                      │
│  ├─ SageMaker: Upstage Document OCR 엔드포인트 (과업2)             │
│  ├─ Bedrock Claude: 구조화 추출, 번역, 후처리 (과업1,2)            │
│  ├─ S3: 세션 파일 저장                                             │
│  └─ Cognito: 인증 (JWT)                                           │
└──────────────────────────────────────────────────────────────────┘
```

---

## 5. 실행 계획

### Phase 1 — 과업2 프론트엔드 완성 + E2E 검증

| # | 작업 | 상세 | 예상 |
|---|------|------|------|
| 1 | `ProcessFlowResult.tsx` 수정 | 백엔드 TaskResult 스키마에 맞게 원료 테이블, 공정 단계 테이블, 검증 결과 표시 | 0.5일 |
| 2 | `config/tasks.ts` processingSteps 라벨 수정 | Upstage OCR 반영, 5단계 라벨 일치 | 0.5h |
| 3 | 과업3 TaskCard 비활성화 | "준비 중" 배지 + 클릭 시 안내 | 0.5h |
| 4 | 과업2 E2E 웹앱 테스트 | 첨부파일3 + 첨부파일4 → 웹앱 → Word 다운로드 | 0.5일 |
| 5 | 과업1 E2E 웹앱 테스트 | 첨부파일1 + 첨부파일2 → 웹앱 → Word 다운로드 | 0.5일 |

### Phase 2 — 안정화 + 배포

| # | 작업 | 상세 | 예상 |
|---|------|------|------|
| 6 | SSE 안정성 검증 | 과업2의 4분+ OCR 동안 SSE 연결 유지 확인 | 0.5일 |
| 7 | Lambda 타임아웃 조정 | 과업2 기준 5분 → 10분으로 확장 필요 여부 확인 | 0.5h |
| 8 | SageMaker 엔드포인트 비용 관리 | 미사용 시 스케일 다운 전략 | 설정 |
| 9 | CDK 업데이트 | 신규 서비스 모듈 반영, IAM 권한 확인 | 0.5일 |

### Phase 3 (향후) — 과업3 진행 시

| # | 작업 | 선행 조건 |
|---|------|----------|
| 10 | 과업3 OCR 테스트 | 안정성 보고서 PDF로 Upstage OCR 정확도 검증 |
| 11 | `pipelines/stability.py` 구현 | OCR 테스트 통과 후 |
| 12 | Excel 통계분석 파싱 | openpyxl + WMF 이미지 대응 |
| 13 | 고찰 문단 생성 프롬프트 | 식약처 고시 준용 |
| 14 | `StabilityResult.tsx` 실 연동 | 편집 가능한 고찰 + 안정성 테이블 |
| 15 | 과업3 카드 활성화 | 모든 검증 완료 후 |

---

## 6. 리스크 & 주의사항

| 리스크 | 영향 | 대응 |
|--------|------|------|
| SSE 연결 타임아웃 (과업2: 4분+) | 프로그레스 표시 중단 | API Gateway/CloudFront idle timeout ≥ 300초 확인. 프론트엔드: 재연결 로직 |
| SageMaker 엔드포인트 비활성 시 | 과업2 실행 불가 | 에러 메시지에 "OCR 서비스가 준비되지 않았습니다" 안내 |
| Lambda 5분 타임아웃 | 과업2 파이프라인 중단 가능 (E2E 247초) | 현재 여유 있으나, 큰 PDF 시 초과 가능 → Lambda 10분 설정 |
| Upstage OCR 비용 | ml.g5.xlarge ~$1.50/hr | 비사용 시간 엔드포인트 축소 또는 비동기 제어 |
| 과업1 Word 양식 구조 의존 | 양식 변경 시 row 매핑 깨짐 | `fill_impurity_template`의 행 인덱스가 양식에 종속됨 |

---

## 7. 요약

**현재 상태:** 백엔드 파이프라인(과업1,2)은 **완전 구현 + 테스트 완료**. 프론트엔드 통합 대시보드도 대부분 구현됨.

**핵심 남은 작업:**
1. `ProcessFlowResult.tsx`를 실제 백엔드 스키마에 맞게 수정
2. 과업 설정 라벨 수정 (BDA → Upstage OCR 반영)
3. 과업3 카드 비활성화
4. 과업1, 2 E2E 웹앱 테스트

**의사결정 사항:**
- 과업2 OCR: **Upstage Document OCR 확정** (테스트 완료, 99%+ 정확도)
- 과업3: **보류** (별도 OCR 테스트 후 진행)
- BDA: 과업1에서 이미지 PDF fallback으로만 사용 (주력 아님)
