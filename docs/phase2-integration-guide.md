# Phase 2: 공정 흐름도 (Process Flow) — 웹앱 Integration 가이드

## 1. 아키텍처 개요

```
Frontend (React + Vite)          Backend (FastAPI)              AWS Services
─────────────────────           ─────────────────              ────────────
                                                                
Step1Upload.tsx                  POST /api/task/                 
  FileDropzone ─── upload ──────→ process-flow/upload           S3 (선택)
                                    ↓ session_id                
Step2Processing.tsx              POST /api/task/                 
  ProgressSteps ─── run ────────→ process-flow/run              
  SSE subscribe ←── stream ─────← GET  .../status/{sid}         
                                    ↓ pipeline 실행             
                                  ┌─ Step1: Upstage OCR ───────→ SageMaker Endpoint
                                  ├─ Step2: Word 파싱           
                                  ├─ Step3: AI 추출 ───────────→ Bedrock Claude
                                  ├─ Step4: 데이터 매핑 ────────→ Bedrock Claude
                                  └─ Step5: Word 생성           
                                                                
Step3Result.tsx                  GET  .../result/{sid}           
  ProcessFlowResult              GET  .../download/{sid} ──────→ S3 presigned URL
  DownloadPanel                                                  (또는 FileResponse)
```

---

## 2. API 엔드포인트 명세

Base URL: `/api/task/process-flow` (또는 `process_flow` — 둘 다 지원)

### 2.1 파일 업로드

```
POST /api/task/process-flow/upload
Authorization: Bearer <cognito_id_token>
Content-Type: multipart/form-data
```

| Form Field       | 타입   | 필수 | 설명                                        |
|------------------|--------|------|---------------------------------------------|
| `source_pdf`     | File   | Yes  | 공정 밸리데이션 보고서 PDF (이미지 기반)     |
| `reference_word` | File   | No   | 참조 공정흐름도 Word (.docx)                 |

**Response:**
```json
{
  "session_id": "a1b2c3d4e5f6",
  "files": [
    { "slot": "source_pdf", "filename": "PV-OTT-08.pdf", "size": 12345678 },
    { "slot": "reference_word", "filename": "첨부파일4.docx", "size": 234567 }
  ]
}
```

> **Note:** `reference_word`는 선택사항. 미업로드 시 파이프라인이 OCR 데이터만으로 진행.

---

### 2.2 파이프라인 실행

```
POST /api/task/process-flow/run
Authorization: Bearer <cognito_id_token>
Content-Type: application/json
```

```json
{ "session_id": "a1b2c3d4e5f6" }
```

**Response:**
```json
{ "status": "started" }
```

---

### 2.3 진행 상태 (SSE)

```
GET /api/task/process-flow/status/{session_id}?token={cognito_id_token}
Accept: text/event-stream
```

> EventSource API는 커스텀 헤더를 지원하지 않으므로, JWT를 query parameter로 전달.

**SSE 이벤트 3종:**

#### `progress` 이벤트
```
event: progress
data: {
  "step": 1,
  "label": "공정 보고서 OCR 분석",
  "status": "running",
  "detail": "이미지 PDF에서 텍스트를 추출하고 있습니다...",
  "progress": 2,
  "elapsed": 0.5
}
```

#### `complete` 이벤트
```
event: complete
data: { ... TaskResult 전체 (아래 3.1 참조) ... }
```

#### `error_event` 이벤트
```
event: error_event
data: { "message": "source_pdf 파일을 찾을 수 없습니다 (.pdf). 업로드를 확인하세요." }
```

**파이프라인 5단계 진행률:**

| step | label                    | progress 범위 | 예상 소요시간 |
|------|--------------------------|---------------|---------------|
| 1    | 공정 보고서 OCR 분석     | 2% → 30%     | ~200초 (47페이지 기준) |
| 2    | 참조 문서 분석           | 32% → 38%    | ~1초          |
| 3    | 공정 파라미터 추출 (AI)  | 40% → 60%    | ~10초         |
| 4    | 데이터 매핑              | 62% → 72%    | ~5초 (참조문서 있을 때) |
| 5    | Word 문서 생성           | 75% → 100%   | ~1초          |

> **Step 1 (OCR)**이 전체 시간의 ~90%를 차지. 47페이지 PDF 기준 약 4분.

---

### 2.4 결과 조회

```
GET /api/task/process-flow/result/{session_id}
Authorization: Bearer <cognito_id_token>
```

**Response:** `TaskResult` 객체 (아래 섹션 3 참조)

---

### 2.5 파일 다운로드

