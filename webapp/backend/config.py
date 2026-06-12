"""Application configuration."""
import os
from pathlib import Path

# Paths
BASE_DIR = Path(__file__).resolve().parent.parent.parent
SESSIONS_DIR = Path(os.getenv("SESSIONS_DIR", "/tmp/structure-extractor-sessions"))
OUTPUT_DIR = BASE_DIR / "output"

# PDF rendering
DEFAULT_DPI = 300
THUMBNAIL_DPI = 72

# File upload
ALLOWED_MIME_TYPES = {"application/pdf"}
MAX_FILE_SIZE = 50 * 1024 * 1024  # 50MB
PDF_MAGIC_BYTES = b"%PDF-"

# File upload — extended types for task API
TASK_ALLOWED_EXTENSIONS = {
    ".pdf": {"application/pdf"},
    ".docx": {"application/vnd.openxmlformats-officedocument.wordprocessingml.document"},
    ".xlsx": {"application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"},
}
TASK_MAGIC_BYTES = {
    ".pdf": b"%PDF-",
    ".docx": b"PK\x03\x04",
    ".xlsx": b"PK\x03\x04",
}

# Session
SESSION_EXPIRY_HOURS = 2
MAX_CONCURRENT_SESSIONS = 10

# AWS Bedrock — Claude LLM
BEDROCK_REGION = os.getenv("BEDROCK_REGION", "us-east-1")
BEDROCK_MODEL_ID = os.getenv("BEDROCK_MODEL_ID", "us.anthropic.claude-sonnet-4-6")
BEDROCK_READ_TIMEOUT = 300
BEDROCK_MAX_TOKENS = 4000
BEDROCK_TEMPERATURE = 0.1

# AWS Bedrock Data Automation (BDA)
BDA_REGION = os.getenv("BDA_REGION", BEDROCK_REGION)
BDA_POLL_INTERVAL = int(os.getenv("BDA_POLL_INTERVAL", "10"))  # seconds
BDA_POLL_MAX_ATTEMPTS = int(os.getenv("BDA_POLL_MAX_ATTEMPTS", "60"))

# Upstage Document OCR (SageMaker Marketplace)
UPSTAGE_OCR_REGION = os.getenv("UPSTAGE_OCR_REGION", BEDROCK_REGION)
UPSTAGE_OCR_ENDPOINT = os.getenv("UPSTAGE_OCR_ENDPOINT", "")
UPSTAGE_OCR_MODEL = os.getenv("UPSTAGE_OCR_MODEL", "ocr")
UPSTAGE_OCR_DPI = int(os.getenv("UPSTAGE_OCR_DPI", "300"))
UPSTAGE_OCR_ROLE_ARN = os.getenv("UPSTAGE_OCR_ROLE_ARN", "")  # cross-account role ARN

# Upstage Document Parse (SageMaker Marketplace)
UPSTAGE_DOCPARSE_REGION = os.getenv("UPSTAGE_DOCPARSE_REGION", BEDROCK_REGION)
UPSTAGE_DOCPARSE_ENDPOINT = os.getenv("UPSTAGE_DOCPARSE_ENDPOINT", "")
UPSTAGE_DOCPARSE_MODEL = os.getenv("UPSTAGE_DOCPARSE_MODEL", "document-parse")
UPSTAGE_DOCPARSE_ROLE_ARN = os.getenv("UPSTAGE_DOCPARSE_ROLE_ARN", UPSTAGE_OCR_ROLE_ARN)

# Auth (PoC: simple API key — not used when Cognito JWT is active)
API_KEY = os.getenv("API_KEY", "")

# CORS
ALLOWED_ORIGINS = [o for o in os.getenv("ALLOWED_ORIGINS", "").split(",") if o]

# Deployment mode
# Set DEPLOYMENT_ENV=lambda in Lambda environment; default is "local"
DEPLOYMENT_ENV = os.getenv("DEPLOYMENT_ENV", "local")

# In local dev, allow all CORS origins; in deployed environments, restrict
CORS_ALLOW_ALL: bool = DEPLOYMENT_ENV == "local"
USE_S3_SESSIONS: bool = DEPLOYMENT_ENV in ("lambda", "fargate")

# S3 session bucket (required when USE_S3_SESSIONS is True)
S3_SESSION_BUCKET = os.getenv("S3_SESSION_BUCKET", "")

# Cognito — JWT validation is performed by FastAPI middleware
COGNITO_USER_POOL_ID = os.getenv("COGNITO_USER_POOL_ID", "")
COGNITO_CLIENT_ID = os.getenv("COGNITO_CLIENT_ID", "")
