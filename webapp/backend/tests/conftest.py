"""Shared test fixtures."""
import os
import sys
import unicodedata

import pytest

# Add project root to path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", ".."))

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))


def _find_file(keyword: str, ext: str = ".pdf") -> str:
    """Find a file by keyword in the project (handles NFD/NFC normalization)."""
    for root, dirs, files in os.walk(PROJECT_ROOT):
        # Skip deep directories (node_modules, .git, cdk.out etc.)
        depth = root.replace(PROJECT_ROOT, "").count(os.sep)
        if depth > 2:
            continue
        for f in files:
            nfc = unicodedata.normalize("NFC", f)
            if keyword in nfc and f.endswith(ext):
                return os.path.join(root, f)
    return ""


@pytest.fixture
def phase2_pdf_path():
    """Path to Phase 2 process validation PDF."""
    path = _find_file("PV-OTT", ".pdf")
    if not path:
        pytest.skip("Phase 2 PDF not found in 송부용 파일/")
    return path


@pytest.fixture
def phase3_pdf_path():
    """Path to Phase 3 stability report PDF."""
    path = _find_file("안정성결과보고서", ".pdf")
    if not path:
        pytest.skip("Phase 3 PDF not found in 송부용 파일/")
    return path


@pytest.fixture
def reference_docx_path():
    """Path to reference Word document (첨부파일4)."""
    path = _find_file("첨부파일4", ".docx")
    if not path:
        pytest.skip("Reference docx not found in 송부용 파일/")
    return path


@pytest.fixture
def phase2_pdf_bytes(phase2_pdf_path):
    """Phase 2 PDF as bytes."""
    with open(phase2_pdf_path, "rb") as f:
        return f.read()


@pytest.fixture
def phase3_pdf_bytes(phase3_pdf_path):
    """Phase 3 PDF as bytes."""
    with open(phase3_pdf_path, "rb") as f:
        return f.read()


@pytest.fixture
def reference_docx_bytes(reference_docx_path):
    """Reference Word document as bytes."""
    with open(reference_docx_path, "rb") as f:
        return f.read()
