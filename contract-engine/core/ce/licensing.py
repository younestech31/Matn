"""Offline device-bound Ed25519 licensing and deactivation/transfer receipts for Matn.

Design goals:
  - Client ships ONLY the public Ed25519 verifying key (never any signing private key).
  - License files live strictly in License/ outside OfficeData/ so database backups,
    upgrades, and uninstalls never mix licensing state with notary office files.
  - Activation, inspection, and transfer receipt generation work 100% offline.
"""
from __future__ import annotations

import base64
import datetime as dt
import hashlib
import json
import os
import pathlib
import platform
import re
import subprocess
import sys
import uuid
from typing import Any

def _load_openssl_ed25519():
    """Load real OpenSSL Ed25519 via stdlib ctypes when cryptography is absent."""
    import ctypes
    import ctypes.util

    candidates: list[str] = []
    found = ctypes.util.find_library("crypto")
    if found:
        candidates.append(found)
    candidates.extend([
        "libcrypto.so.3",
        "libcrypto.so.1.1",
        "libcrypto.dylib",
        "libcrypto-3-x64.dll",
        "libcrypto-1_1-x64.dll",
    ])
    lib = None
    for name in candidates:
        try:
            lib = ctypes.CDLL(name)
            if hasattr(lib, "EVP_PKEY_new_raw_public_key") and hasattr(lib, "EVP_DigestVerify"):
                break
            lib = None
        except OSError:
            lib = None
    if lib is None:
        return None

    EVP_PKEY_ED25519 = 1087
    lib.EVP_PKEY_new_raw_private_key.argtypes = [ctypes.c_int, ctypes.c_void_p, ctypes.c_char_p, ctypes.c_size_t]
    lib.EVP_PKEY_new_raw_private_key.restype = ctypes.c_void_p
    lib.EVP_PKEY_new_raw_public_key.argtypes = [ctypes.c_int, ctypes.c_void_p, ctypes.c_char_p, ctypes.c_size_t]
    lib.EVP_PKEY_new_raw_public_key.restype = ctypes.c_void_p
    lib.EVP_PKEY_free.argtypes = [ctypes.c_void_p]
    lib.EVP_PKEY_free.restype = None
    lib.EVP_PKEY_get_raw_public_key.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.POINTER(ctypes.c_size_t)]
    lib.EVP_PKEY_get_raw_public_key.restype = ctypes.c_int
    lib.EVP_MD_CTX_new.argtypes = []
    lib.EVP_MD_CTX_new.restype = ctypes.c_void_p
    lib.EVP_MD_CTX_free.argtypes = [ctypes.c_void_p]
    lib.EVP_MD_CTX_free.restype = None
    lib.EVP_DigestSignInit.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p]
    lib.EVP_DigestSignInit.restype = ctypes.c_int
    lib.EVP_DigestSign.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.POINTER(ctypes.c_size_t), ctypes.c_char_p, ctypes.c_size_t]
    lib.EVP_DigestSign.restype = ctypes.c_int
    lib.EVP_DigestVerifyInit.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p]
    lib.EVP_DigestVerifyInit.restype = ctypes.c_int
    lib.EVP_DigestVerify.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_size_t, ctypes.c_char_p, ctypes.c_size_t]
    lib.EVP_DigestVerify.restype = ctypes.c_int

    class _InvalidSignature(Exception):
        pass

    class _RawFormat:
        Raw = "raw"

    class _NoEncryption:
        pass

    class _Serialization:
        Encoding = _RawFormat
        PrivateFormat = _RawFormat
        PublicFormat = _RawFormat

        @staticmethod
        def NoEncryption():
            return _NoEncryption()

    class _OpenSSLEd25519PublicKey:
        def __init__(self, raw_pub: bytes) -> None:
            raw_b = bytes(raw_pub)
            if len(raw_b) != 32:
                raise ValueError("Ed25519 public key must be 32 bytes")
            self._raw = raw_b

        @classmethod
        def from_public_bytes(cls, data: bytes) -> "_OpenSSLEd25519PublicKey":
            return cls(data)

        def public_bytes(self, encoding=None, format=None) -> bytes:
            return self._raw

        def verify(self, signature: bytes, data: bytes) -> None:
            sig_b = bytes(signature)
            msg_b = bytes(data)
            if len(sig_b) != 64:
                raise _InvalidSignature()
            pkey = lib.EVP_PKEY_new_raw_public_key(EVP_PKEY_ED25519, None, self._raw, len(self._raw))
            if not pkey:
                raise _InvalidSignature()
            ctx = lib.EVP_MD_CTX_new()
            if not ctx:
                lib.EVP_PKEY_free(pkey)
                raise _InvalidSignature()
            try:
                if lib.EVP_DigestVerifyInit(ctx, None, None, None, pkey) != 1:
                    raise _InvalidSignature()
                if lib.EVP_DigestVerify(ctx, sig_b, len(sig_b), msg_b, len(msg_b)) != 1:
                    raise _InvalidSignature()
            finally:
                lib.EVP_MD_CTX_free(ctx)
                lib.EVP_PKEY_free(pkey)

    class _OpenSSLEd25519PrivateKey:
        def __init__(self, raw_priv: bytes) -> None:
            raw_b = bytes(raw_priv)
            if len(raw_b) != 32:
                raise ValueError("Ed25519 private key must be 32 bytes")
            self._raw = raw_b

        @classmethod
        def generate(cls) -> "_OpenSSLEd25519PrivateKey":
            return cls(os.urandom(32))

        @classmethod
        def from_private_bytes(cls, data: bytes) -> "_OpenSSLEd25519PrivateKey":
            return cls(data)

        def private_bytes(self, encoding=None, format=None, encryption_algorithm=None) -> bytes:
            return self._raw

        def public_key(self) -> _OpenSSLEd25519PublicKey:
            pkey = lib.EVP_PKEY_new_raw_private_key(EVP_PKEY_ED25519, None, self._raw, len(self._raw))
            if not pkey:
                raise RuntimeError("EVP_PKEY_new_raw_private_key failed")
            try:
                pub_buf = ctypes.create_string_buffer(32)
                pub_len = ctypes.c_size_t(32)
                if lib.EVP_PKEY_get_raw_public_key(pkey, pub_buf, ctypes.byref(pub_len)) != 1:
                    raise RuntimeError("EVP_PKEY_get_raw_public_key failed")
                return _OpenSSLEd25519PublicKey(pub_buf.raw[:pub_len.value])
            finally:
                lib.EVP_PKEY_free(pkey)

        def sign(self, data: bytes) -> bytes:
            msg_b = bytes(data)
            pkey = lib.EVP_PKEY_new_raw_private_key(EVP_PKEY_ED25519, None, self._raw, len(self._raw))
            if not pkey:
                raise RuntimeError("EVP_PKEY_new_raw_private_key failed")
            ctx = lib.EVP_MD_CTX_new()
            if not ctx:
                lib.EVP_PKEY_free(pkey)
                raise RuntimeError("EVP_MD_CTX_new failed")
            try:
                if lib.EVP_DigestSignInit(ctx, None, None, None, pkey) != 1:
                    raise RuntimeError("EVP_DigestSignInit failed")
                sig_buf = ctypes.create_string_buffer(64)
                sig_len = ctypes.c_size_t(64)
                if lib.EVP_DigestSign(ctx, sig_buf, ctypes.byref(sig_len), msg_b, len(msg_b)) != 1:
                    raise RuntimeError("EVP_DigestSign failed")
                return sig_buf.raw[:sig_len.value]
            finally:
                lib.EVP_MD_CTX_free(ctx)
                lib.EVP_PKEY_free(pkey)

    # Self-test roundtrip & invalid signature rejection
    try:
        priv = _OpenSSLEd25519PrivateKey.generate()
        pub = priv.public_key()
        sig = priv.sign(b"matn-ed25519-selftest")
        pub.verify(sig, b"matn-ed25519-selftest")
        try:
            pub.verify(sig, b"tampered")
            return None
        except _InvalidSignature:
            pass
        return _InvalidSignature, _Serialization, _OpenSSLEd25519PrivateKey, _OpenSSLEd25519PublicKey
    except Exception:
        return None


