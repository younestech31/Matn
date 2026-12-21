"""OS secret store access (Linux Secret Service, Windows Credential Manager + DPAPI, macOS Keychain).

Never writes keys to a plaintext file or passes secrets in CLI arguments.
"""
from __future__ import annotations

import base64
import ctypes
from ctypes import wintypes
import shutil
import subprocess
import sys
import uuid

SERVICE = "matn-auto-vault-v1"
DPAPI_PREFIX = b"dpapi1:"
CRYPTPROTECT_UI_FORBIDDEN = 0x4
CRED_TYPE_GENERIC = 1
CRED_PERSIST_LOCAL_MACHINE = 2


class SecretStoreUnavailable(RuntimeError):
    pass


def _validate_account(account: str) -> None:
    if len(account) != 32 or any(c not in "0123456789abcdef" for c in account):
        raise SecretStoreUnavailable("معرّف مخزن الأسرار غير صالح")


# --------------------------------------------------------------------------- #
# Linux Secret Service (secret-tool via stdin)
# --------------------------------------------------------------------------- #
def _run_secret_tool(args: list[str], *, input_text: str | None = None) -> str:
    executable = shutil.which("secret-tool") if sys.platform.startswith("linux") else None
    if not executable:
        raise SecretStoreUnavailable("مخزن أسرار النظام غير متاح")
    try:
        result = subprocess.run(
            [executable, *args],
            input=input_text,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            timeout=10,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise SecretStoreUnavailable("تعذّر الاتصال بمخزن أسرار النظام") from exc
    if result.returncode:
        raise SecretStoreUnavailable("تعذّر استخدام مخزن أسرار النظام")
    return result.stdout.rstrip("\n")


# --------------------------------------------------------------------------- #
# Windows Credential Manager + DPAPI (crypt32 + advapi32 via ctypes)
# --------------------------------------------------------------------------- #
class _DATA_BLOB(ctypes.Structure):
    _fields_ = [
        ("cbData", wintypes.DWORD),
        ("pbData", ctypes.POINTER(ctypes.c_ubyte)),
    ]


class _CREDENTIALW(ctypes.Structure):
    _fields_ = [
        ("Flags", wintypes.DWORD),
        ("Type", wintypes.DWORD),
        ("TargetName", wintypes.LPWSTR),
        ("Comment", wintypes.LPWSTR),
        ("LastWritten", wintypes.FILETIME),
        ("CredentialBlobSize", wintypes.DWORD),
        ("CredentialBlob", ctypes.POINTER(ctypes.c_ubyte)),
        ("Persist", wintypes.DWORD),
        ("AttributeCount", wintypes.DWORD),
        ("Attributes", ctypes.c_void_p),
        ("TargetAlias", wintypes.LPWSTR),
        ("UserName", wintypes.LPWSTR),
    ]


def _win32_libs():  # pragma: no cover - Windows runtime loader
    windll = getattr(ctypes, "windll", None)
    if windll is None:
        raise SecretStoreUnavailable("واجهات Windows غير متاحة")
    return windll.crypt32, windll.advapi32, windll.kernel32


def _make_blob(raw: bytes) -> tuple[_DATA_BLOB, ctypes.Array[ctypes.c_ubyte]]:
    buf = (ctypes.c_ubyte * len(raw)).from_buffer_copy(raw)
    return _DATA_BLOB(len(raw), ctypes.cast(buf, ctypes.POINTER(ctypes.c_ubyte))), buf


def _win_dpapi_protect(raw: bytes) -> bytes:
    crypt32, _advapi32, kernel32 = _win32_libs()
    in_blob, _buf = _make_blob(raw)
    out_blob = _DATA_BLOB()
    ok = crypt32.CryptProtectData(
        ctypes.byref(in_blob),
        "Matn Vault Key",
        None,
        None,
        None,
        CRYPTPROTECT_UI_FORBIDDEN,
        ctypes.byref(out_blob),
    )
    if not ok:
        raise SecretStoreUnavailable("تعذّر تشفير مفتاح المكتب عبر DPAPI")
    try:
        sealed = ctypes.string_at(out_blob.pbData, out_blob.cbData)
    finally:
        if out_blob.pbData:
            kernel32.LocalFree(out_blob.pbData)
    return DPAPI_PREFIX + base64.b64encode(sealed)


def _win_dpapi_unprotect(raw: bytes) -> bytes:
    if not raw.startswith(DPAPI_PREFIX):
        return raw
    crypt32, _advapi32, kernel32 = _win32_libs()
    try:
        sealed = base64.b64decode(raw[len(DPAPI_PREFIX):], validate=True)
    except Exception as exc:
        raise SecretStoreUnavailable("بيانات DPAPI المخزنة تالفة") from exc
    in_blob, _buf = _make_blob(sealed)
    out_blob = _DATA_BLOB()
    ok = crypt32.CryptUnprotectData(
        ctypes.byref(in_blob),
        None,
        None,
        None,
        None,
        CRYPTPROTECT_UI_FORBIDDEN,
        ctypes.byref(out_blob),
    )
    if not ok:
        raise SecretStoreUnavailable("تعذّر فك مفتاح المكتب عبر DPAPI")
    try:
        return ctypes.string_at(out_blob.pbData, out_blob.cbData)
    finally:
        if out_blob.pbData:
            kernel32.LocalFree(out_blob.pbData)


def _win_store(account: str, value: str) -> None:
    _crypt32, advapi32, _kernel32 = _win32_libs()
    sealed_bytes = _win_dpapi_protect(value.encode("utf-8"))
    blob_arr = (ctypes.c_ubyte * len(sealed_bytes)).from_buffer_copy(sealed_bytes)
    target = f"{SERVICE}:{account}"
    cred = _CREDENTIALW(
        Flags=0,
        Type=CRED_TYPE_GENERIC,
        TargetName=target,
        Comment="Matn automatic vault recovery key (DPAPI sealed)",
        CredentialBlobSize=len(sealed_bytes),
        CredentialBlob=ctypes.cast(blob_arr, ctypes.POINTER(ctypes.c_ubyte)),
        Persist=CRED_PERSIST_LOCAL_MACHINE,
        AttributeCount=0,
        Attributes=None,
        TargetAlias=None,
        UserName=account,
    )
    if not advapi32.CredWriteW(ctypes.byref(cred), 0):
        raise SecretStoreUnavailable("تعذّر حفظ المفتاح في Windows Credential Manager")


def _win_load(account: str) -> str:
    _crypt32, advapi32, _kernel32 = _win32_libs()
    pcred = ctypes.POINTER(_CREDENTIALW)()
    target = f"{SERVICE}:{account}"
    if not advapi32.CredReadW(target, CRED_TYPE_GENERIC, 0, ctypes.byref(pcred)):
        raise SecretStoreUnavailable("مفتاح المكتب غير موجود في مخزن Windows")
    try:
        cred = pcred.contents
        raw = ctypes.string_at(cred.CredentialBlob, cred.CredentialBlobSize)
    finally:
        advapi32.CredFree(pcred)
    if not raw:
        raise SecretStoreUnavailable("مفتاح المكتب فارغ في مخزن Windows")
    return _win_dpapi_unprotect(raw).decode("utf-8")


# --------------------------------------------------------------------------- #
# macOS Keychain (security -i via stdin so secret never appears in argv)
# --------------------------------------------------------------------------- #
def _macos_security(stdin_cmd: str) -> str:
    executable = shutil.which("security")
    if not executable:
        raise SecretStoreUnavailable("مخزن أسرار macOS غير متاح")
    try:
        result = subprocess.run(
            [executable, "-i"],
            input=stdin_cmd,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            timeout=10,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise SecretStoreUnavailable("تعذّر الاتصال بـ macOS Keychain") from exc
    if result.returncode:
        raise SecretStoreUnavailable("تعذّر استخدام macOS Keychain")
    return result.stdout.strip()


def _macos_escape(val: str) -> str:
    return '"' + val.replace("\\", "\\\\").replace('"', '\\"') + '"'


def _macos_load(account: str) -> str:
    out = _macos_security(
        f"find-generic-password -w -s {_macos_escape(SERVICE)} -a {_macos_escape(account)}\n"
    )
    if not out:
        raise SecretStoreUnavailable("مفتاح المكتب غير موجود في Keychain")
    return out


def _macos_store(account: str, value: str) -> None:
    _macos_security(
        f"add-generic-password -U -s {_macos_escape(SERVICE)} "
        f"-a {_macos_escape(account)} -w {_macos_escape(value)}\n"
    )


# --------------------------------------------------------------------------- #
# Public cross-platform API
# --------------------------------------------------------------------------- #
def new_id() -> str:
    return uuid.uuid4().hex


def load(account: str) -> str:
    _validate_account(account)
    if sys.platform.startswith("win"):
        value = _win_load(account)
    elif sys.platform == "darwin":
        value = _macos_load(account)
    elif sys.platform.startswith("linux"):
        value = _run_secret_tool(["lookup", "service", SERVICE, "account", account])
    else:
        raise SecretStoreUnavailable("مخزن أسرار النظام غير مدعوم على هذه المنصة")
    if not value:
        raise SecretStoreUnavailable("مفتاح المكتب غير موجود في مخزن النظام")
    return value


def store(account: str, value: str) -> None:
    _validate_account(account)
    if sys.platform.startswith("win"):
        _win_store(account, value)
    elif sys.platform == "darwin":
        _macos_store(account, value)
    elif sys.platform.startswith("linux"):
        _run_secret_tool(
            ["store", "--label=Matn vault recovery", "service", SERVICE, "account", account],
            input_text=value,
        )
    else:
        raise SecretStoreUnavailable("مخزن أسرار النظام غير مدعوم على هذه المنصة")

    if load(account) != value:
        raise SecretStoreUnavailable("تعذّر التحقق من تخزين مفتاح المكتب")
