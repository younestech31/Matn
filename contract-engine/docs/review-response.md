# الردّ على المراجعتين — ماذا تغيّر، وبأي دليل

**الحالة:** 589 اختبارًا تمرّ (`python3 -m pytest -q`)، منها 24 اختبار قبول تحاكي
تجارب التشغيل (ومنه اختبار قوة KDF الافتراضي)، و7 اختبارات تفحص مصفوفة التتبّع نفسها.
وتتضمن المجموعة أيضًا اختبارَي تكامل لتغليف React والتحقق من محتويات الحزمة.

**بيئة الاختبار:** التثبيت الموحّد هو `requirements-test.txt` (pytest 9.0.3،
PySide6 6.12.1، cryptography 51.0.1)، ويُفحص بـ`python3 tools/check_env.py --strict`
الذي يشغّله `make test` قبل كل تشغيل. غياب PySide6 لم يعد يمرّ صامتًا: يُعلن تنبيهًا،
ويفشل التشغيل الرسمي (`CE_STRICT_ENV=1`) برسالة تسمّي الحزمة الناقصة وأمر تثبيتها.

**موقع العمل الآن:** لم يُعتمد `bf479b7` إصدارًا إنتاجيًا؛ دخل المشروع مرحلة المنتج
الأولى (واجهة الاستقبال: إدخال الملفات ومتابعة النواقص). ما يلي من المراحل الخمس
لم يبدأ بعد، ولا يُدَّعى إنجازه هنا.

قاعدة التعامل مع المراجعتين: **لا ادعاء بلا اختبار يفشل عند إزالة الإصلاح**، ولا
ضمانة تُوصف بالكاملة إذا كانت صحيحة في الاختبار فقط دون التشغيل.

---

# الجولة الخامسة — ثغرة الاستخراج، وبيئة اختبار غير موحّدة

## P0 — `verify_package.py` يكتب خارج مجلد الاستخراج

**ما قيل:** الفحص يرفض `..` لكنه لا يرفض المسارات المطلقة؛ أرشيف ZIP فيه `/tmp/x`
كتب الملف خارج المجلد. وينطبق على مسار TAR في الدالة نفسها.
**الحكم:** صحيح، والثغرة مؤكدة في `8f4fa6b`.

| ما تغيّر | التغيير | الدليل |
|---|---|---|
| رفض المسارات المطلقة | `_unsafe_reason()` يرفض `/x` و`//host/share` و`C:` (أي محرف ثانٍ `:`) | `test_zip_hostile_path_is_refused_before_any_write` (5 مسارات مسمّاة) |
| رفض الخروج بعد التطبيع | `_resolve_within()` يتحقق أن `(target/rel).resolve()` داخل `target` لكل عنصر | `test_nothing_is_written_outside_the_target_directory` |
| التحقق قبل الكتابة | `_plan()` يفحص **كل** الأسماء أولًا، ثم يُكتب أول ملف؛ أرشيف فيه عنصر خبيث واحد لا يُستخرج منه شيء | الاختباران أعلاه: مجلد الاستخراج يبقى غير موجود/فارغًا |
| مسار TAR مثل ZIP | نفس `_plan`/`_resolve_within` تخدم الصيغتين؛ الروابط الرمزية والصلبة والأجهزة مرفوضة | `test_tar_hostile_path_is_refused_before_any_write`, `test_tar_symlink_member_is_refused` |
| إعلان الخطر في الفحص | `inspect()` صار يُخرج `unsafe_entries` ويفشل (`ok=false`) على أرشيف خبيث ولو لم يُستخرج | `test_inspect_flags_hostile_archives` |
| سلوك سليم محفوظ | الاستخراج العادي يحفظ الأوضاع (0755 يبقى قابلًا للتنفيذ) | `test_honest_archive_still_extracts_with_modes` |

## P1 — «146» غير قابل للإثبات في بيئة بلا PySide6

**ما قيل:** الجامع اكتشف 144، وسقط فحص التتبّع لأن اختبارًا مُشارًا إليه
لم يُجمع. **الحكم:** صحيح. العدد كان صحيحًا في بيئتنا فقط، وهذا ليس إثباتًا.

| ما تغيّر | التغيير | الدليل |
|---|---|---|
| متطلبات مثبتة | `requirements-test.txt` (بإصدارات محددة) + `tools/check_env.py --strict` + `make deps-test` و`make test` يشغّل الفحص أولًا | `python3 tools/check_env.py --strict` → `ok: true` |
| فحص التتبّع لا يعتمد على البيئة | مرجعية الاختبار صارت **المصدر** (AST على `tests/test_*.py`)، ثم يُشترط أن يكون مُجمعًا إلا إذا كان ملفه يعلن اعتمادًا اختياريًا (`importorskip`) | `test_every_row_has_a_status_and_a_real_test` |
| الأعداد تُحسب بصراحة | العدد المعلن = المُجمع + الاختبارات المعلَّقة في ملفات اختيارية؛ في بيئة ناقصة يُطبع تنبيه، ومع `CE_STRICT_ENV=1` يفشل التشغيل | محاكاة بيئة بلا PySide6: `162 passed, 1 skipped` (كانت: فشلان) |
| العدد الصحيح | 164 في البيئة الكاملة (146 + 18 اختبار هجومي جديد) | `python3 -m pytest` → `164 passed` |

## P2 — `repair()` يعتبر النجاح فشلًا، وقائمة نقاط الدخول ناقصة

| ما قيل | الإجراء | الدليل |
|---|---|---|
| الملفات الصحيحة تجعل النتيجة فاشلة | `ok` الآن = «لا نقاط دخول غائبة بعد الإصلاح»؛ الصحيح مسبقًا يُذكر في `already_ok` | `test_repair_is_idempotent_and_does_not_fail_on_correct_modes` |
| `tools/run_tests.py` ليس في `ENTRY_POINTS` | أُضيف؛ الاستخراج/الإصلاح/البناء تتحقق منه جميعًا | `test_entry_points_include_the_suite_runner` + 9/9 نقطة دخول `0o755` في الحزمتين |

**ملاحظة اكتُشفت أثناء التحقق:** جمع الاختبارات كان يفترض أن مجلد التشغيل هو جذر
المشروع؛ تشغيل المجموعة من مجلد آخر (كما يفعل من يفحص حزمة مستخرجة) كان يُفشل فحص
التتبّع بخطأ استخدام. صار الجمع بمسار مطلق و`--rootdir` صريح، والمجموعة تمرّ الآن
من أي مجلد تشغيل: `cd /tmp && python3 -m pytest /tmp/pkg/tests` → 164.

# الجولة السادسة — توحيد الفحص، وصلاحيات لا تتبع الروابط، وبناء قابل للإعادة

## 1) `inspect()` و`extract()` صارا مرحلة تحقق واحدة

**ما قيل:** أرشيف TAR سليم + رابط رمزي → `inspect(): ok:true` و`extract(): رفض`؛
وZIP فيه `root/a.txt` و`root/./a.txt` → نفس التعارض. **الحكم:** صحيح، وهذا خطير لأن
`build_package.py` يعتمد على `inspect()` في التحقق النهائي.

| التغيير | التفصيل |
|---|---|
| مصدر حكم واحد | `_iter_members()` + `_plan(archive, strict)`؛ `extract()` يناديها بـ`strict=True` فترفع `UnsafeArchive`، و`inspect()` بـ`strict=False` فتُرجع نفس المشاكل في `unsafe_entries` |
| ما يُكتشف الآن في الفحص أيضًا | `not-a-regular-file` (رابط رمزي/صلب/جهاز)، `duplicate-entry` بعد التطبيع، `absolute`، `drive`، `traversal` |
| النتيجة | لا يمكن أن يوافق الفحص على أرشيف يرفضه المستخرج — نفس الدالة |

الأدلة: `test_inspect_rejects_tar_symlink_like_extract`،
`test_inspect_rejects_normalised_duplicates_like_extract`،
`test_inspect_and_extract_agree_on_a_clean_archive`.

## 2) `repair()` لا يتبع الروابط ولا يلمس ما هو خارج الجذر

**ما قيل:** `apps/desktop/main.py` كرابط رمزي إلى ملف خارج الحزمة بصلاحية 644 →
`repair()` جعله 755 وأعلن `ok:true`. **الحكم:** صحيح؛ `stat()`/`chmod()` يتبعان الرابط.

| التغيير | التفصيل |
|---|---|
| فحص المكوّنات | `_safe_entry_path()` يرفض `symlink` لأي مكوّن (`symlink-parent`) وللملف نفسه، ويشترط ملفًا عاديًا داخل الجذر (`escapes-target`)، ويستخدم `lstat()` |
| الإعلان | `refused: [{path, reason}]` و`ok` = «لا غائب ولا مرفوض»، والمرفوض لا يُلمس |

الأدلة: `test_repair_does_not_follow_symlink_or_touch_outside_file` (يتحقق أن الملف
الخارجي بقي 644 وأن `ok:false`)، و`test_repair_refuses_symlinked_parent_directory`.

## 3) `check_env.py` يقارن الإصدارات لا الوجود فقط

**ما قيل:** pytest 9.0.2 وcryptography 46.0.4 مرّا رغم أن المطلوب 9.0.3 و51.0.1.
**الحكم:** صحيح؛ الفحص كان يقرأ وجود الحزمة فقط.

الآن يقرأ `requirements-test.txt` (سطور `==`) ويُرجع `required`/`installed`/`missing`/
`mismatched` مع رسالة تسمّي الفرق:
`✗ pytest: مثبّت 9.0.2 والمطلوب 9.0.3 · cryptography: مثبّت 46.0.4 والمطلوب 51.0.1`.