try:
    from cryptography.exceptions import InvalidSignature
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import (
        Ed25519PrivateKey,
        Ed25519PublicKey,
    )
    HAVE_ED25519 = True
except ImportError:  # pragma: no cover - minimal env without cryptography
    _ed = _load_openssl_ed25519()
    if _ed is not None:
        InvalidSignature, serialization, Ed25519PrivateKey, Ed25519PublicKey = _ed
        HAVE_ED25519 = True
    else:
        InvalidSignature = Exception  # type: ignore[assignment,misc]
        serialization = None  # type: ignore[assignment]
        Ed25519PrivateKey = None  # type: ignore[assignment,misc]
        Ed25519PublicKey = None  # type: ignore[assignment,misc]
        HAVE_ED25519 = False

LICENSE_FILENAME = "license.dat"
TRANSFERRED_FILENAME = "transferred.json"
FORMAT_VERSION = 1
ACTIVATION_REQUEST_TYPE = "matn-activation-request"
BUILD_CHANNELS = ("production", "qa")
LICENSE_EDITIONS = ("commercial", "qa", "trial")
_FROZEN_CHANNEL_MODULE = "_matn_build_channel"
_HEX64_RE = re.compile(r"^[0-9a-f]{64}$")

#: Embedded Matn vendor verifying public key (Ed25519 raw base64) — never holds private signing key.
#: Pinned in frozen/packaged builds: neither env vars nor caller arguments may substitute it.
DEFAULT_PUBLIC_KEY_B64 = "pnKppEYX8lWEG+rSsaG91n3JF/6ME3ghhrrqfqGUpPE="


