# ADR-006 — تسوية عدد القوالب: 28 ← 26 ← 17

- **الحالة:** مُعتمَد (تصحيح لرقم في الدراسة)
- **السياق:** الدراسة تذكر «28 قالب عرض»، والصفحة المرجعية تُظهر 26 صفًا، منها 17
  ملف DOCX قابل للتنزيل. لا يجوز تجاوز الفرق بصمت ولا باختلاق قوالب.

## القرار
1. **الرقم المرجعي هو 26 نوعًا** (عدّ صفّي موثَّق)، والـ28 كانت عدًّا لعناوين الأقسام — `ملاحظ`.
2. الحالات تُسجَّل كما هي في `template_registry`:
   `INSTALLED`، `BROKEN_PATH` (1: `reference.docx` ⇒ 404)،
   `MISSING_IN_REFERENCE` (8).
3. **مكتبة رسمية واحدة (تحديث 2026-12-21):** الملفات الـ17 الرسمية في `assets/templates/matn/`
   هي مصدر الإنتاج الوحيد، بايتًا ببايت، ببيان واحد `manifest_matn.json`. حُذفت المكتبة المصطنعة
   ومجلد `source/` وكل مسار بديل؛ لا يُقبل ملف ناقص أو مختلف البصمة (ADR-018).
4. الواجهة تُظهر الحالة لكل صف، وتُرفض محاولة تصدير أي نوع غير `INSTALLED`.
5. **لا يُنشأ** أي قالب بديل للثمانية الناقصة؛ تبقى قيد «غامض» حتى توفير ملفاتها الرسمية.

## الأدلة
`docs/library-parity.md`، `docs/adr/ADR-018-template-independence-and-dynamic-pagination.md`،
`core/ce/library.py::DOC_TYPES`، `core/ce/recipes.py::DOCUMENT_RECIPES`،
`installer/build_package.py`، `tests/test_docx_ooxml_and_pagination.py`.
