# مَتْن — مقارنة فعلية بالدراسة السلوكية وتقرير التعديل والتطوير

**تاريخ المقارنة:** 13 ديسمبر 2026 · **اللغة:** العربية (RTL) · **الحالة:** فحص ومقارنة فقط؛ لا تنفيذ تعديلات على المستودع.

**المستودع:** [younestech31/Matn — main](https://github.com/younestech31/Matn) · **الالتزام المفحوص:** `b996cfe8fa240a3be9347b53b839c648d5016d58` · **المرجع:** [الدراسة السلوكية السابقة — التقرير](reference/report.html) و[بياناتها](reference/audit.json).

> **النتيجة التنفيذية:** مَتْن محرّر RTL قوي وقابل للبناء عليه، لكنه ليس نظام توثيق مكتبي مكتملًا، ولا نسخة من النظام المرصود. أهم ما يمنع البناء المهني الآن: الأصل لا يتجمد عند التوقيع، والاستئناف قد يعيد بيانات محجوبة، والقوالب قد تحتفظ بلقطات الأطراف، وواجهة المحرر غير مربوطة بالمختبر الخادمي. لا تستخدم بيانات عملاء ولا توقّع مخرجاته في الحالة الحالية. لا يوجد طلب أو تنفيذ لرفع تغييرات إلى GitHub.

## فهرس التقرير

- [01 — النطاق والمرجع والمصادر](#scope)
- [02 — ما يوجد فعلًا وما لا يوجد](#inventory)
- [03 — المقارنة حسب مبادئ الدراسة](#principles)
- [04 — الفجوات مرتبة بالأولوية](#gaps)
- [05 — محاذاة الحقول والمخرجات](#projection)
- [06 — خطة التطوير والمعمارية المقترحة](#roadmap)
- [07 — اختبارات القبول وخطة التحقق](#acceptance)
- [08 — الأدلة ونتائج التشغيل وحدودها](#evidence)
- [09 — ملاحق ومسارات التسليم](#appendix)

<a id="scope"></a>

## 01 — النطاق والمرجع والمصادر

### ما قورن؟

| العنصر | الحقيقة الثابتة |
|---|---|
| المستودع | استنساخ عام ضحل إلى `/home/user/Matn` على `main`؛ الفحص مرتبط بالالتزام أعلاه، لا بأحدث نسخة مستقبلية. |
| المصدر المرجعي | الدراسة السابقة في `/home/user/notaire-audit/`: 25 دليلًا E01–E25، 31 حقلًا، 38 مخرجًا/معاينة، 1178 خلية إسقاط، 21 حدثًا، 8 مبادئ، 9 دوال و21 جدولًا مقترحًا. |
| الواجهة المنشورة | فُحصت صفحة [matn-jet.vercel.app](https://matn-jet.vercel.app/) قراءةً؛ عرضت عنوان «عقد بيع عقار — مَتْن» ومثال `MTN-2026-001`. لم تُجرَ اختبارات تفاعلية أو مقارنة نشر مقابل التزام Git. |
| طبيعة التنفيذ | قراءات مصدر، اختبارات المستودع، واختبارات تمييز محلية ببيانات اصطناعية. لا حساب مكتب حقيقي، ولا حفظ/توقيع/تسجيل/إرسال/توليد وثائق رسمية في هذه المقارنة. |
| حدود Git | لم يتغير المستودع: `git status --short` فارغ بعد إزالة ملفات `__pycache__` التي أنشأتها اختبارات Python. ملفات التقرير والأدلة خارج المستودع. |
| قاعدة البيانات | فحوص SQLite بقاعدة ذاكرة اصطناعية فقط؛ لا اتصال بين المتصفح وSQLite، ولا خادم HTTP مستخدم للفحوص. |

### كيف تُقرأ مستويات الثقة؟

- **Observed:** مرصود في المصدر أو اختبار محلي قابل للتكرار، أو في دليل الدراسة المشار إليه. بالنسبة للدراسة: وجود زر/عنوان/طلب لا يساوي نجاح التنفيذ أو إسقاط بيانات فعلية.
- **Inferred:** استنتاج من مصدر أو اختبار؛ يُذكر صراحةً، ولا يُنسب للنظام الخارجي أو لخادمه.
- **Unknown:** غير مثبت في الدراسة أو هذا المستودع أو الاختبارات؛ لا يُحوَّل إلى قاعدة قانونية أو إلى ميزة مفترضة.
- **الثقة العالية:** مصدر مباشر أو اختبار محلي مثبت؛ **متوسطة:** تفسير محدود؛ **منخفضة:** يتطلب جهة/مكتب/عينة. فجوات السلوك المبينة هنا ذات ثقة عالية في الكود/الاختبارات المحلية، لا في قانونية المنتج النهائي.
- في الدراسة المرجعية: 1176 خلية `unknown` و2 `recomputed` فقط في معاينة حساب الفهرس O38. القواعد والجداول والدوال المقترحة ليست ميزات مرصودة في النظام المرجعي. لا يُنسب غياب API أو freeze في مرجع خارجي إلى مجرد عدم العثور عليه في JS.

### تمييز مهم بين أدلة المستودع والدراسة

مستودع Matn يذكر E01–E07 في وثائقه الداخلية كدراسة سلوكية مستقلة قديمة. أدلة **E01–E25 في هذا التقرير** تخص الدراسة السابقة المرفقة، وليست أرقامًا متطابقة مع وثائق Matn. فحوص المقارنة الجديدة تحمل المعرفات **Q01–Q18**؛ وبذلك لا تلتبس مصادر الأدلة.

<a id="inventory"></a>

## 02 — ما يوجد فعلًا وما لا يوجد

### قدرات قابلة للاستفادة

| القدرة | التنفيذ الفعلي | الدليل ومسارات المصدر |
|---|---|---|
| محرر عربي RTL | واجهة عربية، شجرة تحرير، عقد حقول ذرية، بنود، فهرس، فحص تدقيق وروابط مواضع؛ لا يحتاج التطبيق إلى خادم أو طلب خارجي في الفحص. | [src/tree.js:1–45](https://github.com/younestech31/Matn/blob/b996cfe8fa240a3be9347b53b839c648d5016d58/src/tree.js#L1-L45)؛ [src/editor.js:1–80](https://github.com/younestech31/Matn/blob/b996cfe8fa240a3be9347b53b839c648d5016d58/src/editor.js#L1-L80)؛ [src/app.js:1–75](https://github.com/younestech31/Matn/blob/b996cfe8fa240a3be9347b53b839c648d5016d58/src/app.js#L1-L75)؛ [اختبار المتصفح](evidence/browser-results.json) |
| بيانات موحدة داخل الوثيقة | `fields[]` بمعرّف ثابت، `{{key}}`، C.reconcile يرفض قيمًا متعارضة ولا يختار الأول/الأخير. لا يساوي ذلك سجل حقائق مشتركًا بين الملفات. | [src/core.js:76–96](https://github.com/younestech31/Matn/blob/b996cfe8fa240a3be9347b53b839c648d5016d58/src/core.js#L76-L96)؛ [src/core.js:537–575](https://github.com/younestech31/Matn/blob/b996cfe8fa240a3be9347b53b839c648d5016d58/src/core.js#L537-L575)؛ [tests/core.test.js:1–80](https://github.com/younestech31/Matn/blob/b996cfe8fa240a3be9347b53b839c648d5016d58/tests/core.test.js#L1-L80) |
| حفظ ومراجعات | autosave وundo/redo، سجل مراجعات، C.commit/C.snap وSHA-256 وسلسلة prevHash؛ تعارض الكتابة في نافذتين يرفض التعديل المتأخر. | [src/core.js:584–642](https://github.com/younestech31/Matn/blob/b996cfe8fa240a3be9347b53b839c648d5016d58/src/core.js#L584-L642)؛ [src/core.js:693–703](https://github.com/younestech31/Matn/blob/b996cfe8fa240a3be9347b53b839c648d5016d58/src/core.js#L693-L703)؛ [src/session.js:99–135](https://github.com/younestech31/Matn/blob/b996cfe8fa240a3be9347b53b839c648d5016d58/src/session.js#L99-L135) |
| كتالوج مجال | 7 مدخلات: 5 قياسية (4 طبائع مسماة + مستند فارغ) و2 مختبر. 25 بندًا، 23 متغيرًا، 15 دورًا، 8 أنواع حقول؛ هناك رسوم/مهل/وثائق مطلوبة وصفية في الكتالوج، لا محرك رسوم. | [src/domain/contract-types.json:1–197](https://github.com/younestech31/Matn/blob/b996cfe8fa240a3be9347b53b839c648d5016d58/src/domain/contract-types.json#L1-L197)؛ [src/domain/clauses.json:1–245](https://github.com/younestech31/Matn/blob/b996cfe8fa240a3be9347b53b839c648d5016d58/src/domain/clauses.json#L1-L245)؛ [src/domain/variables.json:1–261](https://github.com/younestech31/Matn/blob/b996cfe8fa240a3be9347b53b839c648d5016d58/src/domain/variables.json#L1-L261)؛ [src/domain/doc-roles.json:1–353](https://github.com/younestech31/Matn/blob/b996cfe8fa240a3be9347b53b839c648d5016d58/src/domain/doc-roles.json#L1-L353) |
| قوالب وإصدارات | قوالب محلية بإصدارات وSHA-256، ترقية إضافة فقط، حزمة `matn.template/1`، تنسيق `docStyle` واستيراد مرجع DOCX؛ لا يثبت ذلك صلاحية قانونية أو سلامة الخصوصية. | [src/store.js:101–140](https://github.com/younestech31/Matn/blob/b996cfe8fa240a3be9347b53b839c648d5016d58/src/store.js#L101-L140)؛ [src/domain.js:268–355](https://github.com/younestech31/Matn/blob/b996cfe8fa240a3be9347b53b839c648d5016d58/src/domain.js#L268-L355)؛ [src/domain.js:513–575](https://github.com/younestech31/Matn/blob/b996cfe8fa240a3be9347b53b839c648d5016d58/src/domain.js#L513-L575) |
| أطراف وهوية داخل المسودة | سجل أطراف محلي، لقطات ربط بحسب إصدار الشخص، فصل أسماء متطابقة بمعرّف؛ دعم فرد/مجموعة/جهة في الواجهة، وخمسة أنواع في SQLite. | [src/parties.js:36–105](https://github.com/younestech31/Matn/blob/b996cfe8fa240a3be9347b53b839c648d5016d58/src/parties.js#L36-L105)؛ [service/schema.sql:49–70](https://github.com/younestech31/Matn/blob/b996cfe8fa240a3be9347b53b839c648d5016d58/service/schema.sql#L49-L70) |
| إخراج Word | مولّد DOCX RTL وهوامش/ترويسة/تذييل وOOXML؛ قارئ DOCX مع تحذير من جداول/حواشٍ/صور/تعليقات/تغييرات/حقول Word غير مدعومة. PDF من طباعة المتصفح فقط. | [src/docx.js:118–185](https://github.com/younestech31/Matn/blob/b996cfe8fa240a3be9347b53b839c648d5016d58/src/docx.js#L118-L185)؛ [src/docx_import.js:124–150](https://github.com/younestech31/Matn/blob/b996cfe8fa240a3be9347b53b839c648d5016d58/src/docx_import.js#L124-L150) |
| مختبر معاملات | SQLite مستقل: صلاحيات reader/writer، idempotency، optimistic locking، revision immutable، سلسلة hashes، export job pinned وartifact ببايتات DOCX. ليس خادم ويب ولا مصادقة إنتاجية. | [service/engine.py:396–435](https://github.com/younestech31/Matn/blob/b996cfe8fa240a3be9347b53b839c648d5016d58/service/engine.py#L396-L435)؛ [service/engine.py:764–812](https://github.com/younestech31/Matn/blob/b996cfe8fa240a3be9347b53b839c648d5016d58/service/engine.py#L764-L812)؛ [service/schema.sql:73–124](https://github.com/younestech31/Matn/blob/b996cfe8fa240a3be9347b53b839c648d5016d58/service/schema.sql#L73-L124) |
| تخزين ونقل | `StorageAdapter` يعزل العمليات ويعرض `createTransportAdapter` لربط مستقبلي؛ لا نقل فعلي في المحرر. `server.js` يقدّم HTML فقط؛ OpenAPI تصميم. النسخ الاحتياطي المشفر اختياري وليس تشفير قاعدة. | [src/storage_adapter.js:111–165](https://github.com/younestech31/Matn/blob/b996cfe8fa240a3be9347b53b839c648d5016d58/src/storage_adapter.js#L111-L165)؛ [src/app.js:2308–2329](https://github.com/younestech31/Matn/blob/b996cfe8fa240a3be9347b53b839c648d5016d58/src/app.js#L2308-L2329)؛ [server.js:1–45](https://github.com/younestech31/Matn/blob/b996cfe8fa240a3be9347b53b839c648d5016d58/server.js#L1-L45)؛ [specs/matn.openapi.yaml:1–140](https://github.com/younestech31/Matn/blob/b996cfe8fa240a3be9347b53b839c648d5016d58/specs/matn.openapi.yaml#L1-L140) |

### ما لا يوجد أو لا يُثبت

| المجال | حكم المقارنة |
|---|---|
| استقبال/ملف/فروع الطبيعة | لا Dossier أو Intake أو branching بدوام؛ شركة/فريضة/وكالة غير موجودة في الكتالوج الحالي. رُصدت شركة وفريضة في المرجع، لا تعميمًا لعدد الطبائع القانونية. |
| توقيع/تسليم/أصل | `SIGNED` مجرد انتقال حالة لا دليل توقيع؛ التعديل بعده مقبول. الأصل غير مجمد مع `signedSnapshot` أو `signatureEvidence` أو `factsHash`. لا سجل تسليم/استلام أو موعد توقيع مستقل. |
| فهرسة/تسجيل/شهر/أرشيف | لا فهرس/دفتر/رقم مكتب-سنة أو نسخ تسجيل/إشهار مستقلة مثبتة؛ حالات `REGISTERED/PUBLISHED/ARCHIVED` لا تعني إتمام إجراء خارجي. لا مرفقات/نقل أرشيف مثبت. |
| مخرجات | 15 دورًا لا تعادل 38 مخرج/معاينة. لا وصولات استلام/وديعة/حساب/PR4BIS/صكوك/بطاقات دفع/إحصائيات/جدول إرسال/فهرس رسمي مستقل، ولا محرك حساب فهرس. |
| حقائق مشتركة وأصول | الحقول داخل المسودة؛ لا facts/fact_revisions أو provenance عام أو أصل ملكية/عقار مستقل. لا حساب الخمس/الرسوم أو صياغة قانونية مؤرخة. |
| أمان مكتبي | لا مصادقة إنتاجية أو عزل مستخدمين في المتصفح، ولا تشفير قاعدة افتراضي؛ لا سياسة احتفاظ طويلة أو نسخ بايتات مخرجات في المتصفح. SQLite يملك actor موثوقًا كمدخل مكتبة، لا موفر هوية. |
| نشر/تكامل | `server.js` HTML فقط، `specs` ليس API منشورًا. SQLite مختبر منفصل. لا outbox/integration jobs أو إرسال جهة مثبت. |

### حدود رقمية مهمة

- في مرجع الدراسة: **266 خيارًا فريدًا بالقيمة** في فهرس عام، وليست 266 طبيعة قانونية فريدة؛ 18/137/2 فروع طبيعة أعادت نماذج/وثائق/رسوم مختلفة. في Matn: **4 طبائع مسماة** فقط؛ البيع التجريبي والمستند الفارغ ومختبر الربط لا يُحسبون طبائع جديدة.
- 38 مخرج/معاينة مرجعية: 16 تقابلًا جزئيًا، 20 غير موجودة، و2 `Unknown` (نسخ التسجيل/الإشهار المستقلة). لا تعني الأعداد نسبة إنجاز نظام.
- المرجع: فحص قيمة اصطناعية `1,000,000` أعاد طابع `240`، تسجيل `50,000`، شهر `10,000`، أتعاب `25,000`، TVA `4,750`، المجموع `89,990`، مع 4 صفحات ونسخة واحدة. هذا دليل تجريبي للمعاينة O38 فقط، وليس قانونًا أو تعريفة معتمدة. Matn لا يحسب هذه القيم.

<a id="principles"></a>

## 03 — المقارنة حسب مبادئ الدراسة

هذه المبادئ من [ملف المبادئ المرجعي](reference/evidence/principles.json). قرارات Keep/Reframe/Drop تخص المعمارية المقترحة، لا ضمان تنفيذ في النظام المرجعي.

| المبدأ | قرار المرجع | حكم Matn والقرار المقترح |
|---|---|---|
| P01 — واجهة عربية RTL وسجل المعطيات | Keep | موجود RTL وحقول موحدة في المسودة؛ أضف سجل استقبال مستقل وإظهار حقائق الملف. حافظ على النواة ولا تنسخ تصميم المرجع. |
| P02 — مسار استلام وفهرسة وإجراءات | Keep | الحالات الست موجودة لكنها لا تعادل استقبالًا/فهرسة/تسليمًا؛ أضف أحداثًا وإجراءات مستقلة. الفهرس الرسمي/العام في المرجع ليس محررًا ثانيًا. |
| P03 — التقاط البيانات مرة واحدة | Reframe | الربط داخل المسودة موجود وقوي؛ أضف `facts` و`fact_revisions` و`provenance` ومرجع طرف/عقار، لا تكرار حقول مستقلة لكل مخرج. |
| P04 — عائلة القوالب والإسقاط | Reframe | موجود قوالب وإصدارات و15 دورًا؛ مفقود `outputType` مستقل وسياسة إسقاط ثابتة. `REFERENCE_COPY` مرجع تنسيق، لا عائلة كاملة. |
| P05 — البنود والشروط | Reframe | موجود كتالوج وشروط؛ افصل الهوية عن العنوان، احفظ `clauseCode`، وأبلغ عن شروط غير قابلة للتقييم بدل ظهور صامت. |
| P06 — الأصل والتجميد | Reframe | قُبل تعديل بعد SIGNED في JS وSQLite؛ نفّذ freezeAtSignature مرتبطًا بدليل توقيع ولقطة حقائق/بنود/قوالب. المرجع نفسه لم يثبت التوقيع الفعلي. |
| P07 — الأحداث والتكرار والتدقيق | Reframe | SQLite يملك idempotency/locking/chain؛ الواجهة تحفظ 30/60، والانتقالات لا تدخل command_receipt. أضف حدثًا عامًا، outbox، تسليم، واحتفاظًا مهنيًا. |
| P08 — النسخ والذكاء الاصطناعي | Drop | لا نسخ يدوي أو AI غير مراجع؛ أداة `reviewer.js` محلية قائمة قواعد، ليست مصدرًا قانونيًا. قارئ الهوية أو AI/OCR اختياري ومعزول وبموافقة بشرية. |

<a id="gaps"></a>

## 04 — الفجوات مرتبة بالأولوية

**P0** مانع للمرحلة المهنية/الأمنية أو سلامة الأصل والمخرجات؛ **P1** مطلوب لاكتمال نظام المكتب ولا يمنع إصلاح P0 أولًا. الترتيب هنا تنفيذ مقترح، لا موعد تسليم مضمون. كل فجوة تربط النتيجة بالمصدر/الاختبار والمرجع.

### G05 — P0 — هوية المخرجات والاستئناف: خلل مثبت وتسرب اصطناعي

**Observed:** 15 دورًا في `doc-roles.json` تُختزل إلى ثلاث مجموعات قديمة: `original` (2)، `standard` (4)، `extract` (9). المهمة والأثر والإيصال تحفظ `copyRole` فقط. Q18 فتح المتصفح محليًا على HTML المستودع، أنشأ مشروعًا اصطناعيًا، وطلب `EXTRACT` ثم `SALE_CERT` على نفس المراجعة؛ الملفان مختلفان، لكن IndexedDB احتوى مهمة واحدة وأثرًا واحدًا. البصمة في الأثر بقيت للأول حتى بعد الاستئناف، بينما بصمة المهمة تطابقت مع الملف المستأنف؛ والإيصالات سجلت بصمتين تحت `extract` دون `documentRole`.

**الاختبار الحاسم Q18:** بعد تمييز المهمة محليًا كـ`pending` لمحاكاة مقاطعة، استئنافها أعاد بند الثمن `SYNTHETIC-PAYMENT` والقيمة `9000000,00` دون الحجب، رغم أن الملفين الأصليين كانا محجوبين. هذا اختبار اصطناعي صريح: الحالة عُدلت في IndexedDB لمحاكاة انقطاع؛ لم يُحاكَ انهيار متصفح فعلي. لا يُنسب أي تسرب لبيانات مكتب حقيقية.

**Observed أيضًا:** في SQLite، الأمر العام `export` لا يدعم دورًا، و`_pin` لا يستدعي `export_check`؛ Q12 أثبت أن export العام مقبول في DRAFT رغم رفض `export_check(ENFORCEABLE_COPY)` صراحةً. `bridge.js` لا يستدعي `prepareRoleView`. Q15: طلب export مع `role` أعاد `INVALID_COMMAND`؛ جدول `export_job` بلا `document_role` والمفتاح الفريد لا يميز الدور. هذا لا يثبت تسرب SQLite؛ يثبت فقد الهوية في مساره.

**Inferred:** خطر خلط أثرين وسياسة إخراج مختلفة؛ لا يمكن الاعتماد على سجل الإخراج لتحديد ما طُلب أو استؤنف. **Unknown:** محتوى نسخ الجهات ونسخ التسجيل/الإشهار المستقلة؛ وجود زر في الدراسة ليس تأكيدًا لمخرج مستقل.

**التعديل المقترح:** ثبّت `documentRole/outputType/templateVersion/projectionVersion/sourceSha/renderer/layout/format` في المهمة والأثر والإيصال؛ مفتاح مستقل لكل مخرج. الاستئناف يعيد نفس الدور والسياسة أو يفشل صراحةً، ويستعمل meta المراجعة المثبتة لا meta الحالية. مرّر الدور إلى SQLite/Worker وفرض `export_check` قبل التثبيت؛ افصل نسخ الجهات عند توفر دليل.

**أدلة:** Q05/Q12/Q15/Q18؛ مرجع E06/E08/E10/E15/E25. **مصدر:** [src/domain/doc-roles.json:1–353](https://github.com/younestech31/Matn/blob/b996cfe8fa240a3be9347b53b839c648d5016d58/src/domain/doc-roles.json#L1-L353)؛ [src/app.js:1336–1492](https://github.com/younestech31/Matn/blob/b996cfe8fa240a3be9347b53b839c648d5016d58/src/app.js#L1336-L1492)؛ [src/session.js:137–154](https://github.com/younestech31/Matn/blob/b996cfe8fa240a3be9347b53b839c648d5016d58/src/session.js#L137-L154)؛ [src/store.js:30–35](https://github.com/younestech31/Matn/blob/b996cfe8fa240a3be9347b53b839c648d5016d58/src/store.js#L30-L35)؛ [src/store.js:281–333](https://github.com/younestech31/Matn/blob/b996cfe8fa240a3be9347b53b839c648d5016d58/src/store.js#L281-L333)؛ [service/engine.py:115–121](https://github.com/younestech31/Matn/blob/b996cfe8fa240a3be9347b53b839c648d5016d58/service/engine.py#L115-L121)؛ [service/bridge.js:8–24](https://github.com/younestech31/Matn/blob/b996cfe8fa240a3be9347b53b839c648d5016d58/service/bridge.js#L8-L24)؛ [service/engine.py:608–633](https://github.com/younestech31/Matn/blob/b996cfe8fa240a3be9347b53b839c648d5016d58/service/engine.py#L608-L633)؛ [service/engine.py:764–812](https://github.com/younestech31/Matn/blob/b996cfe8fa240a3be9347b53b839c648d5016d58/service/engine.py#L764-L812)؛ [service/schema.sql:87–111](https://github.com/younestech31/Matn/blob/b996cfe8fa240a3be9347b53b839c648d5016d58/service/schema.sql#L87-L111). **قبول:** A03/A04/A07.

### G02 — P0 — الأصل والتوقيع والفهرسة والتسليم

**Observed:** دورة `DRAFT→VALIDATED→SIGNED→REGISTERED→PUBLISHED→ARCHIVED`. في JS، `transitionState` يغيّر meta بإنشاء مراجعة، دون شرط جاهزية أو توقيع. Q02: انتقال VALIDATED بلا جاهزية قُبل، و`ENFORCEABLE_COPY` مسموح عند VALIDATED (ومرفوض DRAFT). Q02/Q14: تعديل `ref` بعد SIGNED قُبل، إلى rev 4، وبقيت الحالة SIGNED في SQLite. Q02: `signedSnapshot/signatureEvidence/factsHash` غائبة في مسار JS. Q14: ثلاثة أوامر في command_receipt و0 إيصالات انتقال للحالتين؛ Q13: `transition()` لا يستقبل `signatureEvidence`. الواجهة تمرر `مستخدم المكتب` حرفيًا؛ هذا ليس هوية موثوقة. لا حالات استقبال/فهرسة/تسليم أو فروع الإجراءات.

**Inferred:** SIGNED ليس تجميد أصل ولا إثبات توقيع، ولا ضمان أن النسخة التنفيذية نابعة من أصل مجمد. **Unknown:** المرجع E21 يثبت موعد توقيع فقط؛ لا توقيع/تسليم فعلي أو freeze في المرجع. الترتيب المهني المقترح لا يُنسب للنظام المرصود.

**التعديل المقترح:** `freezeAtSignature` مع `signatureEvidence` و`expectedVersion` ولقطة `facts/clause/template versions` وhash و`signed_at`؛ منع تعديل الأصل أو إنشاء تصحيح مرتبط. افصل `indexContract` و`recordDelivery` عن حالات النص. أظهر مسار الفهرسة المباشر المرصود صراحةً دون افتراض أنه مرّ بتوقيع.

**أدلة:** Q02/Q13/Q14؛ مرجع E08/E09/E10/E18/E19/E21/E25. **مصدر:** [src/core.js:80–96](https://github.com/younestech31/Matn/blob/b996cfe8fa240a3be9347b53b839c648d5016d58/src/core.js#L80-L96)؛ [src/core.js:584–665](https://github.com/younestech31/Matn/blob/b996cfe8fa240a3be9347b53b839c648d5016d58/src/core.js#L584-L665)؛ [src/app.js:525–608](https://github.com/younestech31/Matn/blob/b996cfe8fa240a3be9347b53b839c648d5016d58/src/app.js#L525-L608)؛ [src/domain.js:371–387](https://github.com/younestech31/Matn/blob/b996cfe8fa240a3be9347b53b839c648d5016d58/src/domain.js#L371-L387)؛ [service/engine.py:538–633](https://github.com/younestech31/Matn/blob/b996cfe8fa240a3be9347b53b839c648d5016d58/service/engine.py#L538-L633). **قبول:** A02/A04/A10.

### G06 — P0 — خصوصية القوالب ولقطات الأطراف

**Observed:** Q06 أنشأ لقطة طرف اصطناعية في `partyRoles` ثم حفظها كقالب محلي ومحمول. بقيت اللقطة في `freshTemplate` والقالب المحلي والمحمول رغم إفراغ قيم الحقول والمرجع. `freshTemplate` يفرغ `fields[].value` و`ref` فقط، ولا يزيل `partyRoles`. `store.save` ينقل `partyRoles` إلى `doc`، و`store.saveTemplateVersion` يستدعي `freshTemplate`؛ portable template يستدعيه أيضًا.

**Inferred:** بيانات طرف مرتبطة بالمسودة قد تنتقل إلى قالب قابل للتصدير؛ الخطر موجود حتى لو لم تظهر القيم في لوحة الحقول. **Unknown:** لا دليل على وجود بيانات عملاء حقيقية في القوالب. لا يُوصف هذا كحادث تسرب فعلي.

**التعديل المقترح:** افصل القالب عن بيانات المشروع واللقطات؛ امسح `partyRoles` ولقطات الهوية، وراجع النص الثابت والقيم الحساسة وفق سياسة صريحة قبل التصدير. لا تعتمد على SHA-256 لإخفاء البيانات أو إثبات هوية الناشر. اختبر القالب المحلي والمحمول والنسخ الاحتياطي.

**أدلة:** Q06؛ مرجع E05/E06/E22. **مصدر:** [src/core.js:679–684](https://github.com/younestech31/Matn/blob/b996cfe8fa240a3be9347b53b839c648d5016d58/src/core.js#L679-L684)؛ [src/store.js:101–124](https://github.com/younestech31/Matn/blob/b996cfe8fa240a3be9347b53b839c648d5016d58/src/store.js#L101-L124)؛ [src/store.js:234–255](https://github.com/younestech31/Matn/blob/b996cfe8fa240a3be9347b53b839c648d5016d58/src/store.js#L234-L255)؛ [src/domain.js:515–529](https://github.com/younestech31/Matn/blob/b996cfe8fa240a3be9347b53b839c648d5016d58/src/domain.js#L515-L529)؛ [src/app.js:1283–1293](https://github.com/younestech31/Matn/blob/b996cfe8fa240a3be9347b53b839c648d5016d58/src/app.js#L1283-L1293). **قبول:** A06.

### G01 — P0 — ملف الاستقبال والكتالوج وطبائع العقود

**Observed:** كتالوج `contract-types.json` يضم بيع عقار، إيجار سكني، إقرار بدين، إيجار تجاري، مستند فارغ، تجربة ربط، مثال بيع مكتمل. لا شركة/فريضة/وكالة. Q17 في المتصفح: نوع JSON اصطناعي ظهر بعد الاستيراد ثم اختفى بعد إعادة تحميل الصفحة؛ Q09 يعيد النتيجة على مستوى الوحدة. UI import يستدعي `registerContractTypeJson` فقط، ولا يحفظ الكتالوج في IndexedDB؛ `service/schema.sql` لا يملك Dossier أو Intake. الدراسة رصدت نوعي 137/2 وإرجاع نماذج/وثائق/رسوم مختلفة، وليس دليلًا على جميع الطبائع.

**Inferred:** مسودة مستقلة لا تمثل استقبالًا أو ملف مكتب أو فرع طبيعة. استيراد نوع وقتي لا يعادل كتالوجًا دائمًا بإصدارات وصلاحيات. **Unknown:** نطاق الطبائع التي يجب دعمها أولًا، قواعد الفروع القانونية، صلاحيات إنشاء القوالب في النظام المرجعي.

**التعديل المقترح:** أضف Dossier/Intake مستقلًا وكتالوج طبائع دائمًا مع إصدارات وصلاحيات وربط المسودة بالملف. ابدأ ببيع/شركة/فريضة كعينات اصطناعية. لا تساوِ 266 خيار واجهة بعدد الطبائع القانونية.

**أدلة:** Q01/Q09/Q17؛ مرجع E02/E07/E13/E18/E22/E24. **مصدر:** [src/domain/contract-types.json:1–197](https://github.com/younestech31/Matn/blob/b996cfe8fa240a3be9347b53b839c648d5016d58/src/domain/contract-types.json#L1-L197)؛ [src/domain.js:123–193](https://github.com/younestech31/Matn/blob/b996cfe8fa240a3be9347b53b839c648d5016d58/src/domain.js#L123-L193)؛ [src/app.js:1133–1253](https://github.com/younestech31/Matn/blob/b996cfe8fa240a3be9347b53b839c648d5016d58/src/app.js#L1133-L1253)؛ [src/app.js:2192–2201](https://github.com/younestech31/Matn/blob/b996cfe8fa240a3be9347b53b839c648d5016d58/src/app.js#L2192-L2201)؛ [service/schema.sql:18–111](https://github.com/younestech31/Matn/blob/b996cfe8fa240a3be9347b53b839c648d5016d58/service/schema.sql#L18-L111). **قبول:** A01/A05.

### G03 — P0 — مساران للقوالب وفقدان هوية البند

**Observed:** Q03: البيع القياسي `T.sale` بلا `contractTypeId` و`clauseCode`؛ البيع الكتالوجي `D.buildDraftFromType` يضيفهما. `C.source` ثم `C.readSource` يعيدان نفس `section.id` إذا لم يتغير العنوان، لكنهما يفقدان `clauseCode`. `buildDraftFromType` ينسخ `clauseCode/title/text/align` فقط، لا `isMandatory/version/conditionExpr`. `cleanProject` يحفظ `clauseCode` فقط؛ الترقية إضافة فقط. واجهة «مثال بيع مكتمل» و«بيع عقار» القياسي كلاهما يمرّان عبر T.sale (الثاني يفرغ القيم)، بينما `D.buildDraftFromType` يستعمله مسار `type:` للأنواع غير المعينة مباشرة في keyMap، مثل `commercial_lease` أو نوع مستورد.

**Inferred:** قد تتباين نتائج الإخراج أو قواعد البنود بين مسارات البيع؛ لا يمكن الاعتماد على عنوان البند كهوية دائمة. **Unknown:** علاقة نموذج النظام المرجعي بمخرجه، ومدى اعتماد القالب المستقل أو التنسيق المرجعي.

**التعديل المقترح:** وحّد الإنشاء عبر كتالوج واحد؛ احفظ هوية البند وإصداره وإلزاميته وشروطه في المصدر والاستيراد والتصدير. أضف `template_families/template_versions/projection_rules`؛ افصل مرجع التنسيق عن المحتوى والمخرج. حماية البنود الإلزامية صريحة.

**أدلة:** Q03؛ مرجع E04/E06/E07/E11/E17/E22/E24. **مصدر:** [src/templates.js:7–16](https://github.com/younestech31/Matn/blob/b996cfe8fa240a3be9347b53b839c648d5016d58/src/templates.js#L7-L16)؛ [src/domain.js:196–265](https://github.com/younestech31/Matn/blob/b996cfe8fa240a3be9347b53b839c648d5016d58/src/domain.js#L196-L265)؛ [src/domain.js:270–355](https://github.com/younestech31/Matn/blob/b996cfe8fa240a3be9347b53b839c648d5016d58/src/domain.js#L270-L355)؛ [src/core.js:499–535](https://github.com/younestech31/Matn/blob/b996cfe8fa240a3be9347b53b839c648d5016d58/src/core.js#L499-L535)؛ [src/app.js:1137–1251](https://github.com/younestech31/Matn/blob/b996cfe8fa240a3be9347b53b839c648d5016d58/src/app.js#L1137-L1251). **قبول:** A05.

### G08 — P0 — التخزين والأمان والتدقيق والاستمرارية

**Observed:** الواجهة تستخدم IndexedDB أو ذاكرة مؤقتة؛ SQLite تجربة مستقلة. المتصفح يحفظ آخر 30 مراجعة و60 طلب إخراج؛ Q08: عند rev 31 بقيت rev 2–31 فقط، و`verifyChain` نجح على النافذة المتبقية. هذا ليس سجلًا كاملاً. `artifacts` محليًا يحفظ metadata/hash لا بايتات، عكس SQLite الذي يحفظ BLOB. لا تشفير قاعدة في التطبيق أو engine، والنسخ الاحتياطي المشفر اختياري. TransportAdapter موجود كواجهة فقط. `server.js` يقدّم HTML، ولا API.

**Inferred:** التخزين الحالي ليس سياسة أرشفة مكتبية أو تدقيق طويل. قفل نافذتين وحفظ hash ليسا حماية من حذف المتصفح أو تغيير جهاز أو هوية محلية. **Unknown:** سياسة الاحتفاظ المهنية، صلاحيات المكتب، احتياجات LAN، وحماية الجهاز.

**التعديل المقترح:** ابدأ بربط SQLite مكتبي مشفر عبر IPC/StorageAdapter، مع مهاجر IndexedDB، صلاحيات موثوقة وأرشفة بايتات/manifest وسياسة احتفاظ. LAN اختياري، بلا رفع عقود للسحابة افتراضيًا. PostgreSQL/سحابة الدراسة خيار تصميم مرجعي وليس التزامًا بهذه المقارنة.

**أدلة:** Q08/Q14؛ مرجع E16/E19/E25. **مصدر:** [src/app.js:604–608](https://github.com/younestech31/Matn/blob/b996cfe8fa240a3be9347b53b839c648d5016d58/src/app.js#L604-L608)؛ [src/app.js:2308–2329](https://github.com/younestech31/Matn/blob/b996cfe8fa240a3be9347b53b839c648d5016d58/src/app.js#L2308-L2329)؛ [src/store.js:18–44](https://github.com/younestech31/Matn/blob/b996cfe8fa240a3be9347b53b839c648d5016d58/src/store.js#L18-L44)؛ [src/store.js:281–333](https://github.com/younestech31/Matn/blob/b996cfe8fa240a3be9347b53b839c648d5016d58/src/store.js#L281-L333)؛ [src/core.js:584–642](https://github.com/younestech31/Matn/blob/b996cfe8fa240a3be9347b53b839c648d5016d58/src/core.js#L584-L642)؛ [src/storage_adapter.js:111–165](https://github.com/younestech31/Matn/blob/b996cfe8fa240a3be9347b53b839c648d5016d58/src/storage_adapter.js#L111-L165)؛ [service/engine.py:157–170](https://github.com/younestech31/Matn/blob/b996cfe8fa240a3be9347b53b839c648d5016d58/service/engine.py#L157-L170)؛ [src/backup.js:194–237](https://github.com/younestech31/Matn/blob/b996cfe8fa240a3be9347b53b839c648d5016d58/src/backup.js#L194-L237)؛ [src/backup.js:302–340](https://github.com/younestech31/Matn/blob/b996cfe8fa240a3be9347b53b839c648d5016d58/src/backup.js#L302-L340)؛ [README-AR.md:14–15](https://github.com/younestech31/Matn/blob/b996cfe8fa240a3be9347b53b839c648d5016d58/README-AR.md#L14-L15)؛ [server.js:1–45](https://github.com/younestech31/Matn/blob/b996cfe8fa240a3be9347b53b839c648d5016d58/server.js#L1-L45). **قبول:** A06/A08/A10.

### G04 — P1 — الشروط والظهور والتحقق

**Observed:** كتالوج البيع يذكر شفعة شرطية، لكن `clauseCodes` لا تتضمنها؛ Q04: إدراجها يدويًا لا يضيف `rera_ref` افتراضيًا، ويظهر البند رغم غياب الحقل، ثم يختفي عند وجود حقل فارغ ويظهر عند ملئه. Q10: `G.applyRules` يعيد خطأً لشرط يدوي مفقود الحقل، لكن `prepareRoleView` لا يعيده ويتجاهل شرط الكتالوج المفقود الحقل. واجهة الحذف تمنع فقط حذف آخر بند؛ لا فحص إلزامية كل بند.

**Inferred:** غياب حقل قد يتحول إلى ظهور صامت؛ لا تحقق من شروط البنود أو أولوياتها أو مخرجاتها. **Unknown:** شروط إدراج البنود ومخرجاتها في النظام المرجعي؛ أثر مربعات التحديد الأربعة في D1.

**التعديل المقترح:** أجبر شرطًا مفقود الحقل على إبلاغ صريح أو إضافة تلقائية وفق سياسة مهنية. أعد الأخطاء من prepareRoleView؛ أضف `planClauses` والتحقق من البنود الإلزامية والإصدارات والشروط. لا تفترض أن غياب دليل يعني شرطًا افتراضيًا.

**أدلة:** Q04/Q10؛ مرجع E04/E17. **مصدر:** [src/grammar.js:124–194](https://github.com/younestech31/Matn/blob/b996cfe8fa240a3be9347b53b839c648d5016d58/src/grammar.js#L124-L194)؛ [src/domain.js:397–432](https://github.com/younestech31/Matn/blob/b996cfe8fa240a3be9347b53b839c648d5016d58/src/domain.js#L397-L432)؛ [src/app.js:505–523](https://github.com/younestech31/Matn/blob/b996cfe8fa240a3be9347b53b839c648d5016d58/src/app.js#L505-L523)؛ [src/domain/clauses.json:74–85](https://github.com/younestech31/Matn/blob/b996cfe8fa240a3be9347b53b839c648d5016d58/src/domain/clauses.json#L74-L85). **قبول:** A05.

### G07 — P1 — الحقائق المرجعية والإسقاط والرسوم

**Observed:** الحقول داخل مشروع؛ 23 متغيرًا و8 أنواع أساسية. Q07: الحجب يستبدل `{{price}}` خارج بند payment بقيمة حجب، لكنه يترك القيمة الحرفية `987654321` في نص ثابت. Q07 يفصل بين القالب المهيكل والقيمة الثابتة؛ لا يثبت فقد البيانات في ملف حقيقي. F13/F09 فقط recomputed في معاينة الفهرس O38؛ باقي 1176 خلية unknown في الدراسة. لا دوال upsertFact/renderProjection أو محرك رسوم في الكود المفحوص.

**Inferred:** التقاط البيانات مرة واحدة داخل وثيقة لا يعادل حقائق ملف مشتركة وprovenance وإصدارات؛ الحجب لا يغطي النص الثابت أو الحسابات. **Unknown:** إسقاط كل حقل إلى كل مخرج، الخمس/الرسوم القانونية، وصياغة المبلغ بالحروف.

**التعديل المقترح:** facts/fact_revisions ومرجع طرف/عقار، وخرائط أسماء من الدراسة إلى مفاتيح موحدة؛ مصفوفة 31×38 مع `unknown` افتراضي. قواعد إسقاط صريحة بالأنماط الخمسة، ومحرك رسوم مؤرخ مستقل عن النص القانوني. لا تنسب قاعدة `1,000,000→89,990` إلى قانون أو إلى Matn.

**أدلة:** Q01/Q07؛ مرجع E05/E08/E11/E15/E25. **مصدر:** [src/core.js:35–45](https://github.com/younestech31/Matn/blob/b996cfe8fa240a3be9347b53b839c648d5016d58/src/core.js#L35-L45)؛ [src/core.js:300–345](https://github.com/younestech31/Matn/blob/b996cfe8fa240a3be9347b53b839c648d5016d58/src/core.js#L300-L345)؛ [src/domain.js:423–464](https://github.com/younestech31/Matn/blob/b996cfe8fa240a3be9347b53b839c648d5016d58/src/domain.js#L423-L464)؛ [src/domain/variables.json:1–261](https://github.com/younestech31/Matn/blob/b996cfe8fa240a3be9347b53b839c648d5016d58/src/domain/variables.json#L1-L261)؛ [specs/project.schema.json:14–199](https://github.com/younestech31/Matn/blob/b996cfe8fa240a3be9347b53b839c648d5016d58/specs/project.schema.json#L14-L199). **قبول:** A01/A07.

### G09 — P1 — الأطراف والتمثيل والعقار والهوية

**Observed:** سجل الأطراف المحلي يميز الأسماء المتطابقة بمعرف ويدعم لقطات. Q11/Q16: UI kind `entity` مقابل SQLite `company`، وSQLite يرفض `entity` ويقبل `company`. UI: individual/group/entity؛ SQLite: individual/group/company/minor/representative. لا سجل عقار/أصل ملكية مستقل أو قارئ هوية موصول.

**Inferred:** يلزم عقد موحد للهوية والصفة والتمثيل والمراجع، وإلا يفشل النقل بين المحرر وSQLite. **Unknown:** مصدر الهوية في النظام المرجعي؛ قارئ الهوية اختياري لا دليل ربط فعلي.

**التعديل المقترح:** taxonomy موحد مع migration؛ أضف assets/asset_revisions ومراجع الملكية؛ الدمج بالهوية لا بالاسم. قارئ هوية اختياري ومعزول وموافقة صريحة، لا إرسال تلقائي إلى خدمات خارجية.

**أدلة:** Q11/Q16؛ مرجع E02/E05/E11. **مصدر:** [src/parties.js:36–105](https://github.com/younestech31/Matn/blob/b996cfe8fa240a3be9347b53b839c648d5016d58/src/parties.js#L36-L105)؛ [service/schema.sql:49–70](https://github.com/younestech31/Matn/blob/b996cfe8fa240a3be9347b53b839c648d5016d58/service/schema.sql#L49-L70)؛ [service/engine.py:25–34](https://github.com/younestech31/Matn/blob/b996cfe8fa240a3be9347b53b839c648d5016d58/service/engine.py#L25-L34)؛ [service/engine.py:635–659](https://github.com/younestech31/Matn/blob/b996cfe8fa240a3be9347b53b839c648d5016d58/service/engine.py#L635-L659). **قبول:** A09.

### G11 — P1 — التكاملات والفهرس والتسجيل والشهر والمحاسبة

**Observed:** SQLite يضم 9 جداول (بما فيها `schema_migrations`)، ولا `outbox/integration_jobs/index_records/deliveries` أو accounting/ledger. `BOAL` و`TAX_SITUATION` أدوار وثيقة، لا محولات إرسال مثبتة. الفريضة ليست في كتالوج Matn؛ المرجع رصدها كطبيعة وBOAL كقالب/معالج AI، لا تكاملًا خارجيًا مثبتًا.

**Inferred:** التكاملات يجب أن تبقى خارج قلب المحرر عبر محولات صريحة. وجود حالة/عنوان لا يعني إرسالًا أو حسابًا أو قيدًا محاسبيًا. **Unknown:** واجهات الجهات والمهل والرسوم والإرسال/الاستلام الفعلي ومتطلبات BOAL والفريضة.

**التعديل المقترح:** indexContract/recordDelivery/submitIntegration، أحداث وoutbox ومهام تكامل بمفاتيح فريدة. محاكاة الجهات أولًا، ثم ربط اختياري بعد موافقة وبيئة معزولة. المحاسبة/الدفاتر والفهرس والأرشيف آثار، لا محرر آخر.

**أدلة:** Q15؛ مرجع E09/E10/E13/E18/E19/E20/E23/E25. **مصدر:** [service/schema.sql:18–111](https://github.com/younestech31/Matn/blob/b996cfe8fa240a3be9347b53b839c648d5016d58/service/schema.sql#L18-L111)؛ [src/domain/doc-roles.json:143–235](https://github.com/younestech31/Matn/blob/b996cfe8fa240a3be9347b53b839c648d5016d58/src/domain/doc-roles.json#L143-L235)؛ [specs/matn.openapi.yaml:1–140](https://github.com/younestech31/Matn/blob/b996cfe8fa240a3be9347b53b839c648d5016d58/specs/matn.openapi.yaml#L1-L140)؛ [handbook/engineering-AR.md:33–48](https://github.com/younestech31/Matn/blob/b996cfe8fa240a3be9347b53b839c648d5016d58/handbook/engineering-AR.md#L33-L48). **قبول:** A02/A10.

### G10 — P1 — سلامة الإصدار والتوثيق والاختبارات

**Observed:** `verify.py --full` نجح: 65 JS و23 SQLite و20 مسار متصفح و36 فقرة و5 أمثلة مواصفات. `--manifest` فشل فورًا عند `Matn-Editor.html`; فحص جميع 75 مدخلاً كشف 20 اختلافًا و27 ملفًا متتبعًا غير مذكور (من بينها `src/domain.js`, `src/storage_adapter.js`, `src/backup.js`, `src/tree.js`). البناء الكامل أعاد HTML مطابقًا للمصدر؛ لا يُفسر mismatch بأنه فشل وظيفي أو عبث. README يذكر 32+16، وPDF التاريخي يذكرهما أيضًا. `package.json` يعرّف Express رغم نص README عن غياب تبعيات npm.

**Inferred:** manifest قديم وغير شامل، والوثائق لا تعكس العدد الحالي. **Unknown:** سبب عدم تحديث البصمات؛ لا افتراض اختراق.

**التعديل المقترح:** حدّث manifest وCI بعد البناء، وشمل المصادر/الكتالوجات/المواصفات/التبعيات ذات الصلة مع استثناء صريح للملف نفسه؛ حدّث الأرقام والفصل بين أدلة المستودع والدراسة. npm test/requirements واضحة حسب مسار التشغيل.

**أدلة:** [manifest-check](evidence/manifest-check.json) و[verify-full](evidence/verify-full.log)؛ مرجع E24/E25. **مصدر:** [SHA256SUMS:1–75](https://github.com/younestech31/Matn/blob/b996cfe8fa240a3be9347b53b839c648d5016d58/SHA256SUMS#L1-L75)؛ [verify.py:20–65](https://github.com/younestech31/Matn/blob/b996cfe8fa240a3be9347b53b839c648d5016d58/verify.py#L20-L65)؛ [README-AR.md:42–76](https://github.com/younestech31/Matn/blob/b996cfe8fa240a3be9347b53b839c648d5016d58/README-AR.md#L42-L76)؛ [package.json:1–13](https://github.com/younestech31/Matn/blob/b996cfe8fa240a3be9347b53b839c648d5016d58/package.json#L1-L13)؛ [ملخص PDF التاريخي](evidence/blueprint-summary.json). **قبول:** A11.

### G12 — P1 — Word وPDF وRTL والاعتماد المهني

**Observed:** DOCX RTL وهوامش/ترويسة/تذييل؛ 36 فقرة تطابقت و5 عينات OOXML مرت. قارئ DOCX يرفض أو يحذر من جداول/حواشٍ/صور/تعليقات/تغييرات/حقول Word؛ PDF من طباعة المتصفح فقط. لا اختبار Word مكتبي/طابعة فعلية في هذه المقارنة، ولا اعتماد قانوني.

**Inferred:** التطابق النصي والهيكلي ليس دليلًا على تطابق صفحات أو صلاحية عقد مهني. **Unknown:** Microsoft Word المستهدف، الطابعات، القوالب المرخصة، ومتطلبات الجهات وتخطيطها.

**التعديل المقترح:** حافظ على RTL والنواة؛ أضف قوالب مرخصة ومراجعة مختص توثيق، واختبارات Word/طابعة فعلية. اعتبر PDF جهة مستقلة عن HTML عند الحاجة. لا تنسخ نصوص القوالب أو البنود حرفيًا.

**أدلة:** [verify-full](evidence/verify-full.log) و[browser-results](evidence/browser-results.json)؛ مرجع E06/E15/E25. **مصدر:** [src/docx.js:118–185](https://github.com/younestech31/Matn/blob/b996cfe8fa240a3be9347b53b839c648d5016d58/src/docx.js#L118-L185)؛ [src/docx_import.js:124–150](https://github.com/younestech31/Matn/blob/b996cfe8fa240a3be9347b53b839c648d5016d58/src/docx_import.js#L124-L150)؛ [handbook/acceptance-AR.md:40–49](https://github.com/younestech31/Matn/blob/b996cfe8fa240a3be9347b53b839c648d5016d58/handbook/acceptance-AR.md#L40-L49)؛ [tests/browser.py:100–150](https://github.com/younestech31/Matn/blob/b996cfe8fa240a3be9347b53b839c648d5016d58/tests/browser.py#L100-L150). **قبول:** A12.

<a id="projection"></a>

## 05 — محاذاة الحقول والمخرجات

### التمييز بين «موجود» و«مرصود»

المقارنة هنا لا تقارن أسماءً فقط: **موجود** يعني قدرة في Matn مفحوصة؛ **جزئي** يعني قدرة مشابهة لكنها غير مكتملة؛ **غير موجود** يعني لم يُعثر على مكافئ في الملفات المفحوصة؛ **Unknown** يعني أن الدراسة نفسها لم تثبت وجود مخرج مستقل أو طريقة إسقاطه. لا يُفرض تحويل `unknown` إلى `verbatim` أو `recomputed`.

- [المخرجات كاملة — CSV](output-mapping.csv) و[JSON](output-mapping.json): 38 صفًا مع معرف المرجع والدليل ونتيجة المقارنة. [الحقول كاملة — CSV](field-mapping.csv) و[JSON](field-mapping.json): 31 حقلًا مع الاسم المرجعي/المفتاح المقترح والملاءمة والفجوة.
- [مصفوفة الإسقاط المرجعية](reference/evidence/projection_matrix.json) و[الإسقاط المقترح](reference/evidence/proposed_projection.json) لا يُنسبان إلى Matn أو إلى النظام كقواعد مثبتة.

### عينة حقول تؤثر مباشرة على التصميم

| مرجع | التوافق مع Matn | القرار |
|---|---|---|
| F01 طبيعة العقد | `contractTypeId` جزئي؛ 4 طبائع مسماة | كتالوج دائم وفروع/صلاحيات، لا استخدام 266 خيار كعدد طبائع. |
| F02/F03/F04 الاستقبال/العقد/موعد التوقيع | `date` جزئي فقط؛ لا استقبال أو موعد مستقل | فصل receivedAt/actDate/signingAppointment/signedAt. |
| F05 رقم الفهرس | `ref`/`reference` مرجع حر | فريدية مكتب/سنة/رقم وindex record منفصل. |
| F06/F07/F22 الأطراف | `seller/buyer/partyRoles/person` جزئي | سجل هوية ولقطات وإصدار موحد؛ لا دمج بالاسم. |
| F08/F23 القيمة/الثمن | `price/rent/total` جزئي | حقيقة واحدة مع provenance؛ قيمة بيع لا تعني الخمس أو الرسم. |
| F09/F13 الصفحات/النسخ والرسوم | لا فهرس/حساب | O38 فقط مرصود، والاختبار التجريبي 89,990 لا قانون. |
| F14/F15/F16 البنود والمتغيرات | نص وبنود وحقول موجودة؛ هوية البنود جزئية | حافظ على C.reconcile، أصلح فقد clauseCode والشروط. |
| F18/F19/F20 المكتب/الدفع/أصل الملكية | غير موجودة | جداول/حقائق مستقلة أو محولات؛ لا استنتاج من النصوص. |
| F25 تاريخ التوليد | وقت مراجعة/إخراج جزئي | `generatedAt` منفصل عن `signedAt` و`as_of`. |
| F27/F28 التنسيق/القالب | `docStyle/masterStyle/templateId/familyId/version` جزئي | عائلة/إصدار مخرج مستقل ومرجع تنسيق. |
| F29/F30/F31 المرفقات/التوقيع/الإصدار | أجزاء من revision/hash؛ لا مرفقات/تسليم أو لقطة توقيع | أضف attachments وevents وsigned_snapshots وdeliveries. |

### عينة مخرجات وأدوار Matn

| مرجع | الدور في Matn | الحكم |
|---|---|---|
| O01 المسودة | DRAFT / إخراج قياسي | جزئي: مسودة محلية لا استقبال. |
| O02 الأصل | ORIGINAL | جزئي: دور موجود، لا أصل مجمد عند توقيع مثبت. |
| O03 المستخرج | EXTRACT | جزئي: حجب مباشر موجود، خلل هوية واستئناف مثبت. |
| O04 نسخة عامة | SIMPLE_COPY | جزئي: لا لقطة أصل مثبتة. |
| O05/O06 نسخ التسجيل/الإشهار | — | Unknown في المرجع وغياب دور صريح في Matn؛ لا افتراض وجودهما. |
| O07/O08 الشهر/الوضعية | LAND_REG_EXTRACT / TAX_SITUATION | جزئي: أدوار/عناوين لا إرسال/حساب. |
| O09/O12 شهادة بيع/شراء | SALE_CERT / PURCHASE_CERT | جزئي: دور موجود؛ تصادم مع EXTRACT عند الإخراج/الأثر. |
| O10/O11 الهبات/الإيجارات | GIFT_EXTRACT / RENT_EXTRACT | جزئي: أدوار لا محتوى جهة مثبت. |
| O13–O17 وصولات/PR4BIS/إرسال | — | غير موجودة كقدرة في الكود المفحوص. |
| O18 الصيغة التنفيذية | ENFORCEABLE_COPY | جزئي: يسمح عند VALIDATED قبل SIGNED. |
| O19/O20/O21/O22 قيد/BOAL/اجتماع/زواج | MORTGAGE_INSCRIPTION / BOAL / MEETING_MINUTES / MARRIAGE_NOTICE | جزئي: أدوار لا اعتماد أو إرسال جهة. |
| O23–O36 صكوك/دفع/إحصائيات/فهرس/أرشيف | — | غير موجودة كقدرة في الكود المفحوص. |
| O37 نسخة احتياطية | نسخ احتياطي JSON | جزئي: خيار تشفير، لكن أثر المتصفح metadata فقط. |
| O38 معاينة حساب الفهرس | — | غير موجود؛ tariffClass/deadlines بيانات وصفية لا حساب. |
| لا مقابل مثبت في المرجع | REFERENCE_COPY | مرجع تنسيق في Matn؛ لا يُعد مخرجًا مرجعيًا إضافيًا تلقائيًا. |

### قواعد الإسقاط المقترحة، لا المنفذة

| النمط | المقصود | مثال مقترح |
|---|---|---|
| `verbatim` | نقل حقيقة موثقة دون إعادة صياغة | O01 المسودة قبل التوقيع. |
| `recomputed` | حساب من حقائق مع as_of وrule_version | O08 الوضعية الجبائية؛ O15 وصل الحساب؛ O38 المعاينة المرجعية فقط. |
| `omitted` | استبعاد صريح بحسب سياسة خصوصية | O25 بطاقة الدفع لا تعرض هوية/عقارًا غير لازم. |
| `different-wording` | قالب مستقل يختار حقائق وبنودًا مسموحًا بها | O03 المستخرج؛ O09 شهادة البيع. |
| `snapshot-at-sign` | مصدر لقطة أصل مجمد لا قيم قابلة للتغيير | O02 الأصل؛ O04 نسخة عامة؛ O05/O06 مشروطتان بتأكيد الجهة. |
| `unknown` | لا قاعدة مثبتة؛ لا إسقاط افتراضي | بقية خلايا المصفوفة حتى يتوافر دليل. |

<a id="roadmap"></a>

## 06 — خطة التطوير والمعمارية المقترحة

### ترتيب التنفيذ المقترح

| موجة | الأولوية | نطاق العمل | البوابة |
|---|---|---|---|
| 1 | P0 | إصلاح الأصل/التوقيع، فصل المخرجات والاستئناف، خصوصية القوالب، هوية البنود، ربط التخزين | A02–A06 وA08 |
| 2 | P0/P1 | ملف استقبال وحقائق موحدة وكتالوج دائم وشروط/بنود وإسقاط وطبائع مهنية | A01 وA05 وA07 وA09 |
| 3 | P1 | فهرسة/تسجيل/شهر/تسليم/أرشيف وتكاملات ومحرك رسوم ونسخ جهات مؤكدة | A02 وA07 وA10 |
| 4 | P1 | Word/طباعة فعلية، قوالب مرخصة، CI/manifest وتوثيق وإصدار | A11 وA12 |

### وحدات تنفيذ محددة

| الوحدة | العمل المقترح | بوابة الاختبار |
|---|---|---|
| `src/core.js`, `src/session.js`, `src/store.js` | فصل حالة/توقيع عن المراجعة؛ منع تعديل الأصل بعد التوقيع؛ تثبيت snapshot وsignature evidence؛ دعم احتفاظ قابل للتكوين | A02/A04/A08 |
| `src/app.js`, `src/domain.js`, `src/storage_adapter.js` | تمرير role/policy/templateVersion إلى المهام/الإيصالات/الأثر؛ استئناف من نفس لقطة/سياسة؛ إزالة partyRoles من القالب؛ توحيد الإنشاء والكتالوج | A03/A05/A06 |
| `service/engine.py`, `service/schema.sql`, `service/bridge.js` | قبول role في أوامر التصدير؛ فرض export_check؛ إضافة snapshot/أحداث/فهرس/تسليم/مرفقات وoutbox؛ فصل actor موثوق | A02/A03/A08/A10 |
| `src/domain/*.json`, `src/grammar.js`, `specs/*` | شروط صريحة وهوية البند وإصداره؛ كتالوج دائم؛ schemas للحقائق والمخرجات والأدوار؛ قواعد إسقاط/رسوم مؤرخة | A01/A05/A07/A09 |
| `tests/*`, `verify.py`, `SHA256SUMS` | اختبارات P0 الجديدة، manifest بعد البناء، تحديث README/Blueprint والاعتماد المهني للعينات | A11/A12 |

### ما يُحتفظ به وما يُعاد بناؤه

- **احتفظ:** RTL، الشجرة والحقول، C.reconcile، النواة المشتركة، C.snap والمراجعات، قوالب الإصدارات، سجل الأطراف، OOXML RTL، SQLite idempotency/locking/chain، والنسخ الاحتياطي المشفر الاختياري.
- **أعد صياغة:** فصل ملف/مسودة/حقائق/مخرجات؛ توقيع كحدث ودليل لا مجرد حالة؛ template family وprojection rules؛ مسار إخراج موحد يدعم الدور؛ قواعد شرط صريحة؛ actor موثوق واحتفاظ.
- **أسقط/أجّل:** النسخ اليدوي والتزامن الضمني والـAI غير المراجع، ورفع العقود إلى سحابة افتراضيًا، ونسخ نصوص/قوالب المرجع، وادعاء أن 15 دورًا تعني اكتمال 38 مخرجًا.

### تصميم البيانات المقترح وتطابقه مع المرجع

المرجع اقترح 21 جدولًا؛ هذا تصميم أصلي مشتق من احتياجات الدراسة وليس مخطط النظام الخارجي. يمكن تنفيذه أولًا في SQLite مشفّر محلي مع مهاجر واضح، ثم LAN اختياري عند الحاجة، لا PostgreSQL/سحابة إلزامية.

| مجموعة | كيانات/دوال مقترحة | علاقة Matn الحالية |
|---|---|---|
| مكتب وملف | `tenants`, `users_roles`, `dossiers`, `dossier_parties`; `createIntake` | member/draft موجودان تجريبيًا؛ لا مكتب/استقبال/صلاحيات موثوقة في الواجهة. |
| حقائق وأطراف | `parties`, `facts`, `fact_revisions`, assets/asset_revisions إضافية؛ `upsertFact` | person/party_role وfields/partyRoles؛ يلزم توحيد taxonomy وprovenance. |
| بنود وقوالب | `clause_library`, `clause_rules`, `template_families`, `template_versions`, `projection_rules`; `planClauses` | كتالوج JSON وقوالب محلية؛ لا قواعد مخرجات ثابتة أو دور في القالب. |
| مسودات وأصل | `draft_revisions`, `signed_snapshots`; `saveDraft`, `freezeAtSignature` | revision وhistory موجودان؛ لا لقطة توقيع كاملة أو منع تعديل بعده. |
| آثار وتسليم | `artifacts`, `deliveries`; `renderProjection`, `recordDelivery` | أثر متصفح metadata؛ SQLite artifact ببايتات DOCX؛ لا تسليم. |
| إجراءات وتكامل | `index_records`, `events`, `outbox`, `integration_jobs`, `attachments`; `indexContract`, `submitIntegration` | حالات وcommand_receipt فقط؛ لا فهرس/تكامل/مرفقات. |

### حدود قانونية ومهنية

- لا تستنسخ صيغًا قانونية من النظام المرجعي؛ القوالب في Matn تجريبية ويُحذّر المؤلف من استخدامها مهنيًا.
- توقيع موثوق وتجميد أصل يحتاجان دليلًا موثوقًا وإجراءات مكتبية معتمدة، لا hash وحده ولا خانة موعد توقيع.
- تاريخ `today_date` في تعليمات المرجع موثق كتاريخ توليد/تنزيل، لا تاريخ توقيع. فصله عن `signedAt` يمنع افتراضًا غير مثبت.
- نسخ التسجيل والإشهار المستقلة تبقى `Unknown` حتى تتوافر جهة/عينة/متطلب. حساب `89,990` تجريبي فقط؛ المهلة/التعريفة الوصفية في Matn لا تساوي قاعدة قانونية موثقة.

<a id="acceptance"></a>

## 07 — اختبارات القبول وخطة التحقق

هذه اختبارات قبول مقترحة بعد التطوير، وليست ادعاءً بأنها مرت اليوم. نتائج الاختبارات الحالية منفصلة في القسم التالي. بيانات القبول اصطناعية فقط.

| ID | بوابة القبول | الفجوات |
|---|---|---|
| A01 | إنشاء Dossier اصطناعي لبيع/شركة/فريضة؛ نفس المفتاح والحمولة يعيدان نفس الملف، وحمولة مختلفة ترفض 409؛ مفتاح حقيقة واحد لثمن العقد مع provenance وإصدار؛ لا ازدواجية حقول مستقلة. | G01/G07 |
| A02 | VALIDATED لا يمر بلا جاهزية؛ SIGNED يتطلب دليل توقيع موثوقًا؛ تعديل الأصل بعده مرفوض أو تصحيح مرتبط؛ الفهرس مرتبط بملف/لقطة، والتسليم حدث منفصل؛ مسار الفهرسة المباشر المرصود يُعرض صراحةً. | G02/G11 |
| A03 | EXTRACT وSALE_CERT ومخرجات مماثلة لها مهام وآثار مختلفة؛ الاستئناف بعد مقاطعة يعيد نفس الدور/التصفية/templateVersion/hash أو يفشل صراحةً؛ إعادة الطلب نفسه لا تنشئ أثرًا جديدًا. | G05 |
| A04 | snapshot-at-sign غير قابل للتعديل ويحوي facts/clause/template versions وhash وsigned_at؛ تغيير سجل الأطراف لاحقًا لا يغيرها؛ المخرجات تشير إلى snapshotId وgenerated_at منفصل. | G02/G05 |
| A05 | نوع مستورد يبقى بعد إعادة التشغيل؛ مسارات البيع تنتج contractTypeId وclauseCode نفسها؛ المصدر يحفظ هوية البند وإصداره؛ شرط مفقود الحقل يُبلغ صراحةً؛ بند إلزامي لا يحذف بصمت؛ إصدار قالب لا يغير مسودة قديمة. | G01/G03/G04 |
| A06 | قالب محلي/محمول لا يحوي partyRoles أو لقطات الهوية؛ لا قيمة حساسة في نص ثابت غير مصرح؛ نسخ احتياطية مشفرة وفق سياسة واستعادة ذرية مع hashes؛ لا بيانات مكتب في الاختبار. | G06/G08 |
| A07 | مصفوفة 31×38 تبقى unknown بلا دليل؛ دعم الأنماط الخمسة؛ معاينة اصطناعية 1,000,000 تعيد 89,990 عند نفس rule_version الموثق، دون ادعاء قانونية النسب. | G05/G07 |
| A08 | الواجهة تعمل فعليًا فوق SQLite مشفر محلي أو adapter موثق؛ ترحيل IndexedDB واستعادة بعد إعادة التشغيل؛ نافذتان تتعارضان دون فقد؛ LAN اختياري ولا نقل سحابي افتراضي. | G08 |
| A09 | entity/company موحد عبر migration؛ شخصان بنفس الاسم بمعرفين؛ إصدار الطرف لا يغير لقطة العقد؛ تمثيل/قاصر/عقار/أصل ملكية مرجعي؛ قارئ الهوية اختياري ومعزول. | G09 |
| A10 | idempotency للمؤشر والتسليم وoutbox؛ إعادة إرسال لا تكرر أثرًا خارجيًا؛ محولات تسجيل/شهر/ضرائب/إعلانات تجريبية مع سجل حالة؛ أرشفة بايتات ومرفقات وmanifest. | G02/G08/G11 |
| A11 | --manifest يطابق الملفات المشمولة بعد البناء؛ استثناء صريح للملف نفسه؛ الاختبارات الحالية تبقى خضراء مع اختبارات الفجوات الجديدة؛ README/PDF/backlog لا تعرض أرقامًا قديمة كحالية. | G10 |
| A12 | فحص أسماء/أرقام مختلطة وRTL وهوامش/ترويسة/جداول/حواشٍ/صور حسب نطاق القالب؛ Word/طابعة فعلية بعينات مرخصة؛ لا اعتماد قانوني من بنية OOXML وحدها. | G12 |

### اختبارات إضافية مقترحة قبل اعتماد مخرجات الجهات

- **حظر PII:** قارن DOCX/HTML/PDF الناتجين مع قيم اصطناعية محجوبة، وفي الاستئناف بعد إعادة التشغيل؛ افحص النص الثابت والقالب والنسخ الاحتياطي.
- **التوقيع:** جرب توقيعًا بلا دليل، وتعديلًا بعده، وتغيير طرف أو قالب بعد التوقيع؛ الأصل واللقطات يجب أن تبقى ثابتة.
- **الفهرسة:** جرب فهرسة مباشرة مرصودة وفهرسة من لقطة توقيع؛ لا تفرض مسارًا غير مثبت، ولا تنشئ رقمًا مكررًا لنفس مكتب/سنة.
- **الاختبارات القانونية:** تُراجع القوالب والرسوم والمهل من مختص توثيق وجهات، لا من مولد Word أو AI.

<a id="evidence"></a>

## 08 — الأدلة ونتائج التشغيل وحدودها

### الفحوص الأصلية للمستودع

| الفحص | النتيجة | التفسير |
|---|---|---|
| `python verify.py` | نجح | 65 اختبار Node، 23 Python، OOXML لـ5 عينات، ومثال SQLite/Worker. |
| `PYTHONDONTWRITEBYTECODE=1 PLAYWRIGHT_BROWSERS_PATH=/opt/playwright/browsers python verify.py --full` | نجح | يشمل الاختبارات أعلاه، 5 أمثلة مواصفات، 20 workflow متصفح، 36 زوج فقرة DOCX، 0 طلب خارجي و0 أخطاء صفحة، وتطابق بايتات البيع بين المتصفح وWorker. |
| `python tests/spec_check.py` | نجح بعد تثبيت `openapi-spec-validator==0.7.2` | 5 أمثلة محمولة، 5 أوامر وإيصالات وقراءة؛ لا خادم HTTP استُخدم. |
| `python verify.py --full --manifest` | فشل عند checksum لـ`Matn-Editor.html` | فشل قبل تشغيل الفحوص؛ لا يُحسب فشل اختبار وظيفي. فحص 75 مدخلاً كشف 20 اختلافًا و27 ملفًا متتبعًا غير مذكور. |
| فحص المتصفح المنشور | قراءة `fetch_page` فقط | الصفحة أظهرت مثال البيع التجريبي؛ لا اختبار تفاعلي على المنشور أو مقارنة نشر/التزام. |

### الفحوص الجديدة Q01–Q18

هذه فحوص تمييز ببيانات اصطناعية؛ نجاح تشغيل probe لا يعني نجاح قبول المنتج. بعض النتائج تثبت خللًا.

| ID | الدليل | النتيجة الفعلية |
|---|---|---|
| Q01 | [probes.json](evidence/probes.json) | 7 مدخلات/25 بندًا/23 متغيرًا/15 دورًا/8 أنواع؛ لا company أو inheritance كنوع عقد. |
| Q02 | [probes.json](evidence/probes.json) | SIGNED بلا دليل/لقطة، تعديل بعده مقبول rev4، VALIDATED بلا جاهزية، ENFORCEABLE_COPY عند VALIDATED مسموح. |
| Q03 | [probes.json](evidence/probes.json) | T.sale بلا contractTypeId/clauseCode؛ البيع الكتالوجي يملكهما؛ readSource يفقد clauseCode مع بقاء section.id. |
| Q04 | [probes.json](evidence/probes.json) | شفعة ليست افتراضية؛ عند إدراجها يدويًا `rera_ref` غائب، والشرط يظهر البند رغم غياب الحقل. |
| Q05 | [probes.json](evidence/probes.json) | 15 دورًا تُختزل إلى 3 ملفات تعريف؛ مهام EXTRACT/SALE_CERT تتصادم، ومهمة واحدة لا تحفظ documentRole. |
| Q06 | [probes.json](evidence/probes.json) | لقطة طرف اصطناعية بقيت في قالب freshTemplate، المحلي والمحمول؛ قيم الحقول فُرغت. |
| Q07 | [probes.json](evidence/probes.json) | `{{price}}` خارج بند payment حُجب؛ `987654321` حرفيًا بقي؛ الأصل احتفظ بالقيمة وبند الثمن. |
| Q08 | [probes.json](evidence/probes.json) | rev31، آخر 30 من rev2 إلى rev31؛ verifyChain نجح على النافذة لا التاريخ الكامل. |
| Q09 | [probes.json](evidence/probes.json) | نوع مستورد ظهر ثم اختفى بعد إعادة تحميل الوحدة. |
| Q10 | [probes.json](evidence/probes.json) | G.applyRules أعاد خطأ شرط مفقود؛ prepareRoleView لم يعده وأظهر البند. |
| Q11 | [probes.json](evidence/probes.json) | UI kinds: individual/group/entity؛ SQLite: individual/group/company/minor/representative. |
| Q12 | [engine-probe.json](evidence/engine-probe.json) | export العام من DRAFT مقبول؛ export_check الصريح ENFORCEABLE_COPY مرفوض DRAFT. |
| Q13 | [engine-probe.json](evidence/engine-probe.json) | ENFORCEABLE_COPY عند VALIDATED مسموح؛ transition لا يستقبل signatureEvidence. |
| Q14 | [engine-probe.json](evidence/engine-probe.json) | تعديل بعد SIGNED مقبول rev4 مع بقاء SIGNED؛ 3 command receipts و0 إيصالات انتقال. |
| Q15 | [engine-probe.json](evidence/engine-probe.json) | 9 جداول؛ export مع role أعاد INVALID_COMMAND؛ pin بلا role. |
| Q16 | [engine-probe.json](evidence/engine-probe.json) | SQLite رفض `entity` وقبل `company`. |
| Q17 | [ui-probe.json](evidence/ui-probe.json) | نوع اصطناعي ظهر بعد الاستيراد ثم اختفى بعد إعادة تحميل المتصفح. |
| Q18 | [ui-probe.json](evidence/ui-probe.json) | EXTRACT وSALE_CERT ملفان مختلفان لكن مهمة/أثر واحد؛ الاستئناف أعاد بند الثمن والقيمة دون حجب؛ 0 طلب خارجي. |

### إعادة التشغيل

```bash
# من /home/user/Matn؛ فحوص المستودع، لا تعديل
PYTHONDONTWRITEBYTECODE=1 PLAYWRIGHT_BROWSERS_PATH=/opt/playwright/browsers python verify.py --full
# من أي مجلد؛ الفحوص الجديدة ببيانات اصطناعية فقط
node /home/user/matn-comparison/evidence/probes.js /home/user/Matn
python -B /home/user/matn-comparison/evidence/engine_probe.py /home/user/Matn
PLAYWRIGHT_BROWSERS_PATH=/opt/playwright/browsers python -B /home/user/matn-comparison/evidence/ui_probe.py /home/user/Matn
```

**الحدود:** Node/Python/Chromium هنا محليان. Q18 يحاكي الانقطاع بتعديل مهمة اصطناعية إلى pending في IndexedDB؛ لا يثبت انقطاعًا طبيعيًا أو تسربًا خارجيًا. Q12 يثبت غياب ربط role في مسار SQLite العام، لا تسربه. فحوص Word لا تعادل Microsoft Word/طابعة فعلية أو اعتمادًا مهنيًا. أدلة الدراسة السابقة قراءة/استعراض فقط؛ لم يُجرَ حفظ/توليد/توقيع/إرسال في النظام المرجعي.

<a id="appendix"></a>

## 09 — ملاحق ومسارات التسليم

| الملف | الغرض |
|---|---|
| [report.html](report.html) | النسخة العربية RTL ذات التنسيق، روابط ودليل؛ تعمل دون موارد خارجية. |
| [report.md](report.md) | النص القابل للقراءة والتحرير. |
| [report.pdf](report.pdf) | نسخة للطباعة (19 صفحة)؛ HTML المصدر مع روابط أدلة. |
| [comparison.json](comparison.json) | الفجوات والقبول والخطة ونتائج التشغيل بصيغة قابلة للمعالجة. |
| [output-mapping.csv](output-mapping.csv) / [JSON](output-mapping.json) | 38 مخرجًا/معاينة مع التقابل والمرجع. |
| [field-mapping.csv](field-mapping.csv) / [JSON](field-mapping.json) | 31 حقلًا مع التقابل والمرجع. |
| [evidence/](evidence/) | البرامج Q01–Q18 ونتائجها، سجل الفحوص، نتائج المتصفح وفحص manifest. |
| [manifest.json](manifest.json) | قائمة الملفات وبصماتها في حزمة المقارنة. |
| [الدراسة السابقة](reference/report.html) | المرجع E01–E25؛ يُحفظ منفصلًا ولا تُنسخ بياناته الحساسة. |

**الخصوصية:** لا أسماء عملاء أو هويات أو عناوين حقيقية في التقرير أو أدلة Q؛ أسماء/قيم الاصطناعية واضحة مثل `SYNTHETIC` و`987654321`. لا تتضمن الحزمة ملفات جلسة/كوكيز/حساب أو بيانات مكتب.
