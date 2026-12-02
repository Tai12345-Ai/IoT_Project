"""Mật khẩu băm scrypt, phiên đăng nhập lưu dạng băm, giới hạn số lần thử."""
import hashlib
import hmac
import secrets

from .db import Database

_N, _R, _P = 2**14, 8, 1


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, n=_N, r=_R, p=_P)
    return f"scrypt${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        _, salt, digest = stored.split("$")
    except ValueError:
        return False
    candidate = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=_N, r=_R, p=_P)
    return hmac.compare_digest(candidate.hex(), digest)


def _digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def create_session(db: Database, user_id: int, now: int, ttl_s: int) -> str:
    token = secrets.token_urlsafe(32)
    db.execute("DELETE FROM sessions WHERE expires_at < ?", (now,))
    db.insert("sessions", dict(token_hash=_digest(token), user_id=user_id, expires_at=now + ttl_s * 1000))
    return token


def session_user(db: Database, token: str | None, now: int) -> dict | None:
    if not token:
        return None
    return db.one("SELECT u.id, u.username, u.role FROM sessions s JOIN users u ON u.id = s.user_id "
                  "WHERE s.token_hash = ? AND s.expires_at > ?", (_digest(token), now))


def drop_session(db: Database, token: str | None):
    if token:
        db.execute("DELETE FROM sessions WHERE token_hash = ?", (_digest(token),))


class LoginLimiter:
    """Tối đa `limit` lần sai trong `window_s` cho mỗi địa chỉ."""

    def __init__(self, limit: int = 5, window_s: int = 60):
        self.limit, self.window_ms = limit, window_s * 1000
        self.failures: dict[str, list[int]] = {}

    def blocked(self, key: str, now: int) -> bool:
        recent = [t for t in self.failures.get(key, []) if now - t < self.window_ms]
        self.failures[key] = recent
        return len(recent) >= self.limit

    def fail(self, key: str, now: int):
        self.failures.setdefault(key, []).append(now)
