# حزمة مقارنة Matn بالدراسة السلوكية

ابدأ من [report.html](report.html) أو [report.pdf](report.pdf). النص القابل للتحرير: [report.md](report.md). هذه مقارنة فنية جافة عربية RTL، لا تعديل للمستودع ولا اعتماد مهني.

## المحتويات

- `comparison.json`: فجوات مرتبة، أدلة، خطة تطوير واختبارات قبول.
- `field-mapping.csv` / `field-mapping.json`: 31 حقلًا مرجعيًا.
- `output-mapping.csv` / `output-mapping.json`: 38 مخرجًا/معاينة مرجعية.
- `evidence/`: Q01–Q18 ونتائجها، سجل `verify.py --full`، نتائج المتصفح، وmanifest للمستودع المفحوص.
- `reference/`: نسخة معقّمة كاملة من الدراسة المرجعية السابقة لتعمل روابطها داخل الحزمة دون الاعتماد على مسار خارجي.
- `manifest.json`: بصمات ملفات حزمة المقارنة باستثناء manifest نفسه.
- `FONT-LICENSE.txt`: ترخيص IBM Plex Sans Arabic المضمّن في HTML.

## إعادة تشغيل الأدلة

```bash
node evidence/probes.js /home/user/Matn
python -B evidence/engine_probe.py /home/user/Matn
PLAYWRIGHT_BROWSERS_PATH=/opt/playwright/browsers python -B evidence/ui_probe.py /home/user/Matn
```

لإعادة بناء التقرير محليًا: `python build_report.py` ثم `python render_pdf.py`. متطلبات أدوات التقرير في `requirements.txt`. فحص المستودع الأصلي: `PYTHONDONTWRITEBYTECODE=1 PLAYWRIGHT_BROWSERS_PATH=/opt/playwright/browsers python verify.py --full` من `/home/user/Matn`.

## الحدود

التزام المستودع: `b996cfe8fa240a3be9347b53b839c648d5016d58`. لا بيانات مكتب حقيقية ولا جلسة/كوكيز/حساب في الحزمة. Q18 يحاكي انقطاعًا بتعديل مهمة اصطناعية في IndexedDB؛ لا يثبت تسربًا خارجيًا أو انهيارًا طبيعيًا. المرجع نفسه لم يثبت توقيعًا أو تسليمًا فعليًا أو توليد مخرجات رسمية.
