"""PDF upload and page rendering endpoints."""
import uuid
import shutil
import tempfile
from pathlib import Path

from fastapi import APIRouter, HTTPException, UploadFile, File
from fastapi.responses import Response

from webapp.backend.config import (
    SESSIONS_DIR, ALLOWED_MIME_TYPES, MAX_FILE_SIZE,
    PDF_MAGIC_BYTES, DEFAULT_DPI, THUMBNAIL_DPI, MAX_CONCURRENT_SESSIONS,
    USE_S3_SESSIONS, S3_SESSION_BUCKET,
)
from webapp.backend.services import pdf_renderer

router = APIRouter(prefix="/api/pdf", tags=["pdf"])


def _get_s3_manager():
    from webapp.backend.services.s3_session import S3SessionManager
    return S3SessionManager(S3_SESSION_BUCKET)


# ---------------------------------------------------------------------------
# Local filesystem helpers
# ---------------------------------------------------------------------------

def _session_dir(session_id: str) -> Path:
    d = SESSIONS_DIR / session_id
    if not d.exists():
        raise HTTPException(404, f"Session {session_id} not found")
    return d


def _pdf_path_local(session_id: str) -> str:
    d = _session_dir(session_id)
    pdfs = list(d.glob("*.pdf"))
    if not pdfs:
        raise HTTPException(404, "No PDF in session")
    return str(pdfs[0])


# ---------------------------------------------------------------------------
# S3 helpers
# ---------------------------------------------------------------------------

def _assert_session_s3(session_id: str):
    mgr = _get_s3_manager()
    if not mgr.session_exists(session_id):
        raise HTTPException(404, f"Session {session_id} not found")


def _download_pdf_to_tmp(session_id: str) -> str:
    """Download the session PDF from S3 to a /tmp file and return the path."""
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


# ---------------------------------------------------------------------------
# Upload endpoints
# ---------------------------------------------------------------------------

@router.post("/upload")
async def upload_pdf(file: UploadFile = File(...)):
    """Upload a PDF.

    - Local mode: saves to filesystem, returns session metadata.
    - Lambda/S3 mode: returns a presigned PUT URL for direct S3 upload.
      The client must PUT the file to the presigned URL, then call
      POST /api/pdf/{session_id}/confirm.
    """
    # Validate MIME type
    if file.content_type not in ALLOWED_MIME_TYPES:
        raise HTTPException(400, "PDF 파일만 업로드 가능합니다")

    # Read content
    content = await file.read()

    # Validate magic bytes
    if not content[:5].startswith(PDF_MAGIC_BYTES):
        raise HTTPException(400, "유효한 PDF 파일이 아닙니다")

    # Validate size
    if len(content) > MAX_FILE_SIZE:
        raise HTTPException(413, f"파일 크기가 {MAX_FILE_SIZE // (1024*1024)}MB를 초과합니다")

    if USE_S3_SESSIONS:
        mgr = _get_s3_manager()
        session_id = mgr.create_session()
        filename = file.filename or "upload.pdf"

        # Upload the PDF directly (client already sent the bytes to us)
        mgr.put_file(session_id, filename, content)

        # Get page info — write to /tmp first
        tmp_path = f"/tmp/{session_id}_{filename}"
        Path(tmp_path).write_bytes(content)
        pages = pdf_renderer.get_page_info(tmp_path)
        Path(tmp_path).unlink(missing_ok=True)

        return {
            "session_id": session_id,
            "filename": filename,
            "file_size": len(content),
            "page_count": len(pages),
            "pages": pages,
        }

    # --- Local filesystem mode ---
    SESSIONS_DIR.mkdir(parents=True, exist_ok=True)
    existing = [d for d in SESSIONS_DIR.iterdir() if d.is_dir()]
    if len(existing) >= MAX_CONCURRENT_SESSIONS:
        oldest = min(existing, key=lambda d: d.stat().st_mtime)
        shutil.rmtree(oldest)

    session_id = uuid.uuid4().hex[:12]
    session_dir = SESSIONS_DIR / session_id
    session_dir.mkdir(parents=True)

    pdf_path = session_dir / (file.filename or "upload.pdf")
    pdf_path.write_bytes(content)

    pages = pdf_renderer.get_page_info(str(pdf_path))

    return {
        "session_id": session_id,
        "filename": file.filename,
        "file_size": len(content),
        "page_count": len(pages),
        "pages": pages,
    }


@router.post("/presign")
async def presign_upload(filename: str, content_type: str = "application/pdf"):
    """(S3 mode only) Request a presigned PUT URL for direct browser-to-S3 upload.

    Returns ``{"session_id": str, "presigned_url": str, "key": str}``.
    The client should:
      1. PUT the file bytes to ``presigned_url`` with ``Content-Type: application/pdf``.
      2. Call ``POST /api/pdf/{session_id}/confirm?filename=<filename>``.
    """
    if not USE_S3_SESSIONS:
        raise HTTPException(400, "Presigned upload only available in Lambda/S3 mode")

    mgr = _get_s3_manager()
    session_id = mgr.create_session()
    result = mgr.upload_presigned_url(session_id, filename, content_type=content_type)

    return {
        "session_id": session_id,
        "presigned_url": result["url"],
        "key": result["key"],
    }