def is_frozen_build() -> bool:
    """Return True when running inside a packaged/frozen desktop executable (e.g., PyInstaller)."""
    return bool(getattr(sys, "frozen", False))


def validate_public_key_b64(key_b64: str) -> str:
    """Validate and normalize a raw 32-byte Ed25519 public key in base64."""
    clean = str(key_b64 or "").strip()
    if not clean:
        raise ValueError("مفتاح التحقق العمومي (Ed25519) فارغ")
    try:
        raw = base64.b64decode(clean.encode("ascii"), validate=True)
    except Exception as exc:
        raise ValueError("صيغة base64 لمفتاح التحقق غير صالحة") from exc
    if len(raw) != 32:
        raise ValueError(f"طول مفتاح التحقق Ed25519 يجب أن يكون 32 بايت (المستلم: {len(raw)})")
    return clean


def _load_frozen_channel_config() -> tuple[str, str]:
    """Read build-time channel config compiled into frozen bundles.

    Production builds never embed a QA key and always pin DEFAULT_PUBLIC_KEY_B64.
    QA builds must embed both BUILD_CHANNEL='qa' and a valid 32-byte QA_PUBLIC_KEY_B64
    distinct from DEFAULT_PUBLIC_KEY_B64 (no private key is ever embedded).
    """
    try:
        mod = __import__(_FROZEN_CHANNEL_MODULE)
    except ImportError:
        return "production", DEFAULT_PUBLIC_KEY_B64
    raw_channel = str(getattr(mod, "BUILD_CHANNEL", "production") or "production").strip().lower()
    if raw_channel != "qa":
        return "production", DEFAULT_PUBLIC_KEY_B64
    qa_pub = validate_public_key_b64(str(getattr(mod, "QA_PUBLIC_KEY_B64", "") or ""))
    if qa_pub == DEFAULT_PUBLIC_KEY_B64:
        raise ValueError("مفتاح نسخة الاختبار QA يجب أن يكون مستقلاً عن المفتاح التجاري")
    return "qa", qa_pub


