"""Export structures as JSON + ZIP for pipeline integration."""
import io
import json
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import List

from fastapi import APIRouter, HTTPException
from fastapi.responses import Response, StreamingResponse

from webapp.backend.config import SESSIONS_DIR, USE_S3_SESSIONS, S3_SESSION_BUCKET

router = APIRouter(prefix="/api/export", tags=["export"])


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _get_s3_manager():
    from webapp.backend.services.s3_session import S3SessionManager
    return S3SessionManager(S3_SESSION_BUCKET)


def _assert_session_s3(session_id: str):
    if not _get_s3_manager().session_exists(session_id):
        raise HTTPException(404, f"Session {session_id} not found")


def _session_dir(session_id: str) -> Path:
    d = SESSIONS_DIR / session_id
    if not d.exists():
        raise HTTPException(404, f"Session {session_id} not found")
    return d


def _load_structures(session_id: str) -> List[dict]:
    if USE_S3_SESSIONS:
        mgr = _get_s3_manager()
        try:
            data = mgr.get_file(session_id, "structures.json")
            return json.loads(data)
        except KeyError:
            return []
    else:
        path = SESSIONS_DIR / session_id / "structures.json"
        if not path.exists():
            return []
        return json.loads(path.read_text())


def _read_crop(session_id: str, crop_ref: str) -> bytes:
    if USE_S3_SESSIONS:
        mgr = _get_s3_manager()
        return mgr.get_file(session_id, crop_ref)
    else:
        p = Path(crop_ref)
        if not p.exists():
            raise HTTPException(404, "Crop image not found")
        return p.read_bytes()


def _source_pdf_name(session_id: str) -> str:
    if USE_S3_SESSIONS:
        mgr = _get_s3_manager()
        keys = mgr.list_files(session_id, prefix="")
        pdf_keys = [k for k in keys if k.endswith(".pdf")]
        return pdf_keys[0] if pdf_keys else "unknown.pdf"
    else:
        pdfs = list((SESSIONS_DIR / session_id).glob("*.pdf"))
        return pdfs[0].name if pdfs else "unknown.pdf"


def _build_pipeline_structures(structures: List[dict]) -> List[dict]:
    result = []
    for s in structures:
        desc = s.get("description")
        if isinstance(desc, dict):
            desc_text = desc.get("description", "")
        else:
            desc_text = desc or ""
        result.append({
            "name": s["name"],
            "page": s["page"],
            "index": s["index"],
            "path": f"structures/{s['name']}.png",
            "size": s["size"],
            "bbox": s["bbox"],
            "description": desc_text,
        })
    return result


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------

@router.get("/{session_id}/json")
async def export_json(session_id: str):
    """Export structures.json in pipeline-compatible format."""
    if USE_S3_SESSIONS:
        _assert_session_s3(session_id)
    else:
        _session_dir(session_id)

    structures = _load_structures(session_id)
    source_pdf = _source_pdf_name(session_id)

    export_data = {
        "source_pdf": source_pdf,
        "extraction_date": datetime.now(timezone.utc).isoformat(),
        "structures": _build_pipeline_structures(structures),
    }
    return export_data


@router.get("/{session_id}/zip")
async def export_zip(session_id: str):
    """Export structures.json + cropped images as a ZIP file.

    - Local mode: streams the ZIP directly.
    - S3 mode: builds the ZIP, uploads to S3, returns a presigned download URL.
    """
    if USE_S3_SESSIONS:
        _assert_session_s3(session_id)
    else:
        _session_dir(session_id)

    structures = _load_structures(session_id)
    if not structures:
        raise HTTPException(400, "No structures to export")

    source_pdf = _source_pdf_name(session_id)
    export_data = {
        "source_pdf": source_pdf,
        "extraction_date": datetime.now(timezone.utc).isoformat(),
        "structures": _build_pipeline_structures(structures),
    }

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("structures.json", json.dumps(export_data, ensure_ascii=False, indent=2))
        for s in structures:
            try:
                crop_bytes = _read_crop(session_id, s["crop_path"])
                arcname = f"structures/{s['name']}.png"
                zf.writestr(arcname, crop_bytes)
            except (HTTPException, KeyError):
                pass
    buf.seek(0)

    zip_bytes = buf.getvalue()
    filename = f"structures_{session_id}.zip"

    if USE_S3_SESSIONS:
        mgr = _get_s3_manager()
        zip_key = f"exports/{filename}"
        mgr.put_file(session_id, zip_key, zip_bytes)
        presigned_url = mgr.download_presigned_url(session_id, zip_key, filename=filename)
        return {"download_url": presigned_url, "filename": filename}

    return StreamingResponse(
        io.BytesIO(zip_bytes),
        media_type="application/zip",
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )


@router.get("/{session_id}/crop/{index}")
async def get_crop_image(session_id: str, index: int):
    """Get a single cropped structure image."""
    structures = _load_structures(session_id)
    if index < 0 or index >= len(structures):
        raise HTTPException(404, f"Structure index {index} not found")

    crop_bytes = _read_crop(session_id, structures[index]["crop_path"])
    return Response(content=crop_bytes, media_type="image/png")