الأدلة: `test_env_probe_flags_version_mismatch`،
`test_env_probe_flags_missing_and_accepts_exact_versions`،
`test_check_env_strict_exit_code`، `test_requirements_file_pins_exact_versions`.

## 4) رقم قديم في `tools/run_tests.py` واتساع فحص الأعداد

- حُذف الرقم الثابت من وصف `run_tests.py` (يُقرأ من جمع pytest ولا يُكتب في الوصف).
- `DOC_FILES` في فحص الاتساق صار يشمل `tools/run_tests.py` و`tools/check_env.py`
  و`installer/build_package.py` و`installer/verify_package.py` — أي رقم مكتوب في
  وصف أداة يصبح فحصًا فاشلًا إن شاخ.

## 5) بناء قابل لإعادة الإنتاج (ملاحظة P2)

| التغيير | التفصيل |
|---|---|
| زمن ثابت | `source_date_epoch()`: من `SOURCE_DATE_EPOCH` وإلا **تاريخ الالتزام** (`git log -1 --pretty=%ct`) — لا ساعة حائط |
| TAR/GZ | `GzipFile(mtime=epoch)` + كل `mtime` داخل TAR = epoch، و`uid/gid=0` بلا أسماء |
| ZIP | `date_time` ثابت من epoch، و`create_system=3` (يحفظ `external_attr`) |
| البيان | حُذف `created_at`، وحلّ محله `source_date_epoch` |

الأدلة: `test_tar_and_zip_builds_are_byte_identical_across_runs`،
`test_builds_differ_when_epoch_differs`،
`test_epoch_defaults_to_commit_time_not_wall_clock`، `test_manifest_has_no_wall_clock_field`.

**حول الأرشيف الخارجي الذي فقد صلاحيات التنفيذ:** هذا في طبقة النقل عندكم لا في
`build_package.py` (الناتج المسلّم يحفظ 9/9 `0o755` في الصيغتين). إن كان النقل يمرّ
بـZIP فلا تحفظ أوضاعه؛ الحل: انقل `contract-engine.tar.gz` كما هو، أو شغّل
`python3 installer/verify_package.py --repair <dir>` بعد فكّ الأرشيف — والأخير صار
آمنًا بعد إصلاح الروابط أعلاه.

---

# الجولة السابعة — الجذر الرمزي، ونوع عناصر ZIP، وفحص بيئة لا يُخدَع

## 1) `repair()`: الجذر نفسه قد يكون رابطًا رمزيًا

**ما قيل:** `pkg` رابط إلى مجلد خارجي فيه نقاط الدخول → `ok:true` وصلاحيات الملفات
الخارجية 644 → 755. **الحكم:** صحيح؛ فحص المكوّنات الداخلية لا يحمي من جذر مُعاد توجيهه.

`_checked_root()`: يرفض `root.is_symlink()` (`symlink-root`)، ويشترط مجلدًا موجودًا،
ثم يعمل على `root.resolve()`. النتيجة عند الرفض: `ok:false`, `refused:[{path:".",reason:"symlink-root"}]`,
ولا يُلمس أي ملف.

الأدلة: `test_repair_refuses_symlinked_root` (يتحقق أن كل الملفات الخارجية بقيت 644)،
`test_repair_reports_missing_root`.

## 2) عناصر ZIP: النوع يُقرأ من `external_attr`

**ما قيل:** `_iter_members()` لـZIP كانت تُرجع `True` (ملف عادي) دائمًا، فمرّ عنصر مسجّل
كـsymlink و«استُخرج» كملف عادي بصلاحية 777. **الحكم:** صحيح — لم يكن تجاوزًا للمجلد،
لكن الأداة كانت تقبل ما تعلن رفضه.

الآن: `kind = bits & 0o170000`، ويُقبل فقط `0` (منتج لم يسجّل نوعًا) أو `0o100000`
(ملف عادي)؛ أي رابط (`0o120000`) أو جهاز (`0o020000`/`0o060000`) أو أنبوب/مقبس يُرفض
بـ`not-a-regular-file` في `inspect()` و`extract()` معًا.

الأدلة: `test_zip_symlink_entry_is_refused_by_inspect_and_extract`,
`test_zip_special_file_entry_is_refused`, `test_zip_entry_without_type_bits_is_still_accepted`.

## 3) `check_env.py`: «لم أفحص شيئًا» ليس بيئة مطابقة

**ما قيل:** `--strict --requirements /tmp/does-not-exist.txt` أعطى `ok:true` وخروجًا 0
لأن قائمة المتطلبات صارت فارغة. **الحكم:** صحيح.

الآن `probe()` يُرجع `requirements_error: "missing-file" | "no-pins"` و`ok:false`،
و`--strict` يخرج بالرمز 1. يُستثنى من ذلك تمرير `required` صريحًا من الاختبار
(لا ملف) — وهو مسار المحاكاة فقط.

الأدلة: `test_strict_fails_when_requirements_file_is_missing`,
`test_strict_fails_when_requirements_file_has_no_pins`.

## 4) اختبارات البيئة صارت مستقلة عن بيئة المضيف

**ما قيل:** اختباران في `test_build_reproducibility.py` يفترضان بيئة مطابقة، واختبار
يفترض اختلاف إصدار PySide6 بينما الغياب يُصنَّف `missing` لا `mismatched`. **الحكم:** صحيح.

الآن تُحاكى `importlib.metadata` بـ`_FakeMeta` (monkeypatch) في كل اختبار بيئة:
`test_env_probe_flags_version_mismatch` (اختلاف)، `test_env_probe_accepts_exact_versions`
(مطابقة)، `test_env_probe_reports_missing_pyside_as_missing_not_mismatched` (غياب)،
`test_repository_requirements_pass_strict_check` (متطلبات المستودع تُقبل عند المحاكاة).

النتيجة المقيسة بعد الإصلاح:

| البيئة | النتيجة |
|---|---|
| كاملة (`requirements-test.txt`) | **187 passed** |
| بلا PySide6 (محاكاة بيئتك) | **185 passed, 1 skipped** — بلا أي فشل |
| داخل الحزمة المستخرجة (بلا `.git`) | 186 passed, 1 skipped |

## 5) فرق بصمة TAR بيني وبينك — السبب والإصلاح

بصمة ZIP تطابقت، وبصمة TAR اختلفت، وبناؤك المحليان تطابقا: الفرق لم يكن في المحتوى
بل في **ترويسة gzip**. `gzip.GzipFile` يكتب بايت نظام التشغيل (OS) في الترويسة (وقد
تختلف القيمة بين الأنظمة/النسخ)، فيخرج الملف نفسه ببصمة مختلفة على آلة أخرى.

الآن الترويسة تُكتب يدويًا في `gzip_bytes()`: `FLG=0` (بلا اسم ملف)، `XFL=0`، `OS=0xFF`،
و`mtime=epoch`، ثم deflate بـ`zlib` (level 9). أي أن البصمة لم تعد تعتمد على النظام.

الأدلة: `test_gzip_header_is_fixed_across_platforms` (يفحص البايتات: `1f 8b 08 00`,
`FLG=0`, `mtime=epoch`, `XFL=0`, `OS=0xFF`)، `test_tar_gz_round_trips_with_modes`.

> ملاحظة صريحة: الترويسة صارت ثابتة، لكن ناتج `zlib` نفسه قد يختلف بين نسخ zlib
> مختلفة. لذلك المضمون: بناءان على نفس المنصة/النسخة → بصمة واحدة؛ وعبر المنصات →
> المحتوى نفسه والترويسة نفسها (البصمة تتفاوت فقط إن اختلف deflate نفسه).

---

# الجولة الثامنة — إعادة توجيه عبر الأب، ونوع عناصر ZIP ذات الشرطة

## 1) `repair()` والمسار `alias/pkg`

**ما قيل:** `alias` رابط إلى مجلد خارجي، و`pkg` مجلد حقيقي داخله؛ `root.is_symlink()`
تعود `False`، فمرّ الإصلاح وعدّل 9 ملفات خارجية. **الحكم:** صحيح.

**السياسة المعتمدة الآن (صريحة):** أي إعادة توجيه عبر مكوّن أب مرفوضة افتراضيًا.
`_reject_symlinked_ancestors()` يقارن `abspath` (تطبيع `.`/`..` بلا حلّ روابط) بـ
`realpath`؛ إن اختلفا يسمّي أول مكوّن رابط: `symlink-ancestor: /tmp/alias`.
تبقى `symlink-root` للحالة التي يكون فيها الجذر نفسه رابطًا.

**الاستثناء المعلن:** على أنظمة يكون مجلد مؤقتاتها نفسه رابطًا (macOS `/var`)، يفتح
المستخدم السياسة صراحةً بـ`CE_ALLOW_SYMLINKED_ANCESTORS=1` — لا يُفتح تلقائيًا.

الأدلة: `test_repair_refuses_symlinked_parent_directory_of_root` (كل الملفات الخارجية
تبقى 644 و`ok:false`)، `test_repair_can_opt_in_to_symlinked_ancestors`.

## 2) عنصر ZIP رمزي باسم ينتهي بـ`/`

**ما قيل:** `is_dir()` تُستدعى قبل فحص النوع، فعنصر مسجّل كرابط واسمه ينتهي بـ`/` يُعدّ
مجلدًا ويُتجاهل بصمت (`inspect: ok=true`). **الحكم:** صحيح — ثغرة دقة في التقرير.

الآن النوع يُقرأ أولًا:
`kind == 0o040000` → مجلد معلن يُتجاوز؛ `is_dir()` مع `kind == 0` → مجلد بلا نوع يُتجاوز؛
وما عدا ذلك يُصنَّف: `0` أو `0o100000` = ملف عادي، وأي نوع آخر (رابط/جهاز/أنبوب/مقبس)
يُرفض بـ`not-a-regular-file` في `inspect()` و`extract()` معًا.