def build_channel() -> str:
    """Return active build channel ('production' or 'qa')."""
    if is_frozen_build():
        return _load_frozen_channel_config()[0]
    raw = os.environ.get("MATN_BUILD_CHANNEL", "production").strip().lower()
    return "qa" if raw == "qa" else "production"


def active_pinned_public_key() -> str:
    """Return the pinned public verifying key for the active build."""
    if is_frozen_build():
        return _load_frozen_channel_config()[1]
    if build_channel() == "qa":
        qa_env = os.environ.get("MATN_QA_PUBLIC_KEY_B64", "").strip()
        if qa_env:
            return validate_public_key_b64(qa_env)
    return DEFAULT_PUBLIC_KEY_B64


def resolve_public_key(public_key_b64: str | None = None) -> str:
    """Return the active Ed25519 verifying key, rejecting external keys in frozen builds."""
    caller_key = (public_key_b64 or "").strip()
    env_key = os.environ.get("MATN_LICENSE_PUBLIC_KEY", "").strip()
    if is_frozen_build():
        pinned = active_pinned_public_key()
        if caller_key and caller_key != pinned:
            raise ValueError("مفتاح التحقق الخارجي غير مسموح به في النسخة المجمّعة")
        if env_key and env_key != pinned:
            raise ValueError("تجاوز مفتاح الترخيص عبر متغيرات البيئة غير مسموح به في النسخة المجمّعة")
        return pinned
    if caller_key:
        return caller_key
    if env_key:
        return env_key
    if build_channel() == "qa":
        return active_pinned_public_key()
    return DEFAULT_PUBLIC_KEY_B64


def license_enforcement_enabled(explicit: bool | None = None) -> bool:
    """Always enforce licensing in frozen builds; allow env/explicit toggle only in dev/test source runs."""
    if is_frozen_build():
        return True
    if explicit is not None:
        return bool(explicit)
    raw = os.environ.get("MATN_ENFORCE_LICENSE", "").strip().lower()
    if raw in {"1", "true", "yes", "on"}:
        return True
    if raw in {"0", "false", "no", "off"}:
        return False
    return False


def resolve_license_dir(data_dir: pathlib.Path | str) -> pathlib.Path:
    if not is_frozen_build():
        override = os.environ.get("MATN_LICENSE_DIR", "").strip()
        if override:
            return pathlib.Path(override)
    base = pathlib.Path(data_dir)
    for part in (base, *base.parents):
        if part.name.lower() == "officedata":
            return part.parent / "License"
    return base / "license"


def _canonical_json(payload: dict[str, Any]) -> bytes:
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def _read_raw_machine_source() -> str:
    if sys.platform.startswith("win"):  # pragma: no cover - Windows registry probe
        try:
            import winreg
            with winreg.OpenKey(
                winreg.HKEY_LOCAL_MACHINE,
                r"SOFTWARE\Microsoft\Cryptography",
            ) as key:
                val, _ = winreg.QueryValueEx(key, "MachineGuid")
                if val:
                    return f"win-guid:{str(val).strip()}"
        except OSError:
            pass
    elif sys.platform == "darwin":  # pragma: no cover - macOS hardware UUID
        try:
            out = subprocess.check_output(
                ["ioreg", "-rd1", "-c", "IOPlatformExpertDevice"],
                text=True,
                stderr=subprocess.DEVNULL,
                timeout=3,
            )
            for line in out.splitlines():
                if "IOPlatformUUID" in line and "=" in line:
                    raw = line.split("=", 1)[1].strip().strip('"')
                    if raw:
                        return f"mac-uuid:{raw}"
        except Exception:
            pass
    else:
        for candidate in (pathlib.Path("/etc/machine-id"), pathlib.Path("/var/lib/dbus/machine-id")):
            try:
                if candidate.is_file():
                    text = candidate.read_text("utf-8").strip()
                    if text:
                        return f"linux-id:{text}"
            except OSError:
                pass
    return f"fallback:{platform.node()}:{uuid.getnode():012x}"


