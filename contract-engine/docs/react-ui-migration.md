# وثيقة تتبع نقل واجهة مَتْن إلى React + TypeScript + Vite

**تاريخ خط الأساس:** 24 ديسمبر 2026  
**المرجع التنفيذي:** `upgrade-ui-instructions.md`  
**الحالة الحالية:** اكتملت المراحل 0–4 ورُحّلت الشاشات الخمس إلى React + TypeScript. أصبحت React واجهة التشغيل الافتراضية لسطح المكتب والمعاينة HTTP، مع بقاء Vanilla كمسار رجوع. الأقسام 1–10 أدناه تحفظ خط الأساس وخطة التنفيذ وسجل المراحل التاريخي؛ لا تُستخدم عبارات الحالة القديمة بوصفها الوضع الحالي. راجع القسم 12 وADR-019 للحالة التنفيذية.

---

## 1. بيئة القياس وخط الأساس (Baseline)

| البند | القيمة المقيسة فعليًا |
| --- | --- |
| مستودع Git داخل AI Studio | **غير موجود** (لا يوجد مجلد `.git` في جذر بيئة العمل؛ لا يمكن إنشاء فرع `feature/react-ui-migration` أو الدفع تلقائيًا إلى GitHub) |
| Node.js (بيئة AI Studio) | `v22.24.0` (مع توافق إصدارات الحزم مع **Node 20** المستخدم في GitHub Actions) |
| npm | `10.9.9` |
| Python | `3.11.2` |
| حزم Python غير المتوفرة في الحاوية | `ruff`, `pytest`, `cryptography`, `PySide6`, `PySide6.QtWebEngineWidgets`, `fpdf`, `arabic_reshaper`, `bidi`, `python-docx`, `PIL` |
| حجم `web/dist/index.html` الأساسي (Vanilla JS) | `1,032,818` بايت (~1,009 KiB) |
| حجم `<script>` المضمّن الأساسي | `286,884` بايت |
| عدد سطور `web/js/` (18 ملفًا) | `5,540` سطرًا |
| عدد الخطوط المحلية المضمّنة | `12` ملف `woff2` (`Amiri` + `IBM Plex Sans Arabic`) مع ملفي ترخيص OFL |
| عدد العمليات المسموحة في `server/ce_methods.json` | `113` عملية (عقد API `1.0` — بعد اعتماد Path A وإضافة `set_docs_complete`) |
| عدد استدعاءات `CE.call(...)` النصية في `web/js/` | `125` موقع استدعاء (`99` عملية فريدة مباشرة + `2` عبر `bridge.js` داخليًا: `get_generated_file_location`, `save_generated_file`) |
| عدد استدعاءات `M.views.editor(` في `editor_events.js` | `34` استدعاءً (منها البحث عبر `#varSearchInput`) |
| سياسة CSP الأساسية | `default-src 'self'; script-src 'sha256-...' qrc:; style-src 'unsafe-inline'; connect-src 'self'; font-src data:; img-src data: blob:; object-src 'none'; form-action 'none'; base-uri 'none'` |

### نتائج اختبارات خط الأساس قبل أي تعديل

| الأمر / الاختبار | النتيجة | المدة |
| --- | --- | --- |
| `node --test tests/test_server_security.js tests/test_bridge_qwebchannel.js` | **10/10 ناجح** | `3.05s` |
| `python3 tests/test_engine.py` | **25/25 ناجح** | `3.43s` |
| `python3 tests/test_ce_parity.py` | **24/24 ناجح** | `31.54s` |
| `python3 tests/test_qa_licensing.py` | **3/3 ناجح** | `1.10s` |
| `python3 tests/test_bridge_contract.py` | **12/12 ناجح** | `0.54s` |
| `python3 tests/test_web_e2e.py` | **2/2 ناجح** | `3.76s` |
| `python3 tests/test_desktop_web_shell.py` | **متخطّى (1)** — `PySide6.QtWebEngineWidgets` غير مثبت في الحاوية | — |
| `python3 tests/test_docx_ooxml_and_pagination.py` | **21/21 ناجح** | `1.25s` |
| `python3 contract-engine/tests/test_build_package_integration.py` | **1/1 ناجح** | `2.04s` |
| `tests/test_frontend_architecture.py` | **6/6 ناجح** | — |
| `ruff` / `pytest` (ضمن `verify.py`) | **متخطّى** — غير مثبتين في الحاوية | — |

### ملاحظة حرجة مكتشفة أثناء جرد المرحلة 0 (عيب سابق على ترحيل React)

