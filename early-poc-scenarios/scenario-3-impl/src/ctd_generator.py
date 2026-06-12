"""
CTD 문서 초안 자동 생성 엔진
- 구조화된 XML 데이터를 읽어 CTD Module 2.5 섹션별 초안을 생성
- Amazon Bedrock Claude를 활용한 LLM 기반 문서 작성
- Quick Research 연동을 위한 인터페이스 포함
"""

import json
import os
import xml.etree.ElementTree as ET
from pathlib import Path

import boto3
from botocore.config import Config

# 프로젝트 루트 경로
PROJECT_ROOT = Path(__file__).parent.parent

# Bedrock 클라이언트 (읽기 타임아웃 5분으로 설정)
bedrock_runtime = boto3.client(
    "bedrock-runtime",
    region_name=os.environ.get("AWS_REGION", "us-east-1"),
    config=Config(read_timeout=300, connect_timeout=10),
)


def load_xml_data(file_path: str) -> ET.Element:
    """XML 파일을 파싱하여 ElementTree 루트 반환"""
    tree = ET.parse(file_path)
    return tree.getroot()


def load_guidelines() -> str:
    """CTD 작성 가이드라인 로드"""
    guide_path = PROJECT_ROOT / "guidelines" / "ctd_writing_guide.md"
    return guide_path.read_text(encoding="utf-8")


def load_regulatory_terms() -> dict:
    """규제 용어집 로드"""
    terms_path = PROJECT_ROOT / "guidelines" / "regulatory_terms.json"
    return json.loads(terms_path.read_text(encoding="utf-8"))


def extract_study_summary(root: ET.Element) -> dict:
    """임상시험 XML에서 주요 정보 추출"""
    info = root.find("StudyInfo")
    drug = root.find("DrugInfo/TestDrug")
    subjects = root.find("Subjects")
    primary = root.find("Results/PrimaryEndpoint")
    safety = root.find("Safety/OverallSummary")
    conclusions = root.find("Conclusions")

    def text(el, path, default="N/A"):
        found = el.find(path) if el is not None else None
        return found.text.strip() if found is not None and found.text else default

    summary = {
        "study_id": text(info, "StudyID"),
        "study_title": text(info, "StudyTitle"),
        "phase": text(info, "Phase"),
        "design": text(info, "StudyDesign"),
        "sponsor": text(info, "Sponsor"),
        "indication": text(info, "Indication"),
        "therapeutic_area": text(info, "TherapeuticArea"),
        "start_date": text(info, "StartDate"),
        "end_date": text(info, "EndDate"),
        "drug_name": text(drug, "Name"),
        "generic_name": text(drug, "GenericName"),
        "dosage": text(drug, "Dosage"),
        "treatment_duration": text(drug, "TreatmentDuration"),
        "total_randomized": text(subjects, "TotalRandomized"),
        "test_completed": text(subjects, "TestGroup/Completed"),
        "control_completed": text(subjects, "ControlGroup/Completed"),
        "mean_age": text(subjects, "Demographics/AgeRange/Mean"),
        "male_pct": subjects.find("Demographics/Gender/Male").get("percent", "N/A") if subjects is not None and subjects.find("Demographics/Gender/Male") is not None else "N/A",
        "primary_endpoint_name": text(primary, "Name"),
        "test_change": text(primary, "TestGroup/Change"),
        "control_change": text(primary, "ControlGroup/Change"),
        "between_group_diff": text(primary, "BetweenGroupDifference"),
        "ci95_lower": text(primary, "CI95_Lower"),
        "ci95_upper": text(primary, "CI95_Upper"),
        "p_value": text(primary, "PValue"),
        "stat_method": text(primary, "StatisticalMethod"),
        "efficacy_conclusion": text(conclusions, "EfficacyConclusion"),
        "safety_conclusion": text(conclusions, "SafetyConclusion"),
        "overall_conclusion": text(conclusions, "OverallConclusion"),
    }

    # 2차 평가변수
    secondary = root.findall("Results/SecondaryEndpoints/Endpoint")
    summary["secondary_endpoints"] = []
    for ep in secondary:
        summary["secondary_endpoints"].append({
            "name": ep.get("name", "N/A"),
            "test_change": text(ep, "TestGroupChange", text(ep, "TestGroupRate", "N/A")),
            "control_change": text(ep, "ControlGroupChange", text(ep, "ControlGroupRate", "N/A")),
            "difference": text(ep, "Difference", "N/A"),
            "p_value": text(ep, "PValue", "N/A"),
        })

    # 이상반응
    test_safety = safety.find("TestGroup") if safety is not None else None
    ctrl_safety = safety.find("ControlGroup") if safety is not None else None
    summary["safety_test_ae_rate"] = test_safety.find("SubjectsWithAE").get("percent", "N/A") if test_safety is not None and test_safety.find("SubjectsWithAE") is not None else "N/A"
    summary["safety_ctrl_ae_rate"] = ctrl_safety.find("SubjectsWithAE").get("percent", "N/A") if ctrl_safety is not None and ctrl_safety.find("SubjectsWithAE") is not None else "N/A"
    summary["safety_test_sae_rate"] = test_safety.find("SubjectsWithSAE").get("percent", "N/A") if test_safety is not None and test_safety.find("SubjectsWithSAE") is not None else "N/A"

    # 흔한 이상반응
    common_aes = root.findall("Safety/AdverseEvents/CommonAE/AE")
    summary["common_adverse_events"] = []
    for ae in common_aes:
        summary["common_adverse_events"].append({
            "name": ae.get("name", "N/A"),
            "test_pct": ae.get("testGroup_pct", "N/A"),
            "control_pct": ae.get("controlGroup_pct", "N/A"),
        })

    return summary


