# ADR-019 — واجهة React + TypeScript + Vite لبرنامج مَتْن

- **الحالة:** مُعتمَد للتشغيل المكتبي ومعاينة HTTP بعد اجتياز بوابة CI.
- **التاريخ:** 2026-12-25
- **السياق:** اكتمل نقل الشاشات الخمس إلى React + TypeScript. يلزم توحيد اختيار الواجهة بين سطح المكتب والمعاينة HTTP ومثبّت Linux، مع إبقاء Vanilla JS كمسار رجوع وعدم المساس بمحرك Python أو SQLite.

## القرار

1. **واجهة الإنتاج:** React 18 + TypeScript 5 + Vite 5 + TanStack Query 5 في `web/src/`. يخرج Vite صيغة IIFE إلى `web/build/matn-ui.js` و`web/build/matn-ui.css`، ثم يغلف `web/build_web.py --with-react-shell` هذه الملفات داخل `web/dist/react-shell.html` مستقل، دون أصول خارجية وبـCSP يعتمد SHA-256.
2. **مصدر الحقيقة:** Python (`contract-engine/core/ce`) وحده يملك قواعد الأعمال ودورة حياة العقود والتحقق والتفقيط وتحليل بنية العقد وإدارة الملفات وDOCX/PDF وقاعدة SQLite. React مسؤولة عن العرض والتفاعل وحالة الواجهة فقط.
3. **API الواجهة:** المكونات تستعمل `useCeApi()` و`ceApi` وTanStack Query. النقل محصور في `bridgeAdapter` عبر QWebChannel داخل سطح المكتب أو HTTP Bridge المصادق عليه في المعاينة. لا اتصال SQLite مباشر ولا `fetch('/api/ce')` داخل المكونات.
4. **سطح المكتب:** `apps/desktop/web_main.py` يختار `react-shell.html` أولًا من `web/dist` أو `desktop_runtime/web/dist`، ثم يحتفظ بـ`index.html` كرجوع عند غياب React. حزمة Windows تضمّن الملفين وترفض التجميع إن غابت React production shell.
5. **معاينة HTTP:** `server.js` يقدّم React من `/` و`/index.html` و`/react-shell`. يظل Vanilla متاحًا من `/vanilla-shell` فقط كمسار رجوع صريح. تشغيل سطح المكتب لا يعتمد على Express أو Node.js.
6. **تثبيت Linux:** يبني `installer/install.sh` React وVanilla بواسطة Node.js 20+ وnpm في مجلد مؤقت ولا يترك `node_modules` في مجلد المشروع؛ أو يستخدم الحزمتين المضمّنتين. يرفض التثبيت إن لم تتوفر React shell.
7. **الإبقاء المؤقت على Vanilla:** لا تُحذف `web/js/` أو `web/dist/index.html` حتى استكمال مصفوفة التكافؤ السلوكي واختبارات الوظائف ومسارات الفشل واعتماد قرار حذف مستقل.

## أوامر البناء والتحقق

```bash
npm ci
npm run typecheck
npm run test:ui
npm run build
npm run test:node
python3 verify.py --strict --require-webengine
```

تتضمن بوابة Windows تجميع PyInstaller وInno Setup وتشغيل `Matn.exe --smoke-test` داخل حزمة فعلية، والتحقق من React ready وQWebChannel وعمليات Python الأساسية والطباعة. نجاح اختبار React منفردًا لا يكفي لاعتماد المثبّت.

## الأدلة والحدود

- الترحيل للشاشات الخمس موثق في `docs/react-ui-migration.md`.
- تشغيل React داخل نسخة Windows مجمّعة اجتاز CI رقم 107 على الالتزام `f4c01294f913237b0d2f905fe33efd8704f9758d`.
- تغييرات Express ومثبّت Linux اللاحقة تحتاج اعتماد آخر CI على آخر `main` قبل اعتبارها مثبتة.
- لا توجد بعد ميزانيات أداء رقمية معتمدة لواجهة React؛ راجع `docs/performance.md` ولا تستنتج من قياسات محرك Python.

## خطة إنهاء مسار التراجع `/vanilla-shell` (بوابة مستقلة)

يبقى مسار Vanilla (`web/js/`, `web/dist/index.html`, `/vanilla-shell` في `server.js`) محفوظًا حتى تتحقق جميع الشروط التالية، ثم يُزال في PR مستقل:

1. اجتياز اختبار قبول ميداني كامل لواجهة React على جهاز Windows مكتبي حقيقي بحساب مستخدم قياسي (بما يشمل QWebChannel، واختيار الملفات، والإشعارات عبر `ToastProvider`).
2. مطابقة جميع الشاشات الخمس (`Dashboard`, `Reception`, `Editor`, `Models`, `Settings`) والنوافذ الحرجة مع نتائج اختبار التكافؤ السلوكي ومسارات الفشل.
3. تحديث مسارات التحميل والاختبارات التي تذكر `index.html` أو `/vanilla-shell` (`apps/desktop/web_main.py`, `server.js`, `tests/test_web_e2e.py`, `tests/test_desktop_web_shell.py`, `tests/test_react_shell_qwebengine.py`, `tests/test_server_security.js`, `contract-engine/installer/install.sh`, `contract-engine/installer/matn_desktop.spec`).
4. التحقق من بقاء فحوص `npm run typecheck` و`npm run test:ui` و`npm run build` و`verify.py` خضراء بالكامل بعد الإزالة.

