"""يفحص مصفوفة التتبّع نفسها: العدد، المعرّفات، والحالات، ووجود كل اختبار مذكور.

المصفوفة ليست وثيقة تُكتب بالثقة: هذا الاختبار يفشل إذا نقص متطلب من الـ26، أو
دخل متطلب محلي في الجدول الأصلي، أو أشير إلى اختبار غير موجود في المجموعة.
"""
from __future__ import annotations

import ast
import os
import pathlib
import re
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
DOC = ROOT / "docs" / "traceability.md"

ORIGINAL_REQS = [
    "REQ-SEC-01", "REQ-SEC-02", "REQ-SEC-03", "REQ-SEC-04", "REQ-SEC-05",
    "REQ-VAL-01", "REQ-VAL-02", "REQ-VER-01", "REQ-VER-02",
    "REQ-TPL-01", "REQ-TPL-02", "REQ-TPL-03",
    "REQ-VAR-01", "REQ-VAR-02", "REQ-VAR-03",
    "REQ-STATE-01", "REQ-ROLE-01", "REQ-AUD-01", "REQ-LEG-01", "REQ-DATA-01",
    "REQ-OPS-01", "REQ-DOC-01", "REQ-ARCH-01", "REQ-NUM-01", "REQ-PERF-01",
    "REQ-AI-01",
]
ALLOWED_STATUS = {"✅", "🟡", "↔", "❌"}


def _rows(text: str) -> list[list[str]]:
    rows = []
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped.startswith("|") or set(stripped) <= set("| -:"):
            continue
        cells = [c.strip() for c in stripped.strip("|").split("|")]
        rows.append(cells)
    return rows


def _main_table(text: str) -> list[list[str]]:
    """جدول المتطلبات الأصلية: صفوف تبدأ برقم ثم معرّف REQ."""
    out = []
    for cells in _rows(text):
        if len(cells) < 5:
            continue
        if not re.fullmatch(r"\d+", cells[0]):
            continue
        if "REQ-" not in cells[1]:
            continue
        out.append(cells)
    return out


def _appendix_table(text: str) -> list[list[str]]:
    appendix = text.split("الملحق أ", 1)[1] if "الملحق أ" in text else ""
    out = []
    for cells in _rows(appendix):
        if cells and cells[0].startswith("`REQ-"):
            out.append(cells)
    return out


def _collect_in_process() -> set[str]:
    """يجمع أسماء الاختبارات دون تشغيل pytest كعملية فرعية (أسرع وأكثر موثوقية)."""
    import pytest

    class _Collector:
        def __init__(self) -> None:
            self.items: set[str] = set()

        def pytest_collection_finish(self, session) -> None:   # noqa: D401
            for item in session.items:
                self.items.add(item.name.split("[")[0])

    collector = _Collector()
    # مسار مطلق + rootdir صريح: المجموعة تُجمع كما هي من أي مجلد تشغيل
    code = pytest.main([str(ROOT / "tests"), "--collect-only", "-q", "-p", "no:cacheprovider",
                        f"--rootdir={ROOT}"], plugins=[collector])
    assert code == 0, "فشل جمع الاختبارات"
    return collector.items


