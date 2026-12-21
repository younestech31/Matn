# ADR-006 — تسوية عدد القوالب: 28 ← 26 ← 17

- **الحالة:** مُعتمَد (تصحيح لرقم في الدراسة)
- **السياق:** الدراسة تذكر «28 قالب عرض»، والصفحة المرجعية تُظهر 26 صفًا، منها 17
  ملف DOCX قابل للتنزيل. لا يجوز تجاوز الفرق بصمت ولا باختلاق قوالب.

## القرار
1. **الرقم المرجعي هو 26 نوعًا** (عدّ صفّي موثَّق)، والـ28 كانت عدًّا لعناوين الأقسام — `ملاحظ`.
2. الحالات تُسجَّل كما هي في `template_registry`:
   `INSTALLED`، `BROKEN_PATH` (1: `reference.docx` ⇒ 404)،
   `MISSING_IN_REFERENCE` (8).
3. **الفصل بين قوالب مَتْن والمرجع القديم (تحديث 2026-12-21):**
   - قوالب مَتْن المملوكة توضع في `assets/templates/matn/` مع `manifest_matn.json` (الإصدار، البصمة SHA-256، الوصفة الإنتاجية).
   - تبقى ملفات `assets/templates/source/` كمرجع تاريخي مقصور على التشخيص الداخلي فقط ولا تُحذَف قبل استبدالها الموثَّق، **ولا تُدرَج افتراضيًا في الحزم التجارية** (`build_package.py` لا يشترط الـ17 ملفًا ويستبعد `source/` إلا مع `--include-legacy-reference`).
   - يُعطى `assets/templates/matn/` أولوية التثبيت مع تسجيل `origin` (`matn_owned` مقابل `legacy_reference`).
4. الواجهة تُظهر الحالة لكل صف، وتُرفض محاولة تصدير أي نوع غير `INSTALLED`.
5. **لا يُنشأ** أي قالب بديل للثمانية الناقصة؛ تبقى قيد «غامض» حتى توفير قوالب مَتْن معتمدة.

## الأدلة
`docs/library-parity.md`، `docs/adr/ADR-018-template-independence-and-dynamic-pagination.md`،
`core/ce/library.py::DOC_TYPES`، `core/ce/recipes.py::DOCUMENT_RECIPES`،
`installer/build_package.py`، `tests/test_docx_ooxml_and_pagination.py`.
