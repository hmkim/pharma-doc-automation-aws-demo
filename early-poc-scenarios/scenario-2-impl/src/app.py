"""
시나리오 2: 연구 데이터 XML 자동 구조화 파이프라인 - Streamlit UI
Upstage OCR + Amazon Bedrock Claude + XSD Validation
"""

import os
import sys
from pathlib import Path

import streamlit as st

sys.path.insert(0, str(Path(__file__).parent))
from pipeline import process_document
from structurer import AVAILABLE_MODELS, DEFAULT_MODEL
from s3_storage import (
    is_s3_available,
    upload_input_document,
    upload_xml_result,
    S3_BUCKET,
)

# --- 설정 ---
PROJECT_ROOT = Path(__file__).parent.parent
INPUT_DIR = PROJECT_ROOT / "data" / "input"
SCHEMA_DIR = PROJECT_ROOT / "schemas"

SAMPLE_FILES = {
    "임상시험 결과보고서 (PDF, 한글)": "clinical_trial_report_01.pdf",
    "연구 노트 (PDF, 한/영 혼합)": "research_note_01.pdf",
    "품질검사 성적서 (XLSX, 한글)": "quality_test_01.xlsx",
    "안전성 보고서 (DOCX, 영문)": "safety_report_01.docx",
}

SCHEMA_OPTIONS = {
    "자동 감지": None,
    "임상시험 결과보고서": "clinical_trial_report",
    "연구 노트": "research_note",
    "품질검사 성적서": "quality_test",
    "안전성 보고서": "safety_report",
}

# --- 페이지 설정 ---
st.set_page_config(
    page_title="OO제약 - 연구 데이터 XML 구조화",
    page_icon="🔬",
    layout="wide",
)

# --- 세션 상태 초기화 ---
if "result" not in st.session_state:
    st.session_state.result = None
if "processing" not in st.session_state:
    st.session_state.processing = False
if "s3_available" not in st.session_state:
    st.session_state.s3_available = is_s3_available()

# --- 헤더 ---
st.title("연구 데이터 XML 자동 구조화 파이프라인")
st.caption("OO제약 | Upstage OCR + Amazon Bedrock Claude + XSD Validation")

# --- 사이드바 ---
st.sidebar.header("처리 설정")

mode = st.sidebar.radio(
    "처리 모드",
    ["오프라인 (로컬 템플릿)", "Bedrock Claude (API 호출)"],
    index=0,
    help="오프라인: Bedrock 없이 즉시 변환\nBedrock: 실제 Claude API로 XML 생성",
)

selected_model = DEFAULT_MODEL
if mode == "Bedrock Claude (API 호출)":
    selected_model = st.sidebar.selectbox(
        "Claude 모델",
        list(AVAILABLE_MODELS.keys()),
        index=0,
        help="Sonnet 4.6: 빠르고 비용 효율적\nOpus 4.6: 최고 품질",
    )

st.sidebar.divider()

schema_label = st.sidebar.selectbox("XSD 스키마", list(SCHEMA_OPTIONS.keys()))
schema_override = SCHEMA_OPTIONS[schema_label]

# --- S3 상태 표시 ---
st.sidebar.divider()
st.sidebar.header("S3 스토리지")
if st.session_state.s3_available:
    st.sidebar.success(f"연결됨: `{S3_BUCKET}`")
    s3_upload_enabled = st.sidebar.checkbox("결과를 S3에 자동 업로드", value=True)
else:
    st.sidebar.warning(f"S3 미연결 (`{S3_BUCKET}`)")
    st.sidebar.caption("버킷 생성 후 자동 연결됩니다.")
    s3_upload_enabled = False

st.sidebar.divider()
st.sidebar.header("샘플 파일")
sample_label = st.sidebar.radio("테스트 문서 선택", list(SAMPLE_FILES.keys()))

# --- 메인 영역 ---
col_input, col_status = st.columns([1, 1])

