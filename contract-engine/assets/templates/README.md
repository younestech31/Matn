# مكتبة القوالب الرسمية

> لمَتْن مكتبة قوالب رسمية واحدة. قوالب DOCX الرسمية الـ17 هي مصدر الإنتاج.
>
> *Matn has one official template library. The 17 official DOCX templates are the production source.*

```
assets/templates/
├── matn/<key>.docx      17 قالبًا رسميًا، محفوظة بايتًا ببايت
├── manifest_matn.json   البيان الوحيد
└── inventory.json       جرد بنيوي مشتق من الملفات (أجزاء، أقسام، فقرات، جداول، رموز)
```

النماذج رسمية وليست من تأليف مَتْن؛ البرنامج يخزّنها ويتحقق منها ويملؤها فقط.

## البيان

| الحقل | المعنى |
|---|---|
| `key`, `file`, `label` | مفتاح الوثيقة، اسم الملف، التسمية العربية |
| `bytes`, `sha256` | حجم الملف المشحون وبصمته |
| `original_sha256` | بصمة الملف الرسمي الأصلي |
| `reference_path` | مساره في المصدر الرسمي |
| `transformations` | سجل أي تعديل معتمد؛ فارغ حاليًا لكل الملفات |

إن اختلفت `sha256` عن `original_sha256` بلا سجل في `transformations` رُفض الملف.

## القواعد

1. **لا مولّد ولا مسار بديل.** لا سكربت يكتب في `matn/`، ولا يُستبدل ملف ناقص بغيره.
2. **المكتبة كاملة أو مرفوضة.** `library.check_library()` هي الفحص الوحيد (17 ملفًا بأحجامها
   وبصماتها، بلا DOCX زائد)، ويستعملها `tools/verify_library.py` و`installer/install.sh`
   و`build_package.py` و`verify_package.py` و`matn_desktop.spec` وإقلاع الجسر.
3. **الإصلاح آمن.** `library.install()` يعيد كتابة القالب الناقص أو المختلف فقط، ولا يمس بيانات المكتب.
4. **التصيير على نسخة.** ملء الرموز والترقيم يجريان على نسخة الإخراج؛ القالب لا يتغيّر.
5. **لا اختلاق.** ثمانية أنواع بلا قالب رسمي (`MISSING_IN_REFERENCE`) و`reference` (`BROKEN_PATH`).
6. **تعديل قالب** يتطلّب توثيقه في `transformations` ومعاينته بصريًا في Word قبل اعتماده، ثم
   `python3 tools/verify_library.py --write-inventory`.
