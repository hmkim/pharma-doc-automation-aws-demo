"""Chemical structure detection, cropping, and description endpoints."""
import json
from pathlib import Path
from typing import List, Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from webapp.backend.config import (
    SESSIONS_DIR, DEFAULT_DPI,
    USE_S3_SESSIONS, S3_SESSION_BUCKET,
)
from webapp.backend.services import pdf_renderer, bedrock_vision

router = APIRouter(prefix="/api/structures", tags=["structures"])


class BboxModel(BaseModel):
    x: int
    y: int
    width: int
    height: int


class CropRequest(BaseModel):
    page_num: int
    bbox: BboxModel
    name: str = ""


class UpdateRequest(BaseModel):
    name: Optional[str] = None
    bbox: Optional[BboxModel] = None


# ---------------------------------------------------------------------------
# S3 helpers
# ---------------------------------------------------------------------------

def _get_s3_manager():
    from webapp.backend.services.s3_session import S3SessionManager
    return S3SessionManager(S3_SESSION_BUCKET)


def _assert_session_s3(session_id: str):
    mgr = _get_s3_manager()
    if not mgr.session_exists(session_id):
        raise HTTPException(404, f"Session {session_id} not found")


def _load_structures_s3(session_id: str) -> List[dict]:
    mgr = _get_s3_manager()
    try:
        data = mgr.get_file(session_id, "structures.json")
        return json.loads(data)
    except KeyError:
        return []


def _save_structures_s3(session_id: str, structures: List[dict]):
    mgr = _get_s3_manager()
    mgr.put_file(
        session_id,
        "structures.json",
        json.dumps(structures, ensure_ascii=False, indent=2).encode(),
    )


def _download_pdf_to_tmp_s3(session_id: str) -> str:
    """Download the session PDF from S3 to /tmp and return the path."""
    mgr = _get_s3_manager()
    keys = mgr.list_files(session_id, prefix="")
    pdf_keys = [k for k in keys if k.endswith(".pdf")]
    if not pdf_keys:
        raise HTTPException(404, "No PDF in session")
    pdf_key = pdf_keys[0]
    data = mgr.get_file(session_id, pdf_key)
    tmp_path = f"/tmp/{session_id}_{pdf_key.replace('/', '_')}"
    Path(tmp_path).write_bytes(data)
    return tmp_path


def _get_page_image_s3(session_id: str, page_num: int, dpi: int) -> bytes:
    """Return rendered page bytes, using S3 cache when available."""
    mgr = _get_s3_manager()
    cache_key = f"cache/page_{page_num}_{dpi}.png"

    if mgr.object_exists(session_id, cache_key):
        return mgr.get_file(session_id, cache_key)

    tmp_path = _download_pdf_to_tmp_s3(session_id)
    try:
        img_bytes = pdf_renderer.render_page(tmp_path, page_num, dpi=dpi)
    except ValueError as e:
        raise HTTPException(400, str(e))
    finally:
        Path(tmp_path).unlink(missing_ok=True)

    mgr.put_file(session_id, cache_key, img_bytes)
    return img_bytes


# ---------------------------------------------------------------------------
# Local filesystem helpers
# ---------------------------------------------------------------------------

def _session_dir(session_id: str) -> Path:
    d = SESSIONS_DIR / session_id
    if not d.exists():
        raise HTTPException(404, f"Session {session_id} not found")
    return d


def _structures_path(session_id: str) -> Path:
    return SESSIONS_DIR / session_id / "structures.json"


def _load_structures_local(session_id: str) -> List[dict]:
    path = _structures_path(session_id)
    if not path.exists():
        return []
    return json.loads(path.read_text())


def _save_structures_local(session_id: str, structures: List[dict]):
    path = _structures_path(session_id)
    path.write_text(json.dumps(structures, ensure_ascii=False, indent=2))