- الملف `web/js/views/editor_events.js` (السطر 714) يستدعي `CE.call('set_docs_complete', ...)` من زر `#btnToggleDocsComplete`.
- الملف `server/ce_bridge.py` (السطر 506) يعرّف `op_set_docs_complete` ويستدعي `self.engine.confirm_docs_complete(int(depot_id), bool(complete))`.
- الملف `contract-engine/core/ce/services/depot_service.py` (السطر 297) ينفّذ `confirm_docs_complete` مع فحص الصلاحية `self._require("deposit.edit")` وتحديث المؤشر المعلوماتي فقط (`depots.complete`) دون تجاوز إلزام الوثائق، مع تسجيل حدث تدقيق `docs.completeness` (`REQ-VAL-01`).
- **القرار المعتمد والمنفَّذ:** **المسار (أ) / Path A** — أُدرجت `set_docs_complete` في `server/ce_methods.json` (وموزامنة في `web/src/api/ceTypes.ts`) دون تغيير منطق `confirm_docs_complete`، مع فرض التحقق الصارم من كون `complete` قيمة منطقية (`bool`) داخل `server/ce_bridge.py`، ونقل الاختبار من سطر 605 غير المرتبط بالنسخ الاحتياطية إلى اختبار مخصّص `test_set_docs_complete_allowlist_rbac_lock_audit_and_validation` في `tests/test_ce_parity.py` واختبار HTTP فعلي في `tests/test_server_security.js`.

---

## 2. جرد ملفات الواجهة القديمة ومسارات الاعتماد

### ملفات `web/js/` (5,540 سطرًا)

| الملف | السطور | الدور |
| --- | ---: | --- |
| `web/js/bridge.js` | 360 | جسر QWebChannel/HTTP المزدوج والمصادقة بالذاكرة واختيار الملفات |
| `web/js/app.js` | 405 | الإقلاع، بوابات المصادقة/التشفير، القفل التلقائي، التنقل بين الشاشات |
| `web/js/state.js` | 122 | الحالة العامة `MatnUI.state` |
| `web/js/ui.js` | 101 | أدوات تنسيق/هروب HTML والحوارات والتنبيهات |
| `web/js/features.js` | 24 | تجميع وحدات الميزات |
| `web/js/features/drafting.js` | 263 | تحرير البنود، المتغيرات، القواعد، اللقطات |
| `web/js/features/linguistics.js` | 212 | التفقيط، القواعد اللغوية، التحليل اللغوي |
| `web/js/features/parties.js` | 190 | الأطراف وربطها بالعقد |
| `web/js/features/models_backup.js` | 338 | إنشاء/تعديل النماذج، استيراد DOCX، النسخ الاحتياطي، تدقيق السجل |
| `web/js/views/dashboard.js` | 220 | شاشة لوحة القيادة |
| `web/js/views/reception.js` | 117 | شاشة الاستقبال والبحث |
| `web/js/views/editor.js` | 351 | غلاف المحرر والتحميل |
| `web/js/views/editor_workspace.js` | 159 | مساحة عمل المحرر والبحث في الملفات |
| `web/js/views/editor_events.js` | 829 | ربط أحداث المحرر (34 استدعاءً لـ `M.views.editor`) |
| `web/js/views/editor_lifecycle.js` | 252 | لوحة دورة الحياة والاعتماد والفهرسة والتصدير والأرشفة |
| `web/js/views/modals.js` | 618 | 13 نافذة منبثقة (تتضمن `openSigningDatesModal` مع `renderBody()`) |
| `web/js/views/models.js` | 141 | شاشة نماذج العقود |
| `web/js/views/settings.js` | 838 | شاشة الإعدادات الشاملة (الهوية، القوالب، الوثائق، الأمان، التراخيص) |

### مسارات التشغيل والبناء الحالية

- **سطح المكتب (PySide6):** `web_main.py` يختار `web/dist/react-shell.html` أولًا عبر `QWebEngineView` + `QWebChannel`؛ `index.html` هو Vanilla fallback. لا يحتاج التشغيل المثبّت إلى Node أو npm.
- **معاينة HTTP (Express):** `server.js` يقدم React من `/` و`/index.html` و`/react-shell`؛ Vanilla fallback عبر `/vanilla-shell`، مع مسارات API محمية.
- **تغليف الحزم:** `build_package.py` و`matn_desktop.spec` يضمان `react-shell.html` و`index.html` في `desktop_runtime/web/dist`.
- **تثبيت Linux من المصدر:** `installer/install.sh` يبني React وVanilla بواسطة Node.js 20+ وnpm في مجلد مؤقت، أو يستخدم الحزمتين المضمّنتين.
- **تثبيت Windows:** `build_windows.ps1` يبني Vite وHTML ثم PyInstaller وInno Setup 6.

---

## 3. مصفوفة تتبع الوظائف وعمليات المحرك (`CE.call`)