def format_device_code(device_id_hex: str) -> str:
    clean = device_id_hex[:16].upper()
    return f"MATN-{clean[0:4]}-{clean[4:8]}-{clean[8:12]}-{clean[12:16]}"


def machine_fingerprint(*, raw_source: str | None = None) -> dict[str, str]:
    if is_frozen_build():
        source = _read_raw_machine_source()
    else:
        override = os.environ.get("MATN_DEVICE_SEED", "").strip()
        source = raw_source or (f"env:{override}" if override else _read_raw_machine_source())
    digest = hashlib.sha256(f"matn-device-v1:{source}".encode("utf-8")).hexdigest()
    return {
        "device_id": digest,
        "device_code": format_device_code(digest),
    }


def generate_keypair() -> tuple[str, str]:
    """Vendor utility to generate an Ed25519 (private_b64, public_b64) pair."""
    if not HAVE_ED25519:
        raise RuntimeError("cryptography is required for Ed25519 license keys")
    priv = Ed25519PrivateKey.generate()
    pub = priv.public_key()
    priv_raw = priv.private_bytes(
        encoding=serialization.Encoding.Raw,
        format=serialization.PrivateFormat.Raw,
        encryption_algorithm=serialization.NoEncryption(),
    )
    pub_raw = pub.public_bytes(
        encoding=serialization.Encoding.Raw,
        format=serialization.PublicFormat.Raw,
    )
    return base64.b64encode(priv_raw).decode("ascii"), base64.b64encode(pub_raw).decode("ascii")


def is_valid_device_id(device_id: str) -> bool:
    return bool(_HEX64_RE.fullmatch(str(device_id or "").strip().lower()))


def normalize_device_id(device_id: str) -> str:
    clean = str(device_id or "").strip()
    if clean.upper().startswith("MATN-"):
        raise ValueError(
            "رمز العرض المختصر (MATN-...) يعرض أول 16 محرفًا فقط ولا يكفي لتوقيع الترخيص؛ "
            "استخدم ملف طلب التفعيل (.json) أو معرّف الجهاز الكامل (64 محرفًا hex)."
        )
    low = clean.lower()
    if not _HEX64_RE.fullmatch(low):
        raise ValueError("معرّف الجهاز (device_id) غير صالح: يجب أن يكون 64 محرفًا ست عشريًا (hex)")
    return low


def build_activation_request(
    *,
    office_name: str = "",
    channel: str | None = None,
    app_version: str = "0.3.0",
    raw_source: str | None = None,
    created_at: str | None = None,
) -> dict[str, Any]:
    """Build an offline activation request containing the full 64-hex device_id."""
    fp = machine_fingerprint(raw_source=raw_source)
    active_ch = build_channel()
    if channel is not None and not is_frozen_build():
        req_ch = str(channel).strip().lower()
        if req_ch not in BUILD_CHANNELS:
            raise ValueError(f"قناة البناء غير صالحة: {channel}")
    else:
        req_ch = active_ch
    payload: dict[str, Any] = {
        "type": ACTIVATION_REQUEST_TYPE,
        "v": FORMAT_VERSION,
        "device_id": fp["device_id"],
        "device_code": fp["device_code"],
        "channel": req_ch,
        "edition_requested": "qa" if req_ch == "qa" else "commercial",
        "office_name": str(office_name or "").strip(),
        "platform": platform.system(),
        "app_version": str(app_version or "0.3.0").strip(),
        "created_at": created_at or dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }
    payload["request_sha256"] = hashlib.sha256(_canonical_json(payload)).hexdigest()
    return payload