with col_input:
    st.subheader("입력 문서")

    tab_sample, tab_upload = st.tabs(["샘플 파일", "파일 업로드"])

    with tab_sample:
        sample_file = SAMPLE_FILES[sample_label]
        sample_path = INPUT_DIR / sample_file
        st.info(f"선택됨: **{sample_label}**\n\n`{sample_file}`")

        # 샘플 파일 다운로드 버튼
        if sample_path.exists():
            with open(sample_path, "rb") as f:
                file_bytes = f.read()
            st.download_button(
                f"📥 {sample_file} 다운로드",
                data=file_bytes,
                file_name=sample_file,
                mime="application/octet-stream",
                use_container_width=True,
                key=f"dl_{sample_file}",
            )

        if st.button("변환 시작", type="primary", use_container_width=True, key="btn_sample"):
            st.session_state.processing = True
            st.session_state.result = None
            st.session_state.input_path = str(sample_path)

    with tab_upload:
        uploaded = st.file_uploader(
            "PDF, DOCX, XLSX 파일을 업로드하세요",
            type=["pdf", "docx", "xlsx"],
        )
        if uploaded:
            tmp_dir = PROJECT_ROOT / "data" / "tmp"
            tmp_dir.mkdir(parents=True, exist_ok=True)
            tmp_path = tmp_dir / uploaded.name
            with open(tmp_path, "wb") as f:
                f.write(uploaded.getbuffer())
            st.success(f"업로드됨: {uploaded.name} ({uploaded.size:,} bytes)")

            # S3 업로드
            if s3_upload_enabled:
                s3_result = upload_input_document(str(tmp_path))
                if s3_result["success"]:
                    st.info(f"S3 업로드 완료: `{s3_result['s3_uri']}`")
                else:
                    st.warning(f"S3 업로드 실패: {s3_result['error']}")

            if st.button("변환 시작", type="primary", use_container_width=True, key="btn_upload"):
                st.session_state.processing = True
                st.session_state.result = None
                st.session_state.input_path = str(tmp_path)

    # 전체 샘플 파일 다운로드 섹션
    with st.expander("모든 샘플 파일 다운로드"):
        for label, fname in SAMPLE_FILES.items():
            fpath = INPUT_DIR / fname
            if fpath.exists():
                with open(fpath, "rb") as f:
                    data = f.read()
                file_size = len(data)
                col_a, col_b = st.columns([3, 1])
                with col_a:
                    st.caption(f"**{label}** ({file_size:,} bytes)")
                with col_b:
                    st.download_button(
                        "📥 다운로드",
                        data=data,
                        file_name=fname,
                        mime="application/octet-stream",
                        key=f"dl_all_{fname}",
                    )

with col_status:
    st.subheader("처리 상태")

    if st.session_state.processing:
        input_path = st.session_state.get("input_path", "")
        pipeline_mode = "offline" if "오프라인" in mode else "bedrock"

        step_placeholders = {}
        step_names = {
            "classify": "1. 문서 분류",
            "parse": "2. OCR / 파싱",
            "structure": "3. XML 구조화 (Claude)",
            "validate": "4. XSD 검증",
        }

        for key, label in step_names.items():
            step_placeholders[key] = st.empty()
            step_placeholders[key].markdown(f"⏳ {label} — 대기")

        # S3 업로드 단계 placeholder
        if s3_upload_enabled:
            step_placeholders["s3_upload"] = st.empty()
            step_placeholders["s3_upload"].markdown("⏳ 5. S3 업로드 — 대기")

        with st.spinner("파이프라인 실행 중..."):
            result = process_document(
                input_path,
                schema_override=schema_override,
                mode=pipeline_mode,
                model_name=selected_model if pipeline_mode == "bedrock" else None,
            )

        for step in result["steps"]:
            key = step["step"]
            label = step_names.get(key, key)
            duration = step.get("duration_ms", 0)
            detail = step.get("detail", step.get("error", ""))
            if step["status"] == "success":
                step_placeholders[key].markdown(f"✅ {label} — {duration}ms\n\n`{detail}`")
            elif step["status"] == "warning":
                step_placeholders[key].markdown(f"⚠️ {label} — {duration}ms\n\n`{detail}`")
            else:
                step_placeholders[key].markdown(f"❌ {label} — 실패\n\n`{detail}`")

        # 아직 표시 안 된 단계는 스킵으로
        completed_steps = {s["step"] for s in result["steps"]}
        for key, label in step_names.items():
            if key not in completed_steps:
                step_placeholders[key].markdown(f"⏭️ {label} — 건너뜀")

        # S3 업로드 실행
        if s3_upload_enabled and result.get("xml_content"):
            stem = Path(result["file_path"]).stem
            s3_res = upload_xml_result(result["xml_content"], f"{stem}.xml")
            if s3_res["success"]:
                step_placeholders["s3_upload"].markdown(
                    f"✅ 5. S3 업로드 — 완료\n\n`{s3_res['s3_uri']}`"
                )
                result["s3_output"] = s3_res
            else:
                step_placeholders["s3_upload"].markdown(
                    f"⚠️ 5. S3 업로드 — 실패\n\n`{s3_res['error']}`"
                )
        elif s3_upload_enabled:
            step_placeholders["s3_upload"].markdown("⏭️ 5. S3 업로드 — XML 없음, 건너뜀")

        st.session_state.result = result
        st.session_state.processing = False

    elif st.session_state.result:
        result = st.session_state.result
        step_names = {
            "classify": "1. 문서 분류",
            "parse": "2. OCR / 파싱",
            "structure": "3. XML 구조화 (Claude)",
            "validate": "4. XSD 검증",
        }
        for step in result["steps"]:
            key = step["step"]
            label = step_names.get(key, key)
            duration = step.get("duration_ms", 0)
            detail = step.get("detail", step.get("error", ""))
            if step["status"] == "success":
                st.markdown(f"✅ {label} — {duration}ms\n\n`{detail}`")
            elif step["status"] == "warning":
                st.markdown(f"⚠️ {label} — {duration}ms\n\n`{detail}`")
            else:
                st.markdown(f"❌ {label} — 실패\n\n`{detail}`")

        # S3 결과 표시
        if result.get("s3_output"):
            st.markdown(f"✅ 5. S3 업로드 — 완료\n\n`{result['s3_output']['s3_uri']}`")
    else:
        st.markdown("좌측에서 문서를 선택하고 **변환 시작** 버튼을 누르세요.")