| الشاشة / الوحدة | ملف المصدر الحالي | عمليات Python المستخدمة | المكون React البديل (المخطط) | الاختبار المستهدف | الحالة |
| --- | --- | --- | --- | --- | --- |
| الإقلاع والجلسة والأمان | `web/js/app.js` | `meta`, `security_status`, `setup_encryption`, `unlock_encryption`, `lock_encryption`, `auto_recovery_code`, `ack_auto_recovery` | `features/auth/` + `state/sessionState.tsx` | اختبارات auth/session + `test_web_e2e.py` | جاهز في البنية الأساسية (`ceApi`) |
| لوحة القيادة (Dashboard) | `web/js/views/dashboard.js` | `dashboard`, `load_demo_data` | `features/dashboard/` | React component test + E2E | مرحلة 3 (لم تُرحّل بعد) |
| الاستقبال (Reception) | `web/js/views/reception.js` | `search_depots` (+ `create_depot` من modal) | `features/reception/` | React component test + E2E | مرحلة 3 (لم تُرحّل بعد) |
| نماذج العقود (Models) | `web/js/views/models.js`, `features/models_backup.js` | `modeles_list`, `modele_get`, `modele_create`, `modele_update`, `modele_save`, `modele_duplicate`, `modele_delete`, `search_clauses`, `markdown_stats`, `clause_add`, `docx_import_preview`, `docx_import_apply` | `features/models/` | React component test + E2E | مرحلة 3 (لم تُرحّل بعد) |
| الإعدادات (Settings) | `web/js/views/settings.js`, `features/models_backup.js` | `settings`, `save_office_identity`, `set_followup_settings`, `set_signing_date_rule`, `health_check`, `library`, `install_library`, `template_report`, `import_office_template`, `restore_default_template`, `download_default_template`, `download_office_template`, `set_type_docs_policy`, `save_required_document`, `delete_required_document`, `set_idle_lock`, `rotate_passphrase`, `lock_encryption`, `unlock_encryption`, `license_status`, `export_activation_request`, `activate_license`, `activate_license_file`, `deactivate_license`, `backup_create`, `backup_verify`, `backup_restore_check`, `audit_export` | `features/settings/` + `features/backup/` | React component test + licensing UI test | مرحلة 3 (لم تُرحّل بعد) |
| المحرر (Editor — paper/markdown/lifecycle) | `views/editor*.js`, `features/drafting.js`, `features/linguistics.js`, `features/parties.js` | `depot_detail`, `search_depots`, `start_draft`, `save_draft`, `preview_draft_text`, `set_variable`, `set_exclusions`, `clause_add`, `clause_update`, `clause_duplicate`, `clause_delete`, `clause_move`, `clause_set_meta`, `clause_set_rule`, `insert_variable`, `append_grammar_phrase`, `var_rename`, `var_remove`, `var_occurrences`, `snapshot_diff`, `restore_snapshot`, `grammar_compute`, `tafqeet`, `linguist_analyze`, `linguist_apply`, `parties_list`, `party_save`, `party_delete`, `party_bind`, `party_unbind`, `attach_document`, `detach_document`, `advance`, `index_acte`, `open_new_revision`, `open_working_copy`, `reveal_working_copy`, `save_working_copy`, `export_document`, `export_pdf`, `delivery_receipt`, `receipt_history`, `archive_package`, `load_demo_data`, `set_docs_complete`* | `features/editor/` (مفكك إلى مكونات مستقلة) + `features/drafting/` + `features/linguistics/` + `features/parties/` + `features/working-copies/` | اختبار قبول البحث (`#varSearchInput`) + اختبار `working-copy` التكافؤي + QWebEngine | مرحلة 4 (لم تُرحّل بعد) |
| النوافذ المنبثقة (13 نافذة) | `web/js/views/modals.js` | `create_depot`, `log_followup`, `approve`, `set_signing_dates`, `download_working_copy`, `export_document`, `record_registration`, `record_publication`, `deliver`, `restore_snapshot`, `template_report_for_depot`, `depot_detail`, `security_status` | `components/dialogs/` + `SigningDatesDialog` | اختبار قبول `openSigningDatesModal` + بقاء القيم والتركيز | مرحلة 5 (لم تُرحّل بعد) |
| الجسر وتنزيل الملفات | `web/js/bridge.js` | `get_generated_file_location`, `save_generated_file` (إضافة إلى مسارات `/api/files/*`) | `web/src/api/bridge.ts` + `ceApi.ts` | `tests/test_bridge_qwebchannel.js` + Vitest bridge tests | **تم في المرحلة 1** |

`*` راجع الملاحظة الحرجة أعلاه بشأن `set_docs_complete`.

### عمليات مسموحة في `server/ce_methods.json` غير مستدعاة حرفيًا من `web/js/` (12 عملية)

`approval_queue`, `compliance_status`, `docs_policy_list`, `download_file`, `draft_readiness`, `drafts_ready`, `inventory_legacy_working_files`, `mark_document`, `preview_report`, `signing_dates`, `snapshot_view`, `working_copy_status`. (العمليتان `get_generated_file_location` و`save_generated_file` تُستدعيان داخل `bridge.js`).

---

## 4. خطة قياس الأداء

تُقاس الفروق لاحقًا (المرحلتان 3 و4) باستخدام `performance.mark` / `performance.measure` وReact Profiler دون تسجيل أي نصوص عقود أو بيانات شخصية:

1. زمن فتح الشاشة (`matn:screen:open:<name>`).
2. زمن استدعاء `depot_detail` وتحميل المحرر (`matn:rpc:depot_detail`).
3. عدد استدعاءات `depot_detail` عند الكتابة في بحث المتغيرات (الهدف: **0**).
4. زمن استجابة الفلترة المحلية في `VariableSearch`.
5. عدد مرات إعادة تصيير صفوف `SigningDatesDialog` عند إضافة/تعديل/حذف صف (الهدف: دون إعادة بناء الصفوف غير المتأثرة).
6. حجم الحزمة النهائية `web/dist/index.html` و`web/dist/react-shell.html` و`web/build/matn-ui.js`.