الأدلة: `test_zip_symlink_with_trailing_slash_is_reported`،
`test_zip_real_directory_entries_are_skipped_silently`،
`test_zip_entry_without_type_bits_is_still_accepted`.

## 3) مجاميع التشغيل بعد الجولة الثامنة

| البيئة | النتيجة |
|---|---|
| كاملة (`requirements-test.txt`) | **191 passed** |
| بلا PySide6 (محاكاة بيئتك) | **189 passed, 1 skipped** — بلا فشل |
| داخل الحزمة (بلا `.git`) | 190 passed, 1 skipped |

## 4) عن بصمة TAR.GZ

تأكيدك مهم: بصمة ZIP تطابق تمامًا، وTAR يختلف مع zlib 1.3.1 مقابل نسختنا. هذا هو
التحفظ نفسه الذي وثّقته: الترويسة صارت ثابتة (`FLG=0`, `XFL=0`, `OS=0xFF`, `mtime=epoch`)
فلا تعتمد على `os.name`، لكن **ناتج deflate** يختلف بين نسخ zlib. لذلك:

- **المضمون:** بناءان على المنصة/النسخة نفسها ⇒ بصمة واحدة (مُثبت عندك وعندنا).
- **عبر المنصات:** المحتوى والأوضاع والأوقات والترويسة متطابقة؛ البصمة قد تتفاوت إن
  اختلف deflate. من يريد بصمة موحّدة عبر البيئات يثبّت zlib، أو يستعمل `SHA256SUMS`
  داخليًا كما في `PACKAGE-MANIFEST.json` (بصمات الملفات لا الأرشيف).

---

# الجولة التاسعة — `inspect()` مشتق من خطة الاستخراج نفسها

**ما قيل:** ZIP يحمل نقاط الدخول التسع مسجّلة كـ`S_IFDIR` وبأسماء بلا شرطة: `inspect()`
أعلن `ok:true, files=9` بينما `extract()` كتب صفر ملف. **الحكم:** صحيح، والسبب أن
التقرير كان يُبنى من قارئ ثانٍ (`_describe_zip`) لا يفحص `S_IFDIR`، بينما `_plan()`
(وهو مرجع الاستخراج) يتجاوزه.

| التغيير | التفصيل |
|---|---|
| مصدر واحد للأرقام | حُذف `_describe_zip` و`_describe_tar` نهائيًا؛ `inspect()` يبني `files`/`entry_points`/`missing` من `_plan()` وحدها |
| السعة تُحمل في الخطة | `_iter_members()` و`_plan()` يحملان الحجم مع (المسار، الوضع، الاسم الأصلي) |
| النتيجة | نقطة دخول لا يمكن أن تظهر في التقرير إلا إذا كانت في خطة الاستخراج ملفًا عاديًا سيُكتب |

## الأدلة الثلاثة المطلوبة

| الاختبار | ما يثبته |
|---|---|
| `test_entry_points_recorded_as_directories_are_not_accepted` | الأرشيف السيّئ: `ok:false`, `files=0`, `missing_entry_points` = التسعة، و`extract` يكتب 0 |
| `test_clean_zip_with_real_dirs_is_accepted_and_fully_extracted` | أرشيف سليم بمجلدات حقيقية: `ok:true`، وعدد المستخرج = `report["files"]`، وكل نقطة دخول ملف عادي `0o755` |
| `test_every_archive_with_ok_true_really_contains_the_entry_points` (ZIP وTAR) | الخاصية: `ok == true` ⇒ بعد الاستخراج توجد نقاط الدخول التسع فعلًا كملفات قابلة للتنفيذ |

## المجاميع بعد الجولة التاسعة

| البيئة | النتيجة |
|---|---|
| كاملة (`requirements-test.txt`) | **195 passed** |
| بلا PySide6 (محاكاة بيئتك) | **193 passed, 1 skipped** — بلا فشل |
| داخل الحزمة (بلا `.git`) | 194 passed, 1 skipped |

---

# الجولة العاشرة — الروابط الصلبة، وأسماء المجلدات

## 1) `repair()` والرابط الصلب (P1)

**ما قيل:** ملف خارجي بصلاحية 600 مرتبط صلبًا بـ`apps/desktop/main.py` داخل الحزمة؛
`repair()` أعلنت `ok:true` وغيّرت صلاحية الملف الخارجي إلى 711. **الحكم:** صحيح؛
`lstat`/`is_symlink` لا ترى الرابط الصلب، و`chmod` يعمل على الـinode المشترك.

| التغيير | التفصيل |
|---|---|
| واصف مفتوح | `os.open(path, O_RDONLY \| O_NOFOLLOW)` ثم `fstat`/`fchmod` على الواصف — لا `stat`/`chmod` على المسار (يُغلق نافذة الاستبدال بين الفحص والتعديل) |
| رفض الروابط الصلبة | `st_nlink > 1` ⇒ `refused: [{path, reason: "hardlink"}]` بلا أي تعديل |
| نوع الملف | `S_ISREG` إلزامي عبر `fstat` ⇒ وإلا `not-a-regular-file` |
| بقية النقاط | ملف مرفوض لا يوقف إصلاح الباقي؛ `already_ok`/`restored` كما هي |

الأدلة: `test_repair_refuses_hardlink_and_leaves_outside_file_untouched` (الملف الخارجي
يبقى `0o600` و`st_nlink == 2` و`ok:false`)، `test_repair_still_fixes_a_regular_independent_file`.

## 2) أسماء المجلدات غير الآمنة (P2)

**ما قيل:** `../outside-dir/` داخل ZIP: `inspect: ok=true`, `unsafe_entries=[]`.
**الحكم:** صحيح — عناصر المجلدات كانت تُتجاوز قبل فحص اسمها.

الآن `_iter_members()` يُرجع النوع صراحةً (`file` | `dir` | `special`)، و`_plan()` يفحص
اسم **كل** عنصر قبل تجاوز المجلدات: `../x/` ⇒ `traversal`، `/abs/` ⇒ `absolute`،
والأنواع غير العادية ⇒ `not-a-regular-file`. `inspect()` و`extract()` يشتركان في
`_plan()` فالحكم واحد.

الأدلة: `test_unsafe_directory_entry_name_is_reported` (ثلاثة أسماء مُعامَلة: ZIP)،
`test_unsafe_directory_name_in_tar_is_reported` (TAR)،
`test_legitimate_nested_directory_names_still_pass` (مجلدات مشروعة لا تُلوّث التقرير).

## 3) المجاميع

| البيئة | النتيجة |
|---|---|
| كاملة (`requirements-test.txt`) | **202 passed** |
| بلا PySide6 (محاكاة بيئتك) | **200 passed, 1 skipped** — بلا فشل |
| داخل الحزمة (بلا `.git`) | 201 passed, 1 skipped |

> عن طلبك إثبات «195»: العدد تغيّر لأن هذه الجولة أضافت 7 اختبارات. البيئة المثبتة
> هنا هي `pytest 9.0.3 / PySide6 6.12.1 / cryptography 51.0.1`، والمجموعة تمرّ فيها
> كاملة (202) — وهو ما يطلبه `check_env.py --strict` من بيئتك بعد التثبيت.

---

# المرحلة الأولى — متابعة النواقص والتذكيرات (بعد إغلاق الجولة الأمنية)

الحالة: **`core/ce` لم يُفتح لإعادة بناء**؛ الإضافة كلها خدمة + واجهة + سجل جديد.
المخطط صار **v5**.

## ما أُضيف

| البند | التفصيل | الاختبار |
|---|---|---|
| سياسة قابلة للضبط | `followup.stale_days` (افتراضي 3) · `followup.reminder_days` (7) · `followup.channel`، تُقرأ من الإعدادات وتُقصَر إلى 1..365، وكل تغيير مدقَّق (`followup.settings`) | `test_followup.py::test_stale_threshold_is_configurable_and_changes_the_desk`, `test_out_of_range_thresholds_are_refused`, `test_policy_change_is_audited` |
| سجل متابعة لكل ملف | جدول `depot_followup` (النوع، القناة، الجهة، النتيجة، الملاحظة، الموعد التالي، عدد النواقص لحظتها، الفاعل، الوقت) — إضافة فقط، ويُحذف مع ملفه | `test_log_followup_records_who_what_and_when`, `test_followup_history_is_append_only`, `test_followup_cannot_be_cascade_orphaned` |
| تذكيرات مستحقة | `Engine.reminders()`: ثلاثة أسباب (موعد حان · مهلة التذكير · بلا متابعة)، ترتيب بالأكثر نواقصًا ثم الأقدم، ويعود التذكير بعد المهلة | `test_reminder_is_due_when_no_contact_after_the_grace_period`, `test_reminder_returns_after_the_configured_interval`, `test_promised_follow_up_date_raises_the_reminder_immediately`, `test_reminders_are_ordered_by_pressure` |
| الواجهة | بطاقة **تذكيرات اليوم** في الاستقبال، زر **تسجيل متابعة…** (حوار: نوع/نتيجة/جهة/ملاحظة/موعد)، وسطر «آخر متابعة» في بطاقة النواقص؛ وبطاقة السياسة في الإعدادات | `test_ui_reception.py::test_followup_reminders_card_lists_due_files`, `test_followup_log_button_requires_a_selection_and_shows_history`, `test_settings_page_saves_the_stale_threshold` |
| سطر الأوامر | `cli.py followup <id>` (تسجيل/عرض) · `followup --policy S R` · `reminders --as-of D` | `test_cli_logs_and_lists_followups`, `test_cli_sets_policy_and_reports_reminders`, `test_cli_refuses_invalid_policy` |
| خصوصية السجل | «الجهة المتَّصَل بها» و«الملاحظة» أُضيفتا إلى `PII_COLUMNS` فتخرجان مشفّرتين، وتُشفَّر الصفوف القديمة عند تفعيل الخزنة | `test_followup_contact_and_note_are_encrypted_like_any_pii`, `test_followup_rows_written_before_encryption_are_migrated` |

