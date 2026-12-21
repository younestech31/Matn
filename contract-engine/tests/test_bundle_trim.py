"""اختبارات سياسة قصّ محتوى Qt من حزمة الويندوز (installer/bundle_trim.py).

كل قاعدة هنا تغطّي ملفًا حقيقيًا قِيست داخل حزمة CI سابقًا: موارد Debug
بحجم 72 MiB، وحزم لغات WebEngine كاملة، وشجرة QML تضمّ 2,618 ملفًا بين
Qt Quick/3D/Charts/Multimedia/Location. الفشل هنا يعني عودة الحجم السابق.
"""
from __future__ import annotations

import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "installer"))

import bundle_trim as bt  # noqa: E402


def test_debug_webengine_resources_are_dropped() -> None:
    for dest in (
        "PySide6/resources/qtwebengine_devtools_resources.debug.pak",
        "PySide6/resources/qtwebengine_resources.debug.pak",
        "PySide6/resources/qtwebengine_resources_100p.debug.pak",
        "PySide6/resources/qtwebengine_resources_200p.debug.pak",
        "PySide6/resources/v8_context_snapshot.debug.bin",
    ):
        assert bt.trim_reason(dest) == "webengine-debug-resource", dest


def test_release_webengine_resources_are_kept() -> None:
    # توثيق Qt: هذه ملفات إلزامية لبناء Release (بما فيها DevTools العادي).
    for dest in (
        "PySide6/resources/qtwebengine_resources.pak",
        "PySide6/resources/qtwebengine_resources_100p.pak",
        "PySide6/resources/qtwebengine_resources_200p.pak",
        "PySide6/resources/qtwebengine_devtools_resources.pak",
        "PySide6/resources/v8_context_snapshot.bin",
        "PySide6/resources/icudtl.dat",
    ):
        assert bt.trim_reason(dest) is None, dest


def test_locales_kept_only_for_product_languages() -> None:
    for dest in (
        "PySide6/translations/qtwebengine_locales/ar.pak",
        "PySide6/translations/qtwebengine_locales/fr.pak",
        "PySide6/translations/qtwebengine_locales/en-US.pak",
    ):
        assert bt.trim_reason(dest) is None, dest
    for dest in (
        "PySide6/translations/qtwebengine_locales/de.pak",
        "PySide6/translations/qtwebengine_locales/zh-CN.pak",
        "PySide6/translations/qtwebengine_locales/en-GB.pak",
        "PySide6/translations/qtwebengine_locales/ml.pak",
    ):
        assert bt.trim_reason(dest) == "webengine-locale", dest


def test_qml_import_tree_dropped_for_data_and_binaries() -> None:
    for dest in (
        "PySide6/qml/QtQuick/qtquickcontrols2plugin.dll",
        "PySide6/qml/QtQuick/Imports.qmltypes",
        "PySide6/qml/Qt3D/Input/plugins.qmltypes",
        "PySide6/qml/QtCharts/Charts.qmltypes",
        "PySide6/qml/QtMultimedia/Multimedia.qmltypes",
        "PySide6/qml/QtLocation/plugins.qmltypes",
        "PySide6/Qt/qml/QtQuick/libqtquick2plugin.dll",  # تخطيط PySide6 القديم
    ):
        assert bt.trim_reason(dest) == "qml-import-tree", dest


def test_matn_payload_and_runtime_link_dlls_are_untouched() -> None:
    for dest in (
        # بيانات مَتْن الإلزامية
        "desktop_runtime/web/dist/index.html",
        "desktop_runtime/server/ce_bridge.py",
        "desktop_runtime/server/ce_methods.json",
        "ce/migrations/0001_init.sql",
        "assets/templates/matn/acte.docx",
        "assets/templates/manifest_matn.json",
        # روابط DLL الفعلية لـ QtWebEngine — تبقى دائمًا
        "PySide6/Qt6WebEngineCore.dll",
        "PySide6/Qt6Quick.dll",
        "PySide6/Qt6Qml.dll",
        "PySide6/Qt6QuickWidgets.dll",
        "PySide6/Qt6PrintSupport.dll",
        "PySide6/Qt6Network.dll",
        "PySide6/Qt6Positioning.dll",
        # موارد وترجمات Qt الأخرى خارج نطاق السياسة
        "PySide6/translations/qtbase_ar.qm",
        "PySide6/plugins/imageformats/qjpeg.dll",
        "PySide6/opengl32sw.dll",
        "Matn.exe",
        "QtWebEngineProcess.exe",
    ):
        assert bt.trim_reason(dest) is None, dest


