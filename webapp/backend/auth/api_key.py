"""Simple API key authentication for PoC phase."""
from fastapi import Header, HTTPException

from webapp.backend.config import API_KEY


async def verify_api_key(x_api_key: str = Header(..., alias="X-API-Key")):
    """Verify the API key from request header."""
    if x_api_key != API_KEY:
        raise HTTPException(status_code=401, detail="Invalid API key")
    return x_api_key