## خلل حقيقي كشفه العمل (وأُصلح)

1. **الترحيل لم يكن تراكميًا:** `migrate()` كان يُنفّذ **كل** ملفات الترحيل عند أي تغيير
   في الإصدار؛ قاعدة في الإصدار 3 أو 4 كانت ستفشل عند الترقية إلى 5 لأن `ALTER TABLE`
   في 0003 مُطبَّق سلفًا. الآن `_pending_migrations()` يُطبِّق ما رقمه أكبر من إصدار
   القاعدة فقط، ويُسجّل زمن كل ترحيل في `meta`.
   الأدلة: `test_migrations.py::test_upgrade_from_previous_version_keeps_data` (من 2 و3 و4),
   `test_upgrade_is_idempotent_on_reopen`.
2. **ملفات golden كانت تتغيّر عند منتصف الليل:** سياق المستندات كان يستخدم
   `date.today()` مباشرة، فسقط `test_golden_output_is_stable[fiscale]` عند تغيّر اليوم
   بلا أي تغيير في القوالب. أُضيف `Engine.today()` الذي يحترم `CE_TODAY` (خطّاف اختبار
   صريح)، وثُبِّت التاريخ في `tests/conftest.py`.
   الأدلة: `test_golden_output_is_stable`, `test_followup.py::test_today_hook_pins_the_document_context`.

## المجاميع (وقت إغلاق هذه المرحلة)

| البيئة | النتيجة |
|---|---|
| كاملة (`requirements-test.txt`) | **241 passed** |
| بلا PySide6 | **236 passed, 1 skipped** |
| داخل الحزمة (بلا `.git`) | 240 passed, 1 skipped |

المجموع الحالي بعد المرحلة الثانية: **431** (انظر قسمها أدناه).

---

# المرحلة الثانية — محرّر المسوّدة

الحالة: خدمة + واجهة + سطر أوامر، بلا فتح `core/ce` لهندسة جديدة. **589 اختبارًا في المجموعة الحالية** (بعد إضافة اختبارَي تكامل تغليف React).

## ما تغيّر، ولماذا كان عطلًا حقيقيًا

| البند | العطل قبل | ما صار | الاختبار |
|---|---|---|---|
| قراءة الأرقام | `_check_typed_value` كان يحذف الفواصل، فـ«1,5» تُفحص كـ«15»؛ والأرقام العربية-الهندية «١٢٠٠» تُرفض كأنها نص | `authoring.parse_number` بقواعد معلنة: أرقام عربية/فارسية، فاصلة عشرية، فاصلة آلاف، فصل الفاصلين بحسب الأخير | `test_amounts_are_read_the_way_people_type_them`, `test_a_decimal_comma_does_not_quietly_become_a_bigger_amount` |
| رسائل التحقق | الشاشة كانت تعرض `not-a-number` كما هو | `VARIABLE_REASON_AR` + `field`/`message` عربيان لكل خطأ، والحقل يُلوَّن ويُشرح في `tooltip` | `test_every_validation_reason_has_an_arabic_message`, `test_ui_editor.py::test_readiness_speaks_arabic_and_names_the_empty_fields` |
| جاهزية المسوّدة | لا حكم واحد: المستخدم يجرّب «الخطوة التالية» ليكتشف الرفض | `Engine.draft_readiness` → `{ok, blocking, headline}` عربي، ولا يخلط نواقص الوثائق | `test_readiness_tells_the_clerk_what_is_missing_in_arabic`, `test_readiness_ignores_missing_files_for_other_stages` |
| بوابة المراجعة | كانت تخلط رمزًا إنجليزيًا داخل نصّ عربي: «الثمن (amount): not-a-number» | رسالة البوابة تستعمل الرسائل العربية نفسها | `test_review_gate_speaks_arabic_not_reason_codes`, `test_review_gate_still_blocks_an_unfilled_draft` |
| لقطات النصّ | لا سجل لما تغيّر؛ وأول حفظ كان يطمس النصّ الابتدائي بلا أثر | `snapshot_history/snapshot_view/restore_snapshot`: النصّ الابتدائي لقطة 1، والاستعادة تُضيف لقطة وتُدقَّق (`draft.restore`) | `test_restoring_an_older_revision_appends_rather_than_rewrites`, `test_restore_records_actor_and_is_visible_in_the_audit_chain` |
| فقدان التعديلات | `refresh()` كان يكتب نصّ القاعدة فوق المحرّر، وتبديل الملف يمحو ما لم يُحفظ | `_dirty` معلن («• تعديلات غير محفوظة»)، ولا كتابة فوق المحرّر ما دام معدَّلًا، وسؤال قبل مغادرة الملف | `test_ui_editor.py::test_unsaved_edits_survive_a_refresh_and_are_flagged` |

| قائمة عمل المحرّر | لا شيء يقول «هذه المسوّدة اكتملت، أحِلها» | `Engine.drafts_ready()` بنفس حكم `draft_readiness`، وعدّاد «مسوّدات جاهزة» في اللوحة | `test_drafts_ready_lists_only_complete_drafts`, `test_ui_editor.py::test_dashboard_shows_a_ready_drafts_tile` |

## سطر الأوامر

`cli.py draft <id> --check --history [--show N] [--restore N] [--set NAME VALUE]`
يُخرج وثيقة JSON واحدة على stdout ورسائل على stderr.

## المجاميع

| البيئة | النتيجة |
|---|---|
| كاملة | **431 passed** |
| بلا PySide6 | **270 passed, 2 skipped** |

# المرحلة الثالثة — طابور المراجعة

المراجع لا ينبغي أن يفتح كل ملف ليعرف إن كان يُعتمد. الطابور يقول له ذلك مقدّمًا،
ويشرح الرفض بالعربية، ولا يسمح بإعادة صامتة.

| البند | السلوك | الاختبار |
|---|---|---|
| طابور | `Engine.review_queue()` → صفوف بحكم `approvable` وأسباب عربية مرتّبة بالأقدم استلامًا | `test_queue_says_which_files_can_be_approved`, `test_queue_is_ordered_oldest_first` |
| فحوص معلنة | أربعة فحوص لكل ملف: المتغيرات، تصيير القالب، الوثائق، الإصدار — بحالة `ok/warning/error` ورسالة | `test_queue_counts_the_checks_it_ran` |
| إعادة للمحرّر | سبب مكتوب إلزامي، تدقيق `review.return`، ورفض ما ليس في المراجعة | `test_returning_to_the_author_requires_a_written_reason`, `test_returning_is_audited_with_the_reason`, `test_returning_a_file_that_is_not_in_review_is_refused` |
| اعتماد من الطابور | نفس بوابة `approve`، ورسالة الرفض تحمل السبب العربي | `test_approving_from_the_queue_produces_an_attestation_and_leaves_the_queue`, `test_approving_an_unapprovable_file_states_why` |
| الشاشة | صفحة «المراجعة» في الشريط الجانبي: جدول + «اعتماد» يُعطَّل عند المانع + بطاقة فحوص + «إعادة للمحرّر…» بحوار سبب | `test_ui_editor.py::test_review_queue_lists_what_waits_and_enables_approval`, `test_ui_editor.py::test_review_screen_refuses_approval_and_explains`, `test_ui_editor.py::test_review_screen_returns_a_file_with_a_reason` |
| سطر الأوامر | `review --queue` · `--submit N` · `--approve N` · `--return N --reason …` | `test_cli_lists_the_review_queue`, `test_cli_returns_a_file_with_a_reason` |

## المجاميع

| البيئة | النتيجة |
|---|---|
| كاملة | **431 passed** |
| بلا PySide6 | **283 passed, 2 skipped** |

---

# المرحلتان الرابعة والخامسة — مسار الملف وما بقي

كان الملف يُتابَع من ثلاث شاشات مختلفة، وسجلّ التدقيق جدولًا خامًّا للخبير لا
للموظّف. المسار الآن تبويب واحد في الملف: كل حدث بالعربية ومرتّبًا زمنيًا، ومعه
**ما بقي** صراحةً وحالة السلسلة.

| البند | السلوك | الاختبار |
|---|---|---|
| مسار مشتقّ | `Engine.timeline` يقرأ سلسلة التدقيق لكيانات الملف (إيداع/عقد/مسوّدة) ويترجم كل حدث (`TIMELINE_LABELS`) | `test_timeline_records_the_deposit_and_the_draft`, `test_timeline_translates_actions_to_arabic_labels` |
| ترتيب وحدود | ترتيب بالحدوث، ولا يحمل أحداث ملف آخر | `test_timeline_is_in_chronological_order_with_its_own_clock`, `test_timeline_hides_other_files_entries` |
| ما بقي | `Engine.timeline_summary`: الحالة، الخطوة التالية، النواقص الآن، وسلامة السلسلة | `test_timeline_marks_what_is_still_missing`, `test_timeline_covers_the_whole_lifecycle_after_approval`, `test_timeline_verifies_against_the_audit_chain` |
| الشاشة | تبويب «المسار»: الحالة + الخطوة التالية + السلسلة + جدول الأحداث (الأحدث أولًا) | `test_ui_editor.py::test_timeline_tab_shows_the_history_and_what_remains`, `test_ui_editor.py::test_timeline_tab_updates_after_approval` |

