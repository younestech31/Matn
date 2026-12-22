"""اختبارات Bridge لتخصيص قوالب المكاتب.

تتحقق من أن واجهة JSON تعرض العمليات الجديدة فقط عبر الـ allowlist، وأن Python هو
من يقرأ الملف المختار ويفحصه (JavaScript يمرّر المسار فقط)، وأن واجهة الإعدادات
لا تحتوي على أي منطق DOCX أو تحليل XML.
"""
from __future__ import annotations

import json
import pathlib
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
SERVER_DIR = ROOT / "server"
for p in (str(SERVER_DIR), str(ROOT / "contract-engine" / "core")):
    if p not in sys.path:
        sys.path.insert(0, p)

import ce_bridge  # noqa: E402
from ce import library  # noqa: E402

OFFICIAL_ACTE = ROOT / "contract-engine" / "assets" / "templates" / "matn" / "acte.docx"
SETTINGS_JS = ROOT / "web" / "js" / "views" / "settings.js"
NEW_METHODS = {
    "import_office_template", "restore_default_template",
    "download_default_template", "download_office_template",
}


class OfficeTemplateBridgeTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        root = pathlib.Path(self._tmp.name)
        self.root = root
        self.bridge = ce_bridge.BridgeDispatcher(
            root / "office", auto_vault=False, file_roots=[root])
        self.assertTrue(self.bridge.dispatch("install_library")["ok"])
        self.official = OFFICIAL_ACTE.read_bytes()

    def tearDown(self) -> None:
        self.bridge.close()
        self._tmp.cleanup()

    def _write(self, name: str, data: bytes) -> str:
        path = self.root / name
        path.write_bytes(data)
        return str(path)

    def test_methods_are_allowlisted(self) -> None:
        allow = json.loads((SERVER_DIR / "ce_methods.json").read_text(encoding="utf-8"))
        names = set(allow["methods"] if isinstance(allow, dict) else allow)
        self.assertTrue(NEW_METHODS <= names, NEW_METHODS - names)

    def test_library_rows_expose_only_usage_state(self) -> None:
        rows = {r["key"]: r for r in self.bridge.dispatch("library")["result"]["rows"]}
        acte = rows["acte"]
        self.assertTrue(acte["default_available"])
        self.assertEqual(acte["office_state"], "none")
        self.assertFalse(acte["office_imported_at"])
        for key in library.OFFICIAL_KEYS:
            self.assertIn("office_state", rows[key])
        for leaked in ("office_path", "vault", "rel_path"):
            self.assertNotIn(leaked, acte)

    def test_import_by_path_is_read_and_checked_by_python(self) -> None:
        path = self._write("acte-office.docx", self.official)
        resp = self.bridge.dispatch("import_office_template", {"key": "acte", "source_path": path})
        self.assertTrue(resp["ok"], resp)
        self.assertEqual(resp["result"]["office_state"], "active")
        lib = {r["key"]: r for r in self.bridge.dispatch("library")["result"]["rows"]}
        self.assertEqual(lib["acte"]["office_state"], "active")
        self.assertTrue(lib["acte"]["office_imported_at"])

    def test_corrupt_import_returns_error_and_keeps_state(self) -> None:
        good = self._write("good.docx", self.official)
        self.assertTrue(self.bridge.dispatch(
            "import_office_template", {"key": "acte", "source_path": good})["ok"])
        bad = self._write("bad.docx", b"this is not a docx")
        resp = self.bridge.dispatch("import_office_template", {"key": "acte", "source_path": bad})
        self.assertFalse(resp["ok"])
        lib = {r["key"]: r for r in self.bridge.dispatch("library")["result"]["rows"]}
        self.assertEqual(lib["acte"]["office_state"], "active")

    def test_import_rejects_paths_outside_file_roots(self) -> None:
        outside = pathlib.Path(tempfile.mkdtemp()) / "x.docx"
        outside.write_bytes(self.official)
        resp = self.bridge.dispatch(
            "import_office_template", {"key": "acte", "source_path": str(outside)})
        self.assertFalse(resp["ok"])

    def test_restore_default_is_per_type(self) -> None:
        acte_path = self._write("acte.docx", self.official)
        extrait_path = self._write("extrait.docx", (OFFICIAL_ACTE.parent / "extrait.docx").read_bytes())
        self.assertTrue(self.bridge.dispatch(
            "import_office_template", {"key": "acte", "source_path": acte_path})["ok"])
        self.assertTrue(self.bridge.dispatch(
            "import_office_template", {"key": "extrait", "source_path": extrait_path})["ok"])
        resp = self.bridge.dispatch("restore_default_template", {"key": "acte"})
        self.assertTrue(resp["ok"], resp)
        lib = {r["key"]: r for r in self.bridge.dispatch("library")["result"]["rows"]}
        self.assertEqual(lib["acte"]["office_state"], "none")
        self.assertEqual(lib["extrait"]["office_state"], "active")

    def test_download_default_writes_original_bytes(self) -> None:
        dest = self.root / "out-default.docx"
        resp = self.bridge.dispatch("download_default_template",
                                    {"key": "acte", "dest_path": str(dest)})
        self.assertTrue(resp["ok"], resp)
        self.assertEqual(dest.read_bytes(), self.official)

    def test_download_office_writes_effective_template(self) -> None:
        path = self._write("acte.docx", self.official)
        self.bridge.dispatch("import_office_template", {"key": "acte", "source_path": path})
        dest = self.root / "out-office.docx"
        resp = self.bridge.dispatch("download_office_template",
                                    {"key": "acte", "dest_path": str(dest)})
        self.assertTrue(resp["ok"], resp)
        self.assertEqual(dest.read_bytes(), self.official)

    def test_unknown_key_is_rejected(self) -> None:
        resp = self.bridge.dispatch("restore_default_template", {"key": "no_such_type"})
        self.assertFalse(resp["ok"])


class SettingsViewHasNoDocxLogicTest(unittest.TestCase):
    """لا تحليل DOCX ولا منطق قوالب في واجهة الإعدادات (JS = عرض فقط)."""

    FORBIDDEN = (
        "word/document.xml", "JSZip", "DOMParser", "zipfile", "OOXML",
        "docx_engine", "normalize_template", "template_tokens", "w:document",
    )

    def test_settings_view_contains_no_template_logic(self) -> None:
        source = SETTINGS_JS.read_text(encoding="utf-8")
        for token in self.FORBIDDEN:
            self.assertNotIn(token, source, f"forbidden token in settings view: {token}")

    def test_library_section_uses_python_operations_only(self) -> None:
        source = SETTINGS_JS.read_text(encoding="utf-8")
        self.assertIn("مكتبة القوالب وتخصيصها", source)
        for method in NEW_METHODS:
            self.assertIn(f"'{method}'", source, method)


if __name__ == "__main__":
    unittest.main()
