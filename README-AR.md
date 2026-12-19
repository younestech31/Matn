# مَتْن (Matn) — الدليل التقني المحدّث

هذا المستند يصف الحالة الفعلية الحالية لفرع التشغيل:

1. **مصدر الحقيقة:** محرك `contract-engine` في `contract-engine/core/ce/` (SQLite + Repository + بوابات الاعتماد والتجميد + القوالب الـ17 الثابتة + خزنة الملفات).
2. **الواجهة الموحّدة (`web/`):** واجهة Web عربية مبنية بـ JavaScript مباشرة (`web/js/bridge.js`, `ui.js`, `features.js`, `app.js`) و`web/shell.html`، تُبنى إلى `web/dist/index.html` عبر `python3 web/build_web.py` بتضمين الخطوط (`Amiri`, `IBM Plex Sans Arabic`) وحساب بصمة `sha256` لسكربت CSP بدون `'unsafe-inline'`.
3. **مسار التثبيت الرسمي لسطح المكتب:** يبني `contract-engine/installer/install.sh` حزمة `web/dist/index.html`، ويتحقق من `PySide6 WebEngine`، ويشغّل `contract-engine/apps/desktop/web_main.py` عبر `QWebChannel` بلا خادم شبكة.
4. **مسار HTTP المحلي (`server.js`):** يحمي `/api/ce` بتوكن `Bearer` صادر من `/api/auth/setup` (تأمين أول تشغيل) أو `/api/auth/login` باستخدام `crypto.scryptSync` ومتغير `MATN_ACCESS_PASSCODE` في `.env`، مع قائمة عمليات صريحة `ALLOWED_CE_METHODS` وفحص `Origin`.
5. **نظافة البيانات عند الإقلاع:** يبدأ `server/ce_bridge.py` بقاعدة مكتب نظيفة خالية من العقود الوهمية ما لم يُمرّر `--demo` أو `MATN_DEMO_MODE=1`. كما يستبعد `.gitignore` مجلد `data/` وملفات `.db` و`.db-wal`.

## أوامر الاختبار المعتمدة

```bash
python3 web/build_web.py
python3 verify.py
```

راجع `contract-engine/docs/adr/ADR-017-unified-web-shell-and-server-security.md` للتفاصيل المعمارية ونموذج التهديد.