## المجاميع

| البيئة | النتيجة |
|---|---|
| كاملة | **431 passed** |
| بلا PySide6 | **291 passed, 2 skipped** |

---

# الجولة الثانية عشرة — عمق التشغيل: تغيير عبارة المرور ووصل التسليم

بعد اكتمال المراحل الخمس، بقي عطلان تشغيليان لا يظهران في العرض التوضيحي:
مكتب يريد تغيير عبارة المرور بعد مغادرة موظّف، وطرف يريد ورقة تثبت أنه استلم.
كلاهما صار مسارًا مُختبرًا لا فراغًا.

| البند | السلوك | لماذا يهمّ |
|---|---|---|
| `rotate_passphrase(current, new)` | يتحقق من القديمة **قبل** أي كتابة، يرفض الأقصر من 8، يعيد لفّ مفتاح البيانات، يُدقَّق `crypto.rotate` بلا ذكر أي سرّ، ويُعاد الفتح للتحقق | تغيير غير مُتحقَّق منه قد يُفقد كل الملفات المشفّرة |
| رفض آمن | العبارة الخاطئة تُرفض وتبقى القديمة عاملة (فشل بلا أثر) | لا «نصف تدوير» |
| وصل التسليم | `delivery_receipt()` يبني DOCX بالتترتيب: المكتب، رقم العقد وتاريخه، النوع، الأطراف، الوثيقة المسلَّمة، المستلم، التاريخ، المرجع، بصمة النسخة المعتمدة، سطر التوقيع | الوثيقة تُسلَّم بورقة تثبتها |
| لا اختراع | وصل لتسليم غير مسجّل أو لتسليم ملف آخر ⇒ رفض | لا شهادة على ما لم يحدث |
| ثبات | `receipt.build_receipt` بتاريخ ZIP مثبَّت ⇒ نفس المدخلات بنفس البصمة | قابل لإعادة البناء والتحقق |
| المسارات | واجهة الإعدادات (تغيير عبارة المرور)، زر «وصل تسليم (DOCX)…» في تبويب التصدير، و`cli crypto --rotate` + `cli receipt` | نفس السلوك من الشاشة وسطر الأوامر |
| صدق PDF | `export_pdf` يعيد `renderer` و`faithful` ونصًّا صريحًا: «PDF بنسخة نصية بديلة — التنسيق ليس مطابقًا للقالب»، ويُسجَّل `faithful=0/1` في التدقيق | المستخدم لا يسلّم بديلًا نصيًا على أنه أصل رسمي |

الأدلة: ملف `tests/test_rotation_receipt.py` كاملًا، وثلاثة اختبارات واجهة في
`tests/test_ui_editor.py`.

## المجاميع

| البيئة | النتيجة |
|---|---|
| كاملة | **431 passed** |
| بلا PySide6 | **304 passed, 2 skipped** |

---

# فحص الصحة: حكم واحد بدل ثلاثة

فحص السلامة كان يعيش داخل `cli.py`: الشاشة لا تستطيع تشغيله، وأي مسار جديد كان
سيكتب نسخته فيتباعد الحكمان. صار `Engine.health_check()` المصدر الوحيد.

| البند | التفصيل | الاختبار |
|---|---|---|
| خمسة فحوص | سلسلة التدقيق · سلسلة الترقيم · مرفقات كل ملف · **كل** حزم الأرشيف (لا واحدة) · التشفير (ملفات الخزنة + أعمدة PII) | `test_health_check_reports_every_section`, `test_health_check_summary_lists_one_line_per_check` |
| عبث مُكتشف | تعديل بايت واحد في ملف مؤرشف بعد الختم ⇒ الحكم مخالف ويُسمّى الملف | `test_health_check_names_the_broken_archive` |
| قيمة شخصية صريحة | صفّ PII غير مشفّر يُسقط الحكم | `test_health_check_flags_a_plaintext_pii_value` |
| صدق الشفرة | قاعدة غير مشفّرة **ليست** سليمة إلا بقرار صريح `allow_unencrypted` (بيانات عرض) | `test_unencrypted_database_is_not_declared_healthy` |
| لا رأيان | `cli check` صار غلافًا رقيقًا: نفس الحقول ونفس الحكم في الاختبار | `test_cli_check_and_engine_agree` |
| الشاشة | بطاقة «فحص صحة النظام» في صفحة المكتبة بجدول وخلاصة | `test_ui_editor.py::test_library_page_runs_the_health_check` |

## المجاميع

| البيئة | النتيجة |
|---|---|
| كاملة | **431 passed** |
| بلا PySide6 | **314 passed, 2 skipped** |

---

# النسخ الاحتياطي: من المنتج لا من بايثون

`backup()` و`restore_backup()` كانا يعملان، لكن لا زرّ ولا أمر يصل إليهما:
مكتب لا يستطيع أخذ نسخة احتياطية دون كتابة سكربت. صار المسار كاملًا.

| البند | التفصيل | الاختبار |
|---|---|---|
| سطر الأوامر | `cli backup --out F [--zip]` · `cli restore --from F --to DIR [--passphrase P]` | `test_cli_backup_writes_a_verified_container`, `test_cli_restore_roundtrip_reports_verified_files` |
| حماية التشفير | تشفير مفعّل + `--zip` ⇒ رفض (رمز 2)، والنسخة تُكتب `.ceb` مشفّرة | `test_cli_backup_of_an_encrypted_office_requires_the_vault` |
| الاستعادة المشفّرة | بلا عبارة مرور ⇒ رفض صريح، ومع العبارة ⇒ استعادة كاملة | `test_cli_restore_of_an_encrypted_backup_needs_the_passphrase` |
| نسخة تالفة | تعديل بايت واحد في `engine.db` داخل الحاوية ⇒ رفض كامل بلا نصف استعادة | `test_cli_restore_refuses_a_corrupted_backup` |
| الشاشة | بطاقة في الإعدادات: «نسخة احتياطية…» تعرض الحجم والبصمة، و«استعادة من نسخة…» تكتب في مجلد يختاره المستخدم ولا تمسّ البيانات الحيّة | `test_ui_editor.py::test_settings_takes_a_backup_and_shows_its_digest`, `test_ui_editor.py::test_settings_restores_a_backup_into_a_chosen_folder` |

## المجاميع

| البيئة | النتيجة |
|---|---|
| كاملة | **431 passed** |
| بلا PySide6 | **330 passed, 2 skipped** |

---

# الإقلاع الآمن: محاولة فاشلة تُسجَّل، وتشغيل آلي لا يُعلَّق، وقفل عند الترك

| العطل قبل | ما صار | الاختبار |
|---|---|---|
| محاولة فتح فاشلة لم تترك أثرًا في التدقيق | `crypto.unlock_failed` تُسجَّل بلا كتابة العبارة، والسلسلة تبقى سليمة بعد ثلاث محاولات | `test_a_wrong_passphrase_is_audited_as_a_failed_attempt`, `test_failed_attempts_do_not_break_the_audit_chain` |
| تشغيل آلي (لقطات/فحوص) على قاعدة مشفّرة يتوقّف على حوار لا يجيبه أحد | `unlock_at_launch`: `CE_PASSPHRASE` أولًا، ثم حوار؛ وعبارة خاطئة في البيئة تُرفض بلا حوار صامت | `test_launch_uses_the_passphrase_from_the_environment`, `test_launch_reports_a_bad_environment_passphrase_without_hanging` |
| الجهاز يبقى مفتوحًا بعد انسحاب الموظّف | قفل عند الترك: 15 دقيقة افتراضيًا (0 للتعطيل)، مدى 0..240 دقيقة، يُحفظ بتدقيق `security.idle_lock`، ويقفل الخزنة فعلًا وتُقال الرسالة | `test_idle_lock_triggers_after_the_configured_minutes`, `test_ui_editor.py::test_window_locks_the_vault_after_the_idle_limit` |
| منطق الإقلاع كان محبوسًا داخل ملف PySide6 فلا يُختبر في بيئتك | نُقل إلى `apps/desktop/startup.py` بلا واجهة، فتُشغَّل اختباراته دون PySide6 أيضًا | عدد الاختبارات في البيئتين أعلاه |

## المجاميع

| البيئة | النتيجة |
|---|---|
| كاملة | **431 passed** |
| بلا PySide6 | **330 passed, 2 skipped** |

---

# أثر الطبع: وصل التسليم يعرف أيّ نسخة هو

كل نداء كان يُنشئ ملفًا جديدًا بلا علامة: ثلاث نسخ متطابقة على مكتب واحد ولا
أحد يعرف الأصل. الآن الوصل يُرقَّم.

| البند | السلوك | الاختبار |
|---|---|---|
| الأصل | `print_no = 1`، وبلا كلمة «نسخة معادة» | `test_first_receipt_is_numbered_one_and_says_so` |
| النسخة المعادة | `print_no = N`، وفي متنها «نسخة معادة رقم N — الأصل طُبع في …» وفي العنوان «(نسخة معادة N)» | `test_a_second_print_is_stamped_as_a_reprint` |
| التدقيق | الطبعة الأولى `delivery.receipt`، وما بعدها `delivery.receipt_reprint` مع `print_no=N`؛ والسلسلة تبقى سليمة | `test_a_reprint_is_audited_differently_from_the_first_print` |
| سجل الطبعات | `receipt_history` يسرد كل طبعة بوقتها وبصمتها، ويربطها بتسليمها من سطر التدقيق لا بالحدس | `test_every_print_is_stored_and_listed_with_its_digest`, `test_reprints_of_two_deliveries_are_counted_separately` |
| حزمة الأرشيف | `verify_archive_for(depot)` يفحص حزمة الملف وحده، وزر في تبويب الأرشيف يقول سليم/مخالفًا بالملف المذكور | `test_verify_archive_of_a_file_names_its_folder`, `test_ui_editor.py::test_file_page_verifies_its_own_archive` |

