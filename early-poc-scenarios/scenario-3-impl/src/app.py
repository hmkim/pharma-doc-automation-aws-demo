"""
시나리오 3: 인허가 문서 초안 자동 생성 - Streamlit UI
Amazon Quick 연동 + Bedrock Agent 하이브리드 구조
"""

import datetime
import os
import sys
from pathlib import Path

import streamlit as st

# 프로젝트 경로 추가
sys.path.insert(0, str(Path(__file__).parent))
from ctd_generator import (
    AVAILABLE_MODELS,
    DEFAULT_MODEL,
    extract_safety_summary,
    extract_study_summary,
    generate_section_offline,
    load_xml_data,
)

# --- 설정 ---
PROJECT_ROOT = Path(__file__).parent.parent
DATA_DIR = PROJECT_ROOT / "data" / "structured"
CLINICAL_XML = DATA_DIR / "clinical_trial" / "OO-2024-001.xml"
SAFETY_XML = DATA_DIR / "safety" / "OO-2024-001_safety.xml"

# --- 페이지 설정 ---
st.set_page_config(
    page_title="OO제약 - 인허가 문서 자동 생성",
    page_icon="📋",
    layout="wide",
)

# --- 세션 상태 초기화 ---
if "generated_sections" not in st.session_state:
    st.session_state.generated_sections = {}
if "generating" not in st.session_state:
    st.session_state.generating = False


def load_study_info():
    """임상시험 기본 정보 로드"""
    if CLINICAL_XML.exists():
        root = load_xml_data(str(CLINICAL_XML))
        return extract_study_summary(root)
    return None


def load_safety_info():
    """안전성 데이터 로드"""
    if SAFETY_XML.exists():
        root = load_xml_data(str(SAFETY_XML))
        return extract_safety_summary(root)
    return None


# --- 헤더 ---
st.title("의약품 인허가 문서 초안 자동 생성")
st.caption("CTD Module 2.5 임상 개요 | Amazon Quick + Bedrock 하이브리드")

# --- 사이드바 ---
st.sidebar.header("문서 설정")

# 문서 유형 선택
document_type = st.sidebar.selectbox(
    "문서 유형",
    ["Module 2.5 - 임상 개요 (Clinical Overview)"],
)

# 섹션 선택
section_options = {
    "2.5.1 제품 개발 근거": "2.5.1",
    "2.5.4 유효성 개요": "2.5.4",
    "2.5.5 안전성 개요": "2.5.5",
    "2.5.6 유익성-위해성 결론": "2.5.6",
}

selected_section_labels = st.sidebar.multiselect(
    "생성할 섹션",
    list(section_options.keys()),
    default=["2.5.1 제품 개발 근거"],
)
selected_sections = [section_options[label] for label in selected_section_labels]

# 데이터 소스
st.sidebar.header("데이터 소스")
use_clinical = st.sidebar.checkbox("임상시험 데이터 (XML)", value=True, disabled=True)
use_safety = st.sidebar.checkbox("안전성 보고서 (XML)", value=True)

# 생성 모드
st.sidebar.header("생성 모드")
mode = st.sidebar.radio(
    "모드 선택",
    ["오프라인 (로컬 템플릿)", "Bedrock Claude (API 호출)"],
    index=0,
    help="오프라인: Bedrock 없이 로컬에서 테스트\nBedrock: 실제 Claude API 호출",
)

# 모델 선택 (Bedrock 모드일 때만 표시)
selected_model = DEFAULT_MODEL
if mode == "Bedrock Claude (API 호출)":
    selected_model = st.sidebar.selectbox(
        "Claude 모델",
        list(AVAILABLE_MODELS.keys()),
        index=0,
        help="Sonnet 4.6: 빠르고 비용 효율적\nOpus 4.6: 최고 품질, 더 상세한 문서 생성",
    )

st.sidebar.divider()

# 추가 지시사항
additional_instructions = st.sidebar.text_area(
    "추가 지시사항 (선택)",
    placeholder="예: 안전성 데이터를 더 자세히 기술해주세요.",
    height=100,
)

# --- 메인 영역 ---
col_info, col_action = st.columns([2, 1])

# 데이터 확인 패널
with col_info:
    st.subheader("임상시험 데이터 요약")

    study = load_study_info()
    if study:
        info_col1, info_col2 = st.columns(2)
        with info_col1:
            st.metric("Study ID", study["study_id"])
            st.metric("Phase", study["phase"])
            st.metric("무작위배정", f"{study['total_randomized']}명")
        with info_col2:
            st.metric("의약품", study["drug_name"])
            st.metric("적응증", study["indication"])
            st.metric("1차 평가변수 p-value", study["p_value"])

        with st.expander("상세 데이터 보기"):
            tab1, tab2 = st.tabs(["유효성", "안전성"])
            with tab1:
                st.markdown(f"""
**1차 평가변수**: {study['primary_endpoint_name']}
- 시험군 변화량: **{study['test_change']} mmHg**
- 대조군 변화량: **{study['control_change']} mmHg**
- 군간 차이: **{study['between_group_diff']} mmHg** (95% CI: {study['ci95_lower']} ~ {study['ci95_upper']})
- p-value: **{study['p_value']}**
                """)
            with tab2:
                st.markdown(f"""
- 시험군 이상반응 발현율: **{study['safety_test_ae_rate']}%**
- 대조군 이상반응 발현율: **{study['safety_ctrl_ae_rate']}%**
- 중대한 이상반응 (시험군): **{study['safety_test_sae_rate']}%**
- 사망: **0건**
                """)
                if study.get("common_adverse_events"):
                    st.markdown("**흔한 이상반응:**")
                    for ae in study["common_adverse_events"][:5]:
                        st.markdown(f"  - {ae['name']}: 시험군 {ae['test_pct']}% / 대조군 {ae['control_pct']}%")
    else:
        st.error("임상시험 데이터 파일을 찾을 수 없습니다.")

