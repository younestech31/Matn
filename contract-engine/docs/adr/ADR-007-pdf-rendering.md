# ADR-007 — سياسة توليد PDF وموثوقية التنسيق

- **الحالة:** مُحدَّث ومُعتمَد (2026-12-21)
- **السياق:** الوثيقة القانونية الرسمية هي ملف DOCX النهائي؛ أما PDF فمشتقّ للقراءة والأرشفة أو التسليم، ولا يجوز ادّعاء مطابقة بصرية لم تُتحقَّق فعليًا.

## القرار
1. **المرجع الأول للقبول النهائي:** **Microsoft Word على Windows** هو المرجع الأساسي لتحديث حقول Word (`PAGE`، `NUMPAGES`، `IF`، `updateFields`)، وضبط تخطيط الصفحات العربية، وتوليد PDF الرسمي النهائي.
2. **المحوّل الداخلي (LibreOffice):** يُستخدَم عند توفّره (`renderer = "libreoffice"`) لإنتاج PDF داخل التطبيق، مع إرجاع `word_verified = false` وتنبيه بوجوب التحقق النهائي من الحقول والتنسيق عبر Microsoft Word على Windows قبل الاعتماد الرسمي.
3. **المُصيِّر النصي البديل (`fallback-text-rtl`):** مخصّص **للمعاينة غير الرسمية فقط** (`faithful = false`، `official_pdf = false`، `delivery_allowed = false`). لا يُسمح بتسليمه كأصل رسمي، ويُرفَض تلقائيًا عند تمرير `official_only=True` إلى `export_pdf()`.
4. **الأرشفة القانونية:** تحفظ الخزنة المشفّرة **ملف DOCX** وبصمته SHA-256 بوصفه الأصل القانوني.

## الأدلة
`core/ce/export.py::to_pdf`، `core/ce/services/export_service.py::export_pdf`،
`tests/test_docx_ooxml_and_pagination.py`.
