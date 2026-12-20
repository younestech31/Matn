"""Local security controls (REQ-SEC-01 … SEC-05, adapted to a desktop app).

The study's As-Is findings were web-centric:

    production errors displayed, directory listing on the document folders,
    party names + internal ids inside public file names, documents reachable
    without authentication.

On a single-user desktop the equivalent controls are:

* **SEC-01** opaque UUID file names inside a private vault, never a served path
  (no HTTP server exists at all);
* **SEC-02** application lock: salted PBKDF2-HMAC-SHA256 password hash, stored in
  the local database, never the password itself;
* **SEC-03** secrets are not persisted in the repository (`.gitignore`, settings
  stored in the user data dir);
* **SEC-04** no embedded web view; if one is ever added it must run with a
  restrictive CSP — the constant is kept here so that the rule is testable;
* **SEC-05** every produced document is immutable once attested, and the audit
  trail is append-only and hash-chained.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import os
import time
from dataclasses import dataclass

ITERATIONS = 240_000
LOCK_KEY = "app_lock.hash"
LOCK_ENABLED = "app_lock.enabled"
FAIL_KEY = "app_lock.failures"

CSP_POLICY = ("default-src 'none'; img-src data:; style-src 'unsafe-inline'; "
              "script-src 'none'; frame-ancestors 'none'")


def hash_password(password: str, *, salt: bytes | None = None,
                  iterations: int = ITERATIONS) -> str:
    salt = salt or os.urandom(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)
    return "pbkdf2_sha256${}${}${}".format(
        iterations, base64.b64encode(salt).decode(), base64.b64encode(digest).decode())


def verify_password(password: str, encoded: str) -> bool:
    try:
        scheme, iterations, salt_b64, digest_b64 = encoded.split("$")
    except ValueError:
        return False
    if scheme != "pbkdf2_sha256":
        return False
    salt = base64.b64decode(salt_b64)
    expected = base64.b64decode(digest_b64)
    actual = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, int(iterations))
    return hmac.compare_digest(expected, actual)


@dataclass
class LockState:
    enabled: bool
    locked: bool
    failures: int
    locked_until: float = 0.0


class AppLock:
    """Optional application lock (the machine may be shared in an office)."""

    MAX_FAILURES = 5
    LOCKOUT_SECONDS = 60           # مهلة بعد استنفاد المحاولات
    LOCKOUT_KEY = "app_lock.locked_until"

    def __init__(self, settings) -> None:
        self.settings = settings

    @property
    def enabled(self) -> bool:
        return self.settings.get(LOCK_ENABLED, "0") == "1"

    def set_password(self, password: str) -> None:
        if len(password) < 8:  # يوافق حد عبارة مرور الخزنة في crypto.py
            raise ValueError("كلمة المرور يجب أن تكون 8 أحرف على الأقل")
        if password.strip() != password:
            raise ValueError("لا تُقبل مسافات في بداية/نهاية كلمة المرور")
        self.settings.set(LOCK_KEY, hash_password(password))
        self.settings.set(LOCK_ENABLED, "1")
        self.settings.set(FAIL_KEY, "0")

    def disable(self, password: str) -> None:
        if not self.unlock(password):
            raise ValueError("كلمة المرور غير صحيحة")
        self.settings.set(LOCK_ENABLED, "0")

    def lockout_remaining(self) -> float:
        """الثواني المتبقية قبل قبول محاولة جديدة (0 = غير مقفول)."""
        until = float(self.settings.get(self.LOCKOUT_KEY, "0") or 0)
        return max(0.0, until - time.time())

    def unlock(self, password: str) -> bool:
        encoded = self.settings.get(LOCK_KEY)
        if not encoded:
            return True
        remaining = self.lockout_remaining()
        if remaining > 0:
            raise ValueError(
                f"القفل مؤقت: أعد المحاولة بعد {int(remaining)} ثانية")
        if verify_password(password, encoded):
            self.settings.set(FAIL_KEY, "0")
            self.settings.set(self.LOCKOUT_KEY, "0")
            return True
        failures = int(self.settings.get(FAIL_KEY, "0") or 0) + 1
        self.settings.set(FAIL_KEY, str(failures))
        if failures % self.MAX_FAILURES == 0:
            self.settings.set(self.LOCKOUT_KEY,
                              str(time.time() + self.LOCKOUT_SECONDS))
        return False

    def state(self) -> LockState:
        return LockState(enabled=self.enabled, locked=self.enabled,
                         failures=int(self.settings.get(FAIL_KEY, "0") or 0),
                         locked_until=self.lockout_remaining())


def redact(value: str, keep: int = 4) -> str:
    """Redaction helper for logs (never log a full national id / hash)."""
    if not value:
        return ""
    if len(value) <= keep:
        return "•" * len(value)
    return value[:keep] + "…" + "•" * max(0, len(value) - keep - 1)