---

## 5. مخرجات المرحلة 1 (بنية React + TypeScript + Vite الأولية)

- إضافة اعتماديات React 18 / TypeScript 5 / Vite 5 / TanStack Query 5 / Vitest 2 (متوافقة مع Node 20 وNode 22).
- إنشاء `vite.config.ts` (Library Mode بصيغة `iife`، حزمة واحدة `web/build/matn-ui.js` و`web/build/matn-ui.css` دون externals أو chunks).
- إنشاء `tsconfig.json` و`vitest.config.ts`.
- إنشاء بنية `web/src/` الأولية (نقطة الدخول، `AppShell` التأسيسي، `bridge.ts` ثنائي النقل، `ceApi.ts` مكتوب الأنواع، `queryClient.ts`، `errors.ts`، `appState.tsx`، `sessionState.tsx`، `dev.html`).
- تحديث `web/build_web.py` لمعالجة `</script` وحساب SHA-256 على البايتات النهائية، وفصل بناء Vite عن تغليف HTML، مع دعم تغليف `web/dist/react-shell.html` بجانب `web/dist/index.html` الحالية دون استبدال شاشات Vanilla JS.
- تحديث `server.js` لعدم إعادة بناء الواجهة داخل وقت التشغيل، وإظهار خطأ واضح عند غياب `web/dist/index.html` يوجّه إلى `npm run build`.
- تحديث `contract-engine/installer/build_package.py` لاستخراج ملفات بناء React من `HEAD` وتشغيل `npm ci` (مع دعم `npm ci --offline` عبر `MATN_OFFLINE_BUILD=1` وnpm cache).
- تحديث `contract-engine/installer/windows/build_windows.ps1` و`.github/workflows/ci.yml` بخطوات `typecheck` و`test:ui` و`build:ui` دون حذف اختبارات Python وQt وWindows.

---

## 6. المرحلة 2.1 — ترحيل لوحة القيادة (`Dashboard.tsx`)

### خريطة التكافؤ الوظيفي (`dashboard.js` ↔ Python `op_dashboard` ↔ `Dashboard.tsx`)

| القسم / الوظيفة | مصدر Python (`op_dashboard` / الجسر) | `web/js/views/dashboard.js` | `web/src/features/dashboard/Dashboard.tsx` | ملاحظة |
| --- | --- | --- | --- | --- |
| هوية المكتب والولاية | `identity.name_ar`, `identity.wilaya` | سطر 25 | رأس الصفحة | يعود إلى `مكتب التوثيق` عند غياب الاسم |
| مهام اليوم (المجموع + نواقص/اعتماد/فهرسة) | `work_queue.total`, `work_queue.counts.{missing,approve,index}` | سطور 34–38 | بطاقة KPI 1 | `limit: 15` مطابق تمامًا |
| طابور الاعتماد وعدد الجاهز | `approval_queue.count`, `approval_queue.ready` | سطور 39–43 | بطاقة KPI 2 | — |
| ملفات الاستقبال النشطة والمتأخرة | `reception.{total,with_missing,stale}` | سطور 44–48 | بطاقة KPI 3 | — |
| عدد نماذج العقود | `modeles_count` (بديل: `meta.modeles.length`) | سطور 49–53 | بطاقة KPI 4 | — |
| حالة تطابق قوالب Word الرسمية | `parity.{installed,official_files,all_identical}` | سطور 54–58 | بطاقة KPI 5 | — |
| سلامة سلسلة التدقيق والترقيم | `audit.ok`, `numbering.ok` | سطور 59–63 | بطاقة KPI 6 | — |
| بداية المكتب النظيفة (قاعدة فارغة) | `depots.length === 0` + `load_demo_data` | سطور 66–81 | قسم مستقل + 3 إجراءات | `settings` / `NewDepotDialog` / `load_demo_data` |
| قائمة العمل اليومية وفتح الملف | `work_queue.items[]` | سطور 84–107 | جدول متجاوب RTL | زر `فتح` → `editor` مع `selectedDepotId` |
| مسوّدات بانتظار الاعتماد وأسباب المنع | `approval_queue.rows[]` | سطور 110–130 | قائمة بطاقات صفّية | **تصحيح مطابقة**: يقرأ `row.working_copy?.up_to_date` الفعلي من Python (مع إبقاء `working_copy_up_to_date` كحقل اختياري فقط) |
| المسوّدات المكتملة والجاهزة | `drafts_ready[]` | سطور 132–150 | قائمة بطاقات صفّية | — |
| مؤشرات الالتزام بالآجال | `compliance.{window_days,at_risk,items}` | سطور 152–170 | قائمة محدودة بـ `6` سجلات | الحدّ `slice(0, 6)` محفوظ تمامًا |
| حالة المطابقة والأمان | `audit.ok`, `numbering.ok`, `parity.{observed_rows,installed,all_identical}` | سطور 172–188 | بطاقة المطابقة | — |
| نافذة تسجيل ملف جديد | `security_status` → `create_depot` | `modals.js:openNewDepotModal` | `components/dialogs/NewDepotDialog.tsx` | بدون استدعاء `globalThis.MatnUI`؛ يتحقق من قفل الخزنة ويعالج الأخطاء داخل Python |