```
GET /api/task/process-flow/download/{session_id}
Authorization: Bearer <cognito_id_token>
```

**Response (로컬 모드):** `application/vnd.openxmlformats-officedocument.wordprocessingml.document` (직접 스트림)

**Response (S3 모드):**
```json
{
  "download_url": "https://s3.amazonaws.com/...",
  "filename": "process_flow_result_a1b2c3d4e5f6.docx"
}
```

---

## 3. 데이터 스키마

### 3.1 TaskResult (파이프라인 최종 결과)

```typescript
interface TaskResult {
  summary: {
    "공정 단계": string;    // "7개"
    "원료 목록": string;    // "12종"
    "OCR 페이지": string;   // "47p"
    "OCR 신뢰도": string;   // "98.5%"
    "경고"?: string;        // "2건" (verification issues 있을 때만)
  };
  previewData: {
    process_data: ProcessData;
    ocr_stats: {
      page_count: number;
      total_chars: number;
      confidence: number;     // 0.0 ~ 1.0
      elapsed_sec: number;
    };
    template_structure: TemplateStructure | null;  // 참조문서 미사용시 null
    verification: {
      table_count: number;
      has_materials_table: boolean;
      has_flow_table: boolean;
      step_count: number;
      issues: string[];
      pass: boolean;
    };
  };
  downloadReady: boolean;    // 항상 true (성공 시)
}
```

### 3.2 ProcessData (AI 추출 공정 데이터)

```typescript
interface ProcessData {
  product_name: string;       // "티옥트산정 600mg (OO제약)"
  document_number: string;    // "PV-OTT-08"
  batch_size: string;         // "200,000 Tab"
  materials: Material[];
  steps: ProcessStep[];
}

interface Material {
  category: string;           // "주성분" | "붕해제" | "활택제" | ...
  name: string;               // "티옥트산"
  code?: string;              // "51000256"
  spec: string;               // "KP" | "JP" | "USP"
  amount_per_tab: string;     // "600.0 mg"
  amount_per_batch: string;   // "120,000 g"
}

interface ProcessStep {
  name: string;               // "혼합-①"
  equipment?: string;         // "High Speed Mixer (PTMX16)"
  parameters: Record<string, string>;  // {"Agitator": "120 rpm", "혼합시간": "5분"}
  materials_in: string[];     // ["티옥트산: 120,000g", "저치환HPC: 31,400g"]
  materials_out?: string;     // "혼합물"
  controls: string[];         // ["IPC: 혼합균일성"]
}
```

### 3.3 TemplateStructure (참조문서에서 추출한 템플릿 구조)

```typescript
interface TemplateStructure {
  steps: { name: string; description: string }[];
  parameter_fields: string[];
  source_table_index: number;
}
```

---

## 4. 프론트엔드 연동 포인트

### 4.1 현재 프론트엔드 상태

| 파일 | 상태 | 설명 |
|------|------|------|
| `config/tasks.ts` | 구현됨 | `process-flow` 설정 (uploadSlots, processingSteps) |
| `api/taskClient.ts` | 구현됨 | upload, run, result, download 함수 |
| `api/sse.ts` | 구현됨 | SSE subscribe 함수 |
| `types/index.ts` | 구현됨 | TaskResult, TaskProgressEvent, ProcessingState 등 |
| `context/TaskContext.tsx` | 구현됨 | 상태 관리 (reducer 패턴) |
| `components/task/Step1Upload.tsx` | 구현됨 | 파일 업로드 UI (범용) |
| `components/task/Step2Processing.tsx` | 구현됨 | 진행률 표시 UI (범용) |
| `components/task/Step3Result.tsx` | 구현됨 | 결과 표시 UI (범용, 타입별 분기) |
| `components/results/ProcessFlowResult.tsx` | **수정 필요** | 백엔드 실제 스키마에 맞게 업데이트 필요 |

### 4.2 `ProcessFlowResult.tsx` 수정 사항

현재 컴포넌트는 placeholder 스키마 (`data.parameters`, `data.flowDiagramUrl`)를 사용 중.
백엔드 실제 응답 스키마에 맞게 변경 필요:

```
현재 (placeholder)                       실제 백엔드 응답
─────────────────                        ──────────────────
data.parameters[] (flat list)      →     data.process_data.steps[] (structured)
data.flowDiagramUrl (이미지 URL)   →     없음 (Word 파일 다운로드 방식)
summary.param_count                →     summary["공정 단계"], summary["원료 목록"]
```

