"""Unified task API router.

Endpoints:
  POST /api/task/{task_type}/upload   — upload files for a task
  POST /api/task/{task_type}/run      — start pipeline execution
  GET  /api/task/{task_type}/status/{session_id} — SSE progress stream
  GET  /api/task/{task_type}/result/{session_id} — get result data
  GET  /api/task/{task_type}/download/{session_id} — download generated file
  PUT  /api/task/{task_type}/result/{session_id} — update editable text (task 3)
"""
import asyncio
import json
import logging
import os
import uuid
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, UploadFile, Request
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from typing import Optional
from pydantic import BaseModel
from sse_starlette.sse import EventSourceResponse

from webapp.backend.auth.cognito import require_auth, require_auth_or_query_token
from webapp.backend.config import (
    SESSIONS_DIR,
    USE_S3_SESSIONS,
    S3_SESSION_BUCKET,
    TASK_ALLOWED_EXTENSIONS,
    TASK_MAGIC_BYTES,
    MAX_FILE_SIZE,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/task", tags=["tasks"])

TaskType = Literal["impurity", "process_flow", "stability"]
VALID_TASK_TYPES: set[str] = {"impurity", "process_flow", "process-flow", "stability"}

# In-memory job state: session_id -> {status, events[], result, owner}
_jobs: dict[str, dict] = {}


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _normalize_task_type(t: str) -> str:
    return t.replace("-", "_")


def _validate_task_type(task_type: str) -> str:
    """Validate and return normalized task type."""
    if task_type not in VALID_TASK_TYPES:
        raise HTTPException(400, f"Invalid task type: {task_type}")
    return _normalize_task_type(task_type)


_RESULT_META_KEY = "output/result_meta.json"


def _persist_result(session_id: str, job: dict) -> None:
    """Save completed job metadata + result to storage so it survives restarts."""
    meta = {
        "task_type": job.get("task_type"),
        "status": job["status"],
        "owner": job.get("owner", ""),
        "result": job.get("result"),
    }
    _write_file(session_id, _RESULT_META_KEY, json.dumps(meta, ensure_ascii=False).encode())


def _restore_job(session_id: str) -> Optional[dict]:
    """Try to restore a completed job from storage."""
    try:
        data = _read_file(session_id, _RESULT_META_KEY)
        meta = json.loads(data)
        job = {
            "task_type": meta.get("task_type"),
            "status": meta.get("status", "done"),
            "events": [],
            "result": meta.get("result"),
            "error": None,
            "owner": meta.get("owner", ""),
        }
        _jobs[session_id] = job
        logger.info("Restored job %s from storage", session_id)
        return job
    except (KeyError, FileNotFoundError, json.JSONDecodeError):
        return None


def _get_job_for_user(session_id: str, user: dict) -> dict:
    """Get job and verify ownership. Raises 404 if not found, 403 if wrong owner."""
    job = _jobs.get(session_id)
    # Try to restore from S3/disk if not in memory (e.g. after restart)
    if not job:
        job = _restore_job(session_id)
    if not job:
        raise HTTPException(404, "Session not found")
    owner = job.get("owner")
    user_sub = user.get("sub", "")
    # Enforce ownership check (skip only for local dev dummy user)
    if owner and user_sub and owner != user_sub and user_sub != "local-dev":
        raise HTTPException(403, "Access denied: session belongs to another user")
    return job


def _session_dir(session_id: str) -> Path:
    return SESSIONS_DIR / session_id


def _get_s3():
    """Lazy S3 session manager (imported only when needed)."""
    from webapp.backend.services.s3_session import S3SessionManager
    return S3SessionManager(S3_SESSION_BUCKET)


async def _save_upload(session_id: str, slot: str, upload: UploadFile) -> dict:
    """Save an uploaded file to local disk or S3. Returns file metadata."""
    data = await upload.read()
    if len(data) > MAX_FILE_SIZE:
        raise HTTPException(413, f"File too large: {len(data)} bytes (max {MAX_FILE_SIZE})")

    filename = upload.filename or f"{slot}.bin"
    ext = os.path.splitext(filename)[1].lower()

    # Validate extension
    if ext not in TASK_ALLOWED_EXTENSIONS:
        raise HTTPException(400, f"Unsupported file type: {ext}")

    # Validate magic bytes
    expected_magic = TASK_MAGIC_BYTES.get(ext)
    if expected_magic and not data[:len(expected_magic)] == expected_magic:
        raise HTTPException(400, f"File content does not match extension {ext}")

    # Save
    key = f"uploads/{slot}{ext}"
    if USE_S3_SESSIONS:
        _get_s3().put_file(session_id, key, data)
    else:
        dest = _session_dir(session_id) / key
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(data)

    return {"slot": slot, "filename": filename, "size": len(data)}


def _read_file(session_id: str, key: str) -> bytes:
    """Read a file from local disk or S3."""
    if USE_S3_SESSIONS:
        return _get_s3().get_file(session_id, key)
    path = _session_dir(session_id) / key
    if not path.exists():
        raise KeyError(str(path))
    return path.read_bytes()


def _write_file(session_id: str, key: str, data: bytes) -> None:
    """Write a file to local disk or S3."""
    if USE_S3_SESSIONS:
        _get_s3().put_file(session_id, key, data)
    else:
        dest = _session_dir(session_id) / key
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(data)


def _file_exists(session_id: str, key: str) -> bool:
    if USE_S3_SESSIONS:
        return _get_s3().object_exists(session_id, key)
    return (_session_dir(session_id) / key).exists()


# ---------------------------------------------------------------------------
# POST /upload — multipart file upload
# ---------------------------------------------------------------------------

@router.post("/{task_type}/upload")
async def upload_files(task_type: str, request: Request, user=Depends(require_auth)):
    task_type = _validate_task_type(task_type)

    form = await request.form()
    if not form:
        raise HTTPException(400, "No files uploaded")

    session_id = uuid.uuid4().hex[:12]

    # Create session directory / sentinel
    if USE_S3_SESSIONS:
        _get_s3().create_session()
    else:
        _session_dir(session_id).mkdir(parents=True, exist_ok=True)

    files_meta = []
    for slot, upload in form.multi_items():
        if not hasattr(upload, "read"):
            continue
        meta = await _save_upload(session_id, slot, upload)
        files_meta.append(meta)

    if not files_meta:
        raise HTTPException(400, "No valid files in upload")

    # Initialize job state with owner binding
    _jobs[session_id] = {
        "task_type": task_type,
        "status": "uploaded",
        "events": [],
        "result": None,
        "error": None,
        "owner": user.get("sub", ""),
    }

    return {"session_id": session_id, "files": files_meta}


# ---------------------------------------------------------------------------
# POST /run — start pipeline
# ---------------------------------------------------------------------------

import re

_PAGE_RANGE_PATTERN = re.compile(r"^\d+(-\d+)?(,\d+(-\d+)?)*$")


class RunRequest(BaseModel):
    session_id: str
    page_ranges: Optional[str] = None  # e.g. "7-12" or "1-5,7-12"

    @classmethod
    def _validate_page_ranges(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return v
        v = v.strip()
        if not v:
            return None
        if not _PAGE_RANGE_PATTERN.match(v):
            raise ValueError("Invalid page_ranges format. Use e.g. '7-12' or '1-5,7-12'")
        # Validate individual ranges
        for part in v.split(","):
            nums = [int(n) for n in part.split("-")]
            if any(n < 1 or n > 500 for n in nums):
                raise ValueError("Page numbers must be between 1 and 500")
            if len(nums) == 2 and nums[0] > nums[1]:
                raise ValueError(f"Invalid range: {part} (start > end)")
        return v

    def __init__(self, **data):
        super().__init__(**data)
        # Pydantic v2 doesn't have @validator, so validate in __init__
        self.page_ranges = self._validate_page_ranges(self.page_ranges)


@router.post("/{task_type}/run")
async def run_task(task_type: str, body: RunRequest, user=Depends(require_auth)):
    task_type = _validate_task_type(task_type)
    session_id = body.session_id

    job = _get_job_for_user(session_id, user)
    if job["status"] == "running":
        raise HTTPException(409, "Task is already running")

    job["status"] = "running"
    job["events"] = []
    job["result"] = None
    job["error"] = None
    job["options"] = {"page_ranges": body.page_ranges}

    # Launch pipeline in background
    asyncio.create_task(_run_pipeline(task_type, session_id))

    return {"status": "started"}


async def _run_pipeline(task_type: str, session_id: str):
    """Execute the task pipeline and push SSE events."""
    import time as _time
    job = _jobs[session_id]
    pipeline_start = _time.time()

    def emit(step: int, label: str, status: str, progress: float, detail: str = ""):
        elapsed = round(_time.time() - pipeline_start, 1)
        event = {
            "step": step,
            "label": label,
            "status": status,
            "detail": detail,
            "progress": round(progress * 100),
            "elapsed": elapsed,
        }
        job["events"].append(("progress", event))
        # Structured log for CloudWatch debugging
        logger.info(
            "[pipeline:%s:%s] step=%d label=%s status=%s progress=%.0f%% elapsed=%.1fs detail=%s",
            task_type, session_id, step, label, status, progress * 100, elapsed, detail,
        )

    try:
        if task_type == "impurity":
            from webapp.backend.pipelines.impurity import run_impurity_pipeline
            result = await run_impurity_pipeline(session_id, emit, _read_file, _write_file)
        elif task_type == "process_flow":
            from webapp.backend.pipelines.process_flow import run_process_flow_pipeline
            options = job.get("options", {})
            result = await run_process_flow_pipeline(
                session_id, emit, _read_file, _write_file,
                page_ranges=options.get("page_ranges"),
            )
        elif task_type == "stability":
            from webapp.backend.pipelines.stability import run_stability_pipeline
            options = job.get("options", {})
            result = await run_stability_pipeline(
                session_id, emit, _read_file, _write_file,
                page_ranges=options.get("page_ranges"),
            )
        else:
            raise ValueError(f"Unknown task type: {task_type}")

        job["status"] = "done"
        job["result"] = result
        job["events"].append(("complete", result))

        # Persist result so it survives Fargate restarts
        try:
            _persist_result(session_id, job)
        except Exception as persist_err:
            logger.warning("Failed to persist result for %s: %s", session_id, persist_err)

    except Exception as e:
        logger.exception("Pipeline error for session %s", session_id)
        job["status"] = "error"
        job["error"] = str(e)
        job["events"].append(("error_event", {"message": str(e)}))


# ---------------------------------------------------------------------------
# GET /status/{session_id} — SSE progress stream
# ---------------------------------------------------------------------------

@router.get("/{task_type}/status/{session_id}")
async def task_status_stream(task_type: str, session_id: str, user=Depends(require_auth_or_query_token)):
    task_type = _validate_task_type(task_type)

    job = _get_job_for_user(session_id, user)

    async def event_generator():
        sent = 0
        idle_ticks = 0
        while True:
            # Send any new events
            while sent < len(job["events"]):
                event_type, data = job["events"][sent]
                yield {"event": event_type, "data": json.dumps(data, ensure_ascii=False)}
                sent += 1
                idle_ticks = 0

                # Terminal events — stop after sending
                if event_type in ("complete", "error_event"):
                    return

            # If job is already finished and we've sent everything, exit
            if job["status"] in ("done", "error") and sent >= len(job["events"]):
                return

            await asyncio.sleep(0.5)
            idle_ticks += 1

            # Send SSE keepalive comment every ~15 seconds to prevent
            # CloudFront / ALB / proxy from closing the connection
            if idle_ticks >= 30:  # 30 * 0.5s = 15s
                yield {"event": "ping", "data": ""}
                idle_ticks = 0

    return EventSourceResponse(event_generator())


# ---------------------------------------------------------------------------
# GET /result/{session_id} — result data
# ---------------------------------------------------------------------------

@router.get("/{task_type}/result/{session_id}")
async def get_result(task_type: str, session_id: str, user=Depends(require_auth)):
    task_type = _validate_task_type(task_type)

    job = _get_job_for_user(session_id, user)
    if job["status"] != "done":
        raise HTTPException(400, f"Task not complete (status: {job['status']})")
    if not job["result"]:
        raise HTTPException(500, "Result not available")

    return job["result"]


# ---------------------------------------------------------------------------
# GET /download/{session_id} — download generated file
# ---------------------------------------------------------------------------

@router.get("/{task_type}/download/{session_id}")
async def download_result(
    task_type: str,
    session_id: str,
    format: str = "docx",
    user=Depends(require_auth),
):
    task_type = _validate_task_type(task_type)

    job = _get_job_for_user(session_id, user)

    # Determine file key and MIME type based on format parameter
    _formats = {
        "docx": (
            "output/result.docx",
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            ".docx",
        ),
        "mmd": (
            "output/result.mmd",
            "text/plain; charset=utf-8",
            ".mmd",
        ),
    }
    if format not in _formats:
        raise HTTPException(400, f"Unsupported format: {format}")

    output_key, media_type, ext = _formats[format]
    filename = f"{task_type}_result_{session_id}{ext}"

    if USE_S3_SESSIONS:
        url = _get_s3().download_presigned_url(session_id, output_key, filename=filename)
        return JSONResponse({"download_url": url, "filename": filename})
    else:
        path = _session_dir(session_id) / output_key
        if not path.exists():
            raise HTTPException(400, "Result file not found")
        return FileResponse(
            path,
            media_type=media_type,
            filename=filename,
        )


# ---------------------------------------------------------------------------
# GET /structures/{session_id}/{name} — serve cropped structure image
# ---------------------------------------------------------------------------

@router.get("/{task_type}/structures/{session_id}/{name}")
async def get_structure_image(task_type: str, session_id: str, name: str, user=Depends(require_auth)):
    _validate_task_type(task_type)
    _get_job_for_user(session_id, user)  # ownership check

    key = f"structures/{name}.png"
    try:
        data = _read_file(session_id, key)
    except (KeyError, FileNotFoundError):
        raise HTTPException(404, "Structure image not found")

    return StreamingResponse(
        iter([data]),
        media_type="image/png",
        headers={"Cache-Control": "max-age=3600"},
    )


# ---------------------------------------------------------------------------
# PUT /result/{session_id} — update editable text (task 3: stability)
# ---------------------------------------------------------------------------

class UpdateResultRequest(BaseModel):
    edited_text: str


@router.put("/{task_type}/result/{session_id}")
async def update_result(task_type: str, session_id: str, body: UpdateResultRequest, user=Depends(require_auth)):
    task_type = _validate_task_type(task_type)

    job = _get_job_for_user(session_id, user)
    if job["status"] != "done":
        raise HTTPException(400, "Task not complete")

    if job["result"]:
        job["result"]["editableText"] = body.edited_text

    # For stability task, regenerate Word file with updated commentary
    if task_type == "stability":
        try:
            from webapp.backend.services.stability_generator import rewrite_commentary_paragraph
            docx_bytes = _read_file(session_id, "output/result.docx")
            updated_bytes = rewrite_commentary_paragraph(docx_bytes, body.edited_text)
            _write_file(session_id, "output/result.docx", updated_bytes)
            logger.info("Regenerated stability Word with updated commentary for %s", session_id)
        except Exception as e:
            logger.warning("Failed to regenerate Word with commentary: %s", e)

    # Persist updated result
    try:
        _persist_result(session_id, job)
    except Exception as persist_err:
        logger.warning("Failed to persist updated result for %s: %s", session_id, persist_err)

    return {"status": "updated", "editableText": body.edited_text}