- لم يُحذف `web/js/views/dashboard.js` أو أي ملف من Vanilla JS، وبقيت `web/dist/index.html` على Vanilla JS الافتراضية.
- الشاشات الأخرى (`editor`, `models`, `settings`) لم تُرحّل بعد وتظهر بحالة واضحة ومؤقتة داخل `react-shell.html`.

---

## 7. المرحلة 2.2 — ترحيل شاشة الاستقبال (`Reception.tsx`) وحصر التركيز داخل النوافذ

### إغلاق ملاحظة Focus Trap في `NewDepotDialog`
- أُضيف الخطاف المشترك `web/src/components/dialogs/useDialogFocusTrap.ts` وطُبِّق على `NewDepotDialog.tsx` و`FollowupDialog.tsx`.
- يضمن:
  - التفاف `Tab` من آخر عنصر قابل للتركيز إلى أول عنصر داخل النافذة.
  - التفاف `Shift+Tab` من أول عنصر إلى آخر عنصر داخل النافذة.
  - إغلاق النافذة عبر `Escape` عند عدم وجود عملية حفظ جارية.
  - إعادة التركيز إلى الزر الذي فتح النافذة بعد الإغلاق.
- غُطِّي باختبارات Vitest مباشرة في `web/src/features/reception/Reception.test.tsx`.

### خريطة التكافؤ الوظيفي (`reception.js` + `openFollowupModal` ↔ `Reception.tsx` + `FollowupDialog.tsx`)

| القسم / الوظيفة | مصدر Python / الجسر | `web/js/` القديم | بديل React |
| --- | --- | --- | --- |
| البحث والتصفية (`query`, `state`, `only_missing`, `limit: 200`) وحفظها عند التنقل | `op_search_depots` | `reception.js` سطور 10–46، 97–108 (`M.state.receptionFilter`) | `Reception.tsx` + `appState.receptionFilter` + `ceQueryKeys.depots(...)` (التنفيذ والبحث في Python فقط) |
| عرض قائمة الملفات (8 أعمدة، رقم الفهرس، `fmtMoney`، `shortDate`) | `search_depots.rows[]` | `reception.js` سطور 49–89 | `Reception.tsx` + `lib/format.ts` |
| مؤشر حالة الوثائق الاختياري (`user_confirmed` / `has_attachments` / افتراضي) | `docs_completeness` | `reception.js` سطور 65–78 | `Reception.tsx` (`docsTagClass`) |
| نافذة المتابعة وإضافة سجل غير قابل للتعديل | `depot_detail`, `log_followup` | `modals.js:openFollowupModal` | `components/dialogs/FollowupDialog.tsx` |
| زر «إيداع جديد» | `security_status` → `create_depot` | `modals.js:openNewDepotModal` (حقل الطرف الأول `required`) | `components/dialogs/NewDepotDialog.tsx` (حقل الطرف الأول `required` + تحقق Python + Focus Trap + إبطال `search_depots`) |
| زر «فتح» | توجيه محلي إلى `editor` مع `selectedDepotId` | `reception.js` سطر 111 | `dispatch({ type: 'navigate', screen: 'editor', depotId })` |

- تبقى شاشات `Editor` و`Models` و`Settings` خارج نطاق هذه المرحلة، ولم يُحذف أي ملف من `web/js/` أو يُغيَّر `web/dist/index.html`.

---

## 8. المرحلة 2.3 — ترحيل شاشة نماذج العقود (`Models.tsx`)

### خريطة التكافؤ الوظيفي (`models.js` + `openModelEditorModal` ↔ Python API ↔ `Models.tsx`)

