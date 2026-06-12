"""Word document parser utility for reading and analyzing .docx files.

Provides structured access to paragraphs, tables, and images in Word
documents.  Used by the process_flow pipeline to parse the reference
document (첨부파일4) and extract the process flow template structure.

Usage:
    from webapp.backend.services.word_parser import parse_word, find_tables_near

    doc_info = parse_word("/path/to/reference.docx")
    # or from bytes (S3 sessions)
    doc_info = parse_word_from_bytes(docx_bytes)
"""

import io
import logging
import re
from dataclasses import dataclass, field
from typing import Optional

from docx import Document

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Data classes
# ---------------------------------------------------------------------------

@dataclass
class WordParagraph:
    """A paragraph with its index, style, and text."""
    index: int
    text: str
    style: str = ""


@dataclass
class WordCell:
    """A single table cell."""
    row: int
    col: int
    text: str


@dataclass
class WordTable:
    """A parsed table with metadata."""
    index: int
    row_count: int
    col_count: int
    cells: list[WordCell] = field(default_factory=list)
    header_row: list[str] = field(default_factory=list)
    context_paragraph: str = ""  # paragraph text immediately before the table

    def get_cell(self, row: int, col: int) -> str:
        """Get text of a specific cell."""
        for c in self.cells:
            if c.row == row and c.col == col:
                return c.text
        return ""

    def to_rows(self) -> list[list[str]]:
        """Convert to a 2D list of strings."""
        grid = [[""] * self.col_count for _ in range(self.row_count)]
        for c in self.cells:
            if 0 <= c.row < self.row_count and 0 <= c.col < self.col_count:
                grid[c.row][c.col] = c.text
        return grid

    def to_dicts(self) -> list[dict]:
        """Convert to list of dicts using the first row as header keys."""
        rows = self.to_rows()
        if len(rows) < 2:
            return []
        headers = [h.strip().replace("\n", " ") for h in rows[0]]
        return [
            {h: cell for h, cell in zip(headers, row) if h}
            for row in rows[1:]
        ]


@dataclass
class WordDocInfo:
    """Parsed Word document information."""
    paragraphs: list[WordParagraph] = field(default_factory=list)
    tables: list[WordTable] = field(default_factory=list)
    image_count: int = 0
    section_count: int = 0

    def find_paragraph(self, keyword: str) -> Optional[WordParagraph]:
        """Find first paragraph containing keyword."""
        for p in self.paragraphs:
            if keyword in p.text:
                return p
        return None

    def find_paragraphs(self, keyword: str) -> list[WordParagraph]:
        """Find all paragraphs containing keyword."""
        return [p for p in self.paragraphs if keyword in p.text]

    def find_table_near(self, keyword: str) -> Optional[WordTable]:
        """Find table whose context paragraph contains keyword."""
        for t in self.tables:
            if keyword in t.context_paragraph:
                return t
        return None


# ---------------------------------------------------------------------------
# Parsing
# ---------------------------------------------------------------------------