def parse_activation_request(raw_content: str) -> dict[str, Any]:
    """Parse and integrity-verify an exported activation request JSON document."""
    try:
        data = json.loads(raw_content)
    except json.JSONDecodeError as exc:
        raise ValueError(f"ملف طلب التفعيل ليس JSON صالحًا: {exc.msg}") from exc
    if not isinstance(data, dict) or data.get("type") != ACTIVATION_REQUEST_TYPE:
        raise ValueError("صيغة ملف طلب التفعيل غير معروفة")
    if int(data.get("v") or 0) != FORMAT_VERSION:
        raise ValueError("إصدار طلب التفعيل غير مدعوم")
    device_id = normalize_device_id(str(data.get("device_id") or ""))
    expected_code = format_device_code(device_id)
    given_code = str(data.get("device_code") or "").strip().upper()
    if given_code and given_code != expected_code:
        raise ValueError("عدم تطابق رمز العرض المختصر مع معرّف الجهاز الكامل في طلب التفعيل")
    ch = str(data.get("channel") or "production").strip().lower()
    if ch not in BUILD_CHANNELS:
        raise ValueError(f"قناة طلب التفعيل غير صالحة: {ch}")
    digest = str(data.get("request_sha256") or "").strip().lower()
    if digest:
        unsigned = {k: v for k, v in data.items() if k != "request_sha256"}
        expected_digest = hashlib.sha256(_canonical_json(unsigned)).hexdigest()
        if digest != expected_digest:
            raise ValueError("تعذّر التحقق من سلامة ملف طلب التفعيل (تعديل أو تلف في SHA-256)")
    normalized = dict(data)
    normalized["device_id"] = device_id
    normalized["device_code"] = expected_code
    normalized["channel"] = ch
    return normalized


def issue_license(
    private_key_b64: str,
    *,
    device_id: str,
    office_name: str,
    edition: str = "commercial",
    channel: str | None = None,
    max_devices: int = 1,
    expires_at: str | None = None,
    license_id: str | None = None,
    issued_at: str | None = None,
) -> str:
    """Sign an offline device-bound license file (vendor-side tool / test helper).

    Note: ``max_devices`` is recorded as descriptive metadata only; offline installs
    bind strictly to one hardware ``device_id`` and do not run a central seat server.
    """
    if not HAVE_ED25519:
        raise RuntimeError("cryptography is required to sign Matn licenses")
    norm_dev = normalize_device_id(device_id)
    ed = str(edition or "commercial").strip().lower()
    if ed not in LICENSE_EDITIONS:
        raise ValueError(f"نوع الترخيص غير صالح: {edition}")
    eff_channel = str(channel).strip().lower() if channel else ("qa" if ed == "qa" else "production")
    if eff_channel not in BUILD_CHANNELS:
        raise ValueError(f"قناة الترخيص غير صالحة: {eff_channel}")
    if eff_channel == "production" and ed == "qa":
        raise ValueError("لا يمكن إصدار ترخيص QA لقناة الإنتاج التجارية")
    if eff_channel == "qa" and ed == "commercial":
        raise ValueError("لا يمكن إصدار ترخيص تجاري على قناة الاختبار QA")

    priv = Ed25519PrivateKey.from_private_bytes(base64.b64decode(private_key_b64))
    payload = {
        "v": FORMAT_VERSION,
        "license_id": license_id or uuid.uuid4().hex[:16].upper(),
        "office_name": str(office_name or "").strip(),
        "device_id": norm_dev,
        "max_devices": max(1, int(max_devices)),
        "edition": ed,
        "channel": eff_channel,
        "issued_at": issued_at or dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "expires_at": expires_at,
    }
    sig = priv.sign(_canonical_json(payload))
    envelope = {
        "alg": "ed25519",
        "payload": payload,
        "signature_b64": base64.b64encode(sig).decode("ascii"),
    }
    return json.dumps(envelope, ensure_ascii=False, indent=2)