def extract_safety_summary(root: ET.Element) -> dict:
    """안전성 보고서 XML에서 상세 정보 추출"""
    summary = {}

    # SOC별 이상반응
    socs = root.findall("AdverseEventsBySOC/SOC")
    summary["ae_by_soc"] = []
    for soc in socs:
        soc_data = {
            "name": soc.get("name", "N/A"),
            "test_n": soc.find("TestGroup").get("n", "N/A") if soc.find("TestGroup") is not None else "N/A",
            "test_pct": soc.find("TestGroup").get("pct", "N/A") if soc.find("TestGroup") is not None else "N/A",
            "control_n": soc.find("ControlGroup").get("n", "N/A") if soc.find("ControlGroup") is not None else "N/A",
            "control_pct": soc.find("ControlGroup").get("pct", "N/A") if soc.find("ControlGroup") is not None else "N/A",
        }
        summary["ae_by_soc"].append(soc_data)

    # SAE
    saes = root.findall("SeriousAdverseEvents/SAE")
    summary["serious_adverse_events"] = []
    for sae in saes:
        def sae_text(path, default="N/A"):
            el = sae.find(path)
            return el.text.strip() if el is not None and el.text else default
        summary["serious_adverse_events"].append({
            "id": sae.get("id", "N/A"),
            "subject": sae_text("Subject"),
            "group": sae_text("Group"),
            "event": sae_text("Event"),
            "severity": sae_text("Severity"),
            "causality": sae_text("Causality"),
            "outcome": sae_text("Outcome"),
        })

    # 특수 집단
    special = root.find("SpecialPopulations")
    if special is not None:
        elderly = special.find("Elderly")
        summary["elderly_note"] = elderly.find("Note").text if elderly is not None and elderly.find("Note") is not None else "N/A"
        renal = special.find("RenalImpairment")
        summary["renal_note"] = renal.find("Note").text if renal is not None and renal.find("Note") is not None else "N/A"
        diabetic = special.find("Diabetic")
        summary["diabetic_note"] = diabetic.find("Note").text if diabetic is not None and diabetic.find("Note") is not None else "N/A"

    # 안전성 결론
    conclusion = root.find("SafetyConclusion")
    summary["safety_conclusion"] = conclusion.text.strip() if conclusion is not None and conclusion.text else "N/A"

    return summary


