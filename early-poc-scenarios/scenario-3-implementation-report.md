# 시나리오 3: 인허가 문서 초안 자동 생성 - 구현 보고서

**작성일**: 2026-03-16
**상태**: Bedrock API 연동 테스트 완료

---

## 1. 개요

CTD(Common Technical Document) Module 2.5 임상 개요 문서를 구조화된 XML 임상시험 데이터로부터 자동 생성하는 시스템을 구현하고, Amazon Bedrock Claude API로 실제 동작을 검증하였다.

### 가상 임상시험 데이터: OO-2024-001

| 항목 | 내용 |
|------|------|
| 의약품 | OO-Cardio 정 (아믈로디핀 5mg / 로사르탄칼륨 50mg 복합정) |
| 적응증 | 본태성 고혈압 |
| 설계 | 다기관(12개), 무작위배정, 이중눈가림, 활성 대조, Phase 3 |
| 대상자 | 248명 무작위배정 (시험군 124, 대조군 124) |
| 1차 평가변수 | 시험군 -26.7 vs 대조군 -17.4 mmHg (차이 -9.3, p=0.0001) |
| SAE | 5건 (시험약 관련 1건: 저혈압, 회복) |

---

## 2. 프로젝트 구조

```
scenario-3-impl/
├── data/structured/                    # 테스트 데이터 (XML)
│   ├── clinical_trial/
│   │   └── OO-2024-001.xml            # 임상시험 결과 (248명, Phase 3)
│   ├── safety/
│   │   └── OO-2024-001_safety.xml     # 통합 안전성 보고서 (SAE 5건)
│   └── quality/
│       └── OO-2024-001_quality.xml    # 품질 보고서 (3배치, 안정성)
├── templates/ctd/module_2_5/           # CTD 섹션 템플릿
│   ├── 2_5_1_template.md              # 제품 개발 근거
│   ├── 2_5_4_template.md              # 유효성 개요
│   ├── 2_5_5_template.md              # 안전성 개요
│   └── 2_5_6_template.md              # 유익성-위해성 결론
├── guidelines/                         # 작성 가이드라인
│   ├── ctd_writing_guide.md           # CTD 작성 기준 (식약처 요구사항)
│   └── regulatory_terms.json          # 규제 용어집 (20개, 한/영)
├── src/                                # 핵심 코드
│   ├── ctd_generator.py               # CTD 문서 생성 엔진
│   └── app.py                         # Streamlit UI
├── outputs/                            # 생성 결과물
│   ├── CTD_Module_2_5_Draft.md        # 오프라인 모드 초안
│   └── CTD_Module_2_5_Full_Bedrock.md # Bedrock Claude 생성 초안
└── requirements.txt
```

---

## 3. 핵심 모듈 설명

### 3.1 ctd_generator.py

| 함수 | 역할 |
|------|------|
| `load_xml_data()` | XML 파일 파싱 → ElementTree 반환 |
| `extract_study_summary()` | 임상시험 XML에서 주요 정보 추출 (유효성, 안전성, 인구통계) |
| `extract_safety_summary()` | 안전성 보고서 XML에서 SOC별 AE, SAE, 특수집단 정보 추출 |
| `build_section_prompt()` | 섹션별 Claude 프롬프트 생성 (데이터 + 가이드라인 포함) |
| `invoke_claude()` | Amazon Bedrock Claude API 호출 (모델 선택 지원) |
| `generate_section()` | 특정 CTD 섹션 초안 생성 (Bedrock 모드) |
| `generate_section_offline()` | 오프라인 모드 초안 생성 (Bedrock 없이 템플릿 기반) |

### 3.2 app.py (Streamlit UI)

| 기능 | 설명 |
|------|------|
| 사이드바 | 문서 유형, 섹션 선택, 데이터소스, 생성모드, 모델 선택 |
| 데이터 요약 패널 | OO-2024-001 임상시험 핵심 메트릭 표시 |
| 생성 진행 표시 | 섹션별 진행률 바 + 상태 텍스트 |
| 결과 탭 | 섹션별 탭으로 생성 문서 표시 + 메타 정보 |
| 내보내기 | Markdown / 텍스트 다운로드 |
| Quick 연동 안내 | Amazon Quick Research/Automate 연동 가이드 |

### 3.3 사용 가능한 모델

| 모델 | Inference Profile ID | 특징 |
|------|---------------------|------|
| Claude Sonnet 4 (기본) | `us.anthropic.claude-sonnet-4-20250514-v1:0` | 안정적, 섹션당 ~30초 |
| Claude Sonnet 4.6 | `us.anthropic.claude-sonnet-4-6` | 최신, 더 빠른 출력 |
| Claude Opus 4.6 | `global.anthropic.claude-opus-4-6-v1` | 최고 품질 |

---

## 4. Bedrock API 테스트 결과

### 4.1 섹션별 생성 결과 (Claude Sonnet 4)

| 섹션 | 소요 시간 | 문자 수 | [검토 필요] |
|------|----------|---------|------------|
| 2.5.1 제품 개발 근거 | 34.1초 | 3,510자 | 0건 |
| 2.5.4 유효성 개요 | 26.0초 | 2,770자 | 0건 |
| 2.5.5 안전성 개요 | 54.2초 | 5,155자 | 0건 |
| 2.5.6 유익성-위해성 결론 | 42.5초 | 3,905자 | 0건 |
| **합계** | **156.8초** | **15,340자** | **0건** |