| الوظيفة / العنصر | مصدر Python (`ce_bridge.py` / `modele_manager.py`) | المصدر في Vanilla JS | البديل في React + TypeScript | ملاحظات التنفيذ |
| --- | --- | --- | --- | --- |
| بانر الفصل بين «النموذج» و«القالب المرجعي» | عرض تعريفي صرف | `web/js/views/models.js` سطور 30–34 | `web/src/features/models/Models.tsx` | يحافظ على النص ذاته وبنية التنبيه القياسية |
| البحث والتصفية (`query`, `type_label`) وحفظهما عند التنقل | `modeles_list` | `web/js/views/models.js` سطور 10–14، 37–44، 92–99 (`M.state.modelsFilter`) | `Models.tsx` + `appState.modelsFilter` + `ceQueryKeys.models(...)` | البحث والفلترة في Python فقط؛ تبقى الفلاتر محفوظة عند الانتقال لـ `Dashboard` والعودة |
| جدول النماذج (7 أعمدة + معاينة المتغيرات + وسم المصدر + عدد المسوّدات) | `modeles_list.rows[]` | `web/js/views/models.js` سطور 48–85 | `Models.tsx` | معاينة أول 4 متغيرات (`slice(0, 4)`)، وسم `محلي`/`افتراضي`، وعدد المسوّدات المرتبطة دون تعديل |
| الانتقال إلى القوالب المرجعية | توجيه محلي إلى قسم المكتبة في الإعدادات | `web/js/views/models.js` سطر 100 (`M.navigate('library')`) | `dispatch({ type: 'navigate', screen: 'settings', settingsAnchor: 'library' })` | يفتح واجهة الإعدادات المؤقتة مع رسالة واضحة لطلب المكتبة |
| إنشاء نموذج جديد / تحرير نموذج | `modele_get`, `modele_create`, `modele_update` | `web/js/views/models.js` سطور 101–112 + `features/models_backup.js:openModelEditorModal` | `components/dialogs/ModelEditorDialog.tsx` | تحقق إلزامية `label` و`markdown`، إبطال `modelsAll` و`meta` و`dashboard`، وحصر التركيز بلوحة المفاتيح |
| إدراج `+ بند` و`+ [متغير]` وعداد البنود/المتغيرات الحي | `markdown_stats` | `features/models_backup.js` سطور 132–180 | `ModelEditorDialog.tsx` (`api.markdownStats` مؤجل 250ms مع حارس تسلسل) | لا يُحلّل `# بند` أو `[متغير]` في TypeScript نهائيًا؛ Python هو المصدر الوحيد للإحصاء، مع حفظ موضع المؤشر في مرجع (`onChange`/`onSelect`/`onBlur`) وتعيين النهاية كموضع افتراضي عند الفتح أو بعد `+ بند` |
| نسخ نموذج العقد | `modele_duplicate` | `web/js/views/models.js` سطور 114–125 | `Models.tsx` (`duplicateMutation`) | يحدّث قائمة النماذج وبيانات `meta` ولوحة القيادة |
| حذف نموذج العقد ومعالجة ارتباطه بالمسوّدات | `modele_delete` | `web/js/views/models.js` سطور 127–139 (`window.confirm`) | `components/dialogs/ConfirmDeleteDialog.tsx` → `Models.tsx` (`deleteMutation`) | استبدال `window.confirm` بحوار تأكيد React قابل للوصول مع Focus Trap، وعرض رفض Python عند وجود مسوّدات مرتبطة |

- تبقى شاشتا `Editor` و`Settings` غير مرحّلتين خارج نطاق هذه المرحلة، ولم يُحذف أي ملف من `web/js/` أو يُغيَّر `web/dist/index.html` أو يُعدَّل محرك Python أو قاعدة بيانات SQLite.

## 9. المرحلة 3: ترحيل شاشة الإعدادات (`Settings.tsx`)

تم ترحيل شاشة الإعدادات والتدقيق بالكامل إلى React + TypeScript مع الحفاظ على محرك Python مصدرًا وحيدًا للتحقق والتشفير والترخيص وإدارة الملفات والنسخ الاحتياطي:

- **الشاشة الرئيسية والمقاطع المعزولة**:
  - `web/src/features/settings/Settings.tsx`:
    - **هوية المكتب**: نموذج `#officeForm` يقرأ من `settings` ويرسل التغييرات إلى `save_office_identity` مع تحديث حالة الاكتمال (`identity.complete`).
    - **متابعة النواقص وتواريخ الإمضاء**: نموذجا `set_followup_settings` و`set_signing_date_rule` باستخدام خيارات `meta.signing_rules`.
    - **فحص صحة النظام وجرد البيانات الشخصية**: عرض نتائج `health.checks` و`pii_inventory.plaintext_values` وحجم قاعدة البيانات (`fmtBytes`) وسلسلة التدقيق/الترقيم وزر `health_check`.
    - **النسخ الاحتياطي وفحص الاستعادة**: يفتح نافذة `BackupDialog`.
    - **سجل التدقيق الأخير**: عرض أحدث 25 قيدًا من `audit_entries`.
  - `web/src/features/settings/LicenseSection.tsx`: عرض حالة الترخيص والتجربة (`enforcement_paused`, `enforced`, `status`, `edition`, `expires_at`, `license_id`, `office_name`, `max_devices`)، نسخ `device_code` و`device_id` مع fallback، تصدير طلب التفعيل (`export_activation_request` + `pickSaveFile` + `triggerStagedDownload`)، التفعيل من ملف أو نص (`activate_license_file` / `activate_license`)، وإلغاء التفعيل الآمن (`ConfirmDeleteDialog` ثم `pickSaveFile` أولًا ثم `deactivate_license` فقط عند تأكيد مسار الحفظ).
  - `web/src/features/settings/DocsPolicySection.tsx`: إدارة سياسة الوثائق الإلزامية (`docs_policies`) مع حفظ `selectedPolicyType` في `appState` عبر التنقل، وتبديل الإلزامية (`set_type_docs_policy`)، وإضافة/حذف الوثائق (`save_required_document`, `delete_required_document`).
  - `web/src/features/settings/SecuritySection.tsx`: إعداد مهلة القفل التلقائي (`set_idle_lock`)، وحالات الخزنة اليدوية والتلقائية وغير المشفّرة، مع `lock_encryption` ونوافذ `UnlockVaultDialog` (`unlock_encryption`) و`RotatePassphraseDialog` (`rotate_passphrase`).
  - `web/src/features/settings/LibrarySection.tsx`: إحصاءات ومصفوفة القوالب الرسمية ومكتبة المكتب (`library`, `install_library`, `download_default_template`, `download_office_template`, `import_office_template` مع التحذيرات، `restore_default_template` عبر نافذة تأكيد مدمجة، و`template_report` عبر `TemplateReportDialog`)، بالإضافة إلى التمرير التلقائي عند العودة من شاشة نماذج العقود (`settingsAnchor: 'library'`).
