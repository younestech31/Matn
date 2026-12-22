"""تشفير البيانات في حالة السكون (At-Rest) — الطبقة التشفيرية.

الخلفية: صفحة الأمان في الدراسة (ص.38) رصدت أن الوثائق الأصلية والمولَّدة والنسخ
الاحتياطية في النظام المرجعي **غير مشفّرة**، وأن كلمة المرور تُخزَّن في كوكي.
تطبيق سطح مكتب ينقل الخطر من «مسار عام» إلى «قرص غير مشفّر» — وهو خطر قائم بنفس
الدرجة إذا سُرِق الحاسوب أو نُسخ القرص.

لذلك يُشفَّر هنا:

1. **محتوى الخزنة** (DOCX/PDF/مرفقات) — AES-256-GCM، مفتاح بيانات عشوائي (DEK).
2. **النسخة الاحتياطية** — الحاوية `.ceb` مشفّرة كاملةً، مع manifest داخلي بالبصمات.
3. **الحقول الشخصية في قاعدة البيانات** (أسماء الأطراف، الهويات، العناوين…) —
   تشفير على مستوى العمود مع nonce لكل قيمة.

إدارة المفاتيح (بلا تعقيد مفرط، وقابل للاسترداد):

    عبارة المرور ──PBKDF2-HMAC-SHA256(600k, salt)──► KEK
    KEK يلفّ (AES-GCM key-wrap) مفتاح بيانات عشوائي DEK محفوظ في settings
    DEK يشفر كل شيء. تغيير عبارة المرور يعيد لفّ DEK فقط (لا إعادة تشفير).

**قيد مُعلن:** لا نستطيع تشفير ملف SQLite كاملًا لأن `sqlite3` في هذه البيئة مبني
بلا SQLCipher (`has_cipher = False`). لذلك التشفير على مستوى الحقل + الخزنة، وليس
على مستوى الملف. مذكور صراحةً في ADR-011 وهو فجوة متبقية، لا ادّعاء مكتمل.

إن لم تتوفر حزمة `cryptography` يُستخدم بديل قياسي مبني على HMAC-SHA256
(keystream بعّدي + Encrypt-then-MAC). البديل مُعلن ولا يُستخدم عندما تتوفر
`cryptography`.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import struct
from dataclasses import dataclass

def _load_openssl_aesgcm():
    """Load real OpenSSL EVP AES-256-GCM via stdlib ctypes when cryptography is absent."""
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
            if hasattr(lib, "EVP_aes_256_gcm") and hasattr(lib, "EVP_CIPHER_CTX_new"):
                break
            lib = None
        except OSError:
            lib = None
    if lib is None:
        return None

    lib.EVP_CIPHER_CTX_new.argtypes = []
    lib.EVP_CIPHER_CTX_new.restype = ctypes.c_void_p
    lib.EVP_CIPHER_CTX_free.argtypes = [ctypes.c_void_p]
    lib.EVP_CIPHER_CTX_free.restype = None
    lib.EVP_aes_128_gcm.argtypes = []
    lib.EVP_aes_128_gcm.restype = ctypes.c_void_p
    lib.EVP_aes_192_gcm.argtypes = []
    lib.EVP_aes_192_gcm.restype = ctypes.c_void_p
    lib.EVP_aes_256_gcm.argtypes = []
    lib.EVP_aes_256_gcm.restype = ctypes.c_void_p
    lib.EVP_CIPHER_CTX_ctrl.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_int, ctypes.c_void_p]
    lib.EVP_CIPHER_CTX_ctrl.restype = ctypes.c_int
    lib.EVP_EncryptInit_ex.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_char_p, ctypes.c_char_p]
    lib.EVP_EncryptInit_ex.restype = ctypes.c_int
    lib.EVP_EncryptUpdate.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.POINTER(ctypes.c_int), ctypes.c_char_p, ctypes.c_int]
    lib.EVP_EncryptUpdate.restype = ctypes.c_int
    lib.EVP_EncryptFinal_ex.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.POINTER(ctypes.c_int)]
    lib.EVP_EncryptFinal_ex.restype = ctypes.c_int
    lib.EVP_DecryptInit_ex.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_char_p, ctypes.c_char_p]
    lib.EVP_DecryptInit_ex.restype = ctypes.c_int
    lib.EVP_DecryptUpdate.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.POINTER(ctypes.c_int), ctypes.c_char_p, ctypes.c_int]
    lib.EVP_DecryptUpdate.restype = ctypes.c_int
    lib.EVP_DecryptFinal_ex.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.POINTER(ctypes.c_int)]
    lib.EVP_DecryptFinal_ex.restype = ctypes.c_int

    EVP_CTRL_GCM_SET_IVLEN = 0x9
    EVP_CTRL_GCM_GET_TAG = 0x10
    EVP_CTRL_GCM_SET_TAG = 0x11
    TAG_BYTES = 16

    class _OpenSSLAESGCM:
        def __init__(self, key: bytes) -> None:
            key_bytes = bytes(key)
            if len(key_bytes) == 16:
                self._cipher = lib.EVP_aes_128_gcm()
            elif len(key_bytes) == 24:
                self._cipher = lib.EVP_aes_192_gcm()
            elif len(key_bytes) == 32:
                self._cipher = lib.EVP_aes_256_gcm()
            else:
                raise ValueError("AESGCM key must be 128, 192, or 256 bits.")
            if not self._cipher:
                raise RuntimeError("OpenSSL EVP AES-GCM cipher unavailable")
            self._key = key_bytes

        def encrypt(self, nonce: bytes, data: bytes, associated_data: bytes | None) -> bytes:
            nonce_b = bytes(nonce)
            if not (1 <= len(nonce_b) <= 128):
                raise ValueError("Nonce length must be between 1 and 128 bytes")
            pt = bytes(data)
            aad = bytes(associated_data) if associated_data else b""
            ctx = lib.EVP_CIPHER_CTX_new()
            if not ctx:
                raise RuntimeError("EVP_CIPHER_CTX_new failed")
            try:
                if lib.EVP_EncryptInit_ex(ctx, self._cipher, None, None, None) != 1:
                    raise RuntimeError("EVP_EncryptInit_ex cipher failed")
                if lib.EVP_CIPHER_CTX_ctrl(ctx, EVP_CTRL_GCM_SET_IVLEN, len(nonce_b), None) != 1:
                    raise RuntimeError("EVP_CTRL_GCM_SET_IVLEN failed")
                if lib.EVP_EncryptInit_ex(ctx, None, None, self._key, nonce_b) != 1:
                    raise RuntimeError("EVP_EncryptInit_ex key/nonce failed")
                outlen = ctypes.c_int(0)
                if aad and lib.EVP_EncryptUpdate(ctx, None, ctypes.byref(outlen), aad, len(aad)) != 1:
                    raise RuntimeError("EVP_EncryptUpdate AAD failed")
                out_buf = ctypes.create_string_buffer(max(len(pt) + 16, 16))
                total = 0
                if pt:
                    if lib.EVP_EncryptUpdate(ctx, out_buf, ctypes.byref(outlen), pt, len(pt)) != 1:
                        raise RuntimeError("EVP_EncryptUpdate data failed")
                    total += outlen.value
                fin_buf = ctypes.create_string_buffer(16)
                finlen = ctypes.c_int(0)
                if lib.EVP_EncryptFinal_ex(ctx, fin_buf, ctypes.byref(finlen)) != 1:
                    raise RuntimeError("EVP_EncryptFinal_ex failed")
                tag_buf = ctypes.create_string_buffer(TAG_BYTES)
                if lib.EVP_CIPHER_CTX_ctrl(ctx, EVP_CTRL_GCM_GET_TAG, TAG_BYTES, tag_buf) != 1:
                    raise RuntimeError("EVP_CTRL_GCM_GET_TAG failed")
                return out_buf.raw[:total] + fin_buf.raw[:finlen.value] + tag_buf.raw
            finally:
                lib.EVP_CIPHER_CTX_free(ctx)

        def decrypt(self, nonce: bytes, data: bytes, associated_data: bytes | None) -> bytes:
            nonce_b = bytes(nonce)
            if not (1 <= len(nonce_b) <= 128):
                raise ValueError("Nonce length must be between 1 and 128 bytes")
            blob = bytes(data)
            if len(blob) < TAG_BYTES:
                raise ValueError("Invalid ciphertext length")
            ct = blob[:-TAG_BYTES]
            tag = blob[-TAG_BYTES:]
            aad = bytes(associated_data) if associated_data else b""
            ctx = lib.EVP_CIPHER_CTX_new()
            if not ctx:
                raise RuntimeError("EVP_CIPHER_CTX_new failed")
            try:
                if lib.EVP_DecryptInit_ex(ctx, self._cipher, None, None, None) != 1:
                    raise RuntimeError("EVP_DecryptInit_ex cipher failed")
                if lib.EVP_CIPHER_CTX_ctrl(ctx, EVP_CTRL_GCM_SET_IVLEN, len(nonce_b), None) != 1:
                    raise RuntimeError("EVP_CTRL_GCM_SET_IVLEN failed")
                if lib.EVP_DecryptInit_ex(ctx, None, None, self._key, nonce_b) != 1:
                    raise RuntimeError("EVP_DecryptInit_ex key/nonce failed")
                outlen = ctypes.c_int(0)
                if aad and lib.EVP_DecryptUpdate(ctx, None, ctypes.byref(outlen), aad, len(aad)) != 1:
                    raise RuntimeError("EVP_DecryptUpdate AAD failed")
                out_buf = ctypes.create_string_buffer(max(len(ct) + 16, 16))
                total = 0
                if ct:
                    if lib.EVP_DecryptUpdate(ctx, out_buf, ctypes.byref(outlen), ct, len(ct)) != 1:
                        raise RuntimeError("EVP_DecryptUpdate data failed")
                    total += outlen.value
                tag_buf = ctypes.create_string_buffer(tag, TAG_BYTES)
                if lib.EVP_CIPHER_CTX_ctrl(ctx, EVP_CTRL_GCM_SET_TAG, TAG_BYTES, tag_buf) != 1:
                    raise RuntimeError("EVP_CTRL_GCM_SET_TAG failed")
                fin_buf = ctypes.create_string_buffer(16)
                finlen = ctypes.c_int(0)
                if lib.EVP_DecryptFinal_ex(ctx, fin_buf, ctypes.byref(finlen)) != 1:
                    raise ValueError("AES-GCM authentication tag verification failed")
                return out_buf.raw[:total] + fin_buf.raw[:finlen.value]
            finally:
                lib.EVP_CIPHER_CTX_free(ctx)

    # Self-test roundtrip & tag failure before enabling HAVE_AESGCM
    try:
        test_key = b"\x01" * 32
        test_nonce = b"\x02" * 12
        gcm = _OpenSSLAESGCM(test_key)
        sealed = gcm.encrypt(test_nonce, b"matn-selftest", b"aad")
        if gcm.decrypt(test_nonce, sealed, b"aad") != b"matn-selftest":
            return None
        try:
            gcm.decrypt(test_nonce, sealed[:-1] + bytes([sealed[-1] ^ 0xFF]), b"aad")
            return None
        except ValueError:
            pass
        return _OpenSSLAESGCM
    except Exception:
        return None


try:                                    # pragma: no cover - depends on the host
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    HAVE_AESGCM = True
    AESGCM_BACKEND = "cryptography"
except ImportError:                     # pragma: no cover
    AESGCM = _load_openssl_aesgcm()
    HAVE_AESGCM = AESGCM is not None
    AESGCM_BACKEND = "openssl-libcrypto" if HAVE_AESGCM else "none"

#: لا تخفيض تلقائي إلى الآلية البديلة: التشفير المعتمد AES-256-GCM وحده.
#: (يُسمح بالبديل صراحةً عبر CE_ALLOW_FALLBACK_CRYPTO=1 لبيئات التطوير فقط.)
ALLOW_FALLBACK = os.environ.get("CE_ALLOW_FALLBACK_CRYPTO") == "1"


def require_strong_crypto() -> None:
    """يفشل بصوت عالٍ إذا غابت مكتبة التشفير المعتمدة بدل التخفيض الصامت."""
    if HAVE_AESGCM:
        return
    if ALLOW_FALLBACK:
        return
    raise CryptoError(
        "مكتبة التشفير المعتمدة (cryptography / AES-256-GCM) غير مثبّتة: "
        "ثبّت requirements.txt. لا تخفيض تلقائي إلى آلية بديلة "
        "(يمكن السماح به صراحةً عبر CE_ALLOW_FALLBACK_CRYPTO=1).")


MAGIC = b"CE1"
MAGIC_BACKUP = b"CEB1"
#: عدد دورات PBKDF2. قابل للتخفيض في الاختبارات فقط عبر CE_KDF_ITERATIONS؛
#: القيمة المخزَّنة في القاعدة هي المرجع عند فتح الخزنة (لا القيمة الحالية للوحدة).
KDF_ITERATIONS = int(os.environ.get("CE_KDF_ITERATIONS", "600000"))
KEY_LEN = 32
NONCE_LEN = 12
TAG_LEN = 32


class CryptoError(RuntimeError):
    pass


class LockedError(CryptoError):
    """محاولة قراءة بيانات مشفّرة دون مفتاح."""


# --------------------------------------------------------------------------- #
# primitives
# --------------------------------------------------------------------------- #
def _hmac(key: bytes, data: bytes) -> bytes:
    return hmac.new(key, data, hashlib.sha256).digest()


def _keystream_block(key: bytes, counter: int) -> bytes:
    return _hmac(key, struct.pack(">Q", counter))


def _xor_stream(key: bytes, nonce: bytes, data: bytes) -> bytes:
    """HMAC-SHA256 في وضع العدّاد — بديل مُعلن عند غياب AES-GCM."""
    out = bytearray(len(data))
    for i in range(0, len(data), 32):
        chunk = data[i:i + 32]
        ks = _hmac(key, nonce + struct.pack(">Q", i // 32))
        out[i:i + len(chunk)] = bytes(a ^ b for a, b in zip(chunk, ks))
    return bytes(out)


def _derive(passphrase: str, salt: bytes, iterations: int = KDF_ITERATIONS) -> bytes:
    return hashlib.pbkdf2_hmac("sha256", passphrase.encode("utf-8"), salt, iterations)


@dataclass
class EncryptedBlob:
    payload: bytes
    scheme: str


def seal(dek: bytes, plaintext: bytes, aad: bytes = b"") -> bytes:
    """تشفير + مصادقة. المُخرَج: MAGIC | scheme | nonce | ct+tag."""
    require_strong_crypto()
    nonce = os.urandom(NONCE_LEN)
    if HAVE_AESGCM:
        ct = AESGCM(dek).encrypt(nonce, plaintext, aad or None)
        return MAGIC + b"\x01" + nonce + ct
    ct = _xor_stream(dek, nonce, plaintext)
    tag = _hmac(_hmac(dek, b"mac-key"), nonce + aad + ct)[:TAG_LEN]
    return MAGIC + b"\x02" + nonce + ct + tag


def open_sealed(dek: bytes, blob: bytes, aad: bytes = b"") -> bytes:
    if not blob or not blob.startswith(MAGIC):
        raise CryptoError("ليست حاوية مشفّرة معروفة")
    scheme = blob[3:4]
    nonce = blob[4:4 + NONCE_LEN]
    body = blob[4 + NONCE_LEN:]
    if scheme == b"\x01":
        if not HAVE_AESGCM:
            raise CryptoError("الملف مشفّر بـAES-GCM وحزمة cryptography غير مثبّتة")
        try:
            return AESGCM(dek).decrypt(nonce, body, aad or None)
        except Exception as exc:  # noqa: BLE001
            raise CryptoError("فشل التحقق من سلامة النص المشفّر (تلاعب أو مفتاح خطأ)") from exc
    if scheme == b"\x02":
        ct, tag = body[:-TAG_LEN], body[-TAG_LEN:]
        expected = _hmac(_hmac(dek, b"mac-key"), nonce + aad + ct)[:TAG_LEN]
        if not hmac.compare_digest(tag, expected):
            raise CryptoError("فشل التحقق من سلامة النص المشفّر (تلاعب أو مفتاح خطأ)")
        return _xor_stream(dek, nonce, ct)
    raise CryptoError("إصدار تشفير غير معروف")


def is_sealed_text(value: str) -> bool:
    """هل القيمة النصّية (عمود مشفّر) مختومة أصلًا؟ يمنع التشفير المزدوج.

    القيم المشفّرة في الأعمدة تُخزَّن base64، فالفحص يفكّ الترميز أولًا ثم يقرأ
    الترويسة — وإلا لأُعيد تشفير القيمة مرارًا في كل ترحيل.
    """
    if not isinstance(value, str) or not value:
        return False
    try:
        raw = base64.b64decode(value.encode(), validate=True)
    except Exception:                    # noqa: BLE001
        return False
    return is_sealed(raw)


def is_sealed(blob: bytes) -> bool:
    return bool(blob) and blob.startswith(MAGIC)


def scheme_name() -> str:
    return "AES-256-GCM" if HAVE_AESGCM else "HMAC-SHA256-CTR+EtM (fallback)"


# --------------------------------------------------------------------------- #
# key management
# --------------------------------------------------------------------------- #
SETTINGS_WRAPPED = "crypto.wrapped_dek"
SETTINGS_SALT = "crypto.kdf_salt"
SETTINGS_KDF = "crypto.kdf"
SETTINGS_ENABLED = "crypto.enabled"
SETTINGS_CHECK = "crypto.check"


class Keyring:
    """يدير مفتاح البيانات (DEK) وملفّه المغلق بعبارة المرور."""

    def __init__(self, settings) -> None:
        self.settings = settings
        self._dek: bytes | None = None

    # -- state -------------------------------------------------------------
    @property
    def configured(self) -> bool:
        return self.settings.get(SETTINGS_ENABLED, "0") == "1" and bool(
            self.settings.get(SETTINGS_WRAPPED))

    @property
    def unlocked(self) -> bool:
        return self._dek is not None

    def require_unlocked(self) -> bytes:
        if self._dek is None:
            raise LockedError("الخزنة مقفلة: أدخل عبارة المرور لفتحها")
        return self._dek

    # -- lifecycle ---------------------------------------------------------
    def _stored_iterations(self) -> int:
        """عدد الدورات **المخزَّن** مع المفتاح — لا يُقرأ من الوحدة بعد الآن.

        بدون ذلك، تغيير القيمة الافتراضية (ترقية أو بيئة اختبار) يجعل فتح الخزنة
        مستحيلًا بعبارة المرور الصحيحة.
        """
        raw = self.settings.get(SETTINGS_KDF) or ""
        if "$" in raw:
            _, _, tail = raw.partition("$")
            if tail.isdigit() and int(tail) >= 1000:
                return int(tail)
        return KDF_ITERATIONS

    def setup(self, passphrase: str) -> bytes:
        require_strong_crypto()
        if len(passphrase) < 8:
            raise ValueError("عبارة المرور يجب أن تكون 8 محارف على الأقل")
        salt = os.urandom(16)
        dek = os.urandom(KEY_LEN)
        iterations = KDF_ITERATIONS
        kek = _derive(passphrase, salt, iterations)
        self.settings.set(SETTINGS_SALT, base64.b64encode(salt).decode())
        self.settings.set(SETTINGS_KDF, f"pbkdf2_sha256${iterations}")
        self.settings.set(SETTINGS_WRAPPED, base64.b64encode(seal(kek, dek, b"dek")).decode())
        self.settings.set(SETTINGS_CHECK, base64.b64encode(seal(dek, b"ok")).decode())
        self.settings.set(SETTINGS_ENABLED, "1")
        self._dek = dek
        return dek

    def unlock(self, passphrase: str) -> bytes:
        wrapped_b64 = self.settings.get(SETTINGS_WRAPPED)
        salt_b64 = self.settings.get(SETTINGS_SALT)
        if not wrapped_b64 or not salt_b64:
            raise CryptoError("لا يوجد مفتاح مضبوط لهذه القاعدة")
        salt = base64.b64decode(salt_b64)
        kek = _derive(passphrase, salt, self._stored_iterations())
        try:
            dek = open_sealed(kek, base64.b64decode(wrapped_b64), b"dek")
        except Exception as exc:  # noqa: BLE001
            raise CryptoError("عبارة المرور غير صحيحة") from exc
        self._dek = dek
        self._verify_check()
        return dek

    def _verify_check(self) -> None:
        check = self.settings.get(SETTINGS_CHECK)
        if not check:
            return
        try:
            value = open_sealed(self.require_unlocked(), base64.b64decode(check))
        except Exception as exc:  # noqa: BLE001
            raise CryptoError("مفتاح البيانات لا يطابق التحقق المسبق") from exc
        if value != b"ok":
            raise CryptoError("مفتاح البيانات تالف")

    def lock(self) -> None:
        self._dek = None

    def change_passphrase(self, old: str, new: str) -> None:
        self.unlock(old)
        dek = self.require_unlocked()
        if len(new) < 8:
            raise ValueError("عبارة المرور الجديدة قصيرة")
        salt = os.urandom(16)
        iterations = KDF_ITERATIONS
        kek = _derive(new, salt, iterations)
        self.settings.set(SETTINGS_KDF, f"pbkdf2_sha256${iterations}")
        self.settings.set(SETTINGS_SALT, base64.b64encode(salt).decode())
        self.settings.set(SETTINGS_WRAPPED, base64.b64encode(seal(kek, dek, b"dek")).decode())
        self.settings.set(SETTINGS_CHECK, base64.b64encode(seal(dek, b"ok")).decode())

    # -- convenience -------------------------------------------------------
    def encrypt_bytes(self, data: bytes, aad: bytes = b"") -> bytes:
        return seal(self.require_unlocked(), data, aad)

    def decrypt_bytes(self, blob: bytes, aad: bytes = b"") -> bytes:
        if not is_sealed(blob):
            return blob                      # بيانات قديمة غير مشفّرة (ترحيل لاحق)
        return open_sealed(self.require_unlocked(), blob, aad)

    def encrypt_text(self, text: str, aad: str = "") -> str:
        if text == "":
            return ""
        return base64.b64encode(self.encrypt_bytes(text.encode("utf-8"),
                                                   aad.encode())).decode()

    def decrypt_text(self, value: str, aad: str = "") -> str:
        if not value:
            return ""
        try:
            raw = base64.b64decode(value.encode())
        except Exception:                    # noqa: BLE001
            return value
        if not is_sealed(raw):
            return value
        return self.decrypt_bytes(raw, aad.encode()).decode("utf-8")


# --------------------------------------------------------------------------- #
# PII columns encrypted at the database layer
# --------------------------------------------------------------------------- #
PII_COLUMNS: dict[str, tuple[str, ...]] = {
    "depot": ("party1", "party2", "phone1", "phone2", "note", "assigned_to"),
    "person": ("first_name", "last_name", "father_name", "mother_name", "birth_date",
               "birth_place", "id_number", "id_issued_at", "address", "legal_name",
               "legal_address", "rc_number", "rc_date", "nif", "nae", "job",
               "nationality", "legal_form"),
    "vehicle": ("plate", "serial"),
    "delivery": ("recipient", "note"),
    "integration_ref": ("office_name", "note"),
    # اسم الملف الذي جاء به الموكل يكشف موضوعه (‏«شهادة ملكية فلان.pdf»)
    "depot_document": ("label", "original_name"),
    "generated_file": ("original_name",),
    "depot_followup": ("contact", "note", "channel"),
    "signing_date": ("party_label", "note"),
    "brouillon": ("markdown", "reason"),
    "brouillon_variable": ("value",),
    "revision": ("snapshot_md", "diff", "reason"),
    "attestation": ("signer", "notes"),
    "app_user": ("display_name",),
    # سطر التدقيق يحمل أسماء الأطراف («أصل العقد → فلان») — يُختم لا يُترك صريحًا.
    # البصمة تُحسب على المخزَّن، فالسلسلة تُتحقّق والخزنة مقفلة.
    "audit_log": ("detail",),
}

#: أحداث يجوز تسجيلها والخزنة مقفلة: لا تحمل بيانات شخصية بحكم بنيتها
#: (فشل/نجاح فتح الخزنة). أي حدث آخر يُرفض بدل أن يُكتب نصًّا صريحًا في عمود مختوم.
LOCKED_SAFE_ACTIONS: frozenset[str] = frozenset({"crypto.unlock_failed", "crypto.unlock"})

#: جداول تُقرأ وهي مقفلة بلا كشف: تُحجب القيم المختومة بدل رمي استثناء،
#: لأن سطر التدقيق يلزم لمعرفة «ماذا جرى» حتى والخزنة مقفلة (لا أسرار فيه).
REDACTED_WHEN_LOCKED: frozenset[str] = frozenset({"audit_log"})

#: جداول لا تحمل بيانات شخصية بحكم بنيتها — يُصنَّف كل جدول جديد صراحةً، وإلا
#: فشل الجرد. القاعدة: جدول لم يُصنَّف ⇏ «لا يحتوي PII»، بل ⇏ «لم يُفحص».
NO_PII_TABLES: frozenset[str] = frozenset({
    "meta", "office", "role_permission", "type_acte", "doc_required", "acte",
    "act_modele", "clause", "archive_item", "archive_seal", "template_registry",
    "settings", "numbering_head", "working_copy",
})


def encrypt_row(keyring: Keyring, table: str, data: dict) -> dict:
    cols = PII_COLUMNS.get(table, ())
    if not cols:
        return data
    out = dict(data)
    for col in cols:
        if col in out and isinstance(out[col], str) and out[col]:
            out[col] = keyring.encrypt_text(out[col], f"{table}.{col}")
    return out


def decrypt_row(keyring: Keyring, table: str, row) -> dict:
    cols = PII_COLUMNS.get(table, ())
    out = dict(row)
    if not cols:
        return out
    for col in cols:
        if col in out and isinstance(out[col], str) and out[col]:
            out[col] = keyring.decrypt_text(out[col], f"{table}.{col}")
    return out


# --------------------------------------------------------------------------- #
# encrypted backup container
# --------------------------------------------------------------------------- #
def pack_backup_container(dek: bytes, salt: bytes, wrapped_dek: bytes,
                          iterations: int, inner_zip: bytes,
                          metadata: dict) -> bytes:
    """حاوية نسخة احتياطية تُفتح بعبارة المرور وحدها.

    مادة المفاتيح (salt + DEK الملفوف) تُكتب في ترويسة **غير مشفّرة** لأنها لا
    تكشف شيئًا بلا عبارة المرور — لكنها تسمح بالاستعادة على جهاز آخر.
    """
    header = json.dumps({
        "format": "ce-backup-2",
        "scheme": scheme_name(),
        "kdf": f"pbkdf2_sha256${iterations}",
        "salt": base64.b64encode(salt).decode(),
        "wrapped_dek": base64.b64encode(wrapped_dek).decode(),
        **metadata,
    }, ensure_ascii=False).encode("utf-8")
    body = seal(dek, inner_zip, b"backup")
    return MAGIC_BACKUP + struct.pack(">I", len(header)) + header + body


def read_backup_header(blob: bytes) -> dict:
    if not blob.startswith(MAGIC_BACKUP):
        raise CryptoError("حاوية نسخة احتياطية غير معروفة")
    (hdr_len,) = struct.unpack(">I", blob[4:8])
    return json.loads(blob[8:8 + hdr_len].decode("utf-8"))


def unpack_backup_container(blob: bytes, passphrase: str) -> tuple[bytes, dict]:
    header = read_backup_header(blob)
    if header.get("format") == "ce-backup-1":
        raise CryptoError("نسخة احتياطية قديمة: استخدم المفتاح المحلي لفتحها")
    salt = base64.b64decode(header["salt"])
    iterations = int(str(header["kdf"]).split("$")[1])
    kek = _derive(passphrase, salt, iterations)
    try:
        dek = open_sealed(kek, base64.b64decode(header["wrapped_dek"]), b"dek")
    except Exception as exc:  # noqa: BLE001
        raise CryptoError("عبارة المرور غير صحيحة") from exc
    (hdr_len,) = struct.unpack(">I", blob[4:8])
    body = blob[8 + hdr_len:]
    return open_sealed(dek, body, b"backup"), header


def pack_backup(keyring: Keyring, inner_zip: bytes, metadata: dict) -> bytes:
    header = json.dumps({"format": "ce-backup-1", "scheme": scheme_name(),
                         **metadata}, ensure_ascii=False).encode("utf-8")
    body = seal(keyring.require_unlocked(), inner_zip, b"backup")
    return MAGIC_BACKUP + struct.pack(">I", len(header)) + header + body


def unpack_backup(keyring: Keyring, blob: bytes) -> tuple[bytes, dict]:
    if not blob.startswith(MAGIC_BACKUP):
        raise CryptoError("حاوية نسخة احتياطية غير معروفة")
    offset = len(MAGIC_BACKUP)
    (hdr_len,) = struct.unpack(">I", blob[offset:offset + 4])
    offset += 4
    header = json.loads(blob[offset:offset + hdr_len].decode("utf-8"))
    body = blob[offset + hdr_len:]
    return open_sealed(keyring.require_unlocked(), body, b"backup"), header
