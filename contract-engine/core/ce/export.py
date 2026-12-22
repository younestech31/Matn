"""Document production: vault storage, DOCX output, PDF output.

Security model adapted from the study (REQ-SEC-01 → desktop):

* produced documents are stored in an application *vault* directory outside any
  served path — the As-Is system exposed ``/blackbox/docx/<party>_…_<id>.docx``
  publicly and with directory listing;
* the on-disk name is an opaque UUID; the human name lives only in the DB;
* nothing is written next to the templates, and no HTTP endpoint exists at all
  (single-user desktop, ADR-001).
"""
from __future__ import annotations

import io
import os
import pathlib
import re
import shutil
import subprocess
import tempfile
from dataclasses import dataclass

from .db import new_uuid, sha256_hex

DOCX_MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


@dataclass
class StoredFile:
    uuid: str
    rel_path: str
    bytes: int
    sha256: str

    def as_dict(self) -> dict:
        return {"uuid": self.uuid, "rel_path": self.rel_path,
                "bytes": self.bytes, "sha256": self.sha256}


class Vault:
    """Opaque, UUID-named storage for generated documents.

    When a keyring is attached, every payload is sealed with AES-256-GCM before
    it touches the disk (at-rest encryption, ADR-011). The stored bytes are then
    unreadable without the passphrase even if the disk is stolen.
    """

    def __init__(self, root: pathlib.Path, keyring=None) -> None:
        self.root = pathlib.Path(root)
        self.root.mkdir(parents=True, exist_ok=True)
        self.keyring = keyring

    # -- writing -----------------------------------------------------------
    def put(self, rel_path: str, payload: bytes, aad: bytes | None = None) -> str:
        """الطريق الوحيد للكتابة في الخزنة. يعيد بصمة النص الصريح.

        قاعدتان لا استثناء فيهما (مراجعة P0):
          * إذا كان التشفير مفعّلًا فالخزنة **يجب** أن تكون مفتوحة، وإلا رُفضت
            الكتابة قبل إنشاء أي ملف (لا ملف يتيم غير مشفّر).
          * الكتابة ذرّية (ملف مؤقت + rename) حتى لا يبقى نصف ملف عند الانقطاع.
        """
        binding = aad or self._aad(rel_path)
        if self.keyring is not None and getattr(self.keyring, "configured", False):
            if not getattr(self.keyring, "unlocked", False):
                from .crypto import LockedError
                raise LockedError(
                    "الخزنة مقفلة: لا تُكتب أي ملفات قبل إدخال عبارة المرور (REQ-SEC-06)")
            sealed = self.keyring.encrypt_bytes(payload, binding)
        elif self.keyring is not None and getattr(self.keyring, "unlocked", False):
            sealed = self.keyring.encrypt_bytes(payload, binding)
        else:
            sealed = payload
        path = self.path(rel_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(path.name + ".part")
        tmp.write_bytes(sealed)
        os.replace(tmp, path)
        return sha256_hex(payload)

    @staticmethod
    def _aad(rel_path: str) -> bytes:
        """ربط التشفير بالمسار الكامل: نقل ملف من مسار إلى آخر يُبطله."""
        return pathlib.PurePosixPath(str(rel_path).replace("\\", "/")).as_posix().encode()

    def store(self, payload: bytes, kind: str = "docx",
              aad: bytes | None = None) -> StoredFile:
        ident = new_uuid()
        rel = f"{kind}/{ident[:2]}/{ident}.{kind}"
        digest = self.put(rel, payload, aad)
        return StoredFile(uuid=ident, rel_path=rel, bytes=len(payload), sha256=digest)

    def inventory(self) -> dict:
        """جرد حقيقي: أي ملف على القرص **ليس** مختومًا يُعدّ خرقًا للتشفير."""
        from .crypto import is_sealed
        total = 0
        plaintext: list[str] = []
        for path in sorted(self.root.rglob("*")):
            if not path.is_file():
                continue
            total += 1
            if not is_sealed(path.read_bytes()[:8]):
                plaintext.append(path.relative_to(self.root).as_posix())
        return {"files": total, "plaintext": plaintext,
                "encrypted": not plaintext and total > 0}

    def encrypted_on_disk(self, rel_path: str) -> bool:
        from .crypto import is_sealed
        return is_sealed(self.path(rel_path).read_bytes()[:8])

    def path(self, rel_path: str) -> pathlib.Path:
        """مسار داخل الخزنة فقط — بلا `..` وبلا روابط رمزية خارجة.

        المقارنة النصّية القديمة (`startswith`) كانت تسمح بـ`../vault_escape/x`
        لأن المسار الناتج يبدأ بنفس السلسلة. الفحص الآن بعد `resolve()` وبمقارنة
        مسارات حقيقية (`is_relative_to`)، والروابط الرمزية تُحلّ قبل المقارنة.
        """
        raw = str(rel_path).replace("\\", "/")
        pure = pathlib.PurePosixPath(raw)
        raw_segments = raw.split("/")
        if (pure.is_absolute() or not pure.parts or
                any(segment in ("..", ".", "") for segment in raw_segments)):
            raise PermissionError(f"مسار خارج الخزنة مرفوض: {rel_path} (SEC-01)")
        root = self.root.resolve()
        candidate = (root / pure).resolve()
        if not candidate.is_relative_to(root):
            raise PermissionError(f"مسار خارج الخزنة مرفوض: {rel_path} (SEC-01)")
        return candidate

    def read(self, rel_path: str, aad: bytes | None = None) -> bytes:
        blob = self.path(rel_path).read_bytes()
        from .crypto import is_sealed
        if is_sealed(blob):
            if self.keyring is None:
                raise RuntimeError("خزنة مشفّرة بلا مفتاح — لا يمكن القراءة")
            if not self.keyring.unlocked:
                from .crypto import LockedError
                raise LockedError("الخزنة مقفلة: أدخل عبارة المرور لفتحها")
            canonical = self._aad(rel_path)
            if aad is not None:
                return self.keyring.decrypt_bytes(blob, aad)
            # AAD القياسي = المسار الكامل. الملفات المشفّرة قبل هذا التوحيد استخدمت
            # المكوّن الأعلى ثم الامتداد؛ نجرّبهما كترحيل آمن ثم نُعيد الختم بالمسار.
            top = rel_path.split("/")[0].encode()
            legacy = (self.path(rel_path).suffix.lstrip(".") or "docx").encode()
            for attempt, aad_value in enumerate((canonical, top, legacy)):
                try:
                    payload = self.keyring.decrypt_bytes(blob, aad_value)
                except Exception:  # noqa: BLE001
                    continue
                if aad_value != canonical:      # ترحيل: يُعاد الختم بالمسار الكامل
                    self.put(rel_path, payload)
                return payload
            from .crypto import CryptoError
            raise CryptoError(
                f"تعذّر فتح {rel_path}: المفتاح أو المسار لا يطابقان (SEC-01)")
        return blob

    def reencrypt_all(self) -> int:
        """ترحيل خزنة كانت غير مشفّرة (يُنفَّذ مرة عند تفعيل التشفير)."""
        from .crypto import is_sealed
        count = 0
        for path in self.root.rglob("*"):
            if not path.is_file():
                continue
            blob = path.read_bytes()
            if is_sealed(blob):
                continue
            rel = path.relative_to(self.root).as_posix()
            path.write_bytes(self.keyring.encrypt_bytes(blob, self._aad(rel)))
            count += 1
        return count

    def delete(self, rel_path: str) -> bool:
        """حذف ملف واحد داخل الخزنة (مثلًا استعادة قالب مكتب). يعيد True إذا حُذف.

        يمرّ عبر ``path()`` نفسه فلا يُحذف إلا داخل جذر الخزنة. لا يُستخدم لحذف
        المستندات المُنتَجة (تبقى محفوظة للتدقيق)؛ هو مخصص لملفات ذات مسار ثابت.
        """
        target = self.path(rel_path)
        if not target.is_file():
            return False
        target.unlink()
        return True

    def usage(self) -> dict:
        files = [p for p in self.root.rglob("*") if p.is_file()]
        return {"files": len(files), "bytes": sum(p.stat().st_size for p in files)}


def safe_human_name(acte_label: str, doc_type: str, num: int, year: int) -> str:
    """Human-facing name kept *in the database only* (never as a disk path)."""
    cleaned = re.sub(r"[^\w\u0600-\u06FF\-]+", "_", acte_label).strip("_")[:60]
    return f"{cleaned}_{doc_type}_{num}_{year}.docx"


# --------------------------------------------------------------------------- #
# PDF
# --------------------------------------------------------------------------- #
def docx_text(docx_bytes: bytes) -> list[str]:
    """Plain paragraphs of a DOCX (used by the fallback PDF renderer)."""
    import zipfile
    from xml.etree import ElementTree as ET
    from .docx_engine import w

    out: list[str] = []
    zin = zipfile.ZipFile(io.BytesIO(docx_bytes))
    root = ET.fromstring(zin.read("word/document.xml"))
    for p in root.iter(w("p")):
        text = "".join(t.text or "" for t in p.iter(w("t"))).strip()
        out.append(text)
    return out


def to_pdf(docx_bytes: bytes) -> tuple[bytes, str]:
    """Return (pdf_bytes, renderer_name).

    PDF fidelity policy (ADR-007):
      * Microsoft Word on Windows is the primary reference for final visual
        layout, Word field updates (PAGE/NUMPAGES/IF), and official PDF export.
      * LibreOffice headless conversion is used when available inside Matn
        (returns ``"libreoffice"``), pending Word-side field/layout verification.
      * ``"fallback-text-rtl"`` is strictly an **unofficial text preview** and
        must never be delivered or advertised as layout-faithful.
    """
    soffice = shutil.which("soffice") or shutil.which("libreoffice")
    if soffice:
        with tempfile.TemporaryDirectory() as tmp:
            src = pathlib.Path(tmp) / "doc.docx"
            src.write_bytes(docx_bytes)
            subprocess.run([soffice, "--headless", "--convert-to", "pdf",
                            "--outdir", tmp, str(src)],
                           capture_output=True, timeout=180)
            pdf = pathlib.Path(tmp) / "doc.pdf"
            if pdf.exists():
                return pdf.read_bytes(), "libreoffice"
    return _fallback_pdf(docx_text(docx_bytes)), "fallback-text-rtl"


def _fallback_pdf(paragraphs: list[str]) -> bytes:
    """Text-faithful A4 PDF with Arabic shaping + bidi."""
    try:
        from fpdf import FPDF
        import arabic_reshaper
        from bidi.algorithm import get_display
        from .receipt_pdf import _pick_font
    except ImportError:  # pragma: no cover - optional dependency
        raise RuntimeError(
            "PDF fallback requires fpdf2 + arabic-reshaper + python-bidi "
            "(install extras) or LibreOffice for exact fidelity")

    def shape(text: str) -> str:
        return get_display(arabic_reshaper.reshape(text)) if text else ""

    pdf = FPDF(format="A4")
    pdf.set_auto_page_break(auto=True, margin=15)
    pdf.add_page()
    pdf.add_font("dejavu", "", _pick_font())
    pdf.set_font("dejavu", size=11)
    for line in paragraphs:
        pdf.multi_cell(0, 7, shape(line) if line else "", align="R")
        pdf.ln(1)
    out = pdf.output()
    return bytes(out)


def generated_name_is_opaque(rel_path: str) -> bool:
    """Guard used by tests: no Arabic party names / ids in the stored path."""
    stem = pathlib.Path(rel_path).stem
    return bool(re.fullmatch(r"[0-9a-f]{32}", stem))
