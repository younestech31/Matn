# مَتْن (Matn) — الدليل التقني المحدّث

هذا المستند يصف الحالة الفعلية الحالية لفرع التشغيل:

1. **مصدر الحقيقة:** محرك `contract-engine` في `contract-engine/core/ce/` (SQLite + Repository + بوابات الاعتماد والتجميد + مكتبة رسمية واحدة من 17 قالب DOCX هي مصدر الإنتاج + خزنة الملفات).
2. **الواجهة الموحّدة (`web/`):** واجهة Web عربية مبنية بـ JavaScript مباشرة (`web/js/bridge.js`, `ui.js`, `features.js`, `app.js`) و`web/shell.html`، تُبنى إلى `web/dist/index.html` عبر `python3 web/build_web.py` بتضمين الخطوط (`Amiri`, `IBM Plex Sans Arabic`) وحساب بصمة `sha256` لسكربت CSP بدون `'unsafe-inline'`.
3. **مسار التثبيت الرسمي لسطح المكتب:** يبني `contract-engine/installer/install.sh` حزمة `web/dist/index.html`، ويتحقق من `PySide6 WebEngine`، ويشغّل `contract-engine/apps/desktop/web_main.py` عبر `QWebChannel` بلا خادم شبكة. الملف `contract-engine/apps/desktop/main.py` محفوظ كمرجع قديم مؤرشف (غير مستخدم في الإطلاق الرسمي ولا يُشغّل مباشرة إلا بمتغير `MATN_ALLOW_LEGACY_QT=1`).
4. **مسار HTTP المحلي الاختياري (`server.js`):** مسار منفصل للمعاينة عبر المتصفح والربط المحلي فقط، وليس مطلوبًا للتثبيت المكتبي العادي ولا يُضمَّن في حزمة سطح المكتب. يحمي `/api/ce` بتوكن `Bearer` صادر من `/api/auth/setup` (تأمين أول تشغيل) أو `/api/auth/login` باستخدام `crypto.scryptSync` ومتغير `MATN_ACCESS_PASSCODE` في `.env`، مع قائمة عمليات صريحة `ALLOWED_CE_METHODS` وفحص `Origin`.
5. **منتج أحادي المستخدم وترخيص مثبّت في النسخ المجمّعة:** ميزة المستخدمين والأدوار (RBAC) قدرة داخلية معطّلة افتراضيًا ومقفلة بصورة لا يمكن تفعيلها أو تجاوزها في النسخ المجمّعة (`is_frozen_build()`) وغير معروضة على الجسر (`server/ce_methods.json`). كما يُثبَّت مفتاح التحقق العمومي للترخيص (`DEFAULT_PUBLIC_KEY_B64`) ويُمنع تجاوز فرض الترخيص أو استبدال المفتاح أو مسار الترخيص عبر متغيرات البيئة في النسخ المجمّعة.
6. **توزيع Windows:** سكربت `contract-engine/installer/windows/build_windows.ps1` يجعل التوقيع الرقمي (Authenticode) والتحقق منه (`signtool verify /pa /all`) إلزاميين افتراضيًا لإصدارات النشر (مع استثناء صريح `-AllowUnsignedDevBuild` لفحوص التطوير وCI غير الإصدارية فقط). المثبّت `matn.iss` يعتمد العربية (`RTL`) كلغة أساسية مع الإنجليزية ويؤكد الحفاظ على مجلدي `OfficeData` و`License` أثناء التحديث وإلغاء التثبيت.
7. **نظافة البيانات عند الإقلاع:** يبدأ `server/ce_bridge.py` بقاعدة مكتب نظيفة خالية من العقود الوهمية ما لم يُمرّر `--demo` أو `MATN_DEMO_MODE=1`. كما يستبعد `.gitignore` مجلد `data/` وملفات `.db` و`.db-wal`.

## أوامر الاختبار المعتمدة

```bash
python3 web/build_web.py
python3 verify.py
```

راجع `contract-engine/docs/adr/ADR-017-unified-web-shell-and-server-security.md` للتفاصيل المعمارية ونموذج التهديد.
