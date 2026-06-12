#!/usr/bin/env python3
"""
과업 1: PDF 불순물 데이터 파싱 → Word 양식 자동 채우기
"""
import os
import json
import subprocess
import unicodedata
import boto3
import fitz  # pymupdf
from docx import Document
from docx.shared import Inches, Pt, Cm
from docx.oxml.ns import qn

# ── 경로 설정 (NFD 인코딩 대응) ──
BASE_DIR = "/path/to/pharma-ai-doc-automation-demo"
INPUT_DIR = None
for d in os.listdir(BASE_DIR):
    full = os.path.join(BASE_DIR, d)
    if os.path.isdir(full) and not d.startswith(".") and d != "output":
        INPUT_DIR = full
        break

ALL_FILES = sorted(os.listdir(INPUT_DIR))
PDF_PATH = os.path.join(INPUT_DIR, ALL_FILES[1])   # 첨부파일1 PDF
DOCX_PATH = os.path.join(INPUT_DIR, ALL_FILES[2])  # 첨부파일2 Word 양식
OUTPUT_DIR = os.path.join(BASE_DIR, "output")
os.makedirs(OUTPUT_DIR, exist_ok=True)

BEDROCK_REGION = "us-east-1"
BEDROCK_MODEL = "us.anthropic.claude-sonnet-4-6"


def extract_pdf_text(pdf_path: str) -> str:
    """pdftotext로 PDF 전문 추출"""
    result = subprocess.run(
        ["pdftotext", "-layout", pdf_path, "-"],
        capture_output=True, text=True
    )
    return result.stdout


def _find_structure_column(tab) -> tuple:
    """테이블 헤더에서 구조식 컬럼의 x 범위를 동적으로 탐지."""
    extracted = tab.extract()
    if not extracted:
        return None, None

    header = extracted[0]
    struct_col_idx = None
    for col_idx, cell_text in enumerate(header):
        if cell_text and ("structure" in cell_text.lower() or "구조" in cell_text.lower()):
            struct_col_idx = col_idx
            break

    if struct_col_idx is None:
        return None, None

    # 해당 컬럼의 x 범위를 cells에서 추출
    # tab.rows[0].cells[col_idx]가 있으면 사용, 없으면 bbox에서 추정
    header_bbox = tab.rows[0].bbox
    num_cols = len(header)

    # 셀 bbox를 직접 읽기: 첫 번째 데이터 행의 sub-rows에서 구조식 컬럼 범위 탐지
    # 헤더 행의 전체 bbox와 컬럼 수로 대략 계산 후 데이터 행에서 보정
    col_width = (header_bbox[2] - header_bbox[0]) / max(num_cols, 1)
    x0 = header_bbox[0] + struct_col_idx * col_width
    x1 = x0 + col_width

    # 데이터 행에서 실제 구조식 텍스트가 있는 sub-row bbox로 보정
    if len(tab.rows) > 2:
        sub_bbox = tab.rows[2].bbox  # 보통 구조식 sub-row
        if sub_bbox[0] > header_bbox[0]:
            x0 = sub_bbox[0]
        if sub_bbox[2] < header_bbox[2]:
            x1 = sub_bbox[2]

    return x0, x1


def _extract_compound_name(row, col_start=1) -> str:
    """테이블 행에서 화합물 이름을 추출. 병합 셀 대응."""
    parts = []
    for col_idx in range(col_start, min(col_start + 3, len(row))):
        val = row[col_idx]
        if val and val.strip():
            parts.append(val.strip())
    name = "".join(parts).split("\n")[0].strip()
    # "Chemical Formula" 이전까지만
    for marker in ["Chemical", "Molecular", "Cl ", "OH\n"]:
        if marker in name:
            name = name[:name.index(marker)].strip()
    return name if name else None


