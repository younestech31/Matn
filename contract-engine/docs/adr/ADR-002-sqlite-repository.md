# ADR-002 — SQLite خلف طبقة Repository، ومستخدمون/أدوار مُعطَّلون

- **الحالة:** مُعتمَد
- **السياق:** القيد: «قاعدة SQLite خلف طبقة Repository، ومخطط المستخدمين والأدوار
  موجود لكن مُعطَّل»، مع نموذج بيانات يبدأ من المخطط المُعاد بناؤه في الدراسة.

## القرار
1. **SQLite + WAL + Foreign Keys ON**، ملف واحد داخل مجلد بيانات المستخدم.
2. **كل وصول للبيانات عبر Repository** (`ce/repos.py`)؛ الواجهة والمحرك لا يستعملان SQL.
3. المخطط (`core/ce/migrations/0001_init.sql`, `0002_persons.sql`) يضم 21 جدولًا:
   `office, app_user, role_permission, type_acte, doc_required, depot, depot_document,
   acte, act_modele, clause, brouillon, brouillon_variable, revision, attestation,
   generated_file, integration_ref, delivery, archive_item, template_registry,
   settings, audit_log` + `person, vehicle`.
4. **المستخدمون والأدوار:** الجداول موجودة، والعلم `settings.users_enabled = 0`
   افتراضيًا. في هذه الحالة `Actor.permissions` يمنح كل الصلاحيات للمالك المحلي
   مع تسجيل «فصل المهام: معطّل» في التدقيق (REQ-ROLE-01). تشغيل الأدوار لا يحتاج
   تغيير مخطط، فقط تحويل العلم.
5. **REQ-DATA-01:** `brouillon.acte_id` مفتاح أجنبي إلى `acte` (لا إلى `depot`)،
   لمنع «المسوّدة المعلّقة» عند إعادة الفهرسة. اختبار يثبت أن المسوّدة تبقى مرتبطة
   بالعقد بعد أي تغيير على الإيداع.

## العواقب
- لا اتصال شبكي، لا خدمة خلفية، لا مصادقة مركزية.
- النسخ الاحتياطي = ملف واحد + خزنة (انظر `Engine.backup`).
- **تحديث التصلّب (المنتج التجاري أحادي المستخدم):** قدرة المستخدمين والأدوار
  (`app_user`/`role_permission`) تبقى قدرة داخلية معطّلة افتراضيًا لأغراض التوافق
  والاختبارات الداخلية فقط، ومقفلة تمامًا داخل النسخ المجمّعة (`is_frozen_build()`):
  تعيد `SettingsRepo.users_enabled()` القيمة `False` دائمًا، وترفض
  `enable_users(True)` و`create_user()` و`login()` التنفيذ، ولا تُعرَض أي عملية
  RBAC على جسر `server/ce_methods.json`.

## الأدلة
`core/ce/db.py`, `core/ce/repos.py`, `core/ce/migrations/*`, `core/ce/lifecycle.py`
(`ROLE_PERMISSIONS`, `Actor`), `tests/test_flow.py`.
