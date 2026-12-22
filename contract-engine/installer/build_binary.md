# بناء الحزمة التنفيذية المستقلة (Desktop / Windows)

يستخدم التغليف التجاري ملف المواصفات الموحد `installer/matn_desktop.spec` لنقطة الدخول الرسمية `apps/desktop/web_main.py` مع فصل مجلد البرنامج عن بيانات المكتب (`OfficeData`) والترخيص (`License`).

## البناء على Windows (مُثبّت EXE مستقل)

```powershell
pwsh -File installer\windows\build_windows.ps1
```

ينفّذ السكربت الخطوات التالية آليًا:
1. بناء الواجهة الموحّدة (`web/build_web.py`) من أصولها المستقلة داخل `web/assets/`.
2. تغليف المحرّك و`PySide6` و`QtWebEngine` عبر `pyinstaller --clean -y installer/matn_desktop.spec`.
3. تجميع مُثبّت Windows (`installer/windows/matn.iss` عبر Inno Setup) بحيث يُثبَّت البرنامج في `Program\` وتُحفظ البيانات في `%LOCALAPPDATA%\Matn\OfficeData` مع وسم `uninsneveruninstall` لحماية قاعدة البيانات عند الترقية أو الإزالة.

## البناء اليدوي بـ PyInstaller (Linux / تطوير)

```bash
python3 -m pip install pyinstaller
python3 ../web/build_web.py
pyinstaller --clean -y installer/matn_desktop.spec
```

ملاحظات:
- مكتبة القوالب الرسمية الـ17 (`assets/templates/matn` + `manifest_matn.json`) تُضمَّن في الأرشيف والمُثبّت، والتجميع يُرفض إن نقص منها ملف أو خالف بصمته.
- PDF يحتاج LibreOffice على الجهاز لأعلى أمانة؛ وإلا يعمل المُصيِّر النصّي البديل.

## حجم الحزمة وتقليله (سياسة القصّ)

بلغ حجم أثر CI قبل هذه السياسة نحو **385 MiB** (مثبّت 153 MiB + نسخة
Portable كاملة في الأثر نفسه)، وحجم البرنامج بعد فكه نحو **595 MiB**، منها
نحو 90% ملفات PySide6/Qt وحدها. تُعالَج الحالة في مستويين:

1. **الأثر الأساسي = المثبّت + البصمة فقط** — يرفع CI مجلد Portable في أثر
   مستقل `matn-windows-portable` عند إصدارات tag فقط (عند الحاجة).
2. **قصّ محتوى Qt من الحزمة نفسها** في مكانين متكاملين داخل
   `installer/matn_desktop.spec`:
   - قائمة `excludes`: تمنع خطافات PyInstaller من جلب وحدات Qt غير
     المستخدمة. الأهم منع `PySide6.QtQuick`/`QtQml`: روابط `Qt6WebEngineCore`
     تستورد `Qt6Quick.dll` و`Qt6Qml.dll`، فيقود الخطاف إلى شجرة QML كاملة
     (نحو 2,600 ملف بين Qt Quick/3D/Charts/Multimedia/Location) وترجماتها.
   - `installer/bundle_trim.py` (خط دفاع ثاني على جدول TOC): يقصّ موارد
     WebEngine بصيغة `.debug.` (نسخ بناء Debug فقط بحسب توثيق Qt — ملف وحده
     نحو 72 MiB)، ويترك حزم لغات `qtwebengine_locales` بـ `ar.pak` و`fr.pak`
     و`en-US.pak` فقط، ويحذف شجرة `PySide6/qml/` كاملة.
   - **لا يُحذف أي DLL يدويًا**: روابط Runtime مثل `Qt6Quick.dll` و
     `Qt6Qml.dll` و`Qt6PrintSupport.dll` و`Qt6Positioning.dll` تبقى في
     الحزمة تلقائيًا عبر تحليل الاعتماديات الثنائية — القصّ يمسّ بيانات
     Python فقط.

الفحص الفعلي (لا الاكتفاء بالقياس):
- `tests/test_bundle_trim.py` يغطّي قواعد القصّ بملفات محسوبة من الحزم الرسمية.
- خطوة «Report Windows build footprint» في CI تقيس الحجم **وتفشل البناء** إن ظهر
  ملف debug أو ملف QML أو لغة خارج القائمة داخل الحزمة الجاهزة.
- خطوة «Smoke-test frozen Matn.exe» تشغّل النسخة المجمّعة فعليًا على Windows:
  تحميل الواجهة عبر QWebEngineView، ثم مرور `meta` (المحرك والتصديرات
  والقوالب) و`license_status` و`backup_create` عبر QWebChannel، ثم طباعة
  الصفحة إلى PDF — وتخرج بكود 0 فقط عند نجاح السلسلة كاملة.

قياس الحجم محليًا بعد البناء:

```powershell
$files = Get-ChildItem dist\Matn -Recurse -File
"{0:N1} MiB / {1} ملفًا" -f (($files | Measure-Object Length -Sum).Sum / 1MB), $files.Count
```
