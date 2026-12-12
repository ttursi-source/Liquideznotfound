"""Stateless AES-128 + HMAC (Fernet) encrypted HttpOnly cookie helpers for multi-user IOL sessions.

Each browser stores ONLY its own encrypted session cookie; no user can ever access another user's IOL account,
and sessions work seamlessly across stateless Vercel Serverless Lambdas.
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import secrets
from typing import Any, Dict, Optional

from cryptography.fernet import Fernet, InvalidToken
from fastapi import Request
from fastapi.responses import Response

SESSION_COOKIE_NAME = "hackiol_iol_session"
OAUTH_STATE_COOKIE_NAME = "hackiol_oauth_state"

_RUNTIME_FALLBACK_SECRET = secrets.token_urlsafe(32)


def _get_fernet() -> Fernet:
    raw_secret = os.environ.get("SESSION_SECRET") or os.environ.get("VERCEL_PROJECT_ID") or _RUNTIME_FALLBACK_SECRET
    key_bytes = hashlib.sha256(raw_secret.encode("utf-8")).digest()
    return Fernet(base64.urlsafe_b64encode(key_bytes))


def seal_payload(data: Dict[str, Any]) -> str:
    raw = json.dumps(data, separators=(",", ":")).encode("utf-8")
    return _get_fernet().encrypt(raw).decode("ascii")


def unseal_payload(token: Optional[str], max_age: Optional[int] = 86400 * 7) -> Optional[Dict[str, Any]]:
    if not token:
        return None
    try:
        raw = _get_fernet().decrypt(token.encode("ascii"), ttl=max_age)
        parsed = json.loads(raw.decode("utf-8"))
        return parsed if isinstance(parsed, dict) else None
    except (InvalidToken, Exception):
        return None


def is_https_request(request: Request) -> bool:
    proto = (request.headers.get("x-forwarded-proto") or request.url.scheme or "http").lower()
    return proto == "https"


def read_encrypted_cookie(request: Request, name: str, max_age: int = 86400 * 7) -> Optional[Dict[str, Any]]:
    return unseal_payload(request.cookies.get(name), max_age=max_age)


def set_encrypted_cookie(
    response: Response,
    request: Request,
    name: str,
    data: Dict[str, Any],
    max_age: int = 86400 * 7,
) -> None:
    response.set_cookie(
        key=name,
        value=seal_payload(data),
        max_age=max_age,
        httponly=True,
        samesite="lax",
        secure=is_https_request(request),
        path="/",
    )


def clear_cookie(response: Response, request: Request, name: str) -> None:
    response.delete_cookie(
        key=name,
        path="/",
        httponly=True,
        samesite="lax",
        secure=is_https_request(request),
    )