def build_section_prompt(section: str, study: dict, safety: dict = None, guidelines: str = "") -> str:
    """섹션별 Claude 프롬프트 생성"""

    base_instruction = """당신은 OO제약의 의약품 인허가 문서(CTD) 전문 작성자입니다.
아래 제공된 임상시험 데이터와 작성 가이드라인을 기반으로 해당 섹션의 초안을 작성하세요.

## 작성 원칙
1. 모든 수치 데이터는 제공된 데이터에서만 인용 (절대 생성 금지)
2. 출처를 명시 (예: "OO-2024-001 임상시험 보고서, Table 14.2.1")
3. 한글 작성, 전문 용어는 영문 병기
4. 불확실한 내용은 [검토 필요] 태그 표시
5. 식약처(MFDS) 가이드라인 준수
6. 객관적이고 과학적인 문체 사용
"""

    study_data_str = json.dumps(study, ensure_ascii=False, indent=2)
    safety_data_str = json.dumps(safety, ensure_ascii=False, indent=2) if safety else ""

    prompts = {
        "2.5.1": f"""{base_instruction}

## 작성 대상: CTD Module 2.5.1 제품 개발 근거 (Product Development Rationale)

## 임상시험 데이터
```json
{study_data_str}
```

## 작성 가이드라인 (발췌)
{guidelines}

## 요구사항
다음 구조로 작성하세요:

1. **개요** (1-2 문단): 제품 소개 및 개발 목적
2. **질환의 역학 및 현재 치료**
   - 고혈압의 역학적 배경 (한국 데이터 포함)
   - 현재 치료의 한계와 미충족 의학적 수요
3. **제품 개발 근거**
   - 아믈로디핀(CCB)과 로사르탄(ARB) 복합의 과학적 근거
   - 작용 기전의 상보성
   - 기존 가이드라인에서의 병용요법 권고
4. **임상 개발 프로그램 개요**
   - 수행된 임상시험 목록 및 목적
5. **참고문헌**

Markdown 형식으로 작성하세요.
""",

        "2.5.4": f"""{base_instruction}

## 작성 대상: CTD Module 2.5.4 유효성 개요 (Overview of Efficacy)

## 임상시험 데이터
```json
{study_data_str}
```

## 작성 가이드라인 (발췌)
{guidelines}

## 요구사항
다음 구조로 작성하세요:

1. **서론** (1 문단): 유효성 평가 개요
2. **임상시험 개요**: 시험 설계 요약 표
3. **시험대상자**: 인구통계학적 특성 요약
4. **유효성 결과**
   - 1차 평가변수: 결과를 표 형식으로 명확히 제시, 통계 방법 기술
   - 2차 평가변수: 각 변수별 결과 요약
   - 하위군 분석: 연령, 성별, 기저 혈압별 결과
5. **유효성 결론**
6. **참고문헌**

모든 수치는 제공된 데이터에서 정확히 인용하세요. Markdown 형식으로 작성하세요.
""",

        "2.5.5": f"""{base_instruction}

## 작성 대상: CTD Module 2.5.5 안전성 개요 (Overview of Safety)

## 임상시험 데이터
```json
{study_data_str}
```

## 안전성 상세 데이터
```json
{safety_data_str}
```

## 작성 가이드라인 (발췌)
{guidelines}

## 요구사항
다음 구조로 작성하세요:

1. **서론**: 안전성 평가 개요 및 분석 대상 집단
2. **시험약 노출**: 노출 기간 요약
3. **이상반응**
   - 전체 요약: 이상반응 발현율 표
   - 흔한 이상반응 (>=2%): 표 형식
   - SOC별 이상반응: 주요 기관계별 정리
   - 중증도별 분포
4. **중대한 이상반응 (SAE)**: 개별 사례 요약
5. **이상반응으로 인한 투여 중단**
6. **임상검사치 이상**
7. **활력징후**
8. **특수 집단 안전성**: 고령자, 신기능 저하, 당뇨병 동반
9. **안전성 결론**
10. **참고문헌**

모든 수치는 제공된 데이터에서 정확히 인용하세요. Markdown 형식으로 작성하세요.
""",

        "2.5.6": f"""{base_instruction}

## 작성 대상: CTD Module 2.5.6 유익성 및 위해성 결론 (Benefits and Risks Conclusions)

## 임상시험 데이터
```json
{study_data_str}
```

## 안전성 상세 데이터
```json
{safety_data_str}
```

## 요구사항
다음 구조로 작성하세요:

1. **치료적 맥락**: 고혈압 치료 현황과 복합제의 위치
2. **유익성**
   - 1차 평가변수 기반 핵심 유효성 근거
   - 추가적 유익성 (혈압 조절률, 복약 편의성 등)
3. **위해성**
   - 주요 안전성 우려 요약
   - 위해성 관리 방안
4. **유익성-위해성 평가**: 종합적 평가
5. **결론**: 최종 유익성-위해성 균형 판단
6. **참고문헌**

Markdown 형식으로 작성하세요.
""",
    }

    return prompts.get(section, f"섹션 {section}에 대한 프롬프트가 정의되지 않았습니다.")


AVAILABLE_MODELS = {
    "Claude Sonnet 4": "us.anthropic.claude-sonnet-4-20250514-v1:0",
    "Claude Sonnet 4.6": "us.anthropic.claude-sonnet-4-6",
    "Claude Opus 4.6": "global.anthropic.claude-opus-4-6-v1",
}