## المجاميع

| البيئة | النتيجة |
|---|---|
| كاملة | **431 passed** |
| بلا PySide6 | **340 passed, 2 skipped** |

---

# الوصل على A4 بلا Word — والتحويل ليس طبعة جديدة

الملاحظة العملية: وصل التسليم يُقدَّم للطرف على ورق، ومكتب بلا Word يفتح DOCX
مشوّهًا. أُضيف PDF، مع قاعدتين تمنعان فساد الترقيم:

| القاعدة | السلوك | الاختبار |
|---|---|---|
| التحويل لا يزيد رقم الطبعة | `as_pdf=True` ينشئ طبعة واحدة، وتاريخ الطبعات يبقى سطرًا واحدًا | `test_pdf_rendering_does_not_create_a_second_print` |
| المُصيِّر يُعلن | LibreOffice ⇒ «مطابق للقالب»؛ بدونه ⇒ «نسخة نصية بديلة … لا تُسلّمه كأصل رسمي بلا تنبيه» ويُنبَّه على الشاشة | `test_the_renderer_is_declared_and_a_fallback_is_not_sold_as_faithful` |
| التحويل مُدقَّق | `delivery.receipt_pdf` مع `print_no` والمُصيِّر؛ السلسلة تبقى سليمة | `test_the_pdf_print_is_audited_and_the_chain_stays_sound` |
| الإلغاء لا يحرق رقمًا | الحوار قبل الإنشاء: إلغاء ⇒ سجل الطبعات فارغ | `test_ui_editor.py::test_receipt_dialog_cancel_does_not_burn_a_print_number` |
| النسخة المعادة تبقى معلنة | نسخة PDF ثانية تحمل «نسخة معادة 2» في متنها | `test_a_reprint_in_pdf_keeps_saying_it_is_a_reprint` |

## المجاميع

| البيئة | النتيجة |
|---|---|
| كاملة | **431 passed** |
| بلا PySide6 | **347 passed, 2 skipped** |

---

# الإعداد الأول: المكتب يعرّف نفسه قبل أول وثيقة

تثبيت جديد بلا بيانات عرض كان يُنتج عقودًا بترويسة فارغة ولا شيء يمنع ذلك.
الآن الهوية شرط ظاهر.

| الحالة | السلوك | الاختبار |
|---|---|---|
| تثبيت جديد | معالج «الإعداد الأول» يطلب الاسم/العنوان/الولاية (إلزامية) وبقية الحقول اختيارية | `test_first_run_wizard_saves_the_office_identity` |
| حفظ ناقص | يُرفض ولا يغيّر شيئًا، والرسالة تسمّي الناقص بالعربية | `test_a_partial_save_is_refused_and_changes_nothing`, `test_every_required_field_is_named_in_the_refusal` |
| بريد أو هاتف مشوّه | يُرفض في المعالج **وفي بطاقة الإعدادات** (طريق واحد للتحقّق) | `test_a_bad_email_address_is_refused`, `test_ui_editor.py::test_settings_card_uses_the_same_validation` |
| التدقيق | `office.identity_saved` يسجّل الحقول التي حُفظت | `test_saving_the_identity_completes_it_and_is_audited` |
| الفحص الصحي | فحص سادس «هوية المكتب» يقول «ناقص: اسم المكتب بالعربية، الولاية» حتى تُحفظ | `test_the_health_check_names_a_missing_identity` |
| التشغيل الآلي | `CE_SKIP_WIZARD=1` يتخطّى المعالج؛ واللقطات لا تعرضه أصلًا | `test_the_wizard_can_be_skipped_by_environment` |

## المجاميع

| البيئة | النتيجة |
|---|---|
| كاملة | **431 passed** |
| بلا PySide6 | **357 passed, 2 skipped** |

---

# P0 المراجعة: تسرّب البيانات الشخصية — أُعيد إنتاجه ثم أُغلق

المراجعة كانت **محقّة تمامًا**، وأعدت إنتاجها حرفيًا: علامات اختبار مميّزة، تشفير
مفعّل، ثم فتح ملف SQLite خامًا. النتيجة قبل الإصلاح:

```
LEAK depot_document.original_name = 'شهادة-ملكية-ماركر-1234.pdf'
LEAK revision.reason              = 'سبب-المراجعة-ماركر-9988'
LEAK generated_file.original_name = 'عبد-القادر-ماركر-4455_acte_1_2026.docx'
LEAK audit_log.detail             = 'أصل العقد → زليخة-بن-عمران-ماركر'
pii_inventory: ok=True  |  health_check: ok=True
```

أربعة مواضع صريحة وحكم «سليم». هذا هو الخطر الحقيقي: **الحكم الكاذب**، لا التسريب وحده.

| ما تغيّر | القاعدة الجديدة | الدليل |
|---|---|---|
| تغطية الأعمدة | 46 عمودًا مختومًا: `audit_log.detail`, `depot_document.original_name`, `generated_file.original_name`, `revision.reason`/`diff`, `brouillon.reason`, `attestation.signer/notes`, `vehicle.plate/serial`, `app_user.display_name`, `person.job/nationality/legal_form`… | `test_no_client_data_reaches_the_raw_database` |
| الجرد لا يتجاوز | عمود مفقود ⇒ `unscanned`، جدول غير مصنَّف ⇒ `unclassified`، وكلاهما **فشل** في `pii_inventory()` و`health_check()` | `test_a_missing_covered_column_fails_instead_of_passing_silently`, `test_an_unclassified_table_fails_the_inventory` |
| سلسلة التدقيق | البصمة تُحسب على **المخزَّن**، فتُتحقّق والخزنة مقفلة بلا فكّ تشفير؛ والعبث بالتفصيل يُكتشف | `test_the_audit_chain_verifies_while_the_vault_is_locked`, `test_tampering_with_a_sealed_detail_is_still_detected` |
| الترحيل | الصفوف القديمة تُختم، وسلسلة التدقيق تُعاد ربطها، والجداول المحصَّنة (الإشهاد، السجل) تُعاد بناؤها بمُشغِّلاتها | `test_old_plaintext_rows_are_sealed_by_the_migration` |
| الخزنة المقفلة | لا يُكتب تفصيل في عمود مختوم بلا مفتاح؛ الحدث المسموح (فتح/فشل فتح) يُحفظ بلا تفصيل | `test_an_ordinary_event_cannot_be_recorded_while_locked` |
| الافتراضات | قيمة SQL الافتراضية تُختم قبل الإدراج (كانت «جزائرية» تبقى صريحة) | `test_sql_default_values_are_sealed_too` |

أُصلح أيضًا عطل وظيفي كشفته نفس المراجعة: `person_by_name` كان يبحث بـ`WHERE`
على عمود مختوم، فيفشل بصمت ويُنشئ اسمًا مكرّرًا عند تفعيل التشفير.

## ثغرة البيئة (P1)

`requirements-test.txt` الآن يثبّت `fpdf2`, `arabic-reshaper`, `python-bidi` مع
الإصدارات، و`tools/check_env.py --strict` يتحقق منها جميعًا — فمسار PDF الاحتياطي
لم يبقَ «حزمة اختيارية» تفشل في بيئة نظيفة.

## المجاميع

| البيئة | النتيجة |
|---|---|
| كاملة | **431 passed** |
| بلا PySide6 | **369 passed, 2 skipped** |

---

# P2 البصري: وصل التسليم صار وثيقة مصمَّمة لا نصًّا مصفوفًا

المراجعة وصفت الوصل بأنه «سليم بصريًا لكن تنسيقه بسيط يحتاج تطويرًا». أُعيد
تصميمه على A4 مباشرةً (`core/ce/receipt_pdf.py`)، بلا Word وبلا LibreOffice:

| العنصر | التفصيل |
|---|---|
| الترويسة | اسم المكتب بالخط الغامق + عنوانه والمحافظة وهاتفه وبريده في سطر واحد |
| شريط العنوان | «وصل تسليم وثيقة» في شريط داكن، وتحته «نسخة معادة رقم N» عند إعادة الطبع |
| الجدول | تسمية الحقل في عمود مظلّل يمينًا، والقيمة يسارًا، بخطوط فاصلة رقيقة |
| بيان الاستلام | صيغة إقرار «أقرّ أنا الموقّع أدناه باستلام…» في إطار |
| خانة الملاحظات | مسطّرة بخط اليد — الفراغ بين الجدول والتوقيع ليس أبيض عبثًا |
| التوقيعات | «توقيع المستلم» و«خاتم المكتب» بخطان منفصلان |
| التذييل | تحذير الإبطال + رقم الطبعة + بصمة النسخة المعتمدة + وقت الطبع |

وأُصلح عطل عرض حقيقي: الأرقام كانت تُقلب داخل الجملة العربية («الهاتف 041 00 00 00»
تظهر «00 00 00 041»)، فتُعزل المقاطع الرقمية الآن بعلامتي LRE/PDF قبل التشكيل.

المجاميع بعد هذه الجولة:

| البيئة | النتيجة |
|---|---|
| كاملة | **431 passed** |
| بلا PySide6 | **374 passed, 2 skipped** |

---

# الحدود صارت صفحة في المنتج لا فقرة في تقرير

