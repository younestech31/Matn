"""مكتبة القوالب الأصلية لمَتْن — اختبارات مستقلة تمامًا عن النماذج المرجعية.

كل ملف هنا من إنتاج مَتْن (assets/templates/matn + manifest_matn.json) ويُفحص
كما يُفحص المنتج: التثبيت، التقارير، التصيير، والدورة الكاملة حتى التصدير.
"""
from __future__ import annotations

import hashlib
import json
import pathlib
import re

import pytest

from ce.docx_engine import MergeContext, render, template_tokens
from ce.export import docx_text

ROOT = pathlib.Path(__file__).resolve().parents[1]
MATN_DIR = ROOT / "assets" / "templates" / "matn"
MANIFEST_PATH = ROOT / "assets" / "templates" / "manifest_matn.json"


def _manifest() -> dict:
    return json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))


OWNED = [row["key"] for row in _manifest()["files"]]


def test_manifest_lists_every_owned_template_with_matching_sha():
    rows = _manifest()["files"]
    assert len(rows) >= 17, "بيان القوالب مفقود أو ناقص"
    names = []
    for row in rows:
        path = MATN_DIR / row["file"]
        assert path.is_file(), row["file"]
        assert hashlib.sha256(path.read_bytes()).hexdigest() == row["sha256"], row["key"]
        assert row["version"], row["key"]
        names.append(path.name)
    on_disk = sorted(p.name for p in MATN_DIR.glob("*.docx"))
    assert sorted(names) == on_disk, "ملف خارج البيان أو بيان ناقص"


@pytest.mark.parametrize("key", OWNED)
def test_every_owned_template_renders_without_leftover_tokens(key):
    """لا قالب مملوك يخرج من التصيير وفيه رموز حيّة أو أقواس متبقية."""
    raw = (MATN_DIR / f"{key}.docx").read_bytes()
    inventory = template_tokens(raw)
    values = {name: "قيمة" for name in inventory["names"]}
    payload, report = render(
        raw,
        MergeContext(values=values, lists={"parties": [{"name": "أ"}]}),
        [{"title": "بند", "body": "نص"}],
    )
    assert report.unresolved == [], report.unresolved
    assert not [d for d in report.errors], [d.code for d in report.errors]
    leftover = template_tokens(payload)["tokens"]
    assert leftover == [], leftover


def test_template_reports_are_clean_for_all_owned_templates(engine):
    for key in OWNED:
        report = engine.template_report(key)
        assert report["ok"], (key, report["unknown_tokens"], report["structure"])
        assert report["unbalanced"] is False, key
        assert report["split_tokens"] == 0, key


def test_full_flow_exports_every_owned_template(engine):
    """دورة كاملة: مسوّدة → نسخة عمل → اعتماد → فهرسة → تصدير كل قوالب مَتْن."""
    depot = engine.seed_demo_full()
    engine.download_working_copy(depot)
    engine.approve(depot, signer="local")
    acte = engine.index_acte(depot, act_date="2026-03-04", pages=7)
    assert acte["repertoire"]
    for key in OWNED:
        row = engine.export_document(depot, key)
        payload = engine.open_file_bytes(row["id"])
        text = "\n".join(t for t in docx_text(payload) if t.strip())
        assert "${" not in text, f"{key}: رموز قالب متبقية"
        assert not re.findall(r"\[[^\]\n]{1,40}\]", text), f"{key}: أقواس متبقية"
        assert "](" not in text, f"{key}"
        if key in ("acte", "extrait"):
            assert acte["repertoire"] in text, f"{key}: رقم الفهرس غائب"