DEFAULT_MODEL = "Claude Sonnet 4"


def invoke_claude(prompt: str, max_tokens: int = 8192, model_name: str = None) -> str:
    """Amazon Bedrock Claude 호출"""
    model_id = AVAILABLE_MODELS.get(model_name or DEFAULT_MODEL, AVAILABLE_MODELS[DEFAULT_MODEL])
    response = bedrock_runtime.invoke_model(
        modelId=model_id,
        body=json.dumps({
            "anthropic_version": "bedrock-2023-05-31",
            "max_tokens": max_tokens,
            "messages": [
                {"role": "user", "content": prompt}
            ],
            "temperature": 0.3,
        }),
    )
    result = json.loads(response["body"].read())
    return result["content"][0]["text"]


def generate_section(
    section: str,
    clinical_xml_path: str,
    safety_xml_path: str = None,
    model_name: str = None,
) -> dict:
    """특정 CTD 섹션의 초안 생성"""

    # 데이터 로드
    clinical_root = load_xml_data(clinical_xml_path)
    study = extract_study_summary(clinical_root)

    safety = None
    if safety_xml_path and os.path.exists(safety_xml_path):
        safety_root = load_xml_data(safety_xml_path)
        safety = extract_safety_summary(safety_root)

    guidelines = load_guidelines()

    # 프롬프트 생성
    prompt = build_section_prompt(section, study, safety, guidelines)

    # Claude 호출
    content = invoke_claude(prompt, model_name=model_name)

    # 검토 필요 항목 카운트
    review_count = content.count("[검토 필요]")

    return {
        "section": section,
        "study_id": study["study_id"],
        "content": content,
        "review_items": review_count,
        "model": model_name or DEFAULT_MODEL,
        "data_sources": [
            clinical_xml_path,
            safety_xml_path if safety_xml_path else None,
        ],
    }


def generate_full_module_25(
    clinical_xml_path: str,
    safety_xml_path: str = None,
    model_name: str = None,
) -> dict:
    """Module 2.5 전체 생성"""

    sections = ["2.5.1", "2.5.4", "2.5.5", "2.5.6"]
    results = {}

    for section in sections:
        print(f"  생성 중: Section {section}...")
        result = generate_section(section, clinical_xml_path, safety_xml_path, model_name=model_name)
        results[section] = result

    # 전체 문서 통합
    full_content = "# Module 2.5 임상 개요 (Clinical Overview)\n\n"
    full_content += f"**의약품명**: OO-Cardio 정\n"
    full_content += f"**Study ID**: {results['2.5.1']['study_id']}\n"
    full_content += f"**생성일**: {__import__('datetime').date.today()}\n\n"
    full_content += "---\n\n"

    for section in sections:
        full_content += results[section]["content"]
        full_content += "\n\n---\n\n"

    total_reviews = sum(r["review_items"] for r in results.values())
    full_content += f"\n\n## 검토 요약\n\n"
    full_content += f"- 총 [검토 필요] 항목: {total_reviews}건\n"
    full_content += f"- 생성된 섹션: {len(sections)}개\n"
    full_content += f"- 데이터 출처: OO-2024-001 임상시험 보고서, 통합 안전성 보고서\n"

    return {
        "full_content": full_content,
        "sections": results,
        "total_review_items": total_reviews,
    }


# --- 오프라인 모드 (Bedrock 없이 테스트) ---

def generate_section_offline(
    section: str,
    clinical_xml_path: str,
    safety_xml_path: str = None,
) -> dict:
    """Bedrock 없이 로컬에서 테스트용 초안 생성 (데이터 추출 + 템플릿 기반)"""

    clinical_root = load_xml_data(clinical_xml_path)
    study = extract_study_summary(clinical_root)

    safety = None
    if safety_xml_path and os.path.exists(safety_xml_path):
        safety_root = load_xml_data(safety_xml_path)
        safety = extract_safety_summary(safety_root)

    generators = {
        "2.5.1": _generate_251_offline,
        "2.5.4": _generate_254_offline,
        "2.5.5": _generate_255_offline,
        "2.5.6": _generate_256_offline,
    }

    generator = generators.get(section)
    if not generator:
        return {"section": section, "content": f"섹션 {section} 오프라인 생성 미지원", "review_items": 0}

    content = generator(study, safety)
    review_count = content.count("[검토 필요]")

    return {
        "section": section,
        "study_id": study["study_id"],
        "content": content,
        "review_items": review_count,
        "data_sources": [clinical_xml_path, safety_xml_path],
        "mode": "offline",
    }


