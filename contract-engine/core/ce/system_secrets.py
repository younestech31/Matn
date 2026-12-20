"""Optional Linux Secret Service access; never use a file or plaintext fallback.

The key belongs to the OS user/session running the engine, not to a remote
browser. `secret-tool` receives the secret on stdin, never in its arguments.
"""
from __future__ import annotations

import shutil
import subprocess
import sys
import uuid

SERVICE = "matn-auto-vault-v1"


class SecretStoreUnavailable(RuntimeError):
    pass


def _run(args: list[str], *, input_text: str | None = None) -> str:
    executable = shutil.which("secret-tool") if sys.platform.startswith("linux") else None
    if not executable:
        raise SecretStoreUnavailable("مخزن أسرار النظام غير متاح")
    try:
        result = subprocess.run([executable, *args], input=input_text, text=True,
                                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                timeout=10, check=False)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise SecretStoreUnavailable("تعذّر الاتصال بمخزن أسرار النظام") from exc
    if result.returncode:
        raise SecretStoreUnavailable("تعذّر استخدام مخزن أسرار النظام")
    return result.stdout.rstrip("\n")


def new_id() -> str:
    return uuid.uuid4().hex


def load(account: str) -> str:
    if len(account) != 32 or any(c not in "0123456789abcdef" for c in account):
        raise SecretStoreUnavailable("معرّف مخزن الأسرار غير صالح")
    value = _run(["lookup", "service", SERVICE, "account", account])
    if not value:
        raise SecretStoreUnavailable("مفتاح المكتب غير موجود في مخزن النظام")
    return value


def store(account: str, value: str) -> None:
    if len(account) != 32 or any(c not in "0123456789abcdef" for c in account):
        raise SecretStoreUnavailable("معرّف مخزن الأسرار غير صالح")
    _run(["store", "--label=Matn vault recovery", "service", SERVICE, "account", account],
         input_text=value)
    if load(account) != value:
        raise SecretStoreUnavailable("تعذّر التحقق من تخزين مفتاح المكتب")