def _source_tests() -> dict[str, str]:
    """كل `def test_…` في الملفات المصدرية: الاسم ← اسم الملف.

    المصدر هو المرجع، لا ما جُمِع في هذه اللحظة: اختبار يعتمد على مكتبة اختيارية
    موجود في الشيفرة وإن غابت المكتبة من البيئة.
    """
    found: dict[str, str] = {}
    for path in sorted((ROOT / "tests").glob("test_*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.FunctionDef) and node.name.startswith("test_"):
                found.setdefault(node.name, path.name)
    return found


def _optional_modules() -> set[str]:
    """ملفات اختبار تعتمد مكتبة اختيارية (تستخدم importorskip) — تُعلن نفسها."""
    optional = set()
    for path in sorted((ROOT / "tests").glob("test_*.py")):
        if "importorskip" in path.read_text(encoding="utf-8"):
            optional.add(path.name)
    return optional


def _optional_not_collected(collected: set[str]) -> list[str]:
    source = _source_tests()
    optional = _optional_modules()
    return sorted(name for name, module in source.items()
                  if module in optional and name not in collected)


def _collected_count() -> int:
    """العدد الكلي الحقيقي (بما فيه الاختبارات ذات الوسائط)."""
    result = subprocess.run(
        [sys.executable, "-m", "pytest", str(ROOT / "tests"), "--collect-only",
         "-o", "addopts=", "-q", f"--rootdir={ROOT}"],
        cwd=ROOT, capture_output=True, text=True)
    match = re.search(r"(\d+) tests collected", result.stdout)
    assert match, result.stdout[-400:]
    return int(match.group(1))


def _collected_tests() -> set[str]:
    return _collect_in_process()


def test_matrix_has_exactly_the_26_original_requirements():
    rows = _main_table(DOC.read_text(encoding="utf-8"))
    ids = [re.search(r"REQ-[A-Z]+-\d+", cells[1]).group(0) for cells in rows]
    assert len(ids) == 26, f"عدد صفوف المتطلبات الأصلية {len(ids)} لا 26"
    assert sorted(ids) == sorted(ORIGINAL_REQS), (
        "المعرّفات لا تطابق متطلبات الدراسة: " + str(set(ids) ^ set(ORIGINAL_REQS)))


def test_local_requirements_are_in_the_appendix_only():
    text = DOC.read_text(encoding="utf-8")
    main_ids = {re.search(r"REQ-[A-Z]+-\d+", c[1]).group(0) for c in _main_table(text)}
    appendix_ids = {re.search(r"REQ-[A-Z]+-\d+", c[0]).group(0) for c in _appendix_table(text)}
    assert "REQ-SEC-06" in appendix_ids, "المتطلب المحلي SEC-06 يجب أن يكون في الملحق"
    assert not (main_ids & appendix_ids), "متطلب محلي تسلّل إلى جدول الـ26"
    assert appendix_ids, "الملحق أ فارغ"


def test_every_row_has_a_status_and_a_real_test():
    """كل اختبار مُشار إليه يجب أن يوجد في المصدر، وأن يُجمع فعلًا.

    الاستثناء الوحيد المعلن: اختبار في ملف يعتمد مكتبة اختيارية (`importorskip`)
    وغابت المكتبة. يُقبل وجوده في المصدر، ويُسجّل في `_optional_not_collected`
    التي يعتمد عليها فحص الأعداد — دون أن يصبح «غير موجود».
    """
    text = DOC.read_text(encoding="utf-8")
    collected = _collected_tests()
    source = _source_tests()
    optional = _optional_modules()
    for cells in _main_table(text) + _appendix_table(text):
        statuses = {s for s in cells if s in ALLOWED_STATUS}
        assert len(statuses) == 1, f"حالة غير واضحة في الصف: {cells[0]}"
        joined = " ".join(cells).replace(".py", "")
        referenced = set(re.findall(r"(?:^|::)(test_[a-z0-9_]+)", joined))
        assert referenced, f"لا يوجد اختبار مُشار إليه في الصف {cells[0]}"
        unknown = sorted(t for t in referenced if t not in source)
        assert not unknown, f"اختبارات مُشار إليها وغير موجودة في المصدر: {unknown}"
        skipped_optional = sorted(t for t in referenced
                                  if t not in collected and source[t] in optional)
        not_collected = sorted(t for t in referenced
                               if t not in collected and t not in skipped_optional)
        assert not not_collected, (
            f"اختبارات موجودة في المصدر لكنها لم تُجمع، وملفاتها ليست معلنة كاختيارية: "
            f"{not_collected}")


def test_declared_counts_match_the_table():
    text = DOC.read_text(encoding="utf-8")
    rows = _main_table(text)
    counts = {s: 0 for s in ALLOWED_STATUS}
    for cells in rows:
        for cell in cells:
            if cell in ALLOWED_STATUS:
                counts[cell] += 1
                break
    match = re.search(r"(\d+) ✅ · (\d+) 🟡 · (\d+) ↔ · (\d+) ❌", text)
    assert match, "سطر الحصيلة مفقود"
    declared = tuple(int(x) for x in match.groups())
    actual = (counts["✅"], counts["🟡"], counts["↔"], counts["❌"])
    assert declared == actual, f"الحصيلة المعلنة {declared} لا تطابق الجدول {actual}"
    assert sum(declared) == 26


def test_no_row_claims_completion_without_behavioural_evidence():
    """كل صف ✅ يجب أن يشير إلى اختبار سلوكي (لا ملف توثيق فقط)."""
    text = DOC.read_text(encoding="utf-8")
    for cells in _main_table(text):
        if "✅" not in cells:
            continue
        joined = " ".join(cells)
        assert re.search(r"::test_[a-z0-9_]+", joined.replace(".py", "")), (
            f"صف مكتمل بلا اختبار سلوكي: {cells[1]}")


# --------------------------------------------------------------------------- #
# اتساق الأعداد: رقم واحد للتعداد، وكل وثيقة تقوله صحيحًا
# --------------------------------------------------------------------------- #
DOC_FILES = ("README.md", "docs/traceability.md", "docs/review-response.md",
             "docs/performance.md", "Makefile", "tools/run_tests.py",
             "tools/check_env.py", "installer/build_package.py",
             "installer/verify_package.py")


def test_documented_test_counts_match_the_suite():
    """أي «N اختبارًا» في الوثائق أو Makefile يجب أن يطابق العدد الفعلي.

    التناقض السابق (129 في المصفوفة و134 في الردّ) كان يمرّ لأن أحدًا لا يفحصه.
    """
    collected = _collected_count()
    assert collected > 0
    pending = _optional_not_collected(_collected_tests())
    actual = collected + len(pending)
    strict = os.environ.get("CE_STRICT_ENV") == "1"
    if pending:
        message = (f"بيئة ناقصة: {len(pending)} اختبارًا لم يُجمع ({pending}). "
                   f"ثبّت المتطلبات: python3 -m pip install -r requirements-test.txt")
        assert not strict, message
        print("تنبيه: " + message, file=sys.stderr)
    patterns = [re.compile(r"(\d+)\s*اختبارًا"), re.compile(r"الاختبارات:\s*\*{0,2}(\d+)")]
    seen = []
    for name in DOC_FILES:
        path = ROOT / name
        text = path.read_text(encoding="utf-8")
        for pattern in patterns:
            for match in pattern.finditer(text):
                seen.append((name, int(match.group(1)), match.group(0)))
    assert seen, "لا يوجد أي إعلان عن عدد الاختبارات — الوثائق يجب أن تصرّح به"
    wrong = [(name, value, snippet) for name, value, snippet in seen if value != actual]
    assert not wrong, f"العدد الصحيح {actual}، لكن الوثائق تقول: {wrong}"


def test_no_always_true_assertions_remain_in_the_suite():
    """لا `or True` ولا `assert ... or 1` في أي اختبار — شرط ينجح دائمًا ليس اختبارًا."""
    offenders = []
    for path in sorted((ROOT / "tests").glob("test_*.py")):
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            stripped = line.strip()
            if not stripped.startswith("assert"):
                continue
            if re.search(r"\bor\s+True\b", stripped) or re.search(r"\bor\s+1\b", stripped):
                offenders.append(f"{path.name}:{number}: {stripped[:60]}")
    assert not offenders, offenders
