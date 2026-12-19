# ADR-014 — النسخة الاحتياطية: لقطة متسقة وتحقّق من المحتوى

- **الحالة:** مُعتمَد — يعالج ملاحظة P0 في الجولة الثانية (نسخة احتياطية بلا جداول)
- **السياق:** `backup()` كانت تنسخ `engine.db` بـ`read_bytes()`. القاعدة تعمل في
  وضع **WAL**، وكل ما لم يُدمج بعد موجود في `engine.db-wal`. النتيجة في تجربة المراجعة:
  نسخة تُفتح لكن بلا جداول (`no such table: depot`)، مع أن `integrity_check` يمرّ.
  أي أن المستخدم يظنّ أن لديه نسخة، ولا يملك استعادة.

## القرار

1. **اللقطة** تُؤخذ بـ`sqlite3.Connection.backup()` (Online Backup API) إلى قاعدة
   في الذاكرة، ثم `serialize()`. هذا يقرأ كل المعاملات المثبَّتة، بما فيها صفحات WAL،
   دون إيقاف العمل ودون نسخ ملفات `-wal`/`-shm` يدويًا.
2. **عدّ المحتوى** يُحسب من **اللقطة نفسها** (لا من القاعدة الحيّة) ويُخزَّن في
   `manifest.json`: `depot, acte, brouillon, brouillon_variable, revision,
   depot_document, generated_file, attestation, delivery, integration_ref, audit_log`.
3. **الاستعادة** لا تقبل بصمات الملفات وحدها:
   * تفتح القاعدة المستعادة،
   * تُشغّل `integrity_check`،
   * تقارن كل عدّاد بما كان في الـmanifest،
   * وإن اختلف أي عدّاد ⇒ `EngineError: النسخة المستعادة لا تطابق محتوى النسخة`.
4. التشفير يبقى كما في ADR-011: حاوية `.ceb` كاملة التشفير تحمل ملحها وDEK الملفوف،
   فتُفتح على جهاز آخر بعبارة المرور وحدها.

## لماذا لا يكفي `integrity_check`
`integrity_check` يجيب: «هل بنية الملف سليمة؟» لا «هل بياناتي هنا؟». نسخة فارغة
تمامًا تجتازه بنجاح. لذلك صار الحكم على **المحتوى** (عقود، مسودات، متغيرات، مراجعات،
مرفقات) لا على الملف.

## الأدلة
`Engine._db_snapshot`, `Engine._verify_restored_content`,
`tests/test_acceptance.py::test_backup_snapshot_includes_rows_that_only_exist_in_the_wal`,
`tests/test_acceptance.py::test_restore_reproduces_contracts_variables_attachments_and_revisions`,
`tests/test_acceptance.py::test_restore_rejects_a_snapshot_whose_content_was_lost`.