st.divider()

# --- 결과 영역 ---
if st.session_state.result:
    result = st.session_state.result

    # 요약 메트릭
    m1, m2, m3, m4 = st.columns(4)
    with m1:
        cat = result["classification"]["document_category"] if result["classification"] else "N/A"
        st.metric("문서 유형", cat.replace("_", " ").title())
    with m2:
        lang = result["classification"]["language"] if result["classification"] else "N/A"
        st.metric("언어", lang)
    with m3:
        valid = result["validation"]["is_valid"] if result["validation"] else False
        st.metric("XSD 검증", "통과" if valid else "실패")
    with m4:
        total_ms = sum(s.get("duration_ms", 0) for s in result["steps"])
        st.metric("총 처리 시간", f"{total_ms}ms")

    st.divider()

    # 탭별 상세 결과
    tab_xml, tab_parsed, tab_validation = st.tabs(
        ["XML 결과", "파싱 중간 결과", "검증 상세"]
    )

    with tab_xml:
        if result["xml_content"]:
            st.code(result["xml_content"], language="xml")

            col_dl1, col_dl2, col_dl3 = st.columns(3)
            with col_dl1:
                stem = Path(result["file_path"]).stem
                st.download_button(
                    "📥 XML 다운로드",
                    result["xml_content"],
                    file_name=f"{stem}.xml",
                    mime="application/xml",
                    use_container_width=True,
                )
            with col_dl2:
                if result.get("xml_output_path"):
                    st.caption(f"로컬: `{result['xml_output_path']}`")
            with col_dl3:
                if result.get("s3_output"):
                    st.caption(f"S3: `{result['s3_output']['s3_uri']}`")
        else:
            st.warning("XML이 생성되지 않았습니다.")

    with tab_parsed:
        if result["parsed"]:
            import json
            st.json(result["parsed"])
        else:
            st.warning("파싱 결과가 없습니다.")

    with tab_validation:
        if result["validation"]:
            v = result["validation"]
            if v["is_valid"]:
                st.success(f"XSD 검증 통과 — 오류 0건")
            else:
                st.error(f"XSD 검증 실패 — 오류 {v['error_count']}건")
                for i, err in enumerate(v["errors"], 1):
                    st.markdown(f"**{i}.** `{err.get('path', '')}` — {err['message']}")

            # 사용된 스키마 표시
            if result["classification"]:
                xsd_path = result["classification"]["schema_file"]
                with st.expander("사용된 XSD 스키마 보기"):
                    try:
                        with open(xsd_path, encoding="utf-8") as f:
                            st.code(f.read(), language="xml")
                    except FileNotFoundError:
                        st.warning(f"스키마 파일을 찾을 수 없습니다: {xsd_path}")
        else:
            st.warning("검증 결과가 없습니다.")