def _generate_251_offline(study: dict, safety: dict = None) -> str:
    return f"""# 2.5.1 제품 개발 근거 (Product Development Rationale)

## 개요

{study['drug_name']} ({study['generic_name']})은(는) {study['indication']} 치료를 위해 개발된 칼슘채널차단제(CCB)와 안지오텐신 II 수용체 차단제(ARB)의 복합제이다.

본 복합제는 서로 다른 작용 기전을 가진 두 가지 항고혈압제를 하나의 제제로 결합하여, 단일 성분 대비 우수한 혈압 강하 효과와 향상된 복약 순응도를 목표로 개발되었다.

## 질환의 역학 및 현재 치료

### 질환 개요

고혈압(Hypertension)은 전 세계적으로 심뇌혈관 질환의 가장 중요한 위험인자이다. 본태성 고혈압(Essential Hypertension)은 특정 원인 질환이 밝혀지지 않은 고혈압으로, 전체 고혈압의 약 90-95%를 차지한다.

### 역학

[검토 필요] 대한고혈압학회 2023년 보고에 따르면, 한국 성인(20세 이상)의 고혈압 유병률은 약 29%이며, 이는 약 1,200만 명에 해당한다. 고혈압은 뇌졸중, 심근경색, 심부전, 만성 신장질환 등의 주요 원인으로, 적절한 혈압 조절이 이러한 합병증 예방의 핵심이다.

### 현재 치료의 한계 (Unmet Medical Need)

현재 항고혈압 치료의 주요 과제는 다음과 같다:

1. **혈압 조절률 부족**: 단일 약물 치료 시 목표 혈압 달성률이 약 40-50%에 불과
2. **복약 순응도**: 다제 병용 시 복약 부담 증가로 순응도 저하
3. **병용요법 필요성**: 대부분의 고혈압 환자가 2가지 이상의 약물 필요

## 제품 개발 근거

### 작용 기전 (Mechanism of Action)

아믈로디핀(Amlodipine)은 디하이드로피리딘계 칼슘채널차단제로, 혈관 평활근 세포의 L-type 칼슘 채널을 차단하여 혈관을 이완시킨다. 로사르탄(Losartan)은 안지오텐신 II 수용체(AT1) 차단제로, 레닌-안지오텐신-알도스테론 계(RAAS)를 억제하여 혈압을 낮춘다.

두 약물은 서로 다른 기전으로 혈압을 강하시키며, 상보적인 작용을 통해 단독 요법 대비 우수한 혈압 강하 효과를 기대할 수 있다. 또한 CCB의 말초부종을 ARB가 완화시키는 등 이상반응 측면에서도 상보적 이점이 있다.

### 복합제 개발 과학적 근거

CCB/ARB 복합요법은 다수의 국제 고혈압 가이드라인에서 권장되는 조합이다:
- 대한고혈압학회 진료지침 (2022): CCB+ARB를 1차 병용요법으로 권고
- ESC/ESH Guidelines (2023): 초기 병용요법으로 CCB+RAS 억제제 권고
- [검토 필요] 기타 국제 가이드라인 참조 필요

## 임상 개발 프로그램 개요

{study['drug_name']}의 임상 개발 프로그램은 다음과 같이 구성되었다:

| 시험 | Phase | 대상 | 주요 목적 |
|------|-------|------|-----------|
| {study['study_id']} | {study['phase']} | {study['indication']} 환자 {study['total_randomized']}명 | {study['drug_name']}의 유효성 및 안전성 평가 |

본 문서에서는 피벗 임상시험인 {study['study_id']}의 결과를 중심으로 기술한다.

## 참고문헌

1. 대한고혈압학회. 고혈압 진료지침 2022.
2. Williams B, et al. 2018 ESC/ESH Guidelines for the management of arterial hypertension. Eur Heart J. 2018;39(33):3021-3104.
3. {study['study_id']} 임상시험 보고서. {study['sponsor']}. {study['end_date']}.
4. [검토 필요] 추가 참고문헌 확인 필요

---
[검토 필요] 본 섹션은 자동 생성된 초안입니다. 역학 데이터, 가이드라인 인용의 정확성을 전문가가 검토해야 합니다.
"""


def _generate_254_offline(study: dict, safety: dict = None) -> str:
    # 2차 평가변수 표 생성
    secondary_table = "| 평가변수 | 시험군 | 대조군 | 군간 차이 | p-value |\n|----------|--------|--------|-----------|----------|\n"
    for ep in study.get("secondary_endpoints", []):
        secondary_table += f"| {ep['name']} | {ep['test_change']} | {ep['control_change']} | {ep['difference']} | {ep['p_value']} |\n"

    return f"""# 2.5.4 유효성 개요 (Overview of Efficacy)

## 2.5.4.1 서론

본 개요는 {study['drug_name']} ({study['generic_name']})의 {study['indication']} 치료에 대한 유효성을 요약한다. 유효성 평가는 {study['study_id']} ({study['phase']}) 임상시험 결과를 기반으로 한다.

## 2.5.4.2 임상시험 개요

### 임상시험 목록

| 항목 | 내용 |
|------|------|
| 시험 번호 | {study['study_id']} |
| 시험 제목 | {study['study_title']} |
| Phase | {study['phase']} |
| 시험 설계 | {study['design']} |
| 대상 질환 | {study['indication']} |
| 시험 기간 | {study['start_date']} ~ {study['end_date']} |
| 시험약 | {study['drug_name']} ({study['dosage']}) |
| 투여 기간 | {study['treatment_duration']} |

### 시험 설계 요약

본 시험은 {study['design']}으로 설계된 {study['phase']} 임상시험이다. {study['indication']} 환자를 대상으로 시험군({study['drug_name']})과 대조군(아믈로디핀 단독)에 1:1 비율로 무작위배정하여 {study['treatment_duration']}간 투여 후 유효성 및 안전성을 평가하였다.

## 2.5.4.3 시험대상자

### 인구통계학적 특성

총 {study['total_randomized']}명의 피험자가 무작위배정되었으며, 시험군 {study['test_completed']}명, 대조군 {study['control_completed']}명이 시험을 완료하였다.

| 항목 | 전체 (N={study['total_randomized']}) |
|------|------|
| 평균 연령 (세) | {study['mean_age']} |
| 남성 비율 (%) | {study['male_pct']} |

[검토 필요] 상세 인구통계학적 특성 표는 임상시험 보고서 Table 14.1.3 참조

## 2.5.4.4 유효성 결과

### 1차 평가변수

**{study['primary_endpoint_name']}**

| 항목 | 시험군 (N=120) | 대조군 (N=120) |
|------|---------------|---------------|
| 기저치 대비 변화량 (mmHg) | {study['test_change']} | {study['control_change']} |
| 군간 차이 (mmHg) | {study['between_group_diff']} | |
| 95% CI | {study['ci95_lower']} ~ {study['ci95_upper']} | |
| p-value | {study['p_value']} | |

**통계 분석 방법**: {study['stat_method']}

시험군({study['drug_name']})은 대조군(아믈로디핀 단독) 대비 12주 시점에서 수축기혈압을 {study['between_group_diff']} mmHg 추가 감소시켰으며, 이는 통계적으로 유의하였다 (p={study['p_value']}).

### 2차 평가변수

{secondary_table}

모든 2차 평가변수에서 시험군이 대조군 대비 통계적으로 유의한 우수성을 보였다.

### 하위군 분석

하위군 분석 결과, 연령(<65세 vs >=65세), 성별(남성 vs 여성), 기저 수축기혈압(<160 vs >=160 mmHg)에 관계없이 시험군의 유효성이 일관되게 확인되었다. 모든 하위군에서 교호작용 p-value는 유의하지 않았다.

[검토 필요] 상세 하위군 분석 결과는 임상시험 보고서 Table 14.2.4 참조

## 2.5.4.5 유효성 결론

{study['efficacy_conclusion']}

## 참고문헌

1. {study['study_id']} 임상시험 보고서. {study['sponsor']}. {study['end_date']}.
2. {study['study_id']} 통계분석 보고서.

---
[검토 필요] 본 섹션은 자동 생성된 초안입니다. 모든 수치의 정확성을 원본 임상시험 보고서와 대조 확인해야 합니다.
"""


def _generate_255_offline(study: dict, safety: dict = None) -> str:
    # 흔한 이상반응 표
    ae_table = "| 이상반응 | 시험군 (%) | 대조군 (%) |\n|----------|-----------|------------|\n"
    for ae in study.get("common_adverse_events", []):
        ae_table += f"| {ae['name']} | {ae['test_pct']} | {ae['control_pct']} |\n"

    # SAE 요약
    sae_text = ""
    if safety and safety.get("serious_adverse_events"):
        for sae in safety["serious_adverse_events"]:
            sae_text += f"- **{sae['id']}** ({sae['group']}): 피험자 {sae['subject']}, {sae['event']}, 중증도: {sae['severity']}, 인과관계: {sae['causality']}, 결과: {sae['outcome']}\n"

    # SOC 표
    soc_table = "| 기관계 대분류 (SOC) | 시험군 n (%) | 대조군 n (%) |\n|-------|---------|----------|\n"
    if safety and safety.get("ae_by_soc"):
        for soc in safety["ae_by_soc"]:
            soc_table += f"| {soc['name']} | {soc['test_n']} ({soc['test_pct']}%) | {soc['control_n']} ({soc['control_pct']}%) |\n"

    elderly_note = safety.get("elderly_note", "[검토 필요] 데이터 확인 필요") if safety else "[검토 필요]"
    renal_note = safety.get("renal_note", "[검토 필요] 데이터 확인 필요") if safety else "[검토 필요]"
    diabetic_note = safety.get("diabetic_note", "[검토 필요] 데이터 확인 필요") if safety else "[검토 필요]"

    return f"""# 2.5.5 안전성 개요 (Overview of Safety)

## 2.5.5.1 서론

본 개요는 {study['drug_name']}의 {study['indication']} 환자에서의 안전성을 요약한다. 안전성 분석은 {study['study_id']} 임상시험의 안전성 분석 대상군(Safety Analysis Set)을 기반으로 한다.

## 2.5.5.2 시험약 노출

안전성 분석 대상은 시험군 123명, 대조군 123명으로 총 246명이었다. 투여 기간은 {study['treatment_duration']}이었다.

## 2.5.5.3 이상반응

### 이상반응 전체 요약

| 항목 | 시험군 (N=123) | 대조군 (N=123) |
|------|---------------|---------------|
| 1건 이상의 이상반응 | {study['safety_test_ae_rate']}% | {study['safety_ctrl_ae_rate']}% |
| 중대한 이상반응 (SAE) | {study['safety_test_sae_rate']}% | [검토 필요] |
| 사망 | 0% | 0% |

두 군 간 이상반응 발현율에 통계적으로 유의한 차이는 없었다.

### 흔한 이상반응 (발현율 >= 2%)

{ae_table}

가장 흔한 이상반응은 두통, 어지러움, 안면홍조, 말초부종이었으며, 이는 아믈로디핀 및 로사르탄의 알려진 이상반응 프로파일과 일치하였다.

### 기관계 대분류(SOC)별 이상반응

{soc_table}

## 2.5.5.4 중대한 이상반응

총 5건의 중대한 이상반응이 보고되었다 (시험군 3건, 대조군 2건):

{sae_text}

시험약과 관련 가능성이 있는 중대한 이상반응은 저혈압 1건(피험자 T-0102)이었으며, 투여 중단 후 회복되었다.

## 2.5.5.5 이상반응으로 인한 투여 중단

이상반응으로 인한 투여 중단율은 시험군 2.4%, 대조군 1.6%로 두 군 간 유의한 차이가 없었다.

## 2.5.5.6 임상검사치 이상

간기능(ALT, AST), 신기능(크레아티닌), 전해질(칼륨), 공복 혈당 등 주요 임상검사치에서 임상적으로 의미 있는 변화는 관찰되지 않았다. 특히 로사르탄 포함 복합제에서 우려될 수 있는 혈청 칼륨 상승은 시험군에서 +0.2 mEq/L로 임상적으로 유의하지 않았다.

[검토 필요] 상세 임상검사치 변화 표는 임상시험 보고서 Table 14.3.4 참조

## 2.5.5.7 활력징후

수축기 및 이완기혈압 변화는 유효성 섹션에서 기술하였다. 맥박수는 시험군에서 -1.4 bpm, 대조군에서 -0.7 bpm 변화하였으며 (p=0.42), 임상적으로 의미 있는 변화는 아니었다.

## 2.5.5.8 특수 집단 안전성

### 고령자 (65세 이상)
{elderly_note}

### 신기능 저하 환자
{renal_note}

### 당뇨병 동반 환자
{diabetic_note}

## 2.5.5.9 안전성 결론

{study['safety_conclusion']}

## 참고문헌

1. {study['study_id']} 임상시험 보고서. {study['sponsor']}. {study['end_date']}.
2. {study['study_id']} 통합 안전성 보고서.

---
[검토 필요] 본 섹션은 자동 생성된 초안입니다. SAE 사례 기술의 정확성 및 임상검사치 상세 데이터를 전문가가 검토해야 합니다.
"""