def _pdf_path_local(session_id: str) -> str:
    d = _session_dir(session_id)
    pdfs = list(d.glob("*.pdf"))
    if not pdfs:
        raise HTTPException(404, "No PDF in session")
    return str(pdfs[0])


# ---------------------------------------------------------------------------
# Unified helpers (dispatch based on USE_S3_SESSIONS)
# ---------------------------------------------------------------------------

def _load_structures(session_id: str) -> List[dict]:
    if USE_S3_SESSIONS:
        return _load_structures_s3(session_id)
    return _load_structures_local(session_id)


def _save_structures(session_id: str, structures: List[dict]):
    if USE_S3_SESSIONS:
        _save_structures_s3(session_id, structures)
    else:
        _save_structures_local(session_id, structures)


def _assert_session(session_id: str):
    if USE_S3_SESSIONS:
        _assert_session_s3(session_id)
    else:
        _session_dir(session_id)  # raises 404 if missing


def _get_page_image(session_id: str, page_num: int, dpi: int) -> bytes:
    if USE_S3_SESSIONS:
        return _get_page_image_s3(session_id, page_num, dpi)

    # Local
    pdf_path = _pdf_path_local(session_id)
    cache_path = SESSIONS_DIR / session_id / f"page_{page_num}_{dpi}.png"
    if cache_path.exists():
        return cache_path.read_bytes()
    try:
        img_bytes = pdf_renderer.render_page(pdf_path, page_num, dpi=dpi)
    except ValueError as e:
        raise HTTPException(400, str(e))
    cache_path.write_bytes(img_bytes)
    return img_bytes


def _save_crop(session_id: str, idx: int, name: str, cropped: bytes) -> str:
    """Save a crop image and return a stable identifier (S3 key or file path)."""
    if USE_S3_SESSIONS:
        mgr = _get_s3_manager()
        key = f"crops/{idx}_{name}.png"
        mgr.put_file(session_id, key, cropped)
        return key  # stored as relative key
    else:
        crops_dir = SESSIONS_DIR / session_id / "crops"
        crops_dir.mkdir(exist_ok=True)
        crop_path = crops_dir / f"{idx}_{name}.png"
        crop_path.write_bytes(cropped)
        return str(crop_path)


def _read_crop(session_id: str, crop_ref: str) -> bytes:
    """Read crop bytes given the stored crop_path (local abs path or S3 key)."""
    if USE_S3_SESSIONS:
        mgr = _get_s3_manager()
        return mgr.get_file(session_id, crop_ref)
    else:
        p = Path(crop_ref)
        if not p.exists():
            raise HTTPException(404, "Crop image not found")
        return p.read_bytes()


def _delete_crop(session_id: str, crop_ref: str):
    """Delete a crop image (S3 object or local file)."""
    if USE_S3_SESSIONS:
        try:
            mgr = _get_s3_manager()
            mgr._s3.delete_object(
                Bucket=mgr._bucket,
                Key=mgr._key(session_id, crop_ref),
            )
        except Exception:
            pass
    else:
        p = Path(crop_ref)
        if p.exists():
            p.unlink()


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------

@router.get("/{session_id}")
async def list_structures(session_id: str):
    """List all detected/cropped structures for a session."""
    _assert_session(session_id)
    structures = _load_structures(session_id)
    return {"session_id": session_id, "structures": structures}


@router.post("/{session_id}/detect")
async def detect_structures(session_id: str, page_num: int):
    """Auto-detect chemical structures on a page using Bedrock Vision."""
    _assert_session(session_id)
    page_img = _get_page_image(session_id, page_num, DEFAULT_DPI)

    detected = bedrock_vision.detect_structures(page_img, page_num)

    structures = _load_structures(session_id)
    new_structures = []

    for det in detected:
        bbox = det.get("bbox", {})
        name = det.get("name", f"structure_{len(structures) + len(new_structures) + 1}")

        try:
            cropped = pdf_renderer.crop_region(page_img, bbox)
        except Exception:
            continue

        idx = len(structures) + len(new_structures)
        crop_ref = _save_crop(session_id, idx, name, cropped)

        new_structures.append({
            "index": idx,
            "name": name,
            "page": page_num,
            "bbox": bbox,
            "crop_path": crop_ref,
            "size": len(cropped),
            "description": None,
        })

    structures.extend(new_structures)
    _save_structures(session_id, structures)

    return {
        "session_id": session_id,
        "page_num": page_num,
        "detected_count": len(new_structures),
        "structures": new_structures,
    }