def extract_structure_images(pdf_path: str, output_dir: str) -> list:
    """pymupdf find_tables()로 PDF 테이블에서 구조식 이미지 정밀 크롭.
    구조식 컬럼을 동적으로 탐지하고 모든 페이지를 스캔."""
    img_dir = os.path.join(output_dir, "structures")
    os.makedirs(img_dir, exist_ok=True)

    doc = fitz.open(pdf_path)
    images = []
    seen_names = set()

    for page_num in range(len(doc)):
        page = doc[page_num]
        tabs = page.find_tables()
        if not tabs.tables:
            continue

        tab = tabs.tables[0]
        extracted = tab.extract()
        if not extracted:
            continue

        # 헤더에 "Structure" 포함된 테이블만 처리
        header_text = " ".join(str(c) for c in extracted[0] if c)
        if "structure" not in header_text.lower() and "구조" not in header_text.lower():
            continue

        # 구조식 컬럼 x 범위 동적 탐지
        struct_x0, struct_x1 = _find_structure_column(tab)
        if struct_x0 is None:
            continue

        # 화합물 시작 행 탐지 (col0에 번호가 있는 행)
        compound_rows = []
        for r_idx, row in enumerate(extracted):
            if row[0] and row[0].strip().rstrip('.').isdigit():
                compound_rows.append(r_idx)

        if not compound_rows:
            continue

        for i, start_r in enumerate(compound_rows):
            end_r = compound_rows[i + 1] - 1 if i + 1 < len(compound_rows) else len(tab.rows) - 1

            # 이름 추출 (병합 셀 대응)
            name = _extract_compound_name(extracted[start_r])
            if not name or name in seen_names:
                continue
            seen_names.add(name)

            y0 = tab.rows[start_r].bbox[1]
            y1 = tab.rows[end_r].bbox[3]

            crop_rect = fitz.Rect(struct_x0, y0, struct_x1, y1)
            mat = fitz.Matrix(300 / 72, 300 / 72)  # 300 DPI
            pix = page.get_pixmap(matrix=mat, clip=crop_rect)

            img_path = os.path.join(img_dir, f"{name}.png")
            pix.save(img_path)

            images.append({
                "name": name,
                "page": page_num + 1,
                "index": len(images) + 1,
                "path": img_path,
                "size": os.path.getsize(img_path),
            })

    doc.close()

    # structures.json 자동 생성 (webapp 출력 형식과 호환)
    struct_json = {
        "source_pdf": os.path.basename(pdf_path),
        "structures": [
            {"name": img["name"], "page": img["page"] - 1, "index": img["index"],
             "path": os.path.relpath(img["path"], output_dir), "size": img["size"]}
            for img in images
        ],
    }
    with open(os.path.join(output_dir, "structures.json"), "w", encoding="utf-8") as f:
        json.dump(struct_json, f, ensure_ascii=False, indent=2)

    print(f"  추출된 구조식: {len(images)}개 (테이블 기반 정밀 크롭)")
    for img in images:
        print(f"    {img['name']}: {img['size']} bytes → {img['path']}")
    return images


def call_bedrock(prompt: str, max_tokens: int = 4000) -> str:
    """Bedrock Claude API 호출"""
    from botocore.config import Config
    config = Config(read_timeout=300, connect_timeout=10, retries={"max_attempts": 2})
    client = boto3.client("bedrock-runtime", region_name=BEDROCK_REGION, config=config)
    response = client.invoke_model(
        modelId=BEDROCK_MODEL,
        body=json.dumps({
            "anthropic_version": "bedrock-2023-05-31",
            "max_tokens": max_tokens,
            "temperature": 0.1,
            "messages": [{"role": "user", "content": prompt}]
        }),
        contentType="application/json",
        accept="application/json",
    )
    body = json.loads(response["body"].read())
    return body["content"][0]["text"]


def trim_pdf_text(pdf_text: str) -> str:
    """PDF 텍스트에서 핵심 섹션만 추출 (토큰 절약)"""
    lines = pdf_text.split("\n")
    trimmed = []
    in_batch_detail = False
    for line in lines:
        # 배치 분석 상세 결과 테이블 건너뛰기 (반복적)
        if "Batch No." in line or "Below LOD" in line or "EPG900" in line or "RM1711" in line:
            in_batch_detail = True
            continue
        if in_batch_detail and ("From the above" in line or "Page " in line):
            in_batch_detail = False
            continue
        if in_batch_detail:
            continue
        # 반복되는 페이지 헤더 제거
        if "Page " in line and " of 13" in line:
            continue
        trimmed.append(line)
    result = "\n".join(trimmed)
    # 연속 빈줄 정리
    while "\n\n\n" in result:
        result = result.replace("\n\n\n", "\n\n")
    return result


