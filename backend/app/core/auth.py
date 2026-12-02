"""Authentication dependencies for ingest API key and admin token."""

import secrets

from fastapi import Header, HTTPException, Query, status

from app.core.config import get_settings


async def verify_ingest_api_key(
    x_api_key: str | None = Header(default=None, alias="X-API-Key"),
    api_key: str | None = Query(default=None),
) -> str:
    """Validate ingest API key from X-API-Key header or query parameter."""
    settings = get_settings()
    provided = x_api_key or api_key
    if not provided or not secrets.compare_digest(provided, settings.ingest_api_key):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing ingest API key",
        )
    return provided


async def verify_admin_token(
    authorization: str | None = Header(default=None, alias="Authorization"),
    x_admin_token: str | None = Header(default=None, alias="X-Admin-Token"),
) -> str:
    """Validate admin token from Bearer Authorization or X-Admin-Token header."""
    settings = get_settings()
    token = x_admin_token
    if not token and authorization and authorization.lower().startswith("bearer "):
        token = authorization[7:].strip()
    if not token or not secrets.compare_digest(token, settings.admin_api_token):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing admin token",
        )
    return token
