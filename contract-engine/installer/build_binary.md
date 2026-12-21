# بناء الحزمة التنفيذية المستقلة (Desktop / Windows)

يستخدم التغليف التجاري ملف المواصفات الموحد `installer/matn_desktop.spec` لنقطة الدخول الرسمية `apps/desktop/web_main.py` مع فصل مجلد البرنامج عن بيانات المكتب (`OfficeData`) والترخيص (`License`).

## البناء على Windows (مُثبّت EXE مستقل)

```powershell
pwsh -File installer\windows\build_windows.ps1
```

ينفّذ السكربت الخطوات التالية آليًا:
1. بناء الواجهة الموحّدة (`web/build_web.py`) من أصولها المستقلة داخل `web/assets/`.
2. تغليف المحرّك و`PySide6` و`QtWebEngine` عبر `pyinstaller --clean -y installer/matn_desktop.spec`.
3. تجميع مُثبّت Windows (`installer/windows/matn.iss` عبر Inno Setup) بحيث يُثبَّت البرنامج في `Program\` وتُحفظ البيانات في `%LOCALAPPDATA%\Matn\OfficeData` مع وسم `uninsneveruninstall` لحماية قاعدة البيانات عند الترقية أو الإزالة.

## البناء اليدوي بـ PyInstaller (Linux / تطوير)

```bash
python3 -m pip install pyinstaller
python3 ../web/build_web.py
pyinstaller --clean -y installer/matn_desktop.spec
```

ملاحظات:
- مكتبة القوالب المرجعية **لا تُضمَّن** في الأرشيف أو المُثبّت التجاري.
- PDF يحتاج LibreOffice على الجهاز لأعلى أمانة؛ وإلا يعمل المُصيِّر النصّي البديل.