def verify_license_token(
    raw_content: str,
    *,
    current_device_id: str,
    public_key_b64: str | None = None,
    now_utc: dt.datetime | None = None,
    transferred_ids: set[str] | None = None,
    expected_channel: str | None = None,
) -> dict[str, Any]:
    fp_code = format_device_code(current_device_id)
    active_channel = build_channel()
    check_channel = (
        active_channel
        if (is_frozen_build() or expected_channel is None)
        else str(expected_channel).strip().lower()
    )
    base_info: dict[str, Any] = {
        "licensed": False,
        "status": "invalid",
        "device_id": current_device_id,
        "device_code": fp_code,
        "channel": check_channel,
        "token_channel": "",
        "license_id": "",
        "office_name": "",
        "edition": "",
        "max_devices": 0,
        "max_devices_enforced": False,
        "issued_at": "",
        "expires_at": None,
        "error": "",
    }
    if not HAVE_ED25519:
        base_info["status"] = "crypto_unavailable"
        base_info["error"] = "مكتبة cryptography غير مثبّتة للتحقق من توقيع الترخيص"
        return base_info

    try:
        pub_key_src = resolve_public_key(public_key_b64)
    except ValueError as exc:
        base_info["status"] = "external_key_rejected"
        base_info["error"] = str(exc)
        return base_info

    try:
        envelope = json.loads(raw_content)
        if not isinstance(envelope, dict) or envelope.get("alg") != "ed25519":
            raise ValueError("تنسيق ملف الترخيص غير صالح")
        payload = envelope.get("payload")
        sig_b64 = envelope.get("signature_b64")
        if not isinstance(payload, dict) or not isinstance(sig_b64, str):
            raise ValueError("حقول الترخيص ناقصة")
        pub = Ed25519PublicKey.from_public_bytes(base64.b64decode(pub_key_src))
        pub.verify(base64.b64decode(sig_b64), _canonical_json(payload))
    except InvalidSignature:
        base_info["error"] = "التوقيع الرقمي للترخيص غير صالح"
        return base_info
    except Exception as exc:
        base_info["error"] = f"ملف ترخيص غير صالح: {exc}"
        return base_info

    lic_id = str(payload.get("license_id") or "")
    tok_edition = str(payload.get("edition") or "").strip().lower()
    tok_channel = str(payload.get("channel") or ("qa" if tok_edition == "qa" else "production")).strip().lower()
    base_info.update({
        "license_id": lic_id,
        "office_name": str(payload.get("office_name") or ""),
        "edition": str(payload.get("edition") or ""),
        "token_channel": tok_channel,
        "max_devices": int(payload.get("max_devices") or 1),
        "issued_at": str(payload.get("issued_at") or ""),
        "expires_at": payload.get("expires_at"),
    })

    if check_channel == "production" and (tok_channel == "qa" or tok_edition == "qa"):
        base_info["status"] = "channel_mismatch"
        base_info["error"] = "هذا الترخيص مخصّص لنسخة الاختبار (QA) ولا يمكن استخدامه على النسخة التجارية"
        return base_info
    if check_channel == "qa" and tok_channel != "qa" and tok_edition not in ("qa", "trial"):
        base_info["status"] = "channel_mismatch"
        base_info["error"] = "هذا الترخيص مخصّص للإنتاج التجاري ولا يطابق نسخة الاختبار (QA)"
        return base_info

    if transferred_ids and lic_id in transferred_ids:
        base_info["status"] = "transferred"
        base_info["error"] = "تم إلغاء تفعيل هذا الترخيص محليًا تمهيدًا لنقله إلى جهاز آخر"
        return base_info

    target_dev = str(payload.get("device_id") or "").strip().lower()
    if target_dev != current_device_id.lower():
        base_info["status"] = "device_mismatch"
        base_info["error"] = "الترخيص مربوط بجهاز مختلف عن هذا الجهاز"
        return base_info

    expires_at = payload.get("expires_at")
    if expires_at:
        try:
            exp_dt = dt.datetime.fromisoformat(str(expires_at).replace("Z", "+00:00"))
            if exp_dt.tzinfo is None:
                exp_dt = exp_dt.replace(tzinfo=dt.timezone.utc)
        except ValueError:
            base_info["error"] = "تاريخ انتهاء الترخيص غير صالح"
            return base_info
        now = now_utc or dt.datetime.now(dt.timezone.utc)
        if exp_dt <= now:
            base_info["status"] = "expired"
            base_info["error"] = "انتهت صلاحية الترخيص"
            return base_info

    base_info["licensed"] = True
    base_info["status"] = "active"
    base_info["error"] = ""
    return base_info