**필요한 변경:**
1. **요약 섹션**: `summary["공정 단계"]`, `summary["원료 목록"]`, `summary["OCR 신뢰도"]` 표시
2. **원료 테이블**: `process_data.materials[]` → DataTable
3. **공정 단계 테이블**: `process_data.steps[]` → DataTable (name, equipment, parameters, controls)
4. **검증 결과**: `verification.pass`, `verification.issues[]` 표시
5. **미리보기 이미지**: 삭제 (Word 다운로드로 대체)

### 4.3 `config/tasks.ts` 수정 사항

`processingSteps`가 백엔드 실제 5단계와 불일치:

```typescript
// 현재 (5단계이지만 라벨이 다름)
processingSteps: [
  '공정 보고서 OCR 분석 (Bedrock Data Automation)',  // → Upstage OCR 사용
  '참조 문서 분석',
  '공정 파라미터 추출',
  '제조공정도 생성',                                  // → "데이터 매핑"
  'Word 문서 작성',                                   // → "Word 문서 생성"
],

// 수정 후 (백엔드 emit 라벨과 일치)
processingSteps: [
  '공정 보고서 OCR 분석',
  '참조 문서 분석',
  '공정 파라미터 추출 (AI)',
  '데이터 매핑',
  'Word 문서 생성',
],
```

### 4.4 `reference_word` 업로드 슬롯 Optional 처리

현재 `config/tasks.ts`에서 `reference_word`가 `required: true`로 설정됨.
백엔드에서는 참조문서 없이도 동작하므로, 프론트엔드에서 선택적 업로드를 허용할지 결정 필요:

```typescript
// Option A: required: false로 변경
{ key: 'reference_word', label: '예시 문서 (공정도 참조)', ..., required: false }

// Option B: 현행 유지 (UX상 참조문서 포함 권장)
// → 백엔드는 양쪽 다 처리 가능
```

---

## 5. 통합 흐름 (Frontend → Backend)

### 5.1 전체 Sequence

```
User                Frontend                    Backend
 │                    │                            │
 ├─ 파일 선택 ────────→│                            │
 │                    ├─ uploadTaskFiles() ────────→│ POST /upload
 │                    │   FormData {                │   저장 → session_id
 │                    │     source_pdf: File,       │
 │                    │     reference_word: File     │
 │                    │   }                         │
 │                    ←── session_id ──────────────←│
 │                    │                            │
 ├─ "실행" 클릭 ──────→│                            │
 │                    ├─ runTask(sid) ─────────────→│ POST /run
 │                    ←── { status: "started" } ──←│   asyncio.create_task(pipeline)
 │                    │                            │
 │                    ├─ subscribeTaskStatus(sid) ──→│ GET /status/{sid} (SSE)
 │                    │                            │
 │  ┌─ progress 이벤트 수신 루프 ──────────────────┐│
 │  │                 ←── event: progress ────────←││ Step 1: OCR (2%→30%)
 │  │  dispatch(PROGRESS)                         ││
 │  │  ProgressSteps UI 업데이트                   ││ Step 2: Word 파싱 (32%→38%)
 │  │                 ←── event: progress ────────←││
 │  │  ...반복...                                  ││ Step 3: AI 추출 (40%→60%)
 │  │                 ←── event: progress ────────←││ Step 4: 매핑 (62%→72%)
 │  │                 ←── event: progress ────────←││ Step 5: Word 생성 (75%→100%)
 │  └──────────────────────────────────────────────┘│
 │                    │                            │
 │                    ←── event: complete ─────────←│ { summary, previewData, downloadReady }
 │                    │                            │
 │                    ├─ dispatch(PROCESSING_DONE)  │
 │                    ├─ dispatch(SET_RESULT)        │
 │                    │                            │
 │  결과 화면 표시 ←──│                            │
 │                    │                            │
 ├─ "다운로드" 클릭 ──→│                            │
 │                    ├─ downloadTaskResult(sid) ──→│ GET /download/{sid}
 │                    ←── .docx 파일 ─────────────←│   FileResponse or S3 presigned URL
 │                    │                            │
 │  Word 파일 저장     │                            │
```

### 5.2 기존 코드에서 호출하는 방식

