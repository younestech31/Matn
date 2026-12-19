# ADR-016 — حدود التخزين وجرد البيانات الشخصية (لا وعود بلا قياس)

- **الحالة:** مُعتمَد — يعالج ثلاث ملاحظات في الجولة الثالثة (P0 + P1 + P1)
- **السياق:** ثلاث ثغرات أثبتتها تجارب مستقلة:
  1. `Database.update()` لم تكن تستدعي `_guard_locked`، فكانت كتابة قيمة شخصية صريحة
     **ممكنة والخزنة مقفلة**، وتصل إلى ملف WAL. والأسوأ: `check` أعطى حكمًا سليمًا
     لأن `encryption_status()` كانت تفحص ملفات الخزنة فقط.
  2. `Vault.path()` كانت تقارن النصوص بـ`startswith`، فمرّ مسار مثل
     `../vault_escape_probe/x` وكتب خارج الخزنة.
  3. `backup(dest_is_zip=True)` كانت تُنتج ZIP صريحًا حتى مع تشفير مفعّل.

## القرار

### 1) كل كتابة على جدول حسّاس تمرّ ببوابة واحدة
- `Database.insert` و`update` و`upsert` تستدعي `_guard_locked(table)` قبل أي تنفيذ.
- أُضيف `Database.upsert` لأن `BrouillonVariableRepo.upsert` كانت تكتب SQL خامًا،
  فبقيت **قيم المتغيرات** (أسماء الأطراف، المبالغ) صريحة رغم تفعيل التشفير.
- القاعدة: لا SQL خام لأعمدة PII؛ الاستثناء الوحيد هو `encrypt_existing_pii` نفسه.

### 2) الجرد هو الحكم، لا علم التفعيل
- `Database.plaintext_pii()` يفحص **كل** أعمدة `PII_COLUMNS` في **كل** الجداول،
  من خلال SQLite (أي أنه يرى ما في WAL)، وبلا فكّ تشفير.
- التقرير لا يُظهر القيمة، بل موضعها (`table.column#row`) — التقرير نفسه لا يُسرّب PII.
- `encryption_status()` يعيد `pii_values` و`pii_plaintext` و`pii_ok` إلى جانب جرد
  ملفات الخزنة، و`cli.py check` **يفشل** إذا وُجدت قيمة صريحة واحدة، حتى لو كانت
  كل ملفات الخزنة مختومة.

### 3) حدود الخزنة تُحسب بالمسارات لا بالنصوص
- `Vault.path()` يرفض: المسار المطلق، وأي مقطع `..` أو `.`، والمسار الفارغ.
- ثم يحلّ الروابط الرمزية (`resolve()`) ويقارن بـ`Path.is_relative_to(root)`.
  اختُبرت الحالتان: `../` والرابط الرمزي إلى مجلد خارج الخزنة.

### 4) التشفير مربوط بالمسار الكامل (AAD)
- AAD = المسار النسبي الكامل داخل الخزنة (لا نوع الملف فقط).
- نتيجة: نسخ ملف مشفّر من مسار إلى آخر داخل الخزنة **يُبطله** (`CryptoError`)، فلا
  يمكن استبدال وثيقة بأخرى عبر تبديل البايتات على القرص.
- الملفات القديمة تُفتح عبر ترحيل آمن (AAD سابق: المكوّن الأعلى ثم الامتداد)، وتُعاد
  ختمتها بالمسار الكامل عند أول قراءة.

### 5) لا مسار نسخة احتياطية غير مشفّرة
- `backup(..., dest_is_zip=True)` مع تشفير مفعّل ⇒ `EngineError`، ولا يُنشأ أي ملف.
- عند تعطيل التشفير تُنتج ZIP صريحة **مع** `warning` صريح في النتيجة.
- لم يُضف «تصدير صريح بموافقة»: الواجهة الوحيدة للنسخ هي الحاوية المشفّرة.

## حدود الثقة — كما هي، بلا تسويق
`numbering_head` و`archive_seal` وسجل التدقيق كلها **في قاعدة SQLite نفسها**.
«الاستقلال» هنا استقلال منطقي عن ملف العقد/الـmanifest، **وليس** استقلالًا تخزينيًا
أو تشفيريًا عن القاعدة: من يملك الكتابة على القاعدة يمكنه محاولة تعديلها، وسيكشفه
سجل التدقيق المقترن بالهاش. لا ندّعي مقاومة إدارية أو جنائية مطلقة، ولا تشفيرًا
شاملًا لملف القاعدة (SQLCipher غير متاح — ADR-011).

## الأدلة
`core/ce/db.py::{insert,update,upsert,plaintext_pii,_guard_locked}`,
`core/ce/export.py::{path,_aad,put,read}`, `Engine.backup`, `Engine.pii_inventory`,
`tests/test_acceptance.py::{test_no_plaintext_pii_can_be_written_while_the_vault_is_locked,
test_pii_inventory_detects_a_raw_sql_bypass_and_check_fails,
test_vault_refuses_relative_traversal_and_symlink_escapes,
test_encryption_is_bound_to_the_full_path_not_the_kind,
test_backup_refuses_a_plaintext_zip_when_encryption_is_on}`.