### 4.2 모드별 비교

| 항목 | 오프라인 (템플릿) | Bedrock Claude Sonnet 4 |
|------|------------------|------------------------|
| 총 문자 수 | 9,825자 | **15,340자** (+56%) |
| [검토 필요] | 13건 | **0건** |
| 소요 시간 | <1초 | 156.8초 |
| 문서 품질 | 데이터 삽입 수준 | 전문가급 서술 |
| 표 개수 | 5개 | **12개** |
| 참고문헌 | 3~4개 | **5개** (국제 가이드라인 포함) |

### 4.3 생성 문서 품질 평가

| 평가 항목 | 결과 |
|----------|------|
| 데이터 정확성 | 모든 수치를 XML 데이터에서 정확히 인용 |
| 출처 명시 | "OO-2024-001 임상시험 보고서, Table 14.X.X" 형식 일관 |
| 한영 병기 | "본태성 고혈압(Essential Hypertension)" 등 완비 |
| 표 형식 | 시험 설계, 1차/2차 평가변수, AE, SOC, SAE 등 12개 표 |
| 문서 구조 | CTD 가이드라인 준수 (섹션 번호, 제목 체계) |
| 전문 용어 | 규제 용어집 기반 일관된 용어 사용 |
| 참고문헌 | ESC/ESH, ACC/AHA, 대한고혈압학회 가이드라인 인용 |

---

## 5. 생성 문서 구성 (CTD_Module_2_5_Full_Bedrock.md)

| 섹션 | 줄 범위 | 주요 포함 내용 |
|------|---------|---------------|
| **2.5.1 제품 개발 근거** | 10~92 | 질환 역학, CCB+ARB 복합 과학적 근거, 가이드라인 권고, 임상개발 프로그램 |
| **2.5.4 유효성 개요** | 95~174 | 시험 설계 표, 1차 평가변수(SBP -9.3mmHg, p=0.0001), 2차 평가변수 5개 결과 표, 하위군 분석 |
| **2.5.5 안전성 개요** | 177~310 | AE 발현율 표, 흔한 AE 9종 표, SOC별 6개 분류 표, SAE 5건 개별 사례 표, 임상검사치, 활력징후, 특수집단 |
| **2.5.6 유익성-위해성** | 313~391 | 치료적 맥락, 유익성 3개 근거, 위해성 관리방안 4개, 종합 평가, 최종 결론 |

---

## 6. Amazon Quick 연동 포인트

| Quick 기능 | 활용 방안 |
|-----------|----------|
| **Quick Spaces** | 임상시험 보고서 PDF 업로드 → 팀 공유/검색 |
| **Quick Research** | 생성된 초안 기반 추가 보고서 생성, 최신 가이드라인 조사 |
| **Chat Agent** | 초안에 대한 질의/보강 요청 ("SAE 사례를 더 자세히 기술해줘") |
| **Quick Automate** | S3 XML 업로드 → 초안 생성 → 검토자 알림 자동화 워크플로우 |

### 하이브리드 아키텍처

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
│  │ Claude       │  │ Knowledge    │                  │
│  │ (CTD 전문)   │  │ Base         │                  │
│  └──────────────┘  └──────────────┘                  │
└─────────────────────────────────────────────────────┘
```

---

## 7. 실행 방법

### Streamlit UI 실행

```bash
cd /home/ec2-user/demo-pharma-oo/scenario-3-impl
streamlit run src/app.py --server.port 8501 --server.headless true
```

접속: `https://code.hyunmink.people.aws.dev/proxy/8501/`

### CLI로 직접 생성

```python
from ctd_generator import generate_section, AVAILABLE_MODELS

result = generate_section(
    section="2.5.4",
    clinical_xml_path="data/structured/clinical_trial/OO-2024-001.xml",
    safety_xml_path="data/structured/safety/OO-2024-001_safety.xml",
    model_name="Claude Sonnet 4",
)
print(result["content"])
```

---

## 8. 기술 결정 사항

| 항목 | 결정 | 사유 |
|------|------|------|
| Bedrock 모델 | inference profile 필수 | 직접 modelId 호출 불가, `us.anthropic.claude-*` 형태 사용 |
| 읽기 타임아웃 | 300초 | 기본 60초로는 긴 문서 생성 시 타임아웃 발생 |
| 기본 모델 | Claude Sonnet 4 | 안정성 확인 완료, Sonnet 4.6은 간헐적 타임아웃 |
| temperature | 0.3 | 규제 문서 특성상 일관성과 정확성 우선 |
| max_tokens | 8192 | 섹션당 3,000~5,000자 생성에 충분 |
| 오프라인 모드 | 템플릿 기반 | Bedrock 없이 데모/테스트 가능하도록 듀얼 모드 |

---

## 9. 다음 단계

- [ ] Amazon Quick 30일 무료 체험 활성화
- [ ] Quick Spaces에 샘플 PDF 업로드 및 검색 테스트
- [ ] Quick Research로 CTD 보고서 생성 품질 테스트
- [ ] Module 2.7 (임상 요약서) 섹션 템플릿 추가
- [ ] Word(.docx) 내보내기 기능 구현
- [ ] 다건 임상시험 데이터 통합 분석 지원
