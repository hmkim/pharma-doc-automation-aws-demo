"""FastAPI application for pharmaceutical document automation."""
import logging
import os
from pathlib import Path

# Configure structured logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.base import BaseHTTPMiddleware

from webapp.backend.config import ALLOWED_ORIGINS, USE_S3_SESSIONS, DEPLOYMENT_ENV, CORS_ALLOW_ALL
from webapp.backend.routers import pdf, structures, export, tasks


app = FastAPI(
    title="Pharma Document Automation",
    description="AI 기반 제약 문서 자동화 API — OO제약 PoC",
    version="0.2.0",
)


# ── Origin verification middleware (CloudFront → ALB defense-in-depth) ──
class OriginVerifyMiddleware(BaseHTTPMiddleware):
    """Reject requests that don't come through CloudFront."""

    async def dispatch(self, request: Request, call_next):
        # Only enforce in deployed environments
        if DEPLOYMENT_ENV in ("fargate", "lambda"):
            expected = os.getenv("ORIGIN_VERIFY_SECRET", "")
            if expected:
                actual = request.headers.get("x-origin-verify", "")
                # Allow health check without header
                if request.url.path != "/api/health" and actual != expected:
                    return Response(status_code=403, content="Forbidden")
        return await call_next(request)


app.add_middleware(OriginVerifyMiddleware)

# CORS — local dev allows all origins; deployed restricts to CloudFront domain
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"] if CORS_ALLOW_ALL else ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*", "Authorization"],
)

# Routers
app.include_router(pdf.router)
app.include_router(structures.router)
app.include_router(export.router)
app.include_router(tasks.router)


@app.get("/api/health")
async def health():
    return {"status": "ok", "service": "pharma-doc-automation"}


# Serve frontend static files only when running locally (CloudFront handles it in Lambda)
if not USE_S3_SESSIONS:
    FRONTEND_DIST = Path(__file__).resolve().parent.parent / "frontend" / "dist"
    if FRONTEND_DIST.exists():
        from fastapi.staticfiles import StaticFiles
        from fastapi.responses import FileResponse

        app.mount("/assets", StaticFiles(directory=FRONTEND_DIST / "assets"), name="assets")

        @app.get("/{full_path:path}")
        async def serve_spa(full_path: str):
            """Serve index.html for all non-API routes (SPA fallback)."""
            file_path = FRONTEND_DIST / full_path
            if file_path.exists() and file_path.is_file():
                return FileResponse(file_path)
            return FileResponse(FRONTEND_DIST / "index.html")