@router.post("/{session_id}/confirm")
async def confirm_upload(session_id: str, filename: str):
    """(S3 mode only) Called after the client finishes uploading to the presigned URL.

    Downloads the PDF from S3 to /tmp, reads page info, returns metadata.
    """
    if not USE_S3_SESSIONS:
        raise HTTPException(400, "Confirm endpoint only available in Lambda/S3 mode")

    _assert_session_s3(session_id)
    mgr = _get_s3_manager()

    if not mgr.object_exists(session_id, filename):
        raise HTTPException(404, f"File {filename} not found in session {session_id}")

    data = mgr.get_file(session_id, filename)
    tmp_path = f"/tmp/{session_id}_{filename.replace('/', '_')}"
    Path(tmp_path).write_bytes(data)

    try:
        pages = pdf_renderer.get_page_info(tmp_path)
    finally:
        Path(tmp_path).unlink(missing_ok=True)

    return {
        "session_id": session_id,
        "filename": filename,
        "file_size": len(data),
        "page_count": len(pages),
        "pages": pages,
    }


# ---------------------------------------------------------------------------
# Page rendering endpoints
# ---------------------------------------------------------------------------

@router.get("/{session_id}/pages")
async def list_pages(session_id: str):
    """List pages with metadata."""
    if USE_S3_SESSIONS:
        _assert_session_s3(session_id)
        tmp_path = _download_pdf_to_tmp(session_id)
        try:
            pages = pdf_renderer.get_page_info(tmp_path)
        finally:
            Path(tmp_path).unlink(missing_ok=True)
    else:
        pdf_path = _pdf_path_local(session_id)
        pages = pdf_renderer.get_page_info(pdf_path)
    return {"session_id": session_id, "pages": pages}


@router.get("/{session_id}/pages/{page_num}")
async def get_page_image(session_id: str, page_num: int, dpi: int = DEFAULT_DPI):
    """Render a page as PNG image."""
    if USE_S3_SESSIONS:
        _assert_session_s3(session_id)
        mgr = _get_s3_manager()
        cache_key = f"cache/page_{page_num}_{dpi}.png"

        if mgr.object_exists(session_id, cache_key):
            img_bytes = mgr.get_file(session_id, cache_key)
        else:
            tmp_path = _download_pdf_to_tmp(session_id)
            try:
                try:
                    img_bytes = pdf_renderer.render_page(tmp_path, page_num, dpi=dpi)
                except ValueError as e:
                    raise HTTPException(400, str(e))
            finally:
                Path(tmp_path).unlink(missing_ok=True)
            mgr.put_file(session_id, cache_key, img_bytes)
    else:
        pdf_path = _pdf_path_local(session_id)
        cache_path = SESSIONS_DIR / session_id / f"page_{page_num}_{dpi}.png"
        if cache_path.exists():
            img_bytes = cache_path.read_bytes()
        else:
            try:
                img_bytes = pdf_renderer.render_page(pdf_path, page_num, dpi=dpi)
            except ValueError as e:
                raise HTTPException(400, str(e))
            cache_path.write_bytes(img_bytes)

    return Response(content=img_bytes, media_type="image/png")


@router.get("/{session_id}/pages/{page_num}/thumbnail")
async def get_page_thumbnail(session_id: str, page_num: int):
    """Render a low-res thumbnail."""
    if USE_S3_SESSIONS:
        _assert_session_s3(session_id)
        mgr = _get_s3_manager()
        cache_key = f"cache/thumb_{page_num}.png"

        if mgr.object_exists(session_id, cache_key):
            img_bytes = mgr.get_file(session_id, cache_key)
        else:
            tmp_path = _download_pdf_to_tmp(session_id)
            try:
                try:
                    img_bytes = pdf_renderer.render_thumbnail(tmp_path, page_num, dpi=THUMBNAIL_DPI)
                except ValueError as e:
                    raise HTTPException(400, str(e))
            finally:
                Path(tmp_path).unlink(missing_ok=True)
            mgr.put_file(session_id, cache_key, img_bytes)
    else:
        pdf_path = _pdf_path_local(session_id)
        cache_path = SESSIONS_DIR / session_id / f"thumb_{page_num}.png"
        if cache_path.exists():
            img_bytes = cache_path.read_bytes()
        else:
            try:
                img_bytes = pdf_renderer.render_thumbnail(pdf_path, page_num, dpi=THUMBNAIL_DPI)
            except ValueError as e:
                raise HTTPException(400, str(e))
            cache_path.write_bytes(img_bytes)

    return Response(content=img_bytes, media_type="image/png")


@router.delete("/{session_id}")
async def delete_session(session_id: str):
    """Delete a session and all its data."""
    if USE_S3_SESSIONS:
        _assert_session_s3(session_id)
        _get_s3_manager().delete_session(session_id)
    else:
        d = _session_dir(session_id)
        shutil.rmtree(d)
    return {"deleted": session_id}