```typescript
// Step1Upload.tsx — 업로드 완료 시
import { uploadTaskFiles, runTask } from '../api/taskClient';

const { session_id } = await uploadTaskFiles('process-flow', {
  source_pdf: pdfFile,
  reference_word: docxFile,  // 선택
});
dispatch({ type: 'SET_SESSION', sessionId: session_id });

// Step2Processing.tsx — 실행 시
await runTask('process-flow', sessionId);
dispatch({ type: 'START_PROCESSING', steps: taskConfig.processingSteps });

const unsubscribe = subscribeTaskStatus(
  'process-flow',
  sessionId,
  (event) => dispatch({ type: 'PROGRESS', event }),
  (data) => {
    dispatch({ type: 'PROCESSING_DONE' });
    dispatch({ type: 'SET_RESULT', result: data });
  },
  (error) => dispatch({ type: 'PROCESSING_ERROR', message: error }),
);

// Step3Result.tsx — 다운로드 시
import { downloadTaskResult } from '../api/taskClient';
await downloadTaskResult('process-flow', sessionId);
```

---

## 6. 백엔드 서비스 모듈 구조

### 6.1 모듈 의존성 그래프

```
pipelines/process_flow.py
  ├── services/upstage_ocr.py       ← SageMaker (Upstage Document OCR)
  │     └── config.py               ← UPSTAGE_OCR_ENDPOINT, _REGION, _MODEL, _DPI
  ├── services/word_parser.py        ← python-docx (참조문서 분석)
  ├── services/bedrock_llm.py        ← Bedrock Claude (파라미터 추출)
  │     └── config.py               ← BEDROCK_REGION, BEDROCK_MODEL_ID
  └── services/flow_generator.py     ← python-docx (Word 문서 생성)
```

### 6.2 각 서비스 Public API

| 모듈 | 함수 | 입력 | 출력 | 외부 의존성 |
|------|------|------|------|-------------|
| `upstage_ocr` | `ocr_pdf_from_bytes(pdf_bytes)` | `bytes` | `OCRResult` | SageMaker |
| `upstage_ocr` | `ocr_pdf(pdf_path)` | `str` | `OCRResult` | SageMaker |
| `upstage_ocr` | `ocr_page(image_bytes)` | `bytes` | `OCRPage` | SageMaker |
| `word_parser` | `parse_word_from_bytes(docx_bytes)` | `bytes` | `WordDocInfo` | 없음 |
| `word_parser` | `extract_process_template(doc_info)` | `WordDocInfo` | `dict` | 없음 |
| `flow_generator` | `generate_process_flow(process_data)` | `dict` | `bytes (.docx)` | 없음 |
| `flow_generator` | `verify_process_flow(docx_bytes)` | `bytes` | `dict` | 없음 |

### 6.3 환경 변수

| 변수 | 기본값 | 설명 |
|------|--------|------|
| `UPSTAGE_OCR_REGION` | `us-east-1` | SageMaker 엔드포인트 리전 |
| `UPSTAGE_OCR_ENDPOINT` | (required) | SageMaker 엔드포인트 이름 |
| `UPSTAGE_OCR_MODEL` | `ocr` | Upstage 모델명 (반드시 `ocr`) |
| `UPSTAGE_OCR_DPI` | `300` | PDF→PNG 렌더링 해상도 |
| `BEDROCK_REGION` | `us-east-1` | Bedrock Claude 리전 |
| `BEDROCK_MODEL_ID` | (config.py 참조) | Claude 모델 ID |
| `DEPLOYMENT_ENV` | `local` | `local` / `lambda` / `fargate` |
| `USE_S3_SESSIONS` | (auto) | `DEPLOYMENT_ENV`가 lambda/fargate이면 true |
| `S3_SESSION_BUCKET` | `""` | S3 세션 버킷 (배포 시 필수) |

---

## 7. 테스트 결과

### 7.1 테스트 커버리지 (34/34 passed)

| 테스트 파일 | 단위 | 통합 | 합계 |
|-------------|------|------|------|
| `test_upstage_ocr.py` | 12 | 3 | 15 |
| `test_word_parser.py` | 5 | 2 | 7 |
| `test_flow_generator.py` | 6 | 0 | 6 |
| `test_process_flow_pipeline.py` | 2 | 1 | 3 |
| **합계** | **25** | **6** | **31** |

> 통합 테스트는 `@pytest.mark.integration` 마커 사용. 실제 AWS 서비스 호출 포함.

### 7.2 E2E 테스트 결과 (실제 47페이지 PDF)

```
입력:  PV-OTT-08.pdf (47페이지, 이미지 기반)
       첨부파일4.docx (참조 공정흐름도)
소요:  247초 (4분 7초)
출력:  /tmp/test_process_flow_result.docx

추출 결과:
  - 공정 단계: 7+ steps
  - 원료 목록: 12+ materials
  - OCR 신뢰도: 98%+
```

### 7.3 테스트 실행 방법

