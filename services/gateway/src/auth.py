"""JWT authentication, password hashing, and in-memory rate limiting for M1 Gateway."""

from __future__ import annotations

import os
import time
from collections import defaultdict, deque
from datetime import UTC, datetime, timedelta

import bcrypt
import jwt
from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

security = HTTPBearer(auto_error=False)


def _jwt_secret() -> str:
    return os.getenv("JWT_SECRET", "dev-insecure-secret-change-in-prod")


def _jwt_alg() -> str:
    return os.getenv("JWT_ALGORITHM", "HS256")


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(password: str, hashed: str) -> bool:
    return bcrypt.checkpw(password.encode("utf-8"), hashed.encode("utf-8"))


def create_access_token(user_id: str, email: str) -> str:
    minutes = int(os.getenv("JWT_EXPIRE_MINUTES", "1440"))
    exp = datetime.now(UTC) + timedelta(minutes=minutes)
    payload = {"sub": user_id, "email": email, "exp": exp}
    return jwt.encode(payload, _jwt_secret(), algorithm=_jwt_alg())


def decode_token(token: str) -> dict[str, str]:
    try:
        decoded = jwt.decode(token, _jwt_secret(), algorithms=[_jwt_alg()])
        return {"user_id": str(decoded["sub"]), "email": str(decoded["email"])}
    except jwt.PyJWTError as exc:
        raise HTTPException(status_code=401, detail="Invalid or expired token") from exc


def get_current_user(
    creds: HTTPAuthorizationCredentials | None = Depends(security),
) -> dict[str, str]:
    if creds is None:
        raise HTTPException(status_code=401, detail="Missing authentication bearer token")
    return decode_token(creds.credentials)


class SlidingWindowRateLimiter:
    def __init__(self, max_requests: int = 120, window_seconds: int = 60) -> None:
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._hits: dict[str, deque[float]] = defaultdict(deque)

    def check(self, request: Request) -> None:
        client = request.client.host if request.client else "unknown"
        now = time.time()
        q = self._hits[client]
        while q and now - q[0] > self.window_seconds:
            q.popleft()
        if len(q) >= self.max_requests:
            raise HTTPException(status_code=429, detail="Rate limit exceeded; retry shortly.")
        q.append(now)


RATE_LIMITER = SlidingWindowRateLimiter()