class LicenseManager:
    """Manages offline License/license.dat & transfer deactivation state."""

    def __init__(self, data_dir: pathlib.Path | str, *, license_dir: pathlib.Path | str | None = None) -> None:
        self.license_dir = pathlib.Path(license_dir) if license_dir else resolve_license_dir(data_dir)
        self.license_file = self.license_dir / LICENSE_FILENAME
        self.transferred_file = self.license_dir / TRANSFERRED_FILENAME

    def _transferred_ids(self) -> set[str]:
        if not self.transferred_file.is_file():
            return set()
        try:
            data = json.loads(self.transferred_file.read_text("utf-8"))
            if isinstance(data, list):
                return {str(x.get("license_id") or "") for x in data if isinstance(x, dict)}
        except Exception:
            pass
        return set()

    def status(self, *, public_key_b64: str | None = None) -> dict[str, Any]:
        fp = machine_fingerprint()
        active_channel = build_channel()
        if not self.license_file.is_file():
            return {
                "licensed": False,
                "status": "unlicensed",
                "device_id": fp["device_id"],
                "device_code": fp["device_code"],
                "channel": active_channel,
                "token_channel": "",
                "license_id": "",
                "office_name": "",
                "edition": "",
                "max_devices": 0,
                "max_devices_enforced": False,
                "issued_at": "",
                "expires_at": None,
                "license_path": str(self.license_file),
                "error": "",
            }
        raw = self.license_file.read_text("utf-8", errors="replace")
        info = verify_license_token(
            raw,
            current_device_id=fp["device_id"],
            public_key_b64=public_key_b64,
            transferred_ids=self._transferred_ids(),
        )
        info["license_path"] = str(self.license_file)
        return info

    def activate(self, content: str, *, public_key_b64: str | None = None) -> dict[str, Any]:
        fp = machine_fingerprint()
        info = verify_license_token(
            content,
            current_device_id=fp["device_id"],
            public_key_b64=public_key_b64,
            transferred_ids=self._transferred_ids(),
        )
        if not info["licensed"]:
            raise ValueError(info["error"] or "تعذّر تفعيل الترخيص")
        self.license_dir.mkdir(parents=True, exist_ok=True)
        tmp = self.license_file.with_suffix(".tmp")
        tmp.write_text(content, encoding="utf-8")
        tmp.replace(self.license_file)
        info["license_path"] = str(self.license_file)
        return info

    def deactivate(self, *, public_key_b64: str | None = None) -> dict[str, Any]:
        current = self.status(public_key_b64=public_key_b64)
        if not self.license_file.is_file():
            raise ValueError("لا يوجد ترخيص مفعّل لإلغائه")
        lic_id = current.get("license_id") or ""
        fp = machine_fingerprint()
        receipt = {
            "license_id": lic_id,
            "device_id": fp["device_id"],
            "device_code": fp["device_code"],
            "deactivated_at": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        }
        receipt["receipt_sha256"] = hashlib.sha256(_canonical_json(receipt)).hexdigest()

        self.license_dir.mkdir(parents=True, exist_ok=True)
        history: list[dict[str, Any]] = []
        if self.transferred_file.is_file():
            try:
                loaded = json.loads(self.transferred_file.read_text("utf-8"))
                if isinstance(loaded, list):
                    history = loaded
            except Exception:
                history = []
        if lic_id:
            history.append(receipt)
            self.transferred_file.write_text(
                json.dumps(history, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
        self.license_file.unlink(missing_ok=True)
        return {
            "transfer_receipt": receipt,
            "license": self.status(public_key_b64=public_key_b64),
        }