- **نوافذ بديلة آمنة بدون `window.confirm` أو `window.prompt`**:
  - `BackupDialog.tsx`: `backup_create`, `backup_verify` (`.zip`), و`backup_restore_check` لملفات `.ceb` عبر حقل عبارة مرور مدمج داخل النافذة، و`audit_export`.
  - `UnlockVaultDialog.tsx`، و`RotatePassphraseDialog.tsx`، و`TemplateReportDialog.tsx`، وإعادة استخدام `ConfirmDeleteDialog.tsx` مع `useDialogFocusTrap`.
- تبقى شاشة `Editor` فقط خارج نطاق الترحيل مؤقتًا، مع بقاء `web/js/*` و`web/dist/index.html` وPython/SQLite دون تغيير.

---

## 10. المرحلة 4 (الأخيرة): ترحيل شاشة المحرر (`Editor.tsx`) والنوافذ المرتبطة

### خريطة التكافؤ الوظيفي الكاملة قبل التنفيذ

| الوظيفة / القسم في المحرر | ملف Vanilla JS القديم | عملية Python / CE API المقابلة | مكون React الجديد | التغطية الاختبارية المخططة |
| --- | --- | --- | --- | --- |
| الحالة الفارغة واختيار الملف الافتراضي | `editor.js` (13–41)، `editor_workspace.js` (`ensureDepotList`) | `search_depots`, `load_demo_data`, `security_status` → `create_depot` | `features/editor/Editor.tsx` + `NewDepotDialog.tsx` | `Editor.test.tsx` (حالة القاعدة الفارغة وتحميل التجريبي) |
| شريط الملف العلوي والتبديل بين الأوضاع والملفات وحفظ المسوّدة | `editor.js` (76–126)، `editor_events.js` (14–29, 397, 490–502) | `depot_detail`, `save_draft` | `Editor.tsx` + `ConfirmDeleteDialog.tsx` (حارس التعديلات غير المحفوظة بدل `window.confirm`) | `Editor.test.tsx` (منع فقدان التعديلات عند التنقل/تغيير الملف) |
| فهرس البنود الأيمن والسحب والإفلات وقائمة الأدوات | `editor.js` (129–186)، `editor_events.js` (247–271, 403–481, 811–827) | `clause_move`, `clause_add`, `clause_update`, `clause_duplicate`, `clause_delete`, `clause_set_rule`, `set_exclusions` | `features/editor/EditorOutlineRail.tsx` + `phoneBar` للأجهزة اللوحية | `Editor.test.tsx` + Playwright `1440×900` و`768×1024` |
| شريط الأدوات (تراجع، عريض، محاذاة، إدراج حقل/بند، تكبير) | `editor.js` (188–208)، `editor_events.js` (31–36, 283–395) | `restore_snapshot`, `clause_set_meta`, `insert_variable` | `features/editor/EditorPaperWorkspace.tsx` | `Editor.test.tsx` (تراجع عبر `#tbUndo`, محاذاة، إدراج متغير/بند) |
| بدء الصياغة من نموذج أو مسوّدة فارغة | `editor_workspace.js` (66–95)، `editor_events.js` (504–532) | `start_draft` | `EditorPaperWorkspace.tsx` | `Editor.test.tsx` (`start_draft` من نموذج وفارغة) |
| ورقة العقد (`paper`) وشرائح المتغيرات المفقطة | `editor_workspace.js` (24–48, 121–157)، `editor_events.js` (86–245) | `depot_detail.clauses[].segments`, `tafqeet` | `EditorPaperWorkspace.tsx` (عرض JSX مباشر دون `dangerouslySetInnerHTML`) | `Editor.test.tsx` (`tafqeet` ونقر الرقائق والتركيز) |
| محرر المصدر (`markdown`) والمعاينة الحية | `editor_workspace.js` (97–118)، `editor_events.js` (50–84, 273–281) | `preview_draft_text`, `save_draft` | `EditorPaperWorkspace.tsx` (يحافظ على نص المؤلف وموضع المؤشر) | `Editor.test.tsx` (`preview_draft_text` وبقاء المؤشر والنص) |
| لوحة المتغيرات والبحث المحلي وتبويب الجاهزية | `editor.js` (231–345)، `editor_events.js` (38–48, 86–234) | `set_variable`, `tafqeet`, `draft_readiness`, `transitions` | `features/editor/EditorFieldsRail.tsx` | `Editor.test.tsx` (**0** استدعاءات `depot_detail` أثناء `#varSearchInput`) |
| دورة الحياة، نسخة العمل، الإمضاء، الوثائق، الفهرسة، التصدير، التسجيل/الشهر/التسليم/الأرشيف | `editor_lifecycle.js`، `editor_events.js` (534–809) | `advance`, `save_working_copy`, `open_working_copy`, `reveal_working_copy`, `attach_document`, `detach_document`, `set_docs_complete`, `index_acte`, `export_document`, `export_pdf`, `save_generated_file`, `record_registration`, `record_publication`, `deliver`, `delivery_receipt`, `receipt_history`, `archive_package` | `features/editor/EditorLifecyclePanel.tsx` + `dialogs/LifecycleDialogs.tsx` | `Editor.test.tsx` (نسخة العمل الخارجية، `set_docs_complete`، الفهرسة، التصدير والأرشفة) |
| نوافذ البنود، خصائص المتغير، الصياغة والتفقيط، المساعد اللغوي، الأطراف، استيراد Word، مكتبة البنود، حفظ نموذج، تواريخ الإمضاء، اللقطات والفروق، الإصدارات، فحص القالب، المتابعة، النسخ الاحتياطي | `features/drafting.js`, `linguistics.js`, `parties.js`, `models_backup.js`, `modals.js` | `clause_*`, `var_*`, `grammar_compute`, `append_grammar_phrase`, `tafqeet`, `linguist_*`, `parties_*`, `docx_import_*`, `search_clauses`, `modele_save`, `set_signing_dates`, `approve`, `download_working_copy`, `open_new_revision`, `snapshot_diff`, `restore_snapshot`, `template_report_for_depot`, `log_followup`, `backup_*`, `audit_export` | `features/editor/dialogs/` + `BackupDialog.tsx` + `FollowupDialog.tsx` | `Editor.test.tsx` (تغطية الوظائف وحصر التركيز Focus Trap ومقاومة أخطاء Python) |