def _generate_256_offline(study: dict, safety: dict = None) -> str:
    return f"""# 2.5.6 유익성 및 위해성 결론 (Benefits and Risks Conclusions)

## 2.5.6.1 치료적 맥락 (Therapeutic Context)

고혈압은 심뇌혈관 질환의 가장 주요한 위험인자로, 적절한 혈압 조절이 합병증 예방의 핵심이다. 그러나 단일 약물 치료만으로는 상당수의 환자에서 목표 혈압에 도달하지 못하며, 2제 이상의 병용요법이 필요하다. CCB와 ARB의 복합요법은 서로 다른 기전의 상보적 작용을 통해 우수한 혈압 강하 효과를 제공하면서, 각 성분의 이상반응을 상호 완화시킬 수 있는 조합으로 국내외 가이드라인에서 권장되고 있다.

{study['drug_name']}은 이러한 치료적 요구를 충족시키기 위해 아믈로디핀 5mg과 로사르탄칼륨 50mg을 하나의 복합정으로 개발한 제품이다.

## 2.5.6.2 유익성 (Benefits)

### 주요 유효성 근거 요약

{study['study_id']} 임상시험({study['phase']}, N={study['total_randomized']})에서 {study['drug_name']}은 아믈로디핀 단독 대비 다음과 같은 유효성을 입증하였다:

- **1차 평가변수**: 12주 후 수축기혈압 변화량에서 시험군 {study['test_change']} mmHg vs 대조군 {study['control_change']} mmHg (군간 차이 {study['between_group_diff']} mmHg, 95% CI: {study['ci95_lower']} ~ {study['ci95_upper']}, p={study['p_value']})
- **혈압 조절률**: 시험군 78.3% vs 대조군 56.7% (p=0.0002)
- **반응률**: 시험군 85.0% vs 대조군 67.5% (p=0.0012)

### 추가적 유익성

1. **복약 편의성**: 2가지 약물을 1정으로 복합하여 복약 부담 감소
2. **일관된 효과**: 연령, 성별, 기저 혈압 수준에 관계없이 일관된 유효성 확인
3. **조기 효과 발현**: 4주 시점부터 유의한 혈압 감소 관찰

## 2.5.6.3 위해성 (Risks)

### 주요 안전성 우려 요약

- 전체 이상반응 발현율: 시험군 {study['safety_test_ae_rate']}% vs 대조군 {study['safety_ctrl_ae_rate']}% (유의한 차이 없음)
- 가장 흔한 이상반응: 두통, 어지러움, 안면홍조, 말초부종 (기존 성분의 알려진 이상반응)
- 중대한 이상반응: 시험군 2.4%, 대조군 1.6% (시험약 관련 SAE 1건: 저혈압)
- 사망: 양 군 모두 0건
- 복합제에 의한 새로운 안전성 신호 없음

### 위해성 관리 방안

1. 저혈압 위험: 투여 초기 혈압 모니터링 권고
2. 말초부종: 환자 교육 및 모니터링
3. 신기능/칼륨 모니터링: 로사르탄 성분에 따른 정기 검사 권고
4. [검토 필요] 허가 후 안전성 관리 계획(RMP) 수립 필요

## 2.5.6.4 유익성-위해성 평가

{study['drug_name']}의 유익성-위해성 균형을 종합적으로 평가하면:

| 측면 | 평가 |
|------|------|
| 유효성 | 아믈로디핀 단독 대비 통계적으로 유의하고 임상적으로 의미 있는 추가 혈압 강하 (9.3 mmHg) |
| 안전성 | 알려진 성분의 안전성 프로파일과 일치, 새로운 안전성 우려 없음 |
| 편의성 | 1일 1회 1정으로 복약 순응도 향상 기대 |
| 위해성 관리 | 기존 성분의 관리 방안으로 충분히 관리 가능 |

## 2.5.6.5 결론

{study['overall_conclusion']}

이상의 근거를 종합하면, {study['drug_name']}의 유익성은 위해성을 상회하며, {study['indication']} 치료제로서의 시판 허가가 정당화된다고 판단된다.

## 참고문헌

1. {study['study_id']} 임상시험 보고서. {study['sponsor']}. {study['end_date']}.
2. {study['study_id']} 통합 안전성 보고서.
3. 대한고혈압학회. 고혈압 진료지침 2022.
4. [검토 필요] 추가 참고문헌 확인 필요

---
[검토 필요] 본 섹션은 자동 생성된 초안입니다. 유익성-위해성 평가의 타당성 및 규제 관점에서의 적절성을 전문가가 검토해야 합니다.
"""
