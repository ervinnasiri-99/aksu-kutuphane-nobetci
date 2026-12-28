from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import threading
import time
from typing import Any, Dict, Optional, Tuple

from fastapi import Depends, HTTPException, Request, status

from .config import TOKEN_SECRET

_LOGIN_LOCK = threading.Lock()
_LOGIN_ATTEMPTS: Dict[str, Tuple[int, float]] = {}  # key -> (fail_count, locked_until_monotonic)
LOGIN_MAX_FAILS = 5
LOGIN_LOCKOUT_SECONDS = 300.0


def check_login_rate_limit(key: str) -> None:
    now = time.monotonic()
    with _LOGIN_LOCK:
        fails, locked_until = _LOGIN_ATTEMPTS.get(key, (0, 0.0))
        if locked_until > now:
            wait_sec = int(locked_until - now) + 1
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail=f"Çok fazla hatalı giriş denemesi. {wait_sec} saniye sonra tekrar deneyin.",
            )
        if locked_until and locked_until <= now:
            _LOGIN_ATTEMPTS.pop(key, None)


def record_login_failure(key: str) -> None:
    now = time.monotonic()
    with _LOGIN_LOCK:
        fails, _ = _LOGIN_ATTEMPTS.get(key, (0, 0.0))
        fails += 1
        if fails >= LOGIN_MAX_FAILS:
            _LOGIN_ATTEMPTS[key] = (0, now + LOGIN_LOCKOUT_SECONDS)
        else:
            _LOGIN_ATTEMPTS[key] = (fails, 0.0)


def clear_login_failures(key: str) -> None:
    with _LOGIN_LOCK:
        _LOGIN_ATTEMPTS.pop(key, None)


def reset_login_rate_limits() -> None:
    with _LOGIN_LOCK:
        _LOGIN_ATTEMPTS.clear()


def hash_password(password: str, salt: Optional[str] = None) -> str:
    salt_hex = salt or os.urandom(16).hex()
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), bytes.fromhex(salt_hex), 120_000)
    return f"pbkdf2_sha256${salt_hex}${dk.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        algo, salt_hex, expected_hex = stored.split("$", 2)
        if algo != "pbkdf2_sha256":
            return False
        candidate = hash_password(password, salt_hex)
        return hmac.compare_digest(candidate, stored)
    except Exception:
        return False


def _b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64url_decode(text: str) -> bytes:
    pad = "=" * (-len(text) % 4)
    return base64.urlsafe_b64decode(text + pad)


def create_token(payload: Dict[str, Any], ttl_seconds: int = 86_400 * 7) -> str:
    body = dict(payload)
    body["exp"] = int(time.time()) + ttl_seconds
    raw = json.dumps(body, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    encoded = _b64url(raw)
    sig = hmac.new(TOKEN_SECRET.encode("utf-8"), encoded.encode("ascii"), hashlib.sha256).digest()
    return f"{encoded}.{_b64url(sig)}"


def decode_token(token: str) -> Optional[Dict[str, Any]]:
    try:
        encoded, sig_b64 = token.split(".", 1)
        expected = hmac.new(TOKEN_SECRET.encode("utf-8"), encoded.encode("ascii"), hashlib.sha256).digest()
        if not hmac.compare_digest(_b64url(expected), sig_b64):
            return None
        data = json.loads(_b64url_decode(encoded).decode("utf-8"))
        if int(data.get("exp", 0)) < int(time.time()):
            return None
        return data
    except Exception:
        return None


def extract_bearer_token(request: Request) -> Optional[str]:
    auth = request.headers.get("Authorization", "")
    if auth.lower().startswith("bearer "):
        return auth[7:].strip()
    return request.query_params.get("token")


def get_current_operator(request: Request) -> Dict[str, Any]:
    token = extract_bearer_token(request)
    if not token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Oturum açmanız gerekiyor")
    data = decode_token(token)
    if not data:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Geçersiz veya süresi dolmuş oturum")
    # Enforce token_version revocation for DB-backed operators
    if not data.get("is_recovery"):
        db = getattr(request.app.state, "db", None)
        if db is not None and data.get("username"):
            op = db.get_operator_by_username(str(data["username"]))
            if not op:
                raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Operatör hesabı devre dışı")
            if int(op.get("token_version") or 1) != int(data.get("tv") or 1):
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Şifre güncellendiği için oturum sonlandırıldı. Lütfen tekrar giriş yapın.",
                )
    return data


def require_admin(operator: Dict[str, Any] = Depends(get_current_operator)) -> Dict[str, Any]:
    if operator.get("role") != "admin":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Bu işlem için Yönetici (Öğretmen) yetkisi gerekiyor")
    return operator