def _parse_document(doc: Document) -> WordDocInfo:
    """Internal: parse an already-opened Document object."""
    info = WordDocInfo()

    # Paragraphs
    for i, para in enumerate(doc.paragraphs):
        text = para.text.strip()
        style = para.style.name if para.style else ""
        if text:
            info.paragraphs.append(WordParagraph(index=i, text=text, style=style))

    # Tables — also record which paragraph came just before each table
    # Walk the document body elements in order to associate paragraphs with tables
    body = doc.element.body
    last_para_text = ""
    table_idx = 0
    for child in body:
        tag = child.tag.split("}")[-1] if "}" in child.tag else child.tag
        if tag == "p":
            t = child.text or ""
            # python-docx .text property on lxml element only gets direct text;
            # gather all text runs
            texts = []
            for node in child.iter():
                if node.text:
                    texts.append(node.text)
                if node.tail:
                    texts.append(node.tail)
            combined = "".join(texts).strip()
            if combined:
                last_para_text = combined
        elif tag == "tbl" and table_idx < len(doc.tables):
            tbl = doc.tables[table_idx]
            rows = len(tbl.rows)
            cols = len(tbl.columns) if tbl.rows else 0

            cells = []
            for r_idx, row in enumerate(tbl.rows):
                for c_idx, cell in enumerate(row.cells):
                    cells.append(WordCell(row=r_idx, col=c_idx, text=cell.text.strip()))

            header = [cell.text.strip() for cell in tbl.rows[0].cells] if tbl.rows else []

            info.tables.append(WordTable(
                index=table_idx,
                row_count=rows,
                col_count=cols,
                cells=cells,
                header_row=header,
                context_paragraph=last_para_text,
            ))
            table_idx += 1

    # Images
    img_count = 0
    for rel_id, rel in doc.part.rels.items():
        if "image" in rel.reltype:
            img_count += 1
    info.image_count = img_count

    # Sections
    info.section_count = len(doc.sections)

    logger.info(
        "Parsed Word: %d paragraphs, %d tables, %d images",
        len(info.paragraphs), len(info.tables), img_count,
    )
    return info


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def parse_word(docx_path: str) -> WordDocInfo:
    """Parse a Word document from a file path.

    Returns:
        WordDocInfo with paragraphs, tables, and metadata.
    """
    doc = Document(docx_path)
    return _parse_document(doc)


def parse_word_from_bytes(docx_bytes: bytes) -> WordDocInfo:
    """Parse a Word document from in-memory bytes.

    Useful for S3-based sessions.
    """
    doc = Document(io.BytesIO(docx_bytes))
    return _parse_document(doc)


def extract_process_template(doc_info: WordDocInfo) -> dict:
    """Extract the process flow template structure from a reference document.

    Looks for process-related tables (e.g., '표 4', '표 5' or tables with
    headers like '항목'/'세부사항') and returns a structured template.

    Returns:
        {
            "steps": [
                {"name": "혼합(1)", "description": "..."},
                {"name": "혼합(2)", "description": "..."},
                ...
            ],
            "parameter_fields": ["원료", "장비", "RPM", "혼합시간", ...],
            "source_table_index": int,
        }
    """
    steps = []
    param_fields = []
    source_idx = -1

    # Strategy 1: Find tables with '항목'/'세부사항' headers (process step tables)
    for tbl in doc_info.tables:
        headers_lower = [h.replace("\n", " ").strip() for h in tbl.header_row]
        if "항목" in headers_lower and "세부사항" in headers_lower:
            source_idx = tbl.index
            for row in tbl.to_rows()[1:]:  # skip header
                step_name = row[0].strip() if row else ""
                step_desc = row[1].strip() if len(row) > 1 else ""
                if step_name:
                    steps.append({"name": step_name, "description": step_desc})
            break

    # Strategy 2: Find tables near "공정" keyword in context
    if not steps:
        for tbl in doc_info.tables:
            if "공정" in tbl.context_paragraph and tbl.row_count >= 3:
                source_idx = tbl.index
                rows = tbl.to_rows()
                for row in rows[1:]:
                    name = row[0].strip() if row else ""
                    desc = " / ".join(c.strip() for c in row[1:] if c.strip())
                    if name:
                        steps.append({"name": name, "description": desc})
                break

    # Extract common parameter fields from paragraphs
    known_params = [
        "장비", "RPM", "rpm", "혼합시간", "혼합속도", "온도", "시간",
        "투입량", "충전량", "수율", "Screen", "mesh",
    ]
    for p in doc_info.paragraphs:
        for param in known_params:
            if param.lower() in p.text.lower() and param not in param_fields:
                param_fields.append(param)

    return {
        "steps": steps,
        "parameter_fields": param_fields,
        "source_table_index": source_idx,
    }
