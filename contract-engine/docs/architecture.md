# البنية والقرارات التشغيلية

## 1. طبقات

```
apps/desktop (PySide6)  ─┐
tools/cli.py            ─┼─→  ce.service.Engine  ─→  {lifecycle · validation · approval · export · library · ai}
tests/                  ─┘                                │
                                                          ├─→ ce.repos  ─→ ce.db (SQLite/WAL)
                                                          ├─→ ce.docx_engine (OOXML)
                                                          └─→ ce.tokens · authoring · numbering · letters
```

قاعدة صارمة: **الواجهة لا تلمس SQL ولا XML**. كل شيء عبر `Engine`.

> **ملاحظة:** مجلد `service/` في جذر المستودع نموذج مرجعي مستقل لا يمثّل محرك الإنتاج؛ تطبيق مَتْن يستخدم حصريًا `contract-engine/core/ce/` (`ce.service.Engine`). راجع `service/README.md`.

## 1.1 واجهة الإنتاج ومسار الاتصال

```text
React + TypeScript (AppShell / Features)
  → useCeApi() / ceApi
  → bridgeAdapter
      ├─ Desktop: QWebChannel → QtCEBridge → SerialBridgeWorker
      └─ Browser preview: authenticated HTTP → Express → ce_bridge.py
  → Python Engine → Repositories → SQLite / Vault / DOCX / PDF
```

React هي واجهة الإنتاج الافتراضية لسطح المكتب والمعاينة HTTP. تبقى Vanilla JS في `index.html` و`/vanilla-shell` كمسار رجوع منفصل. لا تنفّذ React قواعد الأعمال ولا تتصل بقاعدة SQLite مباشرةً.

## 2. مجلد البيانات

```
<data_dir>/
├── engine.db                SQLite (WAL)
├── library/<key>.docx        17 قالبًا مثبَّتة (بصمة محفوظة)
├── vault/docx/ab/<uuid>.docx الوثائق المولَّدة (اسم غامض)
├── vault/pdf/…              مشتقات PDF
└── vault/archive/<year>/<num>/…  حزم الأرشيف + manifest.json
```

`CE_DATA_DIR` أو `--data-dir` يغيّران الجذر. لا شيء يُكتب في مجلد التثبيت.

## 3. الجداول (21 + 2)

`office, app_user, role_permission, type_acte, doc_required, depot, depot_document,
acte, act_modele, clause, brouillon, brouillon_variable, revision, attestation,
generated_file, integration_ref, delivery, archive_item, template_registry,
settings, audit_log` + `person, vehicle`.

فرادة الترقيم: فهرس فريد على `(year, num, bis)` في `acte` — يمنع التكرار على مستوى
قاعدة البيانات لا على مستوى الواجهة فقط.

قواعد الثبات: مشغّلات `BEFORE UPDATE/DELETE` على `audit_log` و`attestation` ترفض
التعديل؛ وسلسلة الهاش تجعل أي عبث بقاعدة البيانات قابلًا للكشف.

## 4. تشغيل/صيانة

| المهمة | الأمر |
|---|---|
| نسخ احتياطي | `Engine.backup("backup.zip")` — قاعدة + خزنة + manifest بصمات |
| التحقق من التدقيق | `python3 tools/cli.py audit` |
| التحقق من المكتبة | `python3 tools/verify_library.py` |
| لقطات الواجهة | `make screenshots` |
| الاختبارات | `make test` |

**الاستبقاء (مقترح معلن، غير مُنفَّذ آليًا):** أصل العقد ونسخه 30 سنة على الأقل
(أرشيف الموثق)، الوصولات 10 سنوات، ملفات الوسيط (drafts) 5 سنوات بعد الأرشفة.
التنفيذ الآلي خارج النطاق الحالي.

## 5. مخاطر معروفة

| الخطر | الأثر | التخفيف |
|---|---|---|
| خطأ في `letters.py` (صياغة غير موثّقة) | نص مبلغ/تاريخ غير مألوف | اختبارات + مراجعة بشرية قبل الاعتماد |
| PDF البديل يفقد التنسيق | مستند قراءة فقط | ADR-007 + الإعلان عن المُصيِّر |
| القوالب الناقصة (9) | أنواع بلا قالب رسمي مثبّت (17 من أصل 26) | حالة صريحة في المكتبة، لا اختلاق |
| نسخة احتياطية غير مشفّرة | سرية القرص | ADR/limitation معلنة |
