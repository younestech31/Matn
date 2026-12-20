# بناء ملف تنفيذي واحد (اختياري)

لا يحتاج التطبيق إلى تنفيذ ثنائي؛ `installer/install.sh` يكفي. إن رغبت في ملف واحد للنقطة الرسمية `apps/desktop/web_main.py`:

```bash
python3 -m pip install pyinstaller
python3 ../web/build_web.py
pyinstaller --noconfirm --windowed --name contract-engine \
  --add-data "core/ce/migrations:ce/migrations" \
  --add-data "../web/dist/index.html:desktop_runtime/web/dist" \
  --add-data "../server/ce_bridge.py:desktop_runtime/server" \
  --add-data "../server/ce_methods.json:desktop_runtime/server" \
  --paths core \
  --hidden-import PySide6.QtCore \
  --hidden-import PySide6.QtWebChannel \
  --hidden-import PySide6.QtWebEngineWidgets \
  apps/desktop/web_main.py
```

ملاحظات:
- مكتبة القوالب **لا تُضمَّن** (بحسب قرار المستودع: القوالب خارج git ولا تُوزَّع).
  انسخ `assets/templates/source/` يدويًا إلى جانب الملف التنفيذي عند الاستخدام.
- PDF يحتاج LibreOffice على الجهاز لأعلى أمانة؛ وإلا يعمل المُصيِّر النصّي البديل.
