# Phase 2 & 3 개발 계획

> Phase 1 (불순물 추출·번역) 완료 기반, Task 2·3 파이프라인 구현 계획

---

## Phase 2: 공정 흐름도 작성 (Process Flow Diagram)

### 개요
- **입력**: 이미지 기반 PDF (PV-OTT-08 공정밸리데이션 보고서) + Word 참조문서 (그림 4 공정흐름도 포함)
- **출력**: 공정 파라미터가 채워진 제조공정도 Word 문서
- **핵심 AI**: BDA OCR → 파라미터 추출 (Claude) → Word 생성

### 입력 파일
| 슬롯 | 파일 | 설명 |
|------|------|------|
| `source_pdf` | 첨부파일3_공정밸리데이션(PV-OTT-08)_교정됨.pdf | 이미지 PDF, OCR 필요 |
| `reference_word` | 첨부파일4_32p23_v2.00_예시.docx | 공정흐름도 템플릿 (그림 4) |

### 파이프라인 단계 (5 steps)

```
Step 1: 공정 보고서 OCR 분석
  └─ BDA(S3 모드) 또는 PyMuPDF+Bedrock Vision(로컬 모드)
  └─ 이미지 PDF → 텍스트/테이블 추출
  └─ 출력: document_text, tables[]

Step 2: 참조 문서 분석
  └─ python-docx로 Word 파일 파싱
  └─ 그림 4 (공정흐름도) 위치 및 구조 파악
  └─ 기존 공정 단계명, 파라미터 필드 식별
  └─ 출력: template_structure {steps[], parameter_fields[]}

Step 3: 공정 파라미터 추출 (AI)
  └─ Claude에 document_text + template_structure 전달
  └─ 프롬프트: "공정밸리데이션 보고서에서 각 공정 단계의 파라미터를 추출하세요"
  └─ 추출 필드: 공정 단계명, 온도, 시간, 수율, 용매, 기타 조건
  └─ 출력: process_params[] (JSON array)

Step 4: 제조공정도 생성
  └─ 참조 문서의 공정흐름도 구조를 기반으로 데이터 매핑
  └─ 파라미터를 각 공정 단계에 배치
  └─ 출력: filled_flow_data

Step 5: Word 문서 작성
  └─ python-docx로 참조 문서 복제 후 파라미터 채움
  └─ 또는 새 Word 생성 (테이블 + 흐름도 형태)
  └─ 검증: 모든 공정 단계에 파라미터가 채워졌는지 확인
  └─ 출력: result.docx
```

### 신규 파일

| 파일 | 설명 |
|------|------|
| `pipelines/process_flow.py` | 5-step 파이프라인 (메인 로직) |
| `services/word_parser.py` | python-docx 기반 Word 읽기/분석 유틸 |
| `services/flow_generator.py` | 공정흐름도 Word 생성 로직 |

### 구현 포인트

1. **BDA OCR**: 이미지 PDF이므로 BDA의 OCR 기능이 핵심. 로컬 모드에서는 PyMuPDF `page.get_text()` 가 빈 문자열을 반환할 수 있으므로 Bedrock Vision (이미지→텍스트) 폴백 필요
2. **참조 문서 파싱**: python-docx로 Word의 테이블/이미지 위치를 파악. `그림 4` 라벨을 기준으로 공정흐름도 영역 식별
3. **프롬프트 설계**: 공정밸리데이션 보고서는 구조가 일정하므로 few-shot 없이 zero-shot 추출 가능. 단, 공정 단계 수가 가변적이므로 동적 JSON 스키마 사용
4. **Word 생성 전략**: 참조 문서를 `python-docx`로 열어 기존 테이블 셀에 값을 채우는 방식 (Task 1과 동일 패턴)

### 예상 난이도: **중간**
- BDA/OCR 파이프라인은 Task 1에서 검증됨
- Word 읽기(참조문서 분석)가 추가 작업
- 공정흐름도 "그림" 생성이 아닌, 테이블 형태 파라미터 채움이면 난이도 ↓

---

## Phase 3: 안정성 데이터 해석·고찰 (Stability Data Analysis)

### 개요
- **입력**: 이미지 기반 PDF (안정성 결과보고서) + Word 양식 (32p8) + Excel (Minitab 통계분석)
- **출력**: 안정성 데이터 테이블 + 사용기한 고찰 문단이 채워진 Word 문서
- **핵심 AI**: BDA OCR → 테이블 추출 → Excel 파싱 → 규정 기반 고찰 생성 (Claude)

### 입력 파일
| 슬롯 | 파일 | 설명 |
|------|------|------|
| `source_pdf` | 첨부파일5_안정성결과보고서.pdf | 이미지 PDF, OCR 필요 |
| `template_word` | 첨부파일6_32p8_양식.docx | 결과 기재 양식 |
| `stats_excel` | 첨부파일7_통계분석결과_Excel.xlsx | Minitab 통계분석 결과 |

### 파이프라인 단계 (6 steps)

