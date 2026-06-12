"""Tests for Word document parser service."""
import io
import pytest
from docx import Document

from webapp.backend.services.word_parser import (
    WordDocInfo,
    WordTable,
    WordCell,
    parse_word,
    parse_word_from_bytes,
    extract_process_template,
)


# ---------------------------------------------------------------------------
# Unit tests (synthetic documents)
# ---------------------------------------------------------------------------

class TestWordDocInfo:
    def test_find_paragraph(self):
        from webapp.backend.services.word_parser import WordParagraph
        info = WordDocInfo(paragraphs=[
            WordParagraph(index=0, text="표 1. 원료 목록"),
            WordParagraph(index=1, text="표 2. 공정 흐름도"),
        ])
        p = info.find_paragraph("공정")
        assert p is not None
        assert p.index == 1

    def test_find_paragraph_not_found(self):
        info = WordDocInfo()
        assert info.find_paragraph("없는키워드") is None


class TestWordTable:
    def test_to_rows(self):
        t = WordTable(
            index=0, row_count=2, col_count=3,
            cells=[
                WordCell(0, 0, "A"), WordCell(0, 1, "B"), WordCell(0, 2, "C"),
                WordCell(1, 0, "1"), WordCell(1, 1, "2"), WordCell(1, 2, "3"),
            ],
        )
        rows = t.to_rows()
        assert rows == [["A", "B", "C"], ["1", "2", "3"]]

    def test_to_dicts(self):
        t = WordTable(
            index=0, row_count=3, col_count=2,
            cells=[
                WordCell(0, 0, "이름"), WordCell(0, 1, "값"),
                WordCell(1, 0, "RPM"), WordCell(1, 1, "120"),
                WordCell(2, 0, "시간"), WordCell(2, 1, "5분"),
            ],
        )
        dicts = t.to_dicts()
        assert len(dicts) == 2
        assert dicts[0]["이름"] == "RPM"
        assert dicts[1]["값"] == "5분"

    def test_get_cell(self):
        t = WordTable(
            index=0, row_count=1, col_count=1,
            cells=[WordCell(0, 0, "hello")],
        )
        assert t.get_cell(0, 0) == "hello"
        assert t.get_cell(9, 9) == ""


class TestParseWordSynthetic:
    """Test with a dynamically created docx."""

    def test_parse_synthetic_doc(self):
        doc = Document()
        doc.add_paragraph("제목 문단")
        table = doc.add_table(rows=2, cols=2)
        table.rows[0].cells[0].text = "항목"
        table.rows[0].cells[1].text = "세부사항"
        table.rows[1].cells[0].text = "혼합(1)"
        table.rows[1].cells[1].text = "원료A + 원료B"

        buf = io.BytesIO()
        doc.save(buf)
        buf.seek(0)

        info = parse_word_from_bytes(buf.read())
        assert len(info.paragraphs) >= 1
        assert len(info.tables) == 1
        assert info.tables[0].row_count == 2

    def test_extract_template_from_synthetic(self):
        doc = Document()
        doc.add_paragraph("표 4. 제조공정표")
        table = doc.add_table(rows=3, cols=2)
        table.rows[0].cells[0].text = "항목"
        table.rows[0].cells[1].text = "세부사항"
        table.rows[1].cells[0].text = "혼합(1)"
        table.rows[1].cells[1].text = "주성분+첨가제, RPM 21, 25분"
        table.rows[2].cells[0].text = "충전"
        table.rows[2].cells[1].text = "캡슐 충전"

        buf = io.BytesIO()
        doc.save(buf)
        buf.seek(0)

        info = parse_word_from_bytes(buf.read())
        tpl = extract_process_template(info)

        assert len(tpl["steps"]) == 2
        assert tpl["steps"][0]["name"] == "혼합(1)"
        assert tpl["steps"][1]["name"] == "충전"


# ---------------------------------------------------------------------------
# Integration tests (real reference document)
# ---------------------------------------------------------------------------

@pytest.mark.integration
class TestParseReferenceDoc:
    def test_parse_reference(self, reference_docx_path):
        info = parse_word(reference_docx_path)
        assert len(info.paragraphs) > 10
        assert len(info.tables) >= 3

    def test_extract_template(self, reference_docx_path):
        info = parse_word(reference_docx_path)
        tpl = extract_process_template(info)
        assert len(tpl["steps"]) >= 2

        step_names = [s["name"] for s in tpl["steps"]]
        # Should contain mixing and filling steps
        has_mixing = any("혼합" in n for n in step_names)
        assert has_mixing, f"Expected 혼합 step, got: {step_names}"
