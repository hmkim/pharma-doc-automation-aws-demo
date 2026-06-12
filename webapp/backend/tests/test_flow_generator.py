"""Tests for process flow Word document generator."""
import pytest

from webapp.backend.services.flow_generator import (
    generate_process_flow,
    verify_process_flow,
)


SAMPLE_DATA = {
    "product_name": "테스트제품 600mg",
    "document_number": "PV-OTT-08",
    "batch_size": "200,000 Tab",
    "materials": [
        {
            "category": "주성분",
            "name": "티옥트산",
            "code": "51000256",
            "spec": "KP",
            "amount_per_tab": "600.0 mg",
            "amount_per_batch": "120,000 g",
        },
        {
            "category": "붕해제",
            "name": "저치환히드록시프로필셀룰로오스",
            "spec": "KP",
            "amount_per_tab": "157.0 mg",
            "amount_per_batch": "31,400 g",
        },
    ],
    "steps": [
        {
            "name": "혼합-①",
            "equipment": "High Speed Mixer (PTMX16)",
            "parameters": {
                "Agitator": "120 rpm",
                "Chopper": "1,000 rpm",
                "혼합시간": "5분",
            },
            "materials_in": ["티옥트산: 120,000g", "저치환HPC: 31,400g"],
            "controls": ["IPC: 혼합균일성"],
        },
        {
            "name": "건조",
            "equipment": "유동층건조기 (PTGR18)",
            "parameters": {
                "In-let온도": "38±5°C",
                "건조시간": "60분",
            },
            "materials_in": ["혼합물"],
            "controls": ["IPC: 건조감량"],
        },
        {
            "name": "코팅",
            "equipment": "Coating Pan (PTCO16)",
            "parameters": {"분무속도": "7 rpm"},
            "materials_in": ["정제", "코팅액"],
            "materials_out": "완제품(코팅정)",
            "controls": [],
        },
    ],
}


class TestGenerateProcessFlow:
    def test_basic_generation(self):
        result = generate_process_flow(SAMPLE_DATA)
        assert isinstance(result, bytes)
        assert len(result) > 10000  # Should be a valid docx
        assert result[:4] == b"PK\x03\x04"  # ZIP header (docx format)

    def test_verify_generated(self):
        docx_bytes = generate_process_flow(SAMPLE_DATA)
        v = verify_process_flow(docx_bytes)
        assert v["pass"] is True
        assert v["step_count"] == 3
        assert v["has_flow_table"] is True
        assert v["has_materials_table"] is True

    def test_empty_steps(self):
        data = {"product_name": "Empty", "steps": [], "materials": []}
        docx_bytes = generate_process_flow(data)
        v = verify_process_flow(docx_bytes)
        # Should still generate a document, but with warnings
        assert v["step_count"] == 0

    def test_steps_without_materials(self):
        data = {
            "steps": [
                {"name": "Step1", "parameters": {"RPM": "100"}, "materials_in": [], "controls": []},
            ],
            "materials": [],
        }
        docx_bytes = generate_process_flow(data)
        v = verify_process_flow(docx_bytes)
        assert v["step_count"] == 1
        assert v["has_flow_table"] is True

    def test_single_step(self):
        data = {
            "steps": [
                {
                    "name": "혼합",
                    "equipment": "Mixer",
                    "parameters": {"RPM": "21"},
                    "materials_in": ["A", "B"],
                    "materials_out": "혼합물",
                    "controls": ["IPC"],
                },
            ],
        }
        docx_bytes = generate_process_flow(data)
        v = verify_process_flow(docx_bytes)
        assert v["pass"] is True
        assert v["step_count"] == 1

    def test_many_steps(self):
        data = {
            "steps": [
                {"name": f"Step{i}", "parameters": {}, "materials_in": [], "controls": []}
                for i in range(10)
            ],
        }
        docx_bytes = generate_process_flow(data)
        v = verify_process_flow(docx_bytes)
        assert v["step_count"] == 10
