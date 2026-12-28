"""Shared service authentication. Keep the backend on a private network."""
import hmac
import os
from fastapi import Header, HTTPException


def require_service_key(x_api_key: str | None = Header(default=None)) -> None:
    expected = os.getenv("LOGISTIA_API_KEY", "")
    if not expected:
        raise HTTPException(503, "Configure LOGISTIA_API_KEY")
    if not hmac.compare_digest(x_api_key or "", expected):
        raise HTTPException(401, "Credencial inválida")