# 생성 액션 패널
with col_action:
    st.subheader("문서 생성")

    if not selected_sections:
        st.warning("좌측 사이드바에서 생성할 섹션을 선택하세요.")
    else:
        st.info(f"선택된 섹션: {len(selected_sections)}개")
        for label in selected_section_labels:
            st.markdown(f"- {label}")

        if st.button("문서 생성 시작", type="primary", use_container_width=True):
            st.session_state.generating = True
            st.session_state.generated_sections = {}

st.divider()

# --- 문서 생성 처리 ---
if st.session_state.generating:
    st.subheader("생성 진행 상황")

    progress_bar = st.progress(0)
    status_text = st.empty()

    for i, section in enumerate(selected_sections):
        section_label = [k for k, v in section_options.items() if v == section][0]
        status_text.text(f"생성 중: {section_label}...")

        if mode == "오프라인 (로컬 템플릿)":
            result = generate_section_offline(
                section=section,
                clinical_xml_path=str(CLINICAL_XML),
                safety_xml_path=str(SAFETY_XML) if use_safety else None,
            )
        else:
            # Bedrock 모드 - 실제 API 호출
            try:
                from ctd_generator import generate_section
                result = generate_section(
                    section=section,
                    clinical_xml_path=str(CLINICAL_XML),
                    safety_xml_path=str(SAFETY_XML) if use_safety else None,
                    model_name=selected_model,
                )
            except Exception as e:
                st.error(f"Bedrock 호출 실패: {e}")
                result = generate_section_offline(
                    section=section,
                    clinical_xml_path=str(CLINICAL_XML),
                    safety_xml_path=str(SAFETY_XML) if use_safety else None,
                )
                result["mode"] = "offline (fallback)"

        st.session_state.generated_sections[section] = result
        progress_bar.progress((i + 1) / len(selected_sections))

    status_text.text("생성 완료!")
    st.session_state.generating = False
    st.rerun()

# --- 생성 결과 표시 ---
if st.session_state.generated_sections:
    st.subheader("생성된 문서")

    # 탭으로 섹션별 표시
    section_tabs = st.tabs(
        [f"Section {s}" for s in st.session_state.generated_sections.keys()]
    )

    full_document = ""
    total_reviews = 0

    for tab, (section, result) in zip(
        section_tabs, st.session_state.generated_sections.items()
    ):
        with tab:
            # 메타 정보
            meta_col1, meta_col2, meta_col3 = st.columns(3)
            with meta_col1:
                st.metric("Study ID", result.get("study_id", "N/A"))
            with meta_col2:
                st.metric("[검토 필요] 항목", result.get("review_items", 0))
            with meta_col3:
                st.metric("생성 모드", result.get("mode", "online"))

            # 문서 내용
            st.markdown(result["content"])

            total_reviews += result.get("review_items", 0)
            full_document += result["content"] + "\n\n---\n\n"

    st.divider()

    # 전체 문서 요약 및 다운로드
    st.subheader("문서 요약 및 내보내기")

    summary_col1, summary_col2, summary_col3 = st.columns(3)
    with summary_col1:
        st.metric("생성 섹션 수", len(st.session_state.generated_sections))
    with summary_col2:
        st.metric("총 [검토 필요] 항목", total_reviews)
    with summary_col3:
        st.metric("생성일", str(datetime.date.today()))

    # 헤더 추가
    header = f"""# Module 2.5 임상 개요 (Clinical Overview)

**의약품명**: OO-Cardio 정 (아믈로디핀베실산염/로사르탄칼륨 복합정)
**Study ID**: OO-2024-001
**생성일**: {datetime.date.today()}
**생성 모드**: {mode}

---

"""
    full_document = header + full_document

    # 다운로드 버튼
    dl_col1, dl_col2 = st.columns(2)
    with dl_col1:
        st.download_button(
            "Markdown 다운로드",
            full_document,
            file_name=f"CTD_Module_2_5_Draft_{datetime.date.today()}.md",
            mime="text/markdown",
            use_container_width=True,
        )
    with dl_col2:
        st.download_button(
            "텍스트 다운로드",
            full_document,
            file_name=f"CTD_Module_2_5_Draft_{datetime.date.today()}.txt",
            mime="text/plain",
            use_container_width=True,
        )

    # Quick Research 연동 안내
    with st.expander("Amazon Quick 연동 안내"):
        st.markdown("""
### Amazon Quick Research 연동

생성된 초안을 Amazon Quick에서 추가 보강할 수 있습니다:

1. **Quick Spaces**에 임상시험 보고서 PDF 업로드
2. **Quick Research**에서 다음과 같이 요청:
   - "OO-2024-001 임상시험 결과를 요약한 보고서를 작성해줘"
   - "고혈압 복합제 임상시험의 최신 동향을 조사해줘"
3. **Chat Agent**에서 생성된 초안에 대해 질의:
   - "2.5.5 안전성 개요에서 SAE 사례를 더 자세히 기술해줘"
   - "하위군 분석 결과를 표로 정리해줘"

### Quick Automate 연동

문서 생성 워크플로우를 자동화할 수 있습니다:
1. S3에 새로운 XML 데이터 업로드 시 자동 트리거
2. 초안 생성 → 검토자 알림 → 승인 워크플로우
        """)