@router.post("/{session_id}/crop")
async def crop_structure(session_id: str, req: CropRequest):
    """Manually crop a structure region."""
    _assert_session(session_id)
    page_img = _get_page_image(session_id, req.page_num, DEFAULT_DPI)

    bbox = req.bbox.dict()
    cropped = pdf_renderer.crop_region(page_img, bbox)

    structures = _load_structures(session_id)
    idx = len(structures)
    name = req.name or f"structure_{idx + 1}"
    crop_ref = _save_crop(session_id, idx, name, cropped)

    structure = {
        "index": idx,
        "name": name,
        "page": req.page_num,
        "bbox": bbox,
        "crop_path": crop_ref,
        "size": len(cropped),
        "description": None,
    }
    structures.append(structure)
    _save_structures(session_id, structures)

    return structure


@router.post("/{session_id}/{index}/describe")
async def describe_structure(session_id: str, index: int):
    """Get Bedrock Vision description for a cropped structure."""
    structures = _load_structures(session_id)
    if index < 0 or index >= len(structures):
        raise HTTPException(404, f"Structure index {index} not found")

    s = structures[index]
    crop_bytes = _read_crop(session_id, s["crop_path"])
    description = bedrock_vision.describe_structure(crop_bytes)

    s["description"] = description
    _save_structures(session_id, structures)

    return {"index": index, "description": description}


@router.post("/{session_id}/describe-all")
async def describe_all_structures(session_id: str):
    """Get Bedrock Vision descriptions for all structures without descriptions."""
    structures = _load_structures(session_id)
    updated = []

    for s in structures:
        if s.get("description"):
            continue
        try:
            crop_bytes = _read_crop(session_id, s["crop_path"])
        except (HTTPException, KeyError):
            continue
        description = bedrock_vision.describe_structure(crop_bytes)
        s["description"] = description
        updated.append(s["index"])

    _save_structures(session_id, structures)
    return {"updated_indices": updated, "total": len(structures)}


@router.patch("/{session_id}/{index}")
async def update_structure(session_id: str, index: int, req: UpdateRequest):
    """Update structure name or bbox."""
    structures = _load_structures(session_id)
    if index < 0 or index >= len(structures):
        raise HTTPException(404, f"Structure index {index} not found")

    s = structures[index]
    if req.name is not None:
        s["name"] = req.name
    if req.bbox is not None:
        page_num = s["page"]
        page_img = _get_page_image(session_id, page_num, DEFAULT_DPI)
        bbox = req.bbox.dict()
        cropped = pdf_renderer.crop_region(page_img, bbox)
        crop_ref = _save_crop(session_id, index, s["name"], cropped)
        s["bbox"] = bbox
        s["crop_path"] = crop_ref
        s["size"] = len(cropped)
        s["description"] = None  # Reset description after re-crop

    _save_structures(session_id, structures)
    return s


@router.delete("/{session_id}/{index}")
async def delete_structure(session_id: str, index: int):
    """Delete a structure."""
    structures = _load_structures(session_id)
    if index < 0 or index >= len(structures):
        raise HTTPException(404, f"Structure index {index} not found")

    removed = structures.pop(index)
    for i, s in enumerate(structures):
        s["index"] = i

    _save_structures(session_id, structures)
    _delete_crop(session_id, removed.get("crop_path", ""))

    return {"deleted": index, "remaining": len(structures)}
