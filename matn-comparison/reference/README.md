# حزمة التدقيق السلوكي — محرر العقود

ابدأ من [report.html](report.html) أو [report.pdf](report.pdf). النسخة النصية: [report.md](report.md).

## المحتويات

- `audit.json`: ملخص معقّم شامل، 25 محور دليل، 31 حقلاً، 38 مخرجاً/معاينة، 1178 خلية إسقاط.
- `evidence/session.har`: HAR جزئي معقّم من الجلسة (23 مدخلاً)، وليس مسار عقد كاملاً.
- `evidence/dom_summary.json`: ملخص DOM آمن دون أسماء أو نصوص عقود.
- `evidence/dom_fragments.json`: أجزاء DOM معقّمة للمحددات الرئيسية.
- `evidence/screens/`: 28 لقطة مقصوصة ومعقّمة.
- `evidence/template_tokens.json`: 112 رمزاً/اسماً من تعليمات القوالب.
- `evidence/session-js.zip`: 74 حزمة JS حملها المتصفح فعلاً، مع manifest وSHA-256.
- `evidence/projection_matrix.csv` و`projection.html`: المصفوفة الكاملة.
- `diagrams/`: مصادر Mermaid وSVG أصلية.
- `manifest.json`: فهرس الملفات وSHA-256.

## الحدود

لم يُحفظ عقد أو نموذج أو قالب، ولم يُولّد أو يُنزّل أو يُوقّع مخرج، ولم يُرسل تسجيل أو شهر. لا توجد بيانات اعتماد أو cookies أو أسماء أشخاص أو نصوص عقود/بنود/قوالب في التسليم. أي سلوك خادمي غير مرصود يبقى `Unknown`.
