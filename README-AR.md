# مَتْن (Matn) — الدليل التقني المحدّث

هذا المستند يصف الحالة المنفّذة في فرع `main`:

1. **مصدر الحقيقة:** محرك Python في `contract-engine/core/ce/`؛ يدير دورة حياة العقود والتحقق والتفقيط وتحليل بنية العقد وإدارة الملفات وDOCX/PDF وقاعدة SQLite. لا تنفّذ React قواعد الأعمال ولا تتصل بقاعدة البيانات مباشرةً.
2. **واجهة الإنتاج:** React + TypeScript + Vite في `web/src/`. يُبنى Vite إلى IIFE ثم يغلّف `web/build_web.py --with-react-shell` الملفات داخل `web/dist/react-shell.html` المستقل، بحماية CSP وبصمة SHA-256 ودون أصول خارجية.
3. **واجهة الرجوع:** ملفات Vanilla القديمة ما زالت محفوظة وتُبنى إلى `web/dist/index.html`. لا تُعد الواجهة الأساسية؛ تبقى للرجوع الصريح عبر `/vanilla-shell` حتى اعتماد مراجعة التكافؤ والحذف بشكل مستقل.
4. **سطح المكتب:** `contract-engine/apps/desktop/web_main.py` يختار React أولًا ويحمّلها داخل PySide6 `QWebEngineView` عبر `file://`، مع `QWebChannel` إلى Python. التشغيل المثبّت لا يحتاج Node.js أو HTTP server.
5. **معاينة HTTP:** `server.js` يخدم React افتراضيًا من `/` و`/index.html`، ويوفر `/react-shell` كمسار صريح و`/vanilla-shell` للرجوع. جسر `/api/ce` محمي بمصادقة Bearer وOrigin وقائمة عمليات مسموحة.
6. **تثبيت Linux:** يبني `contract-engine/installer/install.sh` React وVanilla عند توفر Node.js 20+ وnpm داخل مجلد مؤقت، أو يستخدم الحزمتين المضمّنتين. يرفض التثبيت إذا غابت حزمة React.
7. **Windows:** يضمّن PyInstaller واجهتي React وVanilla في `desktop_runtime/web/dist`، ثم ينشئ Inno Setup المثبّت. اختبارات CI تشغّل `Matn.exe` المجمّع وتفحص الجسر والترخيص والنسخ الاحتياطي والطباعة.
8. **النطاق والأمان والمرحلة الحالية:** المنتج أحادي المستخدم وأحادي المكتب (لا مشاركة LAN متعددة الكتّاب). التشفير يغطي ملفات الخزنة والأعمدة الشخصية الـ46 المصنّفة فقط؛ بنية SQLite وملفات DOCX الخاصة بنسخ العمل العادية تبقى غير مشفّرة على القرص، لذا يلزم تفعيل **BitLocker** وحماية النسخ الخارجية. فرض الترخيص **مجمّد مؤقتًا** (`LICENSING_ENFORCEMENT_PAUSED = True`) لأن النسخة لا تزال في المرحلة التجريبية. مجلد `service/` نموذج مرجعي مستقل غير مستخدم في التطبيق الفعلي (راجع `service/README.md`). لا تُدرج بيانات تجريبية تلقائيًا.

## أوامر البناء والاختبار

```bash
npm ci
npm run typecheck
npm run build
python3 verify.py --strict --require-webengine
```

تشغيل سطح المكتب بعد تثبيت متطلبات Python/Qt:

```bash
python3 contract-engine/apps/desktop/web_main.py
```

المعاينة عبر المتصفح: `npm start`؛ React من `/` وVanilla fallback من `/vanilla-shell`.

القرارات المعمارية: [ADR-017](contract-engine/docs/adr/ADR-017-unified-web-shell-and-server-security.md) لتاريخ أمن HTTP، و[ADR-019](contract-engine/docs/adr/ADR-019-react-typescript-vite-ui.md) لواجهة الإنتاج الحالية.