```bash
# 전체 테스트 (단위 + 통합)
cd webapp/backend/tests
python -m pytest -v

# 단위 테스트만
python -m pytest -v -m "not integration"

# 통합 테스트만 (AWS 자격 필요)
python -m pytest -v -m integration
```

---

## 8. 생성되는 Word 문서 구조

`generate_process_flow()` 함수가 생성하는 `.docx` 파일 구조:

```
┌─────────────────────────────────────────────────┐
│                 제조 공정 흐름도                   │
│              Manufacturing Process Flow            │
├─────────────────────────────────────────────────┤
│ 제품명: 티옥트산정 600mg                          │
│ 문서번호: PV-OTT-08                               │
│ 배치크기: 200,000 Tab                             │
├─────────────────────────────────────────────────┤
│                                                   │
│  [원료의약품 및 그 분량 테이블]                     │
│  ┌──────┬────────┬──────┬────────┬───────────┐   │
│  │ 구분 │  원료명 │ 규격 │ 허가량  │  사용량    │   │
│  ├──────┼────────┼──────┼────────┼───────────┤   │
│  │주성분│티옥트산 │  KP  │600.0mg │120,000g   │   │
│  │붕해제│저치환HPC│  KP  │157.0mg │ 31,400g   │   │
│  │ ...  │  ...   │ ...  │  ...   │   ...     │   │
│  └──────┴────────┴──────┴────────┴───────────┘   │
│                                                   │
│  [공정 흐름도 테이블]                              │
│  ┌───────────┬────────┬──────────┬──────────┐    │
│  │ 투입원료  │공정단계│ 공정조건  │ 관리항목  │    │
│  ├───────────┼────────┼──────────┼──────────┤    │
│  │티옥트산   │ 혼합-① │Agitator: │IPC:      │    │
│  │저치환HPC  │ (Mixer)│ 120 rpm  │혼합균일성│    │
│  ├───────────┼────────┼──────────┼──────────┤    │
│  │           │   ↓    │          │          │    │
│  ├───────────┼────────┼──────────┼──────────┤    │
│  │혼합물     │  건조   │In-let:   │IPC:      │    │
│  │           │(유동층) │ 38±5°C   │건조감량  │    │
│  ├───────────┼────────┼──────────┼──────────┤    │
│  │           │   ↓    │          │          │    │
│  │  ...      │  ...   │   ...    │  ...     │    │
│  ├───────────┼────────┼──────────┼──────────┤    │
│  │           │ ▶ 완제품(코팅정)               │    │
│  └───────────┴────────┴──────────┴──────────┘    │
│                                                   │
└─────────────────────────────────────────────────┘
```

---

## 9. 배포 모드별 파일 I/O

| 모드 | `DEPLOYMENT_ENV` | 파일 저장 | 다운로드 방식 |
|------|-----------------|----------|-------------|
| 로컬 개발 | `local` | `sessions/{sid}/uploads/`, `sessions/{sid}/output/` | FileResponse (직접 스트림) |
| Lambda | `lambda` | S3: `{bucket}/{sid}/uploads/` | S3 presigned URL (JSON) |
| Fargate | `fargate` | S3: `{bucket}/{sid}/uploads/` | S3 presigned URL (JSON) |

프론트엔드 `downloadTaskResult()`는 응답 Content-Type으로 자동 분기:
- `application/json` → presigned URL 방식
- 그 외 → Blob 직접 다운로드

---

## 10. 주의 사항

1. **OCR 소요 시간**: 47페이지 기준 약 4분. 프론트엔드에서 적절한 UX 안내 필요 (진행률 + 경과시간 표시)
2. **SSE 연결 유지**: Step 1 OCR 중 긴 시간동안 SSE 연결이 유지되어야 함. 프록시/로드밸런서의 idle timeout 확인 필요 (최소 300초 권장)
3. **task_type 정규화**: 프론트엔드에서 `process-flow` (하이픈), 백엔드에서 `process_flow` (언더스코어). 라우터가 `replace("-", "_")`로 정규화 처리
4. **파일 키 규칙**: 업로드는 `uploads/{slot_name}{ext}` 형태로 저장. 파이프라인에서 여러 키 패턴을 시도하여 조회
5. **Unicode 정규화**: 한글 파일명은 macOS/Linux간 NFD/NFC 차이 있음. `conftest.py`에서 NFC 정규화 적용됨
6. **SageMaker 엔드포인트**: `UPSTAGE_OCR_ENDPOINT` 환경변수로 지정한 엔드포인트가 InService 상태여야 함. 비활성 시 `RuntimeError` 발생