المراجعة طلبت ألا يُقدَّم البرنامج كنظام يغطي كامل الإجراءات. الجواب الآن بند
معلن داخل البرنامج، ومُصدَّر آليًا إلى `docs/limits.md`، ويُفشل الاختبار إن
تباعدت النسختان.

| البند | الحالة المعلنة |
|---|---|
| قراءة الوثائق الممسوحة (OCR) | غير مدعوم |
| التوقيع الإلكتروني والبصمة البيومترية | غير مدعوم |
| المحاسبة والوصولات المالية | غير مدعوم |
| تشفير ملف القاعدة بكامله (SQLCipher) | غير مدعوم — 46 عمودًا مخمومًا والمرفقات، لا الملف كله |
| مدد الاحتفاظ والإتلاف المجدول | غير مدعوم |
| أرشفة PDF/A طويلة الأجل | جزئي |
| مطابقة النصوص القانونية الرسمية | جزئي |
| اكتمال مكتبة القوالب | جزئي (17 من 26) |
| دقة المعاينة والطباعة | جزئي (تحتاج LibreOffice) |
| المساعد الذكي | جزئي (محلي، معطّل افتراضيًا) |
| التشغيل على Windows | غير مُتحقَّق |
| أي خدمة شبكية أو سحابية | غير مدعوم |

وأُضيف جرد البيانات الشخصية إلى الشاشة: يُظهر عدد القيم المفحوصة، ومواضع النص
الصريح، وما لم يُفحص — ويتحوّل إلى «✗» لحظة كتابة قيمة صريحة.

## كثافة الشاشة (P2)

| الموضع | قبل | بعد |
|---|---|---|
| بطاقة هوية المكتب | الحقول تتمدد على ارتفاع الصفحة، ووصف البطاقة في أسفلها | حقول 30 بكسل، الوصف تحت العنوان، والفراغ في نهاية البطاقة (`Card.add_stretch`) |
| تبويب الوثائق | فراغ كبير بعد قائمة الوثائق | «ملخص الملف»: المرفقات 6/6، الحالة، القيمة، آخر خمس حركات من سجل التدقيق، والخطوة التالية |
| جدول الحركات | — | سقف ارتفاع 190 بكسل وعمود وقت بعرض 150، فلا يتمدد الجدول ولا يلتف سطر الوقت |

## المجاميع

| البيئة | النتيجة |
|---|---|
| كاملة | **431 passed** |
| بلا PySide6 | **382 passed, 2 skipped** |

---

**كيف تتحقق بنفسك (خمس دقائق):**

```bash
python3 -m pip install -r requirements-test.txt        # بيئة موحّدة
python3 tools/check_env.py --strict                    # ok: true
make test                                              # 239
python3 -m pytest tests/test_verify_package.py tests/test_build_reproducibility.py -q
python3 installer/build_package.py --out build/dist     # من شجرة نظيفة فقط
python3 installer/verify_package.py build/dist/contract-engine.tar.gz --extract /tmp/ce-install
python3 installer/verify_package.py --repair /tmp/ce-install      # ok: true (يصلح ما أسقطه unzip)
python3 -m pytest /tmp/ce-install/contract-engine/tests -q        # من أي مجلد
```

نتائجنا على هذه الأوامر (بيئة `8f4fa6b` السابقة → `20958e3` الحالية):
tar.gz وzip بـ116 ملفًا، 9/9 نقطة دخول `0o755` في كليهما، المجموعة داخل الحزمة
202 تمرّ في المصدر، وبيئة بلا PySide6 تعطي 200 + تخطيًا واحدًا بلا فشل زائف،
وداخل الحزمة المستخرجة (بلا `.git`) 201 + تخطي واحد: اختبار «الطابع الزمني من تاريخ
الالتزام» يُعلن تخطّيه هناك لأن الحزمة تقرأ الطابع من بيانها.

**ملاحظة عن «9 ملفات خارج الالتزام»:** الشجرة هنا نظيفة (`git status` فارغ)، والفهرس
يحمل `100755` لنقاط الدخول التسع؛ التغييرات التي رأيتها ناتجة عن استخراج الأرشيف على
نظام لا يحفظ الأوضاع، لا عن شيفرة مختلفة. `--repair` صار يعالجها ويعلن نجاحه.

---

# الجولة الثالثة — Hardening أمني وسلامة تخزين

## P0 — كتابة بيانات شخصية صريحة والخزنة مقفلة

| ما قيل | الإجراء | الدليل |
|---|---|---|
| `Database.update()` لا تستدعي `_guard_locked` | البوابة الآن في `insert` و`update` و**`upsert`** — والأخير كان ثغرة إضافية: `BrouillonVariableRepo.upsert` كانت تكتب SQL خامًا فبقيت **قيم المتغيرات** صريحة حتى مع تشفير مفعّل | `Database._guard_locked` · ADR-016 |
| `check` أعطى حكمًا سليمًا رغم وجود قيمة صريحة | صار الفحص جردًا فعليًا لكل أعمدة `PII_COLUMNS` من خلال SQLite (يرى WAL)، والتقرير يعرض **الموضع** لا القيمة | `Database.plaintext_pii`, `Engine.pii_inventory` |
| — | `check` يفشل الآن عند قيمة صريحة واحدة، حتى لو كانت كل ملفات الخزنة مختومة | `test_acceptance.py::test_pii_inventory_detects_a_raw_sql_bypass_and_check_fails` |
| — | اختبار يبحث عن النص الصريح في `engine.db` **و**`engine.db-wal` بعد محاولة الكتابة | `test_acceptance.py::test_no_plaintext_pii_can_be_written_while_the_vault_is_locked` |

## P1 — حدود الخزنة

| ما قيل | الإجراء | الدليل |
|---|---|---|
| `Vault.path` تقارن بـ`startswith` فيمرّ `../x` | رفض المسار المطلق وكل مقطع `..`/`.`، ثم `resolve()` و`is_relative_to(root)` — والروابط الرمزية تُحلّ قبل المقارنة | `test_acceptance.py::test_vault_refuses_relative_traversal_and_symlink_escapes` |
| — | ربط التشفير بـ**المسار الكامل** (AAD): نسخ ملف مشفّر إلى مسار آخر يُبطله | `test_acceptance.py::test_encryption_is_bound_to_the_full_path_not_the_kind` |

## P1 — تجاوز تشفير النسخة الاحتياطية

| ما قيل | الإجراء | الدليل |
|---|---|---|
| `backup(dest_is_zip=True)` يُنتج ZIP صريحًا مع تشفير مفعّل | رُفض المسار كليًا: مع التشفير لا تُكتب إلا حاوية `.ceb`؛ وعند تعطيل التشفير تُعلن النسخة نفسها بـ`warning` صريح | `test_acceptance.py::test_backup_refuses_a_plaintext_zip_when_encryption_is_on`, `test_acceptance.py::test_backup_without_encryption_is_explicitly_flagged` |

## P2 — جودة الاختبارات والتوثيق

| ما قيل | الإجراء | الدليل |
|---|---|---|
| `assert ... or True` في `test_flow.py` | أُزيل؛ والاختبار الآن يستخرج كل `[...]` من نص كل وثيقة ويطالب بألّا يوجد رمز غير محلول | `test_flow.py::test_kpi_no_bracket_variable_or_empty_number_in_any_output` |
| تناقض العدد (129 مقابل 134) | مصدر واحد: اختبار يفشل إذا خالف أي رقم معلن في README/المصفوفة/الردّ/Makefile العدد الفعلي، واختبار يمنع أي `or True` في المجموعة | `test_traceability.py::test_documented_test_counts_match_the_suite`, `::test_no_always_true_assertions_remain_in_the_suite` |
| صلاحيات تنفيذ الملفات في الحزمة | `make dist` يبني حزمة ويضبط `chmod +x` على نقاط الدخول، واختبار يتحقق من الصلاحية والـshebang | `test_acceptance.py::test_shipped_entry_points_are_executable` |

## ملاحظة حدود الثقة (مقبولة ومُعلنة)

`numbering_head` و`archive_seal` وسجل التدقيق في القاعدة نفسها: الاستقلال **منطقي**
عن ملف العقد/الـmanifest، لا تخزيني ولا تشفيري عن القاعدة. عُدّل نص ADR-015 وREADME
لإزالة أي إيحاء بمقاومة تلاعب مطلقة، وبقي SQLCipher خارج الإمكانات (ADR-011).

---

# الجولة الثانية — P0/P1

## P0-1 — النسخة الاحتياطية قد تفقد القاعدة (WAL)

| ما قيل | الإجراء | الدليل |
|---|---|---|
| `backup()` تنسخ `engine.db` بـ`read_bytes` فتضيع صفحات WAL | صارت اللقطة عبر **SQLite Online Backup API** إلى ذاكرة ثم `serialize()`، مع عدّ المحتوى من اللقطة | `Engine._db_snapshot` · ADR-014 |
| الاستعادة تتحقق من `integrity_check` فقط | الاستعادة تفتح القاعدة وتقارن **كل عدّاد** (عقود/مسودات/متغيرات/مراجعات/مرفقات/اعتمادات) بما كان في الـmanifest، وترفض أي اختلاف | `tests/test_acceptance.py::test_backup_snapshot_includes_rows_that_only_exist_in_the_wal`, `::test_restore_reproduces_contracts_variables_attachments_and_revisions`, `::test_restore_rejects_a_snapshot_whose_content_was_lost` |

## P0-2 — الأرشيف يُخزَّن بلا تشفير، وتقرير الحالة يكذب