```
Step 1: 안정성 보고서 OCR 분석
  └─ BDA 또는 Bedrock Vision으로 이미지 PDF 파싱
  └─ 테이블 구조 인식이 핵심 (BDA TABLE entity 활용)
  └─ 출력: document_text, detected_tables[]

Step 2: 안정성 데이터 테이블 추출 (AI)
  └─ Claude에 OCR 결과 전달
  └─ 프롬프트: 시험 조건별 안정성 데이터 추출
  └─ 추출 구조:
    {
      condition: "가속(40±2℃/75±5%RH)",
      duration: "6개월",
      items: [
        {name: "유연물질 합계", value: "0.25%", limit: "≤0.2%"},
        ...
      ],
      verdict: "부적합"  // 또는 "적합"
    }
  └─ 출력: stability_data[] (조건별 배열)

Step 3: Excel 통계분석 결과 파싱
  └─ openpyxl로 Excel 파일 읽기
  └─ Minitab 출력 형식에서 핵심 값 추출:
    - 회귀분석 결과 (95% 신뢰구간)
    - 계산된 저장수명 (예: 150개월)
    - p-value, R² 등 통계 지표
  └─ 출력: stats_result {shelf_life_months, confidence_interval, ...}

Step 4: 데이터 해석 및 Word 초안 생성
  └─ Claude에 stability_data + stats_result 전달
  └─ 안정성 데이터 테이블을 Word 양식에 채움
  └─ 조건별 판정 결과 자동 기재
  └─ 출력: filled_table_data

Step 5: 사용기한 고찰 문단 생성 (AI)
  └─ 가장 핵심적인 단계
  └─ 프롬프트에 포함할 정보:
    - 가속시험 결과 요약 (6개월, 유연물질 초과 → 중간조건 필요)
    - 중간조건 결과 (12개월, 전 항목 적합)
    - 장기보존 결과 (36개월, 유의미한 변화 없음)
    - 통계분석: Minitab 계산 저장수명 150개월
    - 규정 근거: 식약처 고시 제2019-132호 제5조 제2항
  └─ 결론: 사용기한 36개월 설정 가능
  └─ 출력: commentary_text (한국어 고찰 문단)

Step 6: 최종 Word 문서 작성
  └─ 양식 Word에 데이터 테이블 + 고찰 문단 삽입
  └─ 검증: 모든 시험 조건 기재, 판정 결과 일치
  └─ 출력: result.docx
```

### 신규 파일

| 파일 | 설명 |
|------|------|
| `pipelines/stability.py` | 6-step 파이프라인 (메인 로직) |
| `services/excel_parser.py` | openpyxl 기반 Excel 파싱 (Minitab 결과 추출) |
| `services/stability_generator.py` | 안정성 Word 생성 (테이블 채움 + 고찰 삽입) |

### 구현 포인트

1. **OCR 테이블 인식**: 안정성 보고서의 테이블이 이미지이므로 BDA의 TABLE entity 추출 기능이 핵심. BDA가 테이블을 정확히 인식하지 못할 경우 Bedrock Vision으로 이미지→텍스트 변환 후 Claude가 구조화
2. **Excel 파싱**: Minitab 출력 형식이 비정형적일 수 있음. openpyxl로 시트별 스캔 후 핵심 수치(저장수명, 신뢰구간) 추출. Claude를 사용한 "Excel 텍스트 해석"도 대안
3. **규정 기반 고찰 생성**: 식약처 고시 제2019-132호를 프롬프트에 직접 인용. RAG 없이 프롬프트 엔지니어링으로 구현 (규정 조문이 짧고 고정적이므로)
4. **편집 가능 고찰**: 프론트엔드 `StabilityResult.tsx`의 `EditableText`와 연동. `PUT /api/task/stability/result/{session_id}`로 수정된 고찰 텍스트 저장 및 Word 재생성
5. **판정 로직**: AI가 판정하되, 기준값과 측정값의 수치 비교를 코드로 이중 검증

### 예상 난이도: **높음**
- 3개 입력 파일 (PDF + Word + Excel) 조합이 가장 복잡
- 규정 기반 고찰 생성의 품질이 중요 (전문가 검토 필수)
- Excel 파싱의 비정형성 처리
- 편집→재생성 플로우

---

## 공통 인프라 (이미 구현됨, 재사용)

| 컴포넌트 | 상태 | Phase 2·3 활용 |
|----------|------|---------------|
| `routers/tasks.py` | 완료 | upload/run/SSE/result/download 엔드포인트 재사용 |
| `services/bda_parser.py` | 완료 | S3 모드 PDF OCR |
| `services/bedrock_llm.py` | 완료 | `extract_section_async` 재사용, 신규 프롬프트 추가 |
| `pipelines/base.py` | 완료 | ProgressEmitter, FileReader, FileWriter 타입 |
| 프론트엔드 전체 | 완료 | TaskPage, Step1~3, ProcessFlowResult, StabilityResult |

## 구현 순서 권장

```
Phase 2 (예상 3-4일)
  1. services/word_parser.py — Word 읽기 유틸
  2. pipelines/process_flow.py — 5-step 파이프라인
  3. services/flow_generator.py — Word 생성
  4. routers/tasks.py에 process_flow 분기 연결
  5. E2E 테스트

Phase 3 (예상 4-5일)
  1. services/excel_parser.py — Minitab Excel 파싱
  2. services/stability_generator.py — 안정성 Word 생성
  3. pipelines/stability.py — 6-step 파이프라인
  4. 고찰 프롬프트 튜닝 (식약처 고시 반영)
  5. PUT result 엔드포인트 → Word 재생성 연동
  6. E2E 테스트
```

## 리스크 및 의존성

| 리스크 | 영향 | 대응 |
|--------|------|------|
| BDA OCR 테이블 정확도 | Phase 2·3 | BDA TABLE entity 미인식 시 Bedrock Vision 폴백 |
| Minitab Excel 형식 다양성 | Phase 3 | 샘플 파일 기준 파싱 후 예외처리 추가 |
| 공정흐름도 "그림" 생성 | Phase 2 | 테이블 형태로 단순화 (이미지 생성 X) |
| 고찰 문단 품질 | Phase 3 | 프롬프트 반복 튜닝 + 전문가 검토 UX 강화 |
| 로컬 모드 OCR 대안 | Phase 2·3 | Bedrock Vision (이미지→텍스트) 사용 |