---

## 11. اعتماد React كواجهة التشغيل الافتراضية

بعد اكتمال ترحيل الشاشات الخمس والتحقق من React عبر QWebEngine، أصبحت حزمة React هي واجهة التشغيل الافتراضية في سطح المكتب:

- يختار web_main.py ملف react-shell.html أولًا في بيئة المستودع، وفي الحزمة المجمّعة desktop_runtime/web/dist/react-shell.html.
- يبقى index.html المبني من Vanilla JS محفوظًا داخل الحزمة كمسار رجوع تلقائي عند غياب حزمة React، ولم تُحذف ملفات web/js/.
- يضمّن PyInstaller ملفي React وVanilla معًا؛ ويرفض بناء نسخة سطح المكتب إذا غابت حزمة React الإنتاجية.
- فحص التشغيل المجمّع لا يكتفي بتحميل HTML أو نجاح QWebChannel؛ بل ينتظر تركيب React ووصول #workbench[data-app-ready="true"] قبل متابعة فحوص الجسر والبيانات والنسخ الاحتياطي والطباعة.
- أصبح اختبار QWebChannel الشامل يفتح المسار الذي يختاره المشغّل افتراضيًا، ويظل اختبار React المنفصل يتحقق من CSP وعدم وجود أخطاء JavaScript أو طلبات أصول خارجية.

هذا التغيير يبدّل واجهة العرض الافتراضية فقط. محرك Python وقاعدة SQLite وجسر QWebChannel وعمليات الأعمال لم تتغير.


## 12. الحالة التنفيذية المعتمدة بعد الترحيل

اعتبارًا من 25 ديسمبر 2026:

- اكتمل ترحيل `Dashboard` و`Reception` و`Models` و`Settings` و`Editor` إلى React + TypeScript.
- `web_main.py` يختار `react-shell.html` أولًا، وحزمة Windows تضمّن React وVanilla معًا.
- `server.js` يقدم React افتراضيًا من `/` و`/index.html`؛ المسار `/vanilla-shell` للرجوع الصريح.
- مثبّت Linux من المصدر يبني React بواسطة `npm ci` و`npm run build:ui` داخل مجلد مؤقت، ثم يغلف React وVanilla بواسطة `build_web.py --with-react-shell`.
- `web/js/` و`web/dist/index.html` لم يُحذفا؛ لا يُسمح بالحذف قبل مصفوفة تكافؤ كاملة واختبارات للوظائف ومسارات الفشل.
- Python يظل مصدر الحقيقة الوحيد، ولا تتصل React بقاعدة SQLite أو بنظام الملفات مباشرة.

**بوابة CI التي أثبتت تشغيل React داخل نسخة Windows المجمّعة:** الالتزام `f4c01294f913237b0d2f905fe33efd8704f9758d`، تشغيل GitHub Actions رقم 107. أما التوحيد اللاحق لمسار Express ومثبّت Linux فيُعتمد فقط بعد نجاح CI المرتبط بآخر `head_sha`.

**لا توجد حتى الآن أرقام أداء معتمدة لواجهة React نفسها**؛ قياسات `performance.md` الحالية تخص محرك Python ولا يجوز تعميمها على الواجهة.