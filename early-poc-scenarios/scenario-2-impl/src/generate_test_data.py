"""
테스트 데이터 생성기
4종 합성 문서 + 대응 parsed JSON 생성
"""

import json
import os
from pathlib import Path

# --- 경로 설정 ---
PROJECT_ROOT = Path(__file__).parent.parent
INPUT_DIR = PROJECT_ROOT / "data" / "input"
PARSED_DIR = PROJECT_ROOT / "data" / "parsed"

INPUT_DIR.mkdir(parents=True, exist_ok=True)
PARSED_DIR.mkdir(parents=True, exist_ok=True)

KOREAN_FONT_REGULAR = "/usr/share/fonts/google-noto-cjk/NotoSansCJK-Regular.ttc"
KOREAN_FONT_BOLD = "/usr/share/fonts/google-noto-cjk/NotoSansCJK-Bold.ttc"


# ============================================================
# 1. Clinical Trial Report PDF (한글) - fpdf2
# ============================================================
def generate_clinical_trial_pdf():
    from fpdf import FPDF
    from fpdf.enums import XPos, YPos

    pdf = FPDF()
    pdf.add_font("NotoKR", "", KOREAN_FONT_REGULAR)
    pdf.add_font("NotoKR", "B", KOREAN_FONT_BOLD)
    pdf.set_auto_page_break(auto=True, margin=20)

    # --- 표지 ---
    pdf.add_page()
    pdf.ln(40)
    pdf.set_font("NotoKR", "B", 22)
    pdf.cell(0, 12, "임상시험 결과보고서", new_x=XPos.LMARGIN, new_y=YPos.NEXT, align="C")
    pdf.ln(8)
    pdf.set_font("NotoKR", "", 12)
    pdf.cell(0, 8, "Study ID: OO-LAB-2024-002", new_x=XPos.LMARGIN, new_y=YPos.NEXT, align="C")
    pdf.ln(4)
    pdf.set_font("NotoKR", "", 10)
    pdf.multi_cell(0, 7, (
        "OO-Gastro 정 (레바미피드/에소메프라졸 복합제)의\n"
        "미란성 위염 환자에서의 유효성 및 안전성 평가를 위한\n"
        "다기관, 무작위배정, 이중눈가림, 제3상 임상시험"
    ), align="C")
    pdf.ln(8)
    info_lines = [
        "의뢰자: OO제약 주식회사",
        "시험책임자: 홍길동 (OO대학교병원 소화기내과)",
        "시험기간: 2024-01-15 ~ 2024-12-20",
        "보고일: 2025-02-15",
    ]
    for line in info_lines:
        pdf.cell(0, 7, line, new_x=XPos.LMARGIN, new_y=YPos.NEXT, align="C")

    # --- 1. 시험 개요 ---
    pdf.add_page()
    pdf.set_font("NotoKR", "B", 14)
    pdf.cell(0, 10, "1. 시험 개요", new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.set_font("NotoKR", "", 10)
    pdf.multi_cell(0, 6, (
        "본 임상시험은 OO-Gastro 정(레바미피드 100mg/에소메프라졸 20mg 복합제)의 "
        "미란성 위염 환자에서의 유효성 및 안전성을 평가하기 위해 설계된 다기관, 무작위배정, "
        "이중눈가림, 활성 대조, 제3상 임상시험이다. 총 8개 기관에서 시험이 수행되었으며, "
        "에소메프라졸 20mg 단독 투여를 활성 대조약으로 설정하였다. "
        "1차 유효성 평가변수는 8주 시점의 내시경적 치유율이며, "
        "2차 평가변수로 위장 증상 개선도(GSRS 점수 변화량) 및 점막 재생 등급을 평가하였다."
    ))
    pdf.ln(6)

    # --- 2. 피험자 현황 ---
    pdf.set_font("NotoKR", "B", 14)
    pdf.cell(0, 10, "2. 피험자 현황", new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.set_font("NotoKR", "", 9)

    subj_data = [
        ["항목", "시험군(OO-Gastro)", "대조군(에소메프라졸)", "합계"],
        ["스크리닝", "152", "151", "303"],
        ["무작위배정", "130", "130", "260"],
        ["시험 완료", "121", "123", "244"],
        ["중도탈락", "9", "7", "16"],
        ["  - 이상반응", "3", "2", "5"],
        ["  - 동의 철회", "3", "3", "6"],
        ["  - 추적 실패", "2", "1", "3"],
        ["  - 기타", "1", "1", "2"],
    ]
    _draw_table(pdf, subj_data, col_widths=[45, 40, 45, 30], header_color=(46, 80, 144))

    # 인구통계
    pdf.ln(6)
    pdf.set_font("NotoKR", "B", 12)
    pdf.cell(0, 8, "2.1 인구통계학적 특성", new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.set_font("NotoKR", "", 9)

    demo_data = [
        ["특성", "시험군 (N=130)", "대조군 (N=130)", "p-value"],
        ["평균 연령 (세)", "52.3 ± 11.8", "51.7 ± 12.1", "0.689"],
        ["남성 / 여성", "72(55.4%) / 58(44.6%)", "69(53.1%) / 61(46.9%)", "0.715"],
        ["평균 BMI (kg/m²)", "24.1 ± 3.0", "24.4 ± 2.9", "0.421"],
        ["H. pylori 양성률", "42 (32.3%)", "45 (34.6%)", "0.694"],
        ["평균 이환기간 (개월)", "18.5 ± 14.2", "17.8 ± 13.6", "0.698"],
    ]
    _draw_table(pdf, demo_data, col_widths=[40, 42, 42, 28], header_color=(46, 80, 144))

    # --- 3. 유효성 결과 ---
    pdf.ln(6)
    pdf.set_font("NotoKR", "B", 14)
    pdf.cell(0, 10, "3. 유효성 결과", new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.set_font("NotoKR", "B", 12)
    pdf.cell(0, 8, "3.1 1차 유효성 평가변수: 8주 시점 내시경적 치유율", new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.set_font("NotoKR", "", 8)

    eff_data = [
        ["평가변수", "시험군", "대조군", "군간 차이(95% CI)", "p-value"],
        ["내시경적 치유율(8주)", "89.2%(107/120)", "76.7%(92/120)", "12.5%(3.8~21.2%)", "0.0042"],
        ["GSRS 총점 변화량", "-8.4 ± 4.2", "-5.9 ± 4.5", "-2.5(-3.6~-1.4)", "< 0.0001"],
        ["점막재생등급(Gr1-2)", "82.5%(99/120)", "68.3%(82/120)", "14.2%(4.1~24.3%)", "0.0061"],
    ]
    _draw_table(pdf, eff_data, col_widths=[36, 30, 30, 36, 25], header_color=(46, 80, 144))

    pdf.ln(4)
    pdf.set_font("NotoKR", "", 10)
    pdf.multi_cell(0, 6, (
        "시험군(OO-Gastro)은 대조군(에소메프라졸 단독) 대비 8주 시점에서 통계적으로 유의하게 "
        "높은 내시경적 치유율을 보였다 (89.2% vs 76.7%, p=0.0042). "
        "GSRS 총점 변화량에서도 시험군이 대조군 대비 유의한 개선을 보였으며 (p < 0.0001), "
        "점막 재생 등급 Grade 1-2 비율에서도 유의한 차이가 확인되었다."
    ))

    # --- 4. 안전성 결과 ---
    pdf.ln(6)
    pdf.set_font("NotoKR", "B", 14)
    pdf.cell(0, 10, "4. 안전성 결과", new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.set_font("NotoKR", "", 9)

    ae_data = [
        ["이상반응", "시험군 n(%)", "대조군 n(%)", "비고"],
        ["전체 이상반응 발현", "41 (31.5%)", "35 (26.9%)", ""],
        ["약물 관련 이상반응", "24 (18.5%)", "19 (14.6%)", ""],
        ["두통", "8 (6.2%)", "7 (5.4%)", "경증"],
        ["설사", "6 (4.6%)", "4 (3.1%)", "경증-중등도"],
        ["복부팽만감", "5 (3.8%)", "3 (2.3%)", "경증"],
        ["오심", "4 (3.1%)", "3 (2.3%)", "경증"],
        ["변비", "3 (2.3%)", "4 (3.1%)", "경증"],
        ["피로", "2 (1.5%)", "2 (1.5%)", "경증"],
        ["중대한 이상반응", "2 (1.5%)", "1 (0.8%)", ""],
    ]
    _draw_table(pdf, ae_data, col_widths=[40, 35, 35, 30], header_color=(192, 48, 48))

    # --- 5. 결론 ---
    pdf.ln(6)
    pdf.set_font("NotoKR", "B", 14)
    pdf.cell(0, 10, "5. 결론", new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.set_font("NotoKR", "", 10)
    pdf.multi_cell(0, 6, (
        "OO-Gastro 정(레바미피드/에소메프라졸 복합제)은 미란성 위염 환자에서 에소메프라졸 단독 대비 "
        "내시경적 치유율 및 위장 증상 개선도에서 통계적으로 유의하게 우월한 유효성을 보였다. "
        "안전성 프로파일은 두 군 간 유사하였으며, 새로운 안전성 우려는 관찰되지 않았다. "
        "이상의 결과는 OO-Gastro 정의 미란성 위염 치료제로서의 유익성-위해성 균형이 긍정적임을 지지한다."
    ))

    output_path = str(INPUT_DIR / "clinical_trial_report_01.pdf")
    pdf.output(output_path)
    print(f"  Created: {output_path}")
    return output_path


def _draw_table(pdf, data, col_widths, header_color=(46, 80, 144)):
    """fpdf2로 테이블 그리기 헬퍼"""
    line_height = 7

    # 헤더
    pdf.set_font("NotoKR", "B", 9)
    pdf.set_fill_color(*header_color)
    pdf.set_text_color(255, 255, 255)
    for j, cell_text in enumerate(data[0]):
        pdf.cell(col_widths[j], line_height, cell_text, border=1, fill=True, align="C")
    pdf.ln(line_height)

    # 데이터 행
    pdf.set_font("NotoKR", "", 9)
    pdf.set_text_color(0, 0, 0)
    for i, row in enumerate(data[1:]):
        fill = (i % 2 == 1)
        if fill:
            pdf.set_fill_color(240, 244, 250)
        for j, cell_text in enumerate(row):
            align = "L" if j == 0 else "C"
            pdf.cell(col_widths[j], line_height, cell_text, border=1, fill=fill, align=align)
        pdf.ln(line_height)


def generate_clinical_trial_parsed_json():
    """Clinical trial report의 Upstage 파싱 결과 JSON 생성"""
    parsed = {
        "source": "upstage",
        "file_name": "clinical_trial_report_01.pdf",
        "pages": [
            {
                "page_number": 1,
                "elements": [
                    {"type": "text", "content": "임상시험 결과보고서"},
                    {"type": "text", "content": "Study ID: OO-LAB-2024-002"},
                    {"type": "text", "content": "OO-Gastro 정 (레바미피드/에소메프라졸 복합제)의 미란성 위염 환자에서의 유효성 및 안전성 평가를 위한 다기관, 무작위배정, 이중눈가림, 제3상 임상시험"},
                    {"type": "text", "content": "의뢰자: OO제약 주식회사"},
                    {"type": "text", "content": "시험책임자: 홍길동 (OO대학교병원 소화기내과)"},
                    {"type": "text", "content": "시험기간: 2024-01-15 ~ 2024-12-20"},
                    {"type": "text", "content": "보고일: 2025-02-15"},
                ]
            },
            {
                "page_number": 2,
                "elements": [
                    {"type": "text", "content": "1. 시험 개요"},
                    {"type": "text", "content": "본 임상시험은 OO-Gastro 정(레바미피드 100mg/에소메프라졸 20mg 복합제)의 미란성 위염 환자에서의 유효성 및 안전성을 평가하기 위해 설계된 다기관, 무작위배정, 이중눈가림, 활성 대조, 제3상 임상시험이다. 총 8개 기관에서 시험이 수행되었으며, 에소메프라졸 20mg 단독 투여를 활성 대조약으로 설정하였다. 1차 유효성 평가변수는 8주 시점의 내시경적 치유율이며, 2차 평가변수로 위장 증상 개선도(GSRS 점수 변화량) 및 점막 재생 등급을 평가하였다."},
                    {"type": "text", "content": "2. 피험자 현황"},
                    {"type": "table", "content": "항목 | 시험군(OO-Gastro) | 대조군(에소메프라졸) | 합계\n스크리닝 | 152 | 151 | 303\n무작위배정 | 130 | 130 | 260\n시험 완료 | 121 | 123 | 244\n중도탈락 | 9 | 7 | 16\n  - 이상반응 | 3 | 2 | 5\n  - 동의 철회 | 3 | 3 | 6\n  - 추적 실패 | 2 | 1 | 3\n  - 기타 | 1 | 1 | 2"},
                    {"type": "text", "content": "2.1 인구통계학적 특성"},
                    {"type": "table", "content": "특성 | 시험군 (N=130) | 대조군 (N=130) | p-value\n평균 연령 (세) | 52.3 ± 11.8 | 51.7 ± 12.1 | 0.689\n남성 / 여성 | 72 (55.4%) / 58 (44.6%) | 69 (53.1%) / 61 (46.9%) | 0.715\n평균 BMI (kg/m²) | 24.1 ± 3.0 | 24.4 ± 2.9 | 0.421\nH. pylori 양성률 | 42 (32.3%) | 45 (34.6%) | 0.694\n평균 이환기간 (개월) | 18.5 ± 14.2 | 17.8 ± 13.6 | 0.698"},
                ]
            },
            {
                "page_number": 3,
                "elements": [
                    {"type": "text", "content": "3. 유효성 결과"},
                    {"type": "text", "content": "3.1 1차 유효성 평가변수: 8주 시점 내시경적 치유율"},
                    {"type": "table", "content": "평가변수 | 시험군 | 대조군 | 군간 차이 (95% CI) | p-value\n내시경적 치유율(8주) | 89.2% (107/120) | 76.7% (92/120) | 12.5% (3.8~21.2%) | 0.0042\nGSRS 총점 변화량 | -8.4 ± 4.2 | -5.9 ± 4.5 | -2.5 (-3.6~-1.4) | < 0.0001\n점막 재생 등급(Grade 1-2) | 82.5% (99/120) | 68.3% (82/120) | 14.2% (4.1~24.3%) | 0.0061"},
                    {"type": "text", "content": "시험군(OO-Gastro)은 대조군(에소메프라졸 단독) 대비 8주 시점에서 통계적으로 유의하게 높은 내시경적 치유율을 보였다 (89.2% vs 76.7%, p=0.0042). GSRS 총점 변화량에서도 시험군이 대조군 대비 유의한 개선을 보였으며 (p < 0.0001), 점막 재생 등급 Grade 1-2 비율에서도 유의한 차이가 확인되었다."},
                ]
            },
            {
                "page_number": 4,
                "elements": [
                    {"type": "text", "content": "4. 안전성 결과"},
                    {"type": "table", "content": "이상반응 | 시험군 n (%) | 대조군 n (%) | 비고\n전체 이상반응 발현 | 41 (31.5%) | 35 (26.9%) |\n약물 관련 이상반응 | 24 (18.5%) | 19 (14.6%) |\n두통 | 8 (6.2%) | 7 (5.4%) | 경증\n설사 | 6 (4.6%) | 4 (3.1%) | 경증-중등도\n복부팽만감 | 5 (3.8%) | 3 (2.3%) | 경증\n오심 | 4 (3.1%) | 3 (2.3%) | 경증\n변비 | 3 (2.3%) | 4 (3.1%) | 경증\n피로 | 2 (1.5%) | 2 (1.5%) | 경증\n중대한 이상반응 | 2 (1.5%) | 1 (0.8%) |"},
                    {"type": "text", "content": "5. 결론"},
                    {"type": "text", "content": "OO-Gastro 정(레바미피드/에소메프라졸 복합제)은 미란성 위염 환자에서 에소메프라졸 단독 대비 내시경적 치유율 및 위장 증상 개선도에서 통계적으로 유의하게 우월한 유효성을 보였다. 안전성 프로파일은 두 군 간 유사하였으며, 새로운 안전성 우려는 관찰되지 않았다. 이상의 결과는 OO-Gastro 정의 미란성 위염 치료제로서의 유익성-위해성 균형이 긍정적임을 지지한다."},
                ]
            }
        ],
        "full_text": (
            "임상시험 결과보고서\n"
            "Study ID: OO-LAB-2024-002\n"
            "OO-Gastro 정 (레바미피드/에소메프라졸 복합제)의 미란성 위염 환자에서의 유효성 및 안전성 평가를 위한 다기관, 무작위배정, 이중눈가림, 제3상 임상시험\n"
            "의뢰자: OO제약 주식회사\n"
            "시험책임자: 홍길동 (OO대학교병원 소화기내과)\n"
            "시험기간: 2024-01-15 ~ 2024-12-20\n"
            "보고일: 2025-02-15\n\n"
            "1. 시험 개요\n"
            "본 임상시험은 OO-Gastro 정(레바미피드 100mg/에소메프라졸 20mg 복합제)의 미란성 위염 환자에서의 유효성 및 안전성을 평가하기 위해 설계된 다기관, 무작위배정, 이중눈가림, 활성 대조, 제3상 임상시험이다. 총 8개 기관에서 시험이 수행되었으며, 에소메프라졸 20mg 단독 투여를 활성 대조약으로 설정하였다.\n\n"
            "2. 피험자 현황\n"
            "스크리닝: 303명, 무작위배정: 260명 (시험군 130, 대조군 130)\n"
            "시험 완료: 244명, 중도탈락: 16명\n"
            "평균 연령: 시험군 52.3±11.8세, 대조군 51.7±12.1세\n"
            "남성 비율: 시험군 55.4%, 대조군 53.1%\n\n"
            "3. 유효성 결과\n"
            "1차 평가변수 - 8주 내시경적 치유율: 시험군 89.2%, 대조군 76.7% (p=0.0042)\n"
            "GSRS 총점 변화량: 시험군 -8.4±4.2, 대조군 -5.9±4.5 (p<0.0001)\n"
            "점막 재생 등급 Grade 1-2: 시험군 82.5%, 대조군 68.3% (p=0.0061)\n\n"
            "4. 안전성 결과\n"
            "전체 이상반응: 시험군 31.5%, 대조군 26.9%\n"
            "약물 관련 이상반응: 시험군 18.5%, 대조군 14.6%\n"
            "흔한 이상반응: 두통(6.2%/5.4%), 설사(4.6%/3.1%), 복부팽만감(3.8%/2.3%)\n"
            "중대한 이상반응: 시험군 2건(1.5%), 대조군 1건(0.8%)\n\n"
            "5. 결론\n"
            "OO-Gastro 정은 미란성 위염 환자에서 에소메프라졸 단독 대비 유의하게 우월한 유효성을 보였으며, 안전성 프로파일은 양호하였다."
        ),
        "tables": [
            {
                "page": 2,
                "title": "피험자 현황",
                "headers": ["항목", "시험군(OO-Gastro)", "대조군(에소메프라졸)", "합계"],
                "rows": [
                    ["스크리닝", "152", "151", "303"],
                    ["무작위배정", "130", "130", "260"],
                    ["시험 완료", "121", "123", "244"],
                    ["중도탈락", "9", "7", "16"],
                ]
            },
            {
                "page": 2,
                "title": "인구통계학적 특성",
                "headers": ["특성", "시험군 (N=130)", "대조군 (N=130)", "p-value"],
                "rows": [
                    ["평균 연령 (세)", "52.3 ± 11.8", "51.7 ± 12.1", "0.689"],
                    ["남성 / 여성", "72 (55.4%) / 58 (44.6%)", "69 (53.1%) / 61 (46.9%)", "0.715"],
                    ["평균 BMI (kg/m²)", "24.1 ± 3.0", "24.4 ± 2.9", "0.421"],
                ]
            },
            {
                "page": 3,
                "title": "유효성 결과",
                "headers": ["평가변수", "시험군", "대조군", "군간 차이 (95% CI)", "p-value"],
                "rows": [
                    ["내시경적 치유율(8주)", "89.2% (107/120)", "76.7% (92/120)", "12.5% (3.8~21.2%)", "0.0042"],
                    ["GSRS 총점 변화량", "-8.4 ± 4.2", "-5.9 ± 4.5", "-2.5 (-3.6~-1.4)", "< 0.0001"],
                    ["점막 재생 등급(Grade 1-2)", "82.5% (99/120)", "68.3% (82/120)", "14.2% (4.1~24.3%)", "0.0061"],
                ]
            },
            {
                "page": 4,
                "title": "안전성 결과",
                "headers": ["이상반응", "시험군 n (%)", "대조군 n (%)", "비고"],
                "rows": [
                    ["전체 이상반응 발현", "41 (31.5%)", "35 (26.9%)", ""],
                    ["두통", "8 (6.2%)", "7 (5.4%)", "경증"],
                    ["설사", "6 (4.6%)", "4 (3.1%)", "경증-중등도"],
                    ["복부팽만감", "5 (3.8%)", "3 (2.3%)", "경증"],
                    ["오심", "4 (3.1%)", "3 (2.3%)", "경증"],
                    ["중대한 이상반응", "2 (1.5%)", "1 (0.8%)", ""],
                ]
            },
        ]
    }

    output_path = str(PARSED_DIR / "clinical_trial_report_01.json")
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(parsed, f, ensure_ascii=False, indent=2)
    print(f"  Created: {output_path}")


# ============================================================
# 2. Research Note PDF (한/영 혼합) - fpdf2
# ============================================================
def generate_research_note_pdf():
    from fpdf import FPDF
    from fpdf.enums import XPos, YPos

    pdf = FPDF()
    pdf.add_font("NotoKR", "", KOREAN_FONT_REGULAR)
    pdf.add_font("NotoKR", "B", KOREAN_FONT_BOLD)
    pdf.set_auto_page_break(auto=True, margin=20)

    pdf.add_page()

    # 헤더
    pdf.set_font("NotoKR", "B", 16)
    pdf.cell(0, 10, "연구 노트 (Research Note)", new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.set_font("NotoKR", "", 10)
    for line in [
        "실험 ID: EXP-2024-0892",
        "실험일자: 2024-08-15",
        "연구자: 홍길동 (Hong Gil-Dong)",
        "소속: OO제약 중앙연구소 제제연구팀",
    ]:
        pdf.cell(0, 7, line, new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.ln(4)

    # 1. 실험 목적
    pdf.set_font("NotoKR", "B", 12)
    pdf.cell(0, 8, "1. 실험 목적 (Purpose)", new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.set_font("NotoKR", "", 10)
    pdf.multi_cell(0, 6, (
        "OO-Gastro 정의 레바미피드(Rebamipide) 방출 프로파일 최적화를 위한 "
        "코팅 조건 변수 탐색 실험. Eudragit L30D-55 코팅 두께에 따른 "
        "pH-dependent release pattern을 평가하고, target release profile "
        "(pH 6.8에서 80% 이상 방출, 2시간 이내)에 적합한 코팅 조건을 도출한다."
    ))
    pdf.ln(4)

    # 2. 시험 재료
    pdf.set_font("NotoKR", "B", 12)
    pdf.cell(0, 8, "2. 시험 재료 (Materials)", new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.set_font("NotoKR", "", 9)

    mat_data = [
        ["원료명", "Lot No.", "공급처", "사용량"],
        ["Rebamipide", "RM-2024-045", "Zhejiang Jiuzhou", "100 mg/tab"],
        ["Eudragit L30D-55", "EU-B2024-12", "Evonik Industries", "Variable"],
        ["Talc", "TL-2024-08", "OO제약 원료창고", "10 mg/tab"],
        ["Triethyl Citrate", "TC-2024-03", "Vertellus", "3 mg/tab"],
        ["정제수", "WPU-0815", "자체 생산", "적량"],
    ]
    _draw_table(pdf, mat_data, col_widths=[38, 30, 38, 28], header_color=(58, 125, 68))
    pdf.ln(4)

    # 3. 실험 방법
    pdf.set_font("NotoKR", "B", 12)
    pdf.cell(0, 8, "3. 실험 방법 (Methods)", new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.set_font("NotoKR", "", 10)
    pdf.multi_cell(0, 6, (
        "Wurster 유동층 코팅기(Glatt GPCG-1)를 이용하여 코팅을 수행하였다. "
        "코팅액은 Eudragit L30D-55에 TEC(가소제)와 Talc(부착방지제)를 "
        "혼합하여 조제하였으며, 코팅 두께를 3수준(3%, 5%, 7% weight gain)으로 "
        "설정하였다. 코팅 후 40°C/75%RH에서 24시간 curing을 실시하였다. "
        "용출시험은 USP Apparatus II (paddle method, 50 rpm)으로 수행하였으며, "
        "pH 1.2 (2hr) → pH 6.8 (4hr) 단계별 매질 변경법을 적용하였다."
    ))
    pdf.ln(4)

    # 4. 실험 결과
    pdf.set_font("NotoKR", "B", 12)
    pdf.cell(0, 8, "4. 실험 결과 (Results)", new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.set_font("NotoKR", "", 9)
    pdf.cell(0, 7, "4.1 용출 프로파일 (Dissolution Profile)", new_x=XPos.LMARGIN, new_y=YPos.NEXT)

    obs_data = [
        ["시간(min)", "pH", "온도(°C)", "3% Coat(%)", "5% Coat(%)", "7% Coat(%)"],
        ["0", "1.2", "37.0", "0.0", "0.0", "0.0"],
        ["30", "1.2", "37.0", "8.2", "2.1", "0.5"],
        ["60", "1.2", "37.1", "15.6", "4.3", "1.2"],
        ["120", "1.2→6.8", "37.0", "22.4", "6.8", "2.0"],
        ["150", "6.8", "37.1", "58.3", "42.7", "18.5"],
        ["180", "6.8", "37.0", "82.1", "71.5", "45.3"],
        ["240", "6.8", "37.1", "95.4", "89.2", "72.8"],
        ["300", "6.8", "37.0", "98.1", "96.8", "88.4"],
        ["360", "6.8", "37.0", "98.5", "98.2", "95.1"],
    ]
    _draw_table(pdf, obs_data, col_widths=[22, 20, 20, 28, 28, 28], header_color=(58, 125, 68))
    pdf.ln(4)

    # 5. 관찰 사항
    pdf.set_font("NotoKR", "B", 12)
    pdf.cell(0, 8, "5. 관찰 및 고찰 (Observations)", new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.set_font("NotoKR", "", 10)
    pdf.multi_cell(0, 6, (
        "3% weight gain 코팅 시료는 pH 1.2에서 약 22%의 premature release가 관찰되어 "
        "위산 내성이 불충분하였다. 5% 코팅 시료는 pH 1.2에서 방출률 6.8%로 양호한 산 내성을 "
        "보이면서도, pH 6.8 전환 후 2시간(240분 시점)에서 89.2%의 방출률을 달성하여 "
        "target specification을 충족하였다. 7% 코팅 시료는 pH 6.8에서의 방출이 지연되어 "
        "240분 시점 방출률이 72.8%에 불과하였다."
    ))
    pdf.ln(4)

    # 6. 결론
    pdf.set_font("NotoKR", "B", 12)
    pdf.cell(0, 8, "6. 결론 (Conclusion)", new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.set_font("NotoKR", "", 10)
    pdf.multi_cell(0, 6, (
        "Eudragit L30D-55 5% weight gain 코팅 조건이 OO-Gastro 정의 레바미피드 "
        "pH-dependent release에 최적인 것으로 판단된다. 해당 조건에서 위산 환경(pH 1.2)에서의 "
        "방출을 효과적으로 억제하면서도, 장용 환경(pH 6.8)에서 신속한 방출을 달성하였다. "
        "후속 실험으로 배치 스케일업(10kg) 및 가속 안정성 시험을 계획한다."
    ))

    output_path = str(INPUT_DIR / "research_note_01.pdf")
    pdf.output(output_path)
    print(f"  Created: {output_path}")
    return output_path


def generate_research_note_parsed_json():
    parsed = {
        "source": "upstage",
        "file_name": "research_note_01.pdf",
        "pages": [
            {
                "page_number": 1,
                "elements": [
                    {"type": "text", "content": "연구 노트 (Research Note)"},
                    {"type": "text", "content": "실험 ID: EXP-2024-0892"},
                    {"type": "text", "content": "실험일자: 2024-08-15"},
                    {"type": "text", "content": "연구자: 홍길동 (Hong Gil-Dong)"},
                    {"type": "text", "content": "소속: OO제약 중앙연구소 제제연구팀"},
                    {"type": "text", "content": "1. 실험 목적 (Purpose)"},
                    {"type": "text", "content": "OO-Gastro 정의 레바미피드(Rebamipide) 방출 프로파일 최적화를 위한 코팅 조건 변수 탐색 실험. Eudragit L30D-55 코팅 두께에 따른 pH-dependent release pattern을 평가하고, target release profile (pH 6.8에서 80% 이상 방출, 2시간 이내)에 적합한 코팅 조건을 도출한다."},
                    {"type": "text", "content": "2. 시험 재료 (Materials)"},
                    {"type": "table", "content": "원료명 | Lot No. | 공급처 | 사용량\nRebamipide | RM-2024-045 | Zhejiang Jiuzhou Pharma | 100 mg/tab\nEudragit L30D-55 | EU-B2024-12 | Evonik Industries | Variable\nTalc | TL-2024-08 | OO제약 원료창고 | 10 mg/tab\nTriethyl Citrate (TEC) | TC-2024-03 | Vertellus | 3 mg/tab\n정제수 (Purified Water) | WPU-0815 | 자체 생산 | 적량"},
                ]
            },
            {
                "page_number": 2,
                "elements": [
                    {"type": "text", "content": "3. 실험 방법 (Methods)"},
                    {"type": "text", "content": "Wurster 유동층 코팅기(Glatt GPCG-1)를 이용하여 코팅을 수행하였다. 코팅액은 Eudragit L30D-55에 TEC(가소제)와 Talc(부착방지제)를 혼합하여 조제하였으며, 코팅 두께를 3수준(3%, 5%, 7% weight gain)으로 설정하였다."},
                    {"type": "text", "content": "4. 실험 결과 (Results)"},
                    {"type": "table", "content": "시간(min) | pH | 온도(°C) | 3% Coat 방출률(%) | 5% Coat 방출률(%) | 7% Coat 방출률(%)\n0 | 1.2 | 37.0 | 0.0 | 0.0 | 0.0\n30 | 1.2 | 37.0 | 8.2 | 2.1 | 0.5\n60 | 1.2 | 37.1 | 15.6 | 4.3 | 1.2\n120 | 1.2→6.8 | 37.0 | 22.4 | 6.8 | 2.0\n150 | 6.8 | 37.1 | 58.3 | 42.7 | 18.5\n180 | 6.8 | 37.0 | 82.1 | 71.5 | 45.3\n240 | 6.8 | 37.1 | 95.4 | 89.2 | 72.8\n300 | 6.8 | 37.0 | 98.1 | 96.8 | 88.4\n360 | 6.8 | 37.0 | 98.5 | 98.2 | 95.1"},
                    {"type": "text", "content": "5. 관찰 및 고찰 (Observations)"},
                    {"type": "text", "content": "3% weight gain 코팅 시료는 pH 1.2에서 약 22%의 premature release가 관찰되어 위산 내성이 불충분하였다. 5% 코팅 시료는 pH 1.2에서 방출률 6.8%로 양호한 산 내성을 보이면서도, pH 6.8 전환 후 2시간(240분 시점)에서 89.2%의 방출률을 달성하여 target specification을 충족하였다."},
                    {"type": "text", "content": "6. 결론 (Conclusion)"},
                    {"type": "text", "content": "Eudragit L30D-55 5% weight gain 코팅 조건이 OO-Gastro 정의 레바미피드 pH-dependent release에 최적인 것으로 판단된다. 후속 실험으로 배치 스케일업(10kg) 및 가속 안정성 시험을 계획한다."},
                ]
            }
        ],
        "full_text": (
            "연구 노트 (Research Note)\n"
            "실험 ID: EXP-2024-0892\n실험일자: 2024-08-15\n"
            "연구자: 홍길동 (Hong Gil-Dong)\n소속: OO제약 중앙연구소 제제연구팀\n\n"
            "1. 실험 목적\n"
            "OO-Gastro 정의 레바미피드(Rebamipide) 방출 프로파일 최적화를 위한 코팅 조건 변수 탐색 실험.\n\n"
            "2. 시험 재료\nRebamipide 100mg/tab, Eudragit L30D-55, Talc, TEC, 정제수\n\n"
            "3. 실험 방법\nWurster 유동층 코팅기(Glatt GPCG-1), 코팅 두께 3수준(3%, 5%, 7%)\n\n"
            "4. 실험 결과\n5% 코팅: pH 6.8 240분 89.2% 방출\n\n"
            "5. 관찰\n5% weight gain 최적\n\n"
            "6. 결론\nEudragit L30D-55 5% weight gain 코팅 조건 최적. 후속: 스케일업 및 안정성 시험 계획."
        ),
        "tables": [
            {
                "page": 1,
                "title": "시험 재료",
                "headers": ["원료명", "Lot No.", "공급처", "사용량"],
                "rows": [
                    ["Rebamipide", "RM-2024-045", "Zhejiang Jiuzhou Pharma", "100 mg/tab"],
                    ["Eudragit L30D-55", "EU-B2024-12", "Evonik Industries", "Variable"],
                    ["Talc", "TL-2024-08", "OO제약 원료창고", "10 mg/tab"],
                    ["Triethyl Citrate (TEC)", "TC-2024-03", "Vertellus", "3 mg/tab"],
                    ["정제수 (Purified Water)", "WPU-0815", "자체 생산", "적량"],
                ]
            },
            {
                "page": 2,
                "title": "용출 프로파일",
                "headers": ["시간(min)", "pH", "온도(°C)", "3% Coat(%)", "5% Coat(%)", "7% Coat(%)"],
                "rows": [
                    ["0", "1.2", "37.0", "0.0", "0.0", "0.0"],
                    ["30", "1.2", "37.0", "8.2", "2.1", "0.5"],
                    ["60", "1.2", "37.1", "15.6", "4.3", "1.2"],
                    ["120", "1.2→6.8", "37.0", "22.4", "6.8", "2.0"],
                    ["150", "6.8", "37.1", "58.3", "42.7", "18.5"],
                    ["180", "6.8", "37.0", "82.1", "71.5", "45.3"],
                    ["240", "6.8", "37.1", "95.4", "89.2", "72.8"],
                    ["300", "6.8", "37.0", "98.1", "96.8", "88.4"],
                    ["360", "6.8", "37.0", "98.5", "98.2", "95.1"],
                ]
            }
        ]
    }

    output_path = str(PARSED_DIR / "research_note_01.json")
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(parsed, f, ensure_ascii=False, indent=2)
    print(f"  Created: {output_path}")


# ============================================================
# 3. Quality Test XLSX (한글) - openpyxl (unchanged)
# ============================================================
def generate_quality_test_xlsx():
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side

    wb = Workbook()

    # --- Sheet 1: 검사결과 ---
    ws1 = wb.active
    ws1.title = "검사결과"

    header_fill = PatternFill(start_color="2E5090", end_color="2E5090", fill_type="solid")
    header_font = Font(name="맑은 고딕", bold=True, color="FFFFFF", size=10)
    cell_font = Font(name="맑은 고딕", size=10)
    thin_border = Border(
        left=Side(style="thin"), right=Side(style="thin"),
        top=Side(style="thin"), bottom=Side(style="thin"),
    )
    center_align = Alignment(horizontal="center", vertical="center", wrap_text=True)

    ws1.merge_cells("A1:F1")
    ws1["A1"] = "의약품 품질검사 성적서"
    ws1["A1"].font = Font(name="맑은 고딕", bold=True, size=14)
    ws1["A2"] = "제품명: OO-Gastro 정 (레바미피드/에소메프라졸 복합정)"
    ws1["A2"].font = Font(name="맑은 고딕", size=10)
    ws1["A3"] = "제조번호: DWG-2024-B003"
    ws1["A3"].font = cell_font
    ws1["C3"] = "검사일: 2024-10-15"
    ws1["C3"].font = cell_font
    ws1["A4"] = "검사자: 이수정"
    ws1["A4"].font = cell_font
    ws1["C4"] = "승인자: 최동현 (QC팀장)"
    ws1["C4"].font = cell_font

    headers = ["검사항목", "규격", "시험결과", "판정", "시험방법", "비고"]
    for col, h in enumerate(headers, 1):
        cell = ws1.cell(row=6, column=col, value=h)
        cell.fill = header_fill
        cell.font = header_font
        cell.border = thin_border
        cell.alignment = center_align

    test_items = [
        ["성상", "백색~미황색 원형 필름코팅정", "백색 원형 필름코팅정", "적합", "육안검사", ""],
        ["확인시험 (Rebamipide)", "표준품 RT와 일치", "RT 일치 (12.3 min)", "적합", "HPLC", ""],
        ["확인시험 (Esomeprazole)", "표준품 RT와 일치", "RT 일치 (8.7 min)", "적합", "HPLC", ""],
        ["함량 (Rebamipide)", "95.0~105.0%", "99.8%", "적합", "HPLC", "KP 기준"],
        ["함량 (Esomeprazole)", "95.0~105.0%", "101.2%", "적합", "HPLC", "KP 기준"],
        ["용출시험 (Rebamipide)", "Q=80% (120분)", "92.4%", "적합", "USP Apparatus II", "pH 6.8"],
        ["용출시험 (Esomeprazole)", "Q=75% (45분)", "88.7%", "적합", "USP Apparatus II", "pH 6.8"],
        ["제제균일성", "판정값 ≤ 15.0", "AV = 8.3", "적합", "KP 제제균일성 시험법", ""],
        ["붕해시험", "60분 이내", "38분", "적합", "KP 붕해시험법", "장용정 기준"],
        ["경도", "50N 이상", "72N", "적합", "경도시험기", ""],
        ["마손도", "1.0% 이하", "0.12%", "적합", "마손도시험기", "100회전"],
        ["수분", "5.0% 이하", "2.8%", "적합", "Karl Fischer 수분측정법", ""],
        ["미생물한도 (총호기성)", "1000 CFU/g 이하", "< 10 CFU/g", "적합", "KP 미생물한도시험", ""],
        ["미생물한도 (진균)", "100 CFU/g 이하", "< 10 CFU/g", "적합", "KP 미생물한도시험", ""],
        ["특정미생물 (대장균)", "불검출", "불검출", "적합", "KP 특정미생물시험", ""],
    ]

    for row_idx, item in enumerate(test_items, 7):
        for col_idx, val in enumerate(item, 1):
            cell = ws1.cell(row=row_idx, column=col_idx, value=val)
            cell.font = cell_font
            cell.border = thin_border
            if col_idx in (3, 4):
                cell.alignment = center_align

    ws1.cell(row=23, column=1, value="종합판정: 적합").font = Font(name="맑은 고딕", bold=True, size=12, color="006600")

    ws1.column_dimensions["A"].width = 25
    ws1.column_dimensions["B"].width = 25
    ws1.column_dimensions["C"].width = 25
    ws1.column_dimensions["D"].width = 10
    ws1.column_dimensions["E"].width = 25
    ws1.column_dimensions["F"].width = 15

    # --- Sheet 2: 원료검사 ---
    ws2 = wb.create_sheet("원료검사")
    ws2.merge_cells("A1:F1")
    ws2["A1"] = "원료 검사 성적서"
    ws2["A1"].font = Font(name="맑은 고딕", bold=True, size=14)

    raw_headers = ["원료명", "공급처", "Lot No.", "규격", "시험결과", "판정"]
    for col, h in enumerate(raw_headers, 1):
        cell = ws2.cell(row=3, column=col, value=h)
        cell.fill = PatternFill(start_color="3A7D44", end_color="3A7D44", fill_type="solid")
        cell.font = header_font
        cell.border = thin_border
        cell.alignment = center_align

    raw_items = [
        ["Rebamipide", "Zhejiang Jiuzhou Pharma", "RM-2024-045", "함량 99.0% 이상", "99.7%", "적합"],
        ["Esomeprazole Mg Trihydrate", "Hetero Labs", "ESO-B2024-08", "함량 98.5% 이상", "99.2%", "적합"],
        ["Eudragit L30D-55", "Evonik Industries", "EU-B2024-12", "고형분 28.5~31.5%", "30.1%", "적합"],
        ["미결정 셀룰로오스", "Asahi Kasei", "MC-2024-15", "KP 규격 적합", "적합", "적합"],
        ["경질무수규산", "Cabot Corp.", "SA-2024-07", "순도 99.0% 이상", "99.5%", "적합"],
        ["스테아르산마그네슘", "Peter Greven", "MS-2024-11", "KP 규격 적합", "적합", "적합"],
    ]

    for row_idx, item in enumerate(raw_items, 4):
        for col_idx, val in enumerate(item, 1):
            cell = ws2.cell(row=row_idx, column=col_idx, value=val)
            cell.font = cell_font
            cell.border = thin_border
            if col_idx >= 4:
                cell.alignment = center_align

    for col in ["A", "B", "C", "D", "E", "F"]:
        ws2.column_dimensions[col].width = 22

    output_path = str(INPUT_DIR / "quality_test_01.xlsx")
    wb.save(output_path)
    print(f"  Created: {output_path}")
    return output_path


def generate_quality_test_parsed_json():
    parsed = {
        "source": "openpyxl",
        "file_name": "quality_test_01.xlsx",
        "sheets": [
            {
                "name": "검사결과",
                "metadata": {
                    "title": "의약품 품질검사 성적서",
                    "product_name": "OO-Gastro 정 (레바미피드/에소메프라졸 복합정)",
                    "lot_number": "DWG-2024-B003",
                    "test_date": "2024-10-15",
                    "tester": "이수정",
                    "approver": "최동현 (QC팀장)",
                },
                "headers": ["검사항목", "규격", "시험결과", "판정", "시험방법", "비고"],
                "rows": [
                    ["성상", "백색~미황색 원형 필름코팅정", "백색 원형 필름코팅정", "적합", "육안검사", ""],
                    ["확인시험 (Rebamipide)", "표준품 RT와 일치", "RT 일치 (12.3 min)", "적합", "HPLC", ""],
                    ["확인시험 (Esomeprazole)", "표준품 RT와 일치", "RT 일치 (8.7 min)", "적합", "HPLC", ""],
                    ["함량 (Rebamipide)", "95.0~105.0%", "99.8%", "적합", "HPLC", "KP 기준"],
                    ["함량 (Esomeprazole)", "95.0~105.0%", "101.2%", "적합", "HPLC", "KP 기준"],
                    ["용출시험 (Rebamipide)", "Q=80% (120분)", "92.4%", "적합", "USP Apparatus II", "pH 6.8"],
                    ["용출시험 (Esomeprazole)", "Q=75% (45분)", "88.7%", "적합", "USP Apparatus II", "pH 6.8"],
                    ["제제균일성", "판정값 ≤ 15.0", "AV = 8.3", "적합", "KP 제제균일성 시험법", ""],
                    ["붕해시험", "60분 이내", "38분", "적합", "KP 붕해시험법", "장용정 기준"],
                    ["경도", "50N 이상", "72N", "적합", "경도시험기", ""],
                    ["마손도", "1.0% 이하", "0.12%", "적합", "마손도시험기", "100회전"],
                    ["수분", "5.0% 이하", "2.8%", "적합", "Karl Fischer 수분측정법", ""],
                    ["미생물한도 (총호기성)", "1000 CFU/g 이하", "< 10 CFU/g", "적합", "KP 미생물한도시험", ""],
                    ["미생물한도 (진균)", "100 CFU/g 이하", "< 10 CFU/g", "적합", "KP 미생물한도시험", ""],
                    ["특정미생물 (대장균)", "불검출", "불검출", "적합", "KP 특정미생물시험", ""],
                ],
                "overall_judgment": "적합",
            },
            {
                "name": "원료검사",
                "headers": ["원료명", "공급처", "Lot No.", "규격", "시험결과", "판정"],
                "rows": [
                    ["Rebamipide", "Zhejiang Jiuzhou Pharma", "RM-2024-045", "함량 99.0% 이상", "99.7%", "적합"],
                    ["Esomeprazole Mg Trihydrate", "Hetero Labs", "ESO-B2024-08", "함량 98.5% 이상", "99.2%", "적합"],
                    ["Eudragit L30D-55", "Evonik Industries", "EU-B2024-12", "고형분 28.5~31.5%", "30.1%", "적합"],
                    ["미결정 셀룰로오스", "Asahi Kasei", "MC-2024-15", "KP 규격 적합", "적합", "적합"],
                    ["경질무수규산", "Cabot Corp.", "SA-2024-07", "순도 99.0% 이상", "99.5%", "적합"],
                    ["스테아르산마그네슘", "Peter Greven", "MS-2024-11", "KP 규격 적합", "적합", "적합"],
                ],
            }
        ]
    }

    output_path = str(PARSED_DIR / "quality_test_01.json")
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(parsed, f, ensure_ascii=False, indent=2)
    print(f"  Created: {output_path}")


# ============================================================
# 4. Safety Report DOCX (영문) - python-docx (unchanged)
# ============================================================
def generate_safety_report_docx():
    from docx import Document
    from docx.enum.table import WD_TABLE_ALIGNMENT

    doc = Document()

    title = doc.add_heading("Integrated Safety Report", level=0)
    doc.add_paragraph(
        "OO-Gastro Tablet (Rebamipide/Esomeprazole Combination) — Phase 3 Clinical Trial"
    )
    doc.add_paragraph("Study ID: OO-LAB-2024-002")
    doc.add_paragraph("Report Date: February 15, 2025")
    doc.add_paragraph("Reporting Period: January 2024 – December 2024")
    doc.add_paragraph("")

    doc.add_heading("1. Executive Summary", level=1)
    doc.add_paragraph(
        "This integrated safety report summarizes the safety data from the Phase 3 "
        "clinical trial of OO-Gastro tablet in patients with erosive gastritis. "
        "A total of 260 patients were randomized (130 OO-Gastro, 130 esomeprazole alone) "
        "and 246 were included in the safety analysis set. The overall safety profile of "
        "OO-Gastro was favorable and comparable to esomeprazole monotherapy. No new safety "
        "signals were identified during the study period."
    )
    doc.add_paragraph(
        "The most frequently reported adverse events were headache, diarrhea, and abdominal "
        "distension, all of which were mild to moderate in severity. Serious adverse events "
        "were reported in 3 patients (2 in the test group, 1 in the control group), none of "
        "which were considered related to the study drug. No deaths occurred during the study."
    )

    doc.add_heading("2. Study Population", level=1)
    doc.add_paragraph(
        "The safety analysis set comprised 246 patients who received at least one dose of "
        "study medication (123 OO-Gastro, 123 esomeprazole). The mean age was 52.0 years "
        "(range 25–74), and 55.3% were male. The mean duration of exposure was 54.2 days "
        "in the test group and 55.1 days in the control group."
    )

    doc.add_heading("3. Adverse Events", level=1)
    doc.add_paragraph(
        "The overall incidence of adverse events was 31.5% (41/130) in the OO-Gastro group "
        "and 26.9% (35/130) in the esomeprazole group. Drug-related adverse events occurred "
        "in 18.5% and 14.6% of patients, respectively."
    )

    doc.add_heading("Table 1: Adverse Events by System Organ Class", level=2)
    table = doc.add_table(rows=9, cols=4)
    table.style = "Light Grid Accent 1"
    table.alignment = WD_TABLE_ALIGNMENT.CENTER

    headers = ["System Organ Class", "OO-Gastro\nn (%)", "Esomeprazole\nn (%)", "p-value"]
    for i, h in enumerate(headers):
        table.rows[0].cells[i].text = h

    ae_rows = [
        ["Nervous system disorders", "10 (8.1%)", "9 (7.3%)", "0.812"],
        ["  Headache", "8 (6.5%)", "7 (5.7%)", "0.789"],
        ["Gastrointestinal disorders", "18 (14.6%)", "14 (11.4%)", "0.441"],
        ["  Diarrhea", "6 (4.9%)", "4 (3.3%)", "0.519"],
        ["  Abdominal distension", "5 (4.1%)", "3 (2.4%)", "0.472"],
        ["  Nausea", "4 (3.3%)", "3 (2.4%)", "0.702"],
        ["  Constipation", "3 (2.4%)", "4 (3.3%)", "0.702"],
        ["General disorders", "5 (4.1%)", "4 (3.3%)", "0.735"],
    ]
    for row_idx, row_data in enumerate(ae_rows, 1):
        for col_idx, val in enumerate(row_data):
            table.rows[row_idx].cells[col_idx].text = val

    doc.add_paragraph("")

    doc.add_heading("4. Serious Adverse Events", level=1)
    doc.add_paragraph(
        "Three serious adverse events (SAEs) were reported during the study. Two occurred "
        "in the OO-Gastro group and one in the esomeprazole group. All SAEs resolved completely "
        "and none were assessed as related to the study drug."
    )
    doc.add_paragraph(
        "SAE-001 (Subject T-0067, OO-Gastro group): Acute cholecystitis requiring hospitalization "
        "on Day 42. The event was assessed as unrelated to study drug. The patient recovered "
        "following cholecystectomy and continued the study."
    )
    doc.add_paragraph(
        "SAE-002 (Subject T-0098, OO-Gastro group): Pneumonia requiring hospitalization on Day 61. "
        "The event was assessed as unrelated to study drug. The patient recovered with antibiotic "
        "treatment and completed the study."
    )
    doc.add_paragraph(
        "SAE-003 (Subject C-0045, Esomeprazole group): Appendicitis requiring hospitalization "
        "on Day 35. The event was assessed as unrelated to study drug. The patient recovered "
        "following appendectomy and completed the study."
    )

    doc.add_heading("5. Laboratory Findings", level=1)
    doc.add_paragraph(
        "No clinically significant changes in laboratory parameters were observed during the "
        "study. Mean changes from baseline in hepatic function tests (ALT, AST), renal function "
        "(creatinine, BUN), and hematological parameters were small and comparable between "
        "treatment groups. One patient in the OO-Gastro group showed a transient elevation of "
        "ALT to 2.1x ULN at Week 4, which normalized spontaneously by Week 8 without treatment "
        "interruption."
    )

    doc.add_heading("6. Vital Signs", level=1)
    doc.add_paragraph(
        "No clinically meaningful changes in vital signs (systolic/diastolic blood pressure, "
        "heart rate, body temperature) were observed. Mean changes from baseline were minimal "
        "and similar between treatment groups."
    )

    doc.add_heading("7. Conclusion", level=1)
    doc.add_paragraph(
        "The safety profile of OO-Gastro tablet (rebamipide/esomeprazole combination) was "
        "favorable and consistent with the known safety profiles of the individual components. "
        "The incidence and severity of adverse events were comparable between the OO-Gastro and "
        "esomeprazole monotherapy groups. No new safety concerns were identified. The benefit-risk "
        "assessment supports the continued development of OO-Gastro for the treatment of "
        "erosive gastritis."
    )

    output_path = str(INPUT_DIR / "safety_report_01.docx")
    doc.save(output_path)
    print(f"  Created: {output_path}")
    return output_path


def generate_safety_report_parsed_json():
    parsed = {
        "source": "python-docx",
        "file_name": "safety_report_01.docx",
        "paragraphs": [
            {"style": "Title", "text": "Integrated Safety Report"},
            {"style": "Normal", "text": "OO-Gastro Tablet (Rebamipide/Esomeprazole Combination) — Phase 3 Clinical Trial"},
            {"style": "Normal", "text": "Study ID: OO-LAB-2024-002"},
            {"style": "Normal", "text": "Report Date: February 15, 2025"},
            {"style": "Normal", "text": "Reporting Period: January 2024 – December 2024"},
            {"style": "Heading 1", "text": "1. Executive Summary"},
            {"style": "Normal", "text": "This integrated safety report summarizes the safety data from the Phase 3 clinical trial of OO-Gastro tablet in patients with erosive gastritis. A total of 260 patients were randomized (130 OO-Gastro, 130 esomeprazole alone) and 246 were included in the safety analysis set. The overall safety profile of OO-Gastro was favorable and comparable to esomeprazole monotherapy. No new safety signals were identified during the study period."},
            {"style": "Normal", "text": "The most frequently reported adverse events were headache, diarrhea, and abdominal distension, all of which were mild to moderate in severity. Serious adverse events were reported in 3 patients (2 in the test group, 1 in the control group), none of which were considered related to the study drug. No deaths occurred during the study."},
            {"style": "Heading 1", "text": "2. Study Population"},
            {"style": "Normal", "text": "The safety analysis set comprised 246 patients who received at least one dose of study medication (123 OO-Gastro, 123 esomeprazole). The mean age was 52.0 years (range 25–74), and 55.3% were male. The mean duration of exposure was 54.2 days in the test group and 55.1 days in the control group."},
            {"style": "Heading 1", "text": "3. Adverse Events"},
            {"style": "Normal", "text": "The overall incidence of adverse events was 31.5% (41/130) in the OO-Gastro group and 26.9% (35/130) in the esomeprazole group. Drug-related adverse events occurred in 18.5% and 14.6% of patients, respectively."},
            {"style": "Heading 1", "text": "4. Serious Adverse Events"},
            {"style": "Normal", "text": "Three serious adverse events (SAEs) were reported during the study. Two occurred in the OO-Gastro group and one in the esomeprazole group. All SAEs resolved completely and none were assessed as related to the study drug."},
            {"style": "Normal", "text": "SAE-001 (Subject T-0067, OO-Gastro group): Acute cholecystitis requiring hospitalization on Day 42. Unrelated to study drug. Recovered."},
            {"style": "Normal", "text": "SAE-002 (Subject T-0098, OO-Gastro group): Pneumonia requiring hospitalization on Day 61. Unrelated to study drug. Recovered."},
            {"style": "Normal", "text": "SAE-003 (Subject C-0045, Esomeprazole group): Appendicitis requiring hospitalization on Day 35. Unrelated to study drug. Recovered."},
            {"style": "Heading 1", "text": "5. Laboratory Findings"},
            {"style": "Normal", "text": "No clinically significant changes in laboratory parameters were observed during the study. One patient in the OO-Gastro group showed a transient elevation of ALT to 2.1x ULN at Week 4, which normalized spontaneously by Week 8."},
            {"style": "Heading 1", "text": "6. Vital Signs"},
            {"style": "Normal", "text": "No clinically meaningful changes in vital signs were observed. Mean changes from baseline were minimal and similar between treatment groups."},
            {"style": "Heading 1", "text": "7. Conclusion"},
            {"style": "Normal", "text": "The safety profile of OO-Gastro tablet was favorable and consistent with the known safety profiles of the individual components. No new safety concerns were identified. The benefit-risk assessment supports continued development of OO-Gastro for the treatment of erosive gastritis."},
        ],
        "tables": [
            {
                "title": "Adverse Events by System Organ Class",
                "headers": ["System Organ Class", "OO-Gastro n (%)", "Esomeprazole n (%)", "p-value"],
                "rows": [
                    ["Nervous system disorders", "10 (8.1%)", "9 (7.3%)", "0.812"],
                    ["  Headache", "8 (6.5%)", "7 (5.7%)", "0.789"],
                    ["Gastrointestinal disorders", "18 (14.6%)", "14 (11.4%)", "0.441"],
                    ["  Diarrhea", "6 (4.9%)", "4 (3.3%)", "0.519"],
                    ["  Abdominal distension", "5 (4.1%)", "3 (2.4%)", "0.472"],
                    ["  Nausea", "4 (3.3%)", "3 (2.4%)", "0.702"],
                    ["  Constipation", "3 (2.4%)", "4 (3.3%)", "0.702"],
                    ["General disorders", "5 (4.1%)", "4 (3.3%)", "0.735"],
                ]
            }
        ],
        "full_text": (
            "Integrated Safety Report\n"
            "OO-Gastro Tablet (Rebamipide/Esomeprazole Combination) — Phase 3 Clinical Trial\n"
            "Study ID: OO-LAB-2024-002\n"
            "Report Date: February 15, 2025\n"
            "Reporting Period: January 2024 – December 2024\n\n"
            "1. Executive Summary\n"
            "This integrated safety report summarizes the safety data from the Phase 3 clinical trial of OO-Gastro tablet in patients with erosive gastritis. A total of 260 patients were randomized. The overall safety profile was favorable. No new safety signals were identified.\n\n"
            "2. Study Population\n"
            "246 patients in safety analysis set (123 OO-Gastro, 123 esomeprazole). Mean age 52.0 years, 55.3% male.\n\n"
            "3. Adverse Events\n"
            "Overall AE incidence: OO-Gastro 31.5%, Esomeprazole 26.9%. Drug-related: 18.5% vs 14.6%.\n\n"
            "4. Serious Adverse Events\n"
            "3 SAEs total (2 test, 1 control). All unrelated to study drug, all recovered.\n\n"
            "5. Laboratory Findings\n"
            "No clinically significant changes. One transient ALT elevation (2.1x ULN) normalized spontaneously.\n\n"
            "6. Vital Signs\n"
            "No clinically meaningful changes.\n\n"
            "7. Conclusion\n"
            "Safety profile favorable and consistent with known profiles. No new safety concerns. Benefit-risk supports continued development."
        )
    }

    output_path = str(PARSED_DIR / "safety_report_01.json")
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(parsed, f, ensure_ascii=False, indent=2)
    print(f"  Created: {output_path}")


# ============================================================
# Main
# ============================================================
if __name__ == "__main__":
    print("=== 테스트 데이터 생성 시작 ===\n")

    print("[1/4] Clinical Trial Report PDF (한글)...")
    generate_clinical_trial_pdf()
    generate_clinical_trial_parsed_json()

    print("\n[2/4] Research Note PDF (한/영 혼합)...")
    generate_research_note_pdf()
    generate_research_note_parsed_json()

    print("\n[3/4] Quality Test XLSX (한글)...")
    generate_quality_test_xlsx()
    generate_quality_test_parsed_json()

    print("\n[4/4] Safety Report DOCX (영문)...")
    generate_safety_report_docx()
    generate_safety_report_parsed_json()

    print("\n=== 테스트 데이터 생성 완료 ===")
    print(f"\nInput files:  {INPUT_DIR}")
    print(f"Parsed files: {PARSED_DIR}")
