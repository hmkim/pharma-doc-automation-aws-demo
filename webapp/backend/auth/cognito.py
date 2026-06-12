"""Cognito JWT verification for FastAPI."""
import json
import logging
import os
import time
from typing import Optional

import boto3
from fastapi import Depends, HTTPException, Request  # noqa: F811
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

logger = logging.getLogger(__name__)

security = HTTPBearer(auto_error=False)

# JWKS cache
_jwks: Optional[dict] = None
_jwks_fetched_at: float = 0
_JWKS_CACHE_TTL = 3600  # 1 hour


def _get_jwks() -> dict:
    """Fetch and cache Cognito JWKS."""
    global _jwks, _jwks_fetched_at

    if _jwks and (time.time() - _jwks_fetched_at) < _JWKS_CACHE_TTL:
        return _jwks

    region = os.getenv("BEDROCK_REGION", "us-east-1")
    pool_id = os.getenv("COGNITO_USER_POOL_ID", "")
    if not pool_id:
        raise HTTPException(500, "COGNITO_USER_POOL_ID not configured")

    import urllib.request
    url = f"https://cognito-idp.{region}.amazonaws.com/{pool_id}/.well-known/jwks.json"
    try:
        with urllib.request.urlopen(url, timeout=5) as resp:
            _jwks = json.loads(resp.read())
            _jwks_fetched_at = time.time()
            return _jwks
    except Exception as e:
        logger.error("Failed to fetch JWKS: %s", e)
        if _jwks:
            return _jwks  # return stale cache
        raise HTTPException(500, "Cannot fetch Cognito JWKS")


def _b64url_decode(data: str) -> bytes:
    """Base64url decode without padding."""
    padding = 4 - len(data) % 4
    if padding != 4:
        data += "=" * padding
    import base64
    return base64.urlsafe_b64decode(data)


def _verify_jwt(token: str) -> dict:
    """Verify and decode a Cognito JWT token.

    Uses manual verification with cryptography library to avoid
    heavy dependencies like python-jose.
    """
    from cryptography.hazmat.primitives.asymmetric import padding as asym_padding
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric.rsa import RSAPublicNumbers
    from cryptography.hazmat.backends import default_backend

    # Split token
    parts = token.split(".")
    if len(parts) != 3:
        raise HTTPException(401, "Invalid token format")

    # Decode header
    header = json.loads(_b64url_decode(parts[0]))
    kid = header.get("kid")
    alg = header.get("alg")
    if alg != "RS256":
        raise HTTPException(401, f"Unsupported algorithm: {alg}")

    # Find matching key
    jwks = _get_jwks()
    key_data = None
    for key in jwks.get("keys", []):
        if key["kid"] == kid:
            key_data = key
            break
    if not key_data:
        # Refresh JWKS once in case of key rotation
        global _jwks_fetched_at
        _jwks_fetched_at = 0
        jwks = _get_jwks()
        for key in jwks.get("keys", []):
            if key["kid"] == kid:
                key_data = key
                break
    if not key_data:
        raise HTTPException(401, "Token signing key not found")

    # Build RSA public key
    n = int.from_bytes(_b64url_decode(key_data["n"]), "big")
    e = int.from_bytes(_b64url_decode(key_data["e"]), "big")
    public_key = RSAPublicNumbers(e, n).public_key(default_backend())

    # Verify signature
    message = f"{parts[0]}.{parts[1]}".encode()
    signature = _b64url_decode(parts[2])
    try:
        public_key.verify(
            signature,
            message,
            asym_padding.PKCS1v15(),
            hashes.SHA256(),
        )
    except Exception:
        raise HTTPException(401, "Invalid token signature")

    # Decode payload
    payload = json.loads(_b64url_decode(parts[1]))

    # Verify claims
    now = time.time()
    if payload.get("exp", 0) < now:
        raise HTTPException(401, "Token expired")
    if payload.get("iat", 0) > now + 300:
        raise HTTPException(401, "Token issued in the future")

    region = os.getenv("BEDROCK_REGION", "us-east-1")
    pool_id = os.getenv("COGNITO_USER_POOL_ID", "")
    expected_iss = f"https://cognito-idp.{region}.amazonaws.com/{pool_id}"
    if payload.get("iss") != expected_iss:
        raise HTTPException(401, "Invalid token issuer")

    # Reject tokens that are not id or access (e.g. refresh tokens)
    token_use = payload.get("token_use")
    if token_use not in ("id", "access"):
        raise HTTPException(401, f"Invalid token_use: {token_use}")

    # For id_token, check aud; for access_token, check client_id
    client_id = os.getenv("COGNITO_CLIENT_ID", "")
    if token_use == "id":
        if payload.get("aud") != client_id:
            raise HTTPException(401, "Invalid token audience")
    else:  # access
        if payload.get("client_id") != client_id:
            raise HTTPException(401, "Invalid token client_id")

    return payload


async def require_auth(
    creds: Optional[HTTPAuthorizationCredentials] = Depends(security),
) -> dict:
    """FastAPI dependency that requires a valid Cognito JWT.

    Returns the decoded JWT claims.
    """
    deployment = os.getenv("DEPLOYMENT_ENV", "local")

    # Skip auth in local development
    if deployment == "local":
        return {"sub": "local-dev", "email": "dev@local"}

    if not creds:
        raise HTTPException(401, "Authorization header required")

    return _verify_jwt(creds.credentials)


async def require_auth_or_query_token(
    request: Request,
    creds: Optional[HTTPAuthorizationCredentials] = Depends(security),
) -> dict:
    """Accept JWT from either Authorization header or ?token= query param.

    Needed for EventSource/SSE which can't set custom headers.
    """

    deployment = os.getenv("DEPLOYMENT_ENV", "local")
    if deployment == "local":
        return {"sub": "local-dev", "email": "dev@local"}

    # Try header first
    if creds:
        return _verify_jwt(creds.credentials)

    # Fall back to query param
    token = request.query_params.get("token")
    if token:
        return _verify_jwt(token)

    raise HTTPException(401, "Authorization required")