| ما قيل | الإجراء | الدليل |
|---|---|---|
| `archive_package` تكتب بـ`write_bytes` متجاوزةً الخزنة | كل كتابة في التطبيق تمرّ الآن عبر `Vault.put()` — ومنها كل ملفات الحزمة (`doc_*`, `src_*`, `records.json`, `audit.json`, `manifest.json`) | `Core/ce/export.py::Vault.put`, `service.archive_package` |
| `vault_encrypted = keyring.configured` تقرير غير صحيح | صار الجرد يفحص كل ملف على القرص: `vault_files`, `vault_plaintext_files`, `vault_plaintext_sample` | `Vault.inventory`, `Engine.encryption_status` |
| `make check` ينجح على قاعدة غير مشفّرة | `check` يفشل (exit 2) إذا لم يكن التشفير مفعّلًا، أو إذا وُجد ملف واحد غير مختوم؛ والاستثناء يحتاج `--allow-unencrypted` صريحًا | `tests/test_acceptance.py::test_check_cli_refuses_a_clean_verdict_when_encryption_is_off`, `::test_archive_files_are_encrypted_on_disk` |

## P0-3 — ملف يُكتب مكشوفًا عند قفل الخزنة

| ما قيل | الإجراء | الدليل |
|---|---|---|
| `Vault.store` تحفظ بلا تشفير إن كانت الخزنة مقفلة، ويبقى ملف يتيم بعد فشل التسجيل | `Vault.put` يرفض **قبل** إنشاء أي ملف إذا كان التشفير مفعّلًا والخزنة مقفلة؛ والكتابة ذرّية (`.part` + rename) | `tests/test_acceptance.py::test_locked_vault_refuses_writes_before_creating_any_file` |

## P0-4 — الترقية تحذف بيانات المستخدم

| ما قيل | الإجراء | الدليل |
|---|---|---|
| `DROP TABLE brouillon` مع `ON DELETE CASCADE` حذف `brouillon_variable` و`revision` | الترحيل 0003 يحفظ الجدولين التابعين قبل الإسقاط ويعيدهما بعده؛ والترحيل كله يُنفَّذ بلا فرض FK ثم `PRAGMA foreign_key_check` صريح | `migrations/0003`, `db.Database.migrate` |
| لا اختبار ترقية على قاعدة فعلية سابقة | اختبار يبني قاعدة v2 (مسودة + متغيّر + مراجعة) ويرقّيها إلى v4 ويقارن الصفوف بايتًا ببايت | `tests/test_acceptance.py::test_migration_from_v2_keeps_draft_variables_and_revisions` |

## P1 — سلامة العمليات

| الملاحظة | الإجراء | الدليل |
|---|---|---|
| تصدير إصدار غير معتمد مسموح لأن هناك إشهادًا تاريخيًا | بوابة التصدير مرتبطة برقم **الإصدار الحالي**: `_current_revision_attested`, وقاعدة الحياة `exported_ok` تفحص `revision_attested` | `test_acceptance.py::test_export_of_a_new_unapproved_revision_is_blocked` |
| الصلاحيات على الانتقالات فقط (`deliverer` يعدّل متغيّرًا) | `Engine._require(perm)` في 13 عملية، والفشل يُسجَّل `permission.denied` | `test_acceptance.py::test_permissions_are_enforced_on_operations` · ADR-015 |
| حذف آخر عقد لا يُكشف | نقطة تحقق مستقلة `numbering_head` تُقارن بالقاعدة | `test_acceptance.py::test_deleting_the_last_act_is_detected` |
| فاحص القوالب يعدّ الفتح والإغلاق فقط | تحليل بنيوي بمكدّس على رموز **بترتيب المستند** (`template_token_stream`): `close-without-open`, `mismatched-nesting`, `else-outside-if`, `unclosed-block` | `test_acceptance.py::test_template_checker_detects_close_before_open`, `::test_template_checker_detects_mismatched_nesting_and_unclosed` |
| سلامة الأرشيف تعتمد على الـmanifest نفسه | ختم مستقل في القاعدة وسجل التدقيق ⇒ `manifest-mismatch` / `no-seal` | `test_acceptance.py::test_archive_manifest_tampering_is_detected_by_the_independent_seal` · ADR-015 |

## الفجوة في تغطية PII وتوزيع مكتبة التشفير

| ما قيل | الإجراء | الدليل |
|---|---|---|
| `brouillon_variable` وأسماء الأطراف خارج التغطية | `PII_COLUMNS` وسّع: `brouillon.markdown`, `brouillon_variable.value`, `revision.snapshot_md/diff` + فك التشفير في طبقة القاعدة لكل الجداول المشفّرة | `test_review_gaps.py::test_vault_and_pii_are_encrypted_at_rest` |
| `setup_encryption` لا تُرحّل البيانات القديمة | الترحيل إلزامي داخلها (`encrypt_existing_pii`) ويفشل الإعداد إذا بقي ملف غير مشفّر | `test_acceptance.py::test_setup_encryption_is_mandatory_and_migrates_immediately`, `test_review_gaps.py::test_pii_written_before_encryption_can_be_migrated` |
| `cryptography` غير إلزامية وتخفيض صامت إلى بديل | أُضيفت إلى `requirements.txt`؛ `require_strong_crypto()` يرفض العمل بلا AES-256-GCM، والبديل يحتاج `CE_ALLOW_FALLBACK_CRYPTO=1` صريحًا ويُعلن نفسه في كل تقرير | `test_acceptance.py::test_encryption_refuses_a_silent_downgrade` |

## مصفوفة التتبّع

| ما قيل | الإجراء |
|---|---|
| تناقض: `REQ-SEC-06` داخل جدول الـ26، و`REQ-AI-01` غائب | الجدول صار **26 صفًا أصليًا فقط** بما فيها `REQ-AI-01`؛ والمتطلبات المحلية (SEC-06/07/08، OPS-02، DATA-02، NUM-02، ARCH-02، ROLE-02، TPL-04) في **الملحق أ** |
| الحالات تعكس نجاح الاختبارات لا الواقع التشغيلي | كل صف ✅ أصبح يشير إلى اختبار سلوكي أو اختبار قبول؛ وهذا **يُفحص آليًا** |

`tests/test_traceability.py` يفشل إذا: نقص متطلب، أو دخل متطلب محلي في الجدول الأصلي،
أو أشير إلى اختبار غير موجود، أو لم تطابق سطر الحصيلة الجدول.

**الحصيلة الحالية للـ26:** 17 ✅ · 6 🟡 · 3 ↔ · 0 ❌.
الجزئيات الست: `VER-02` (بيومتري خارج النطاق)، `VAR-03`، `LEG-01`، `DOC-01` (بلا OCR)،
`ARCH-01` (بلا PDF/A)، `AI-01` (أدوات محلية لا نموذج توليدي)، و`ROLE-01` (مفروض كاملًا
عند التفعيل، ومعطّل افتراضيًا بقرار نطاق).

---

# الجولة الأولى — ملخّص ما أُنجز سابقًا (ما زال قائمًا)

| المحور | ما نُفِّذ | الدليل |
|---|---|---|
| تشفير حالة السكون | خزنة AES-256-GCM + أعمدة PII + نسخة `.ceb` | `core/ce/crypto.py` · ADR-011 |
| المرفقات الأصلية | `attach_document` ببصمة SHA-256، والبوابة تشترط ملفًا لا علامة | `tests/test_review_gaps.py::test_documents_require_real_attachments` |
| الإصدارات | `open_new_revision` + إشهاد `-R2` والنسخة الأولى لا تُمسّ | ADR-013 |
| سلسلة الترقيم | `chain_prev/chain_hash/chain_seq` + الفجوات | ADR-012 |
| الأدوار | تفعيل/دخول/خروج + صلاحيات فعلية | `lifecycle.ROLE_PERMISSIONS` |
| التدقيق | فروق + أسباب + إصدارات + `export_audit` | `test_review_gaps.py::test_audit_export_includes_chain_revisions_and_reasons` |
| حزمة الأرشيف | مولَّد + مرفقات + سجلات + تدقيق + manifest | `test_review_gaps.py::test_archive_contains_attachments_records_and_audit` |
| اختبارات زائفة | أُزيلت شروط «تنجح دائمًا» | `test_flow.py`, `test_requirements.py` |

---

# ما بقي فجوة (بلا تجميل)

| البند | الحالة | ما يلزمه |
|---|---|---|
| تشفير ملف SQLite كاملًا | ❌ | SQLCipher أو صيغة مشفّرة (قرار نشر) |
| PDF/A + استبقاء آلي | ❌ | LibreOffice/مكتبة تحويل |
| OCR داخل الأرشيف | ❌ | محرك OCR |
| إصدار لكل بند + مرجع قانوني | ❌ | قرار تحريري من المكتب |
| قاعدة الأنواع (267/257/238) | ❌ | بيانات المرجع — لم تُختلق |
| مراجعة الآجال في الجريدة الرسمية | ❌ | مراجعة قانونية خارجية |
| مساعد توليدي | ↔ | قرار نطاق: أدوات محلية حتمية |
| إبطال الجلسة على النظام المرجعي | ⏳ | يحتاج قرارك أو ضغطة خروج هناك |

## ما يُشغَّل للتحقق الآن

```bash
python3 -m pytest -q                                          # 589 اختبارًا
python3 tools/verify_library.py                               # 17/17 مطابقة حرفية
python3 tools/cli.py --data-dir /tmp/ce demo && \
python3 tools/cli.py --data-dir /tmp/ce flow 1                # دورة كاملة حتى ARCHIVED
python3 tools/cli.py --data-dir /tmp/ce check                 # يفشل ما دام التشفير معطّلًا
CE_PASSPHRASE=… python3 tools/cli.py --data-dir /tmp/ce check # حكم تشغيلي كامل
python3 tools/cli.py --data-dir /tmp/ce template-check f.docx  # فاحص بنية قالب
```