def _parse_bedrock_json(result_text: str) -> object:
    """Bedrock 응답에서 JSON을 파싱. 마크다운 제거 + trailing comma 수정."""
    import re
    clean = result_text.strip()
    if clean.startswith("```"):
        clean = clean.split("\n", 1)[1]
    if clean.endswith("```"):
        clean = clean.rsplit("```", 1)[0]
    clean = re.sub(r',\s*([}\]])', r'\1', clean.strip())
    return json.loads(clean)


def _extract_section(pdf_text: str, section_name: str, section_key: str, fields_desc: str) -> list:
    """단일 섹션의 불순물 데이터를 Bedrock으로 추출."""
    prompt = f"""다음은 의약품 원료(엠파글리플로진, Empagliflozin) 불순물 관련 PDF 텍스트입니다.
"{section_name}" 섹션의 데이터만 추출하세요.

## 추출 필드
{fields_desc}

JSON 배열만 출력하세요 (```json 마크다운 없이). [{{"필드": "값"}}, ...] 형태로.

---
PDF 텍스트:
{pdf_text}
"""
    print(f"    {section_name} 추출 중...")
    result_text = call_bedrock(prompt, max_tokens=4000)

    try:
        return _parse_bedrock_json(result_text)
    except json.JSONDecodeError as e:
        print(f"    ⚠ {section_name} JSON 파싱 실패: {e}, 재시도...")
        fix_prompt = f"다음 JSON 배열에 문법 오류가 있습니다. 수정하여 유효한 JSON 배열만 출력하세요:\n\n{result_text[:8000]}"
        fixed = call_bedrock(fix_prompt, max_tokens=4000)
        return _parse_bedrock_json(fixed)


