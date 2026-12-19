# بناء ملف تنفيذي واحد (اختياري)

لا يحتاج التطبيق إلى تنفيذ ثنائي؛ `installer/install.sh` يكفي. إن رغبت في ملف واحد:

```bash
python3 -m pip install pyinstaller
pyinstaller --noconfirm --windowed --name contract-engine \
  --add-data "core/ce/migrations:ce/migrations" \
  --paths core \
  --hidden-import PySide6.QtCore \
  apps/desktop/main.py
```

ملاحظات:
- مكتبة القوالب **لا تُضمَّن** (بحسب قرار المستودع: القوالب خارج git ولا تُوزَّع).
  انسخ `assets/templates/source/` يدويًا إلى جانب الملف التنفيذي عند الاستخدام.
- PDF يحتاج LibreOffice على الجهاز لأعلى أمانة؛ وإلا يعمل المُصيِّر النصّي البديل.