def test_trim_toc_preserves_shape_order_and_counts() -> None:
    toc = [
        ("PySide6/resources/qtwebengine_devtools_resources.debug.pak", "/src/a.pak", "DATA"),
        ("PySide6/resources/qtwebengine_resources.pak", "/src/b.pak", "DATA"),
        ("PySide6/translations/qtwebengine_locales/de.pak", "/src/de.pak", "DATA"),
        ("PySide6/translations/qtwebengine_locales/ar.pak", "/src/ar.pak", "DATA"),
        ("PySide6/qml/QtQuick/libqtquick2plugin.dll", "/src/q.dll", "BINARY"),
        ("PySide6/Qt6Quick.dll", "/src/Qt6Quick.dll", "BINARY"),
        ("desktop_runtime/web/dist/index.html", "/src/index.html", "DATA"),
    ]
    kept, dropped = bt.trim_toc(toc)
    assert [entry[0] for entry in kept] == [
        "PySide6/resources/qtwebengine_resources.pak",
        "PySide6/translations/qtwebengine_locales/ar.pak",
        "PySide6/Qt6Quick.dll",
        "desktop_runtime/web/dist/index.html",
    ]
    assert all(len(entry) == 3 and entry[2] in ("DATA", "BINARY") for entry in kept)
    assert dropped == {
        "webengine-debug-resource": 1,
        "webengine-locale": 1,
        "qml-import-tree": 1,
    }


def test_trim_toc_is_idempotent_and_handles_odd_entries() -> None:
    toc = [
        ("PySide6/qml/QtQuick/x.qml", "/src/x.qml", "DATA"),
        "PySide6/resources/qtwebengine_resources.debug.pak",
        ("PySide6/Qt6Core.dll", "/src/Qt6Core.dll", "BINARY"),
    ]
    kept, dropped = bt.trim_toc(toc)
    assert [entry[0] if isinstance(entry, tuple) else entry for entry in kept] == ["PySide6/Qt6Core.dll"]
    assert dropped == {"qml-import-tree": 1, "webengine-debug-resource": 1}
    kept_again, dropped_again = bt.trim_toc(kept)
    assert kept_again == kept
    assert dropped_again == {}


def test_locale_keep_set_is_exactly_the_product_languages() -> None:
    assert bt.WEBENGINE_LOCALES_KEEP == {"ar.pak", "fr.pak", "en-US.pak"}


def test_spec_file_executes_and_applies_trim(capsys) -> None:
    """يشغّل matn_desktop.spec فعليًا بمحاكاة Analysis/PYZ/EXE/COLLECT.

    يثبت هذا الاختبار أن الـ spec يستورد bundle_trim ويطبّق القصّ على جدول
    TOC بعد Analysis — الجزء الذي لا يمكن التحقق منه بـ pytest دون PyInstaller.
    """
    spec_path = ROOT / "installer" / "matn_desktop.spec"
    spec_src = spec_path.read_text("utf-8")

    fake_datas = [
        ("PySide6/resources/qtwebengine_devtools_resources.debug.pak", "/x/a.pak", "DATA"),
        ("PySide6/translations/qtwebengine_locales/de.pak", "/x/de.pak", "DATA"),
        ("PySide6/translations/qtwebengine_locales/ar.pak", "/x/ar.pak", "DATA"),
        ("PySide6/resources/qtwebengine_resources.pak", "/x/b.pak", "DATA"),
        ("desktop_runtime/web/dist/index.html", "/x/index.html", "DATA"),
    ]
    fake_binaries = [
        ("PySide6/qml/QtQuick/libqtquick2plugin.dll", "/x/q.dll", "BINARY"),
        ("PySide6/Qt6Quick.dll", "/x/Qt6Quick.dll", "BINARY"),
    ]

    class _StubAnalysis:
        instance = None

        def __init__(self, *args, **kwargs):
            self.datas = list(fake_datas)
            self.binaries = list(fake_binaries)
            self.pure = []
            self.scripts = []
            _StubAnalysis.instance = self

    env = {
        "SPECPATH": str(spec_path.parent),
        "Analysis": _StubAnalysis,
        "PYZ": lambda *a, **k: object(),
        "EXE": lambda *a, **k: object(),
        "COLLECT": lambda *a, **k: object(),
    }
    exec(compile(spec_src, str(spec_path), "exec"), env)  # noqa: S102 — تنفيذ spec المستودع الموقّع

    instance = _StubAnalysis.instance
    assert instance is not None
    assert [entry[0] for entry in instance.datas] == [
        "PySide6/translations/qtwebengine_locales/ar.pak",
        "PySide6/resources/qtwebengine_resources.pak",
        "desktop_runtime/web/dist/index.html",
    ]
    assert [entry[0] for entry in instance.binaries] == ["PySide6/Qt6Quick.dll"]
    out = capsys.readouterr().out
    assert "footprint trim applied" in out
    assert "webengine-debug-resource" in out
    assert "webengine-locale" in out
    assert "qml-import-tree" in out