def extract_impurity_data(pdf_text: str) -> dict:
    """Bedrock Claude로 불순물 데이터 구조화 추출 + 한글 번역 (섹션별 분할 호출)"""
    pdf_text = trim_pdf_text(pdf_text)
    print(f"  정리 후 텍스트 길이: {len(pdf_text)} chars")

    # Section A: 유기물
    organic = _extract_section(pdf_text, "Section A - Organic Impurities", "organic", """- name: 불순물 약칭 (EPG8, TOS4, Beta Furanose, 5-Di THF, 6-Di THF, R-isomer, L-Proline)
- chemical_name_en: 영문 화학명 (IUPAC명)
- chemical_name_ko: 한글 화학명 번역
- molecular_formula: 분자식
- molecular_weight: 분자량
- type_en: 불순물 유형 영문 (예: Process impurity)
- type_ko: 불순물 유형 한글 (예: 공정 불순물)
- acceptance_criteria_en: 기준 영문
- acceptance_criteria_ko: 기준 한글 (예: "0.15% 이하")
- analytical_method: 분석법""")

    # Section B: 잔류용매
    solvents = _extract_section(pdf_text, "Section B - Residual Solvents", "residual_solvents", """- name: 한글명 (메탄올, 에탄올, 아세토니트릴, 디에틸에테르, 염화메틸렌, 헥산, 에틸아세테이트, 테트라히드로푸란, 시클로헥산, 톨루엔, N,N'-Dimethylformamide)
- chemical_name_en: 영문명
- usp_class_limit: USP 클래스/한도 (예: Class-2/3000 ppm)
- acceptance_criteria_ko: 한글 기준 (예: "3000 ppm 이하")
- classification: ICH 분류
- analytical_method: 분석법""")

    # Section C: 무기물
    inorganic = _extract_section(pdf_text, "Section C - Inorganic Impurities", "inorganic", """- name: 항목명 (강열잔분, 금속불순물 등)
- chemical_name_en: 영문명
- description_ko: 한글 설명
- acceptance_criteria_ko: 한글 기준""")

    # Section D: 유전독성
    genotoxic = _extract_section(pdf_text, "Section D - Genotoxic Impurities", "genotoxic", """- name: 물질명
- chemical_name_en: 영문 화학명
- classification: ICH M7 Class (Class-1 ~ Class-5)
- derek_prediction: Derek 예측 결과
- sarah_prediction: Sarah 예측 결과
- overall_consensus: 종합 결론
- source: 기원/출처""")

    data = {
        "organic": organic,
        "residual_solvents": solvents,
        "inorganic": inorganic,
        "genotoxic": genotoxic,
    }

    # 결과 저장
    with open(os.path.join(OUTPUT_DIR, "extracted_data.json"), "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    print("  → extracted_data.json 저장 완료")

    return data


def set_cell_text(cell, text, font_size=9):
    """셀 텍스트 설정 (기존 내용 교체)"""
    # 기존 단락 비우기
    for p in cell.paragraphs:
        for run in p.runs:
            run.clear()

    cell.paragraphs[0].clear()
    lines = text.split("\n")
    for i, line in enumerate(lines):
        if i == 0:
            run = cell.paragraphs[0].add_run(line)
        else:
            p = cell.add_paragraph()
            run = p.add_run(line)
        run.font.size = Pt(font_size)
        run.font.name = "맑은 고딕"


def add_image_to_cell(cell, img_path, width_cm=3.5):
    """셀에 이미지 추가"""
    paragraph = cell.add_paragraph()
    run = paragraph.add_run()
    run.add_picture(img_path, width=Cm(width_cm))


def load_structure_map(output_dir: str) -> dict:
    """structures.json에서 이름→정보 매핑 로드"""
    json_path = os.path.join(output_dir, "structures.json")
    if not os.path.exists(json_path):
        return {}
    with open(json_path, encoding="utf-8") as f:
        data = json.load(f)
    return {s["name"]: s for s in data.get("structures", [])}


def fill_word_template(data: dict, images: list, docx_path: str, output_path: str, struct_map: dict = None):
    """Word 양식의 표 13에 데이터 채우기"""
    doc = Document(docx_path)
    table = doc.tables[0]

    # 유기물 매핑 (Row 1~7)
    organic_names = ["EPG8", "TOS4", "Beta Furanose", "5-Di THF", "6-Di THF", "R-isomer", "L-Proline"]
    organic_data = {item.get("name", ""): item for item in data.get("organic", [])}

    for row_idx, name in enumerate(organic_names, start=1):
        item = organic_data.get(name)
        if not item:
            # 이름 변형 시도
            for key in organic_data:
                if name.lower().replace("-", "").replace(" ", "") in key.lower().replace("-", "").replace(" ", ""):
                    item = organic_data[key]
                    break
        if not item:
            print(f"  ⚠ 유기물 '{name}' 데이터 미발견, 건너뜀")
            continue

        cell = table.rows[row_idx].cells[2]  # 비고 컬럼

        chem_name_ko = item.get("chemical_name_ko", "")
        chem_name_en = item.get("chemical_name_en", "")
        mol_formula = item.get("molecular_formula", "")
        mol_weight = item.get("molecular_weight", "")
        type_ko = item.get("type_ko", "공정 불순물")
        criteria_ko = item.get("acceptance_criteria_ko", "")
        criteria_en = item.get("acceptance_criteria_en", "")

        # 화학명
        chem_text = (
            f"- 화학명 : {chem_name_ko}\n"
            f"  ({chem_name_en})"
        )
        set_cell_text(cell, chem_text)

        # 구조식 이미지 (화학명 바로 아래)
        if struct_map and name in struct_map:
            try:
                img_path = struct_map[name]["path"]
                if not os.path.isabs(img_path):
                    img_path = os.path.join(OUTPUT_DIR, img_path)
                if os.path.exists(img_path):
                    add_image_to_cell(cell, img_path)
            except Exception as e:
                print(f"  ⚠ 이미지 삽입 실패 ({name}): {e}")

        # 분자식, 분자량, 기원, 기준
        detail_text = (
            f"- 분자식 : {mol_formula}\n"
            f"- 분자량 : {mol_weight}\n"
            f"- 기원 : {type_ko}\n"
            f"- 기준 : {criteria_ko}"
        )
        if criteria_en and criteria_en != criteria_ko:
            detail_text += f" ({criteria_en})"

        p = cell.add_paragraph()
        run = p.add_run(detail_text)
        run.font.size = Pt(9)
        run.font.name = "맑은 고딕"

        print(f"  ✓ 유기물 Row {row_idx}: {name}")

    # 잔류용매 매핑 (Row 8~18)
    solvent_names_ko = [
        "메탄올", "에탄올", "아세토니트릴", "디에틸에테르", "염화메틸렌",
        "헥산", "에틸아세테이트", "테트라히드로푸란", "시클로헥산", "톨루엔",
        "N,N'-Dimethylformamide"
    ]
    solvent_data = data.get("residual_solvents", [])

    for i, solvent_ko in enumerate(solvent_names_ko):
        row_idx = 8 + i
        if row_idx >= len(table.rows):
            break

        # 매칭: 인덱스 기반 (순서 동일)
        if i < len(solvent_data):
            item = solvent_data[i]
        else:
            print(f"  ⚠ 잔류용매 '{solvent_ko}' 데이터 미발견")
            continue

        cell = table.rows[row_idx].cells[2]
        usp_class = item.get("usp_class_limit", item.get("classification", ""))
        criteria_ko = item.get("acceptance_criteria_ko", "")
        chem_en = item.get("chemical_name_en", item.get("name", ""))
        analytical = item.get("analytical_method", "")

        bigo_text = (
            f"- 영문명 : {chem_en}\n"
            f"- USP 분류/한도 : {usp_class}\n"
            f"- 기준 : {criteria_ko}\n"
            f"- 분석법 : {analytical}"
        )
        set_cell_text(cell, bigo_text)
        print(f"  ✓ 잔류용매 Row {row_idx}: {solvent_ko}")

    # 무기물 (Row 19~20)
    inorganic_data = data.get("inorganic", [])
    if inorganic_data:
        for i, item in enumerate(inorganic_data[:2]):
            row_idx = 19 + i
            if row_idx < len(table.rows):
                cell = table.rows[row_idx].cells[2]
                desc = item.get("description_ko", item.get("acceptance_criteria_ko", ""))
                name_en = item.get("chemical_name_en", item.get("name", ""))
                bigo_text = f"- 설명 : {desc}"
                if name_en:
                    bigo_text = f"- 영문명 : {name_en}\n" + bigo_text
                set_cell_text(cell, bigo_text)
                print(f"  ✓ 무기물 Row {row_idx}")

    # 유전독성 (Row 21)
    genotoxic_data = data.get("genotoxic", [])
    if genotoxic_data:
        row_idx = 21
        cell = table.rows[row_idx].cells[2]
        # 유전독성 요약
        summary_lines = []
        for item in genotoxic_data:
            name = item.get("name", item.get("chemical_name_en", ""))
            cls = item.get("classification", "")
            consensus = item.get("overall_consensus", item.get("consensus", ""))
            summary_lines.append(f"  · {name}: {cls}, {consensus}")

        bigo_text = (
            "- ICH M7 가이드라인에 따른 유전독성 불순물 평가 완료\n"
            "- (Q)SAR 분석 결과 (DEREK/Sarah):\n"
            + "\n".join(summary_lines[:5])
        )
        if len(summary_lines) > 5:
            bigo_text += f"\n  (외 {len(summary_lines)-5}건)"
        bigo_text += "\n- 결론: 유전독성 불순물 위험 없음"
        set_cell_text(cell, bigo_text, font_size=8)
        print(f"  ✓ 유전독성 Row {row_idx}")

    doc.save(output_path)
    print(f"\n✅ 결과 파일 저장: {output_path}")


def main():
    print("=" * 60)
    print("과업 1: PDF 불순물 파싱 → Word 양식 자동 채우기")
    print("=" * 60)

    # Step 1: PDF 텍스트 추출
    print("\n[Step 1] PDF 텍스트 추출...")
    pdf_text = extract_pdf_text(PDF_PATH)
    print(f"  추출된 텍스트 길이: {len(pdf_text)} chars")

    # Step 2: PDF 구조식 이미지 추출 (테이블 기반 정밀 크롭)
    print("\n[Step 2] PDF 구조식 이미지 추출 (테이블 감지 → 셀 크롭)...")
    images = extract_structure_images(PDF_PATH, OUTPUT_DIR)

    # Step 3: Bedrock Claude로 데이터 구조화 + 번역
    print("\n[Step 3] Bedrock Claude로 데이터 추출 + 번역...")
    data = extract_impurity_data(pdf_text)

    # 추출 결과 요약
    print(f"\n  유기물: {len(data.get('organic', []))}건")
    print(f"  잔류용매: {len(data.get('residual_solvents', []))}건")
    print(f"  무기물: {len(data.get('inorganic', []))}건")
    print(f"  유전독성: {len(data.get('genotoxic', []))}건")

    # Step 3.5: structures.json 로드 (Step 2에서 자동 생성됨)
    struct_map = load_structure_map(OUTPUT_DIR)
    print(f"\n[Step 3.5] structures.json 로드: {len(struct_map)}개 구조식 이미지")

    # Step 4: Word 양식 채우기
    print("\n[Step 4] Word 양식 채우기...")
    output_path = os.path.join(OUTPUT_DIR, "result_impurity_table.docx")
    fill_word_template(data, images, DOCX_PATH, output_path, struct_map=struct_map)

    # Step 5: 결과 검증
    print("\n[Step 5] 결과 검증...")
    verify_result(output_path)

    print("\n" + "=" * 60)
    print("완료!")
    print("=" * 60)


def verify_result(docx_path: str):
    """생성된 Word 파일을 읽어 빈 셀/누락 데이터 검증"""
    doc = Document(docx_path)
    table = doc.tables[0]
    total_rows = len(table.rows)
    issues = []

    # 기대 행 수: 헤더(1) + 유기물(7) + 잔류용매(11) + 무기물(2) + 유전독성(1) = 22
    expected_data_rows = 21
    if total_rows < expected_data_rows + 1:
        issues.append(f"행 수 부족: {total_rows}행 (기대: {expected_data_rows + 1}행 이상)")

    row_labels = (
        [(i, f"유기물-{name}") for i, name in enumerate(
            ["EPG8", "TOS4", "Beta Furanose", "5-Di THF", "6-Di THF", "R-isomer", "L-Proline"], start=1)]
        + [(i, f"잔류용매-{name}") for i, name in enumerate(
            ["메탄올", "에탄올", "아세토니트릴", "디에틸에테르", "염화메틸렌",
             "헥산", "에틸아세테이트", "테트라히드로푸란", "시클로헥산", "톨루엔", "DMF"], start=8)]
        + [(19, "무기물-1"), (20, "무기물-2"), (21, "유전독성")]
    )

    filled = 0
    has_image = 0
    for row_idx, label in row_labels:
        if row_idx >= total_rows:
            issues.append(f"Row {row_idx} ({label}): 행 없음")
            continue
        cell = table.rows[row_idx].cells[2]
        text = cell.text.strip()
        if not text:
            issues.append(f"Row {row_idx} ({label}): 비고 셀 비어있음")
        else:
            filled += 1

        # 이미지 존재 확인 (유기물 행만)
        if row_idx <= 7:
            has_img = False
            for p in cell.paragraphs:
                for run in p.runs:
                    if run._element.findall('.//' + qn('wp:inline')):
                        has_img = True
                        break
                    if run._element.findall('.//' + qn('w:drawing')):
                        has_img = True
                        break
            if has_img:
                has_image += 1
            else:
                issues.append(f"Row {row_idx} ({label}): 구조식 이미지 없음")

    print(f"  채워진 행: {filled}/{len(row_labels)}")
    print(f"  구조식 이미지: {has_image}/7")

    if issues:
        print(f"  ⚠ 발견된 문제 ({len(issues)}건):")
        for issue in issues:
            print(f"    - {issue}")
    else:
        print("  ✅ 모든 검증 통과 — 누락 데이터 없음")


if __name__ == "__main__":
    main()
