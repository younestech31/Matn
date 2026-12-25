# مَتْن — خطة الإغلاق الموحّدة (25 ديسمبر 2026)

**المرجع:** مراجعة الالتزام `d8ede8c7b70f5c550541a623c41239cdc27b39de`  
**المرحلة الحالية:** **نسخة تجريبية متقدمة** — فرض الترخيص مجمّد عمدًا (`LICENSING_ENFORCEMENT_PAUSED = True`).

## جدول الحالة والمهام

| المعرّف | الأولوية | المهمة | الحالة الحالية | المرجع / الملفات |
| :--- | :---: | :--- | :--- | :--- |
| `MATN-P0-01` | P0 (عند الإصدار التجاري) | إعادة تفعيل فرض الترخيص (`LICENSING_ENFORCEMENT_PAUSED = False`) وتحديث اختبارات البوابة | **مؤجّل عمدًا — المرحلة التجريبية مستمرة** | `contract-engine/core/ce/licensing.py:229`, `tests/test_ce_parity.py:1187`, `tests/test_qa_licensing.py:327`, `.github/workflows/ci.yml:31,104` |
| `MATN-P0-02` | P0 (عند الإصدار التجاري) | توقيع `Matn.exe` والمثبّت بـ Authenticode ونشر release artifacts للوسوم | **يتطلب شهادة توقيع وبيئة Windows CI** | `.github/workflows/ci.yml`, `contract-engine/installer/windows/build_windows.ps1` |
| `MATN-P1-01` | P1 | حسم سياسة `max_devices` (وصفي حاليًا مع ربط `device_id`) | **الواجهة موثّقة بصدق (`وصفي`) — القرار التجاري مفتوح** | `web/src/features/settings/LicenseSection.tsx:312-314`, `contract-engine/tools/matn_license_issuer.py:19-20,251-252` |
| `MATN-P1-02` | P1 | التحقق الفعلي من حقول `PAGE`/`NUMPAGES`/`IF` داخل Microsoft Word على Windows | **قائمة التحقق أُضيفت — ينتظر اختبار Word الفعلي** | `contract-engine/docs/adr/ADR-018-template-independence-and-dynamic-pagination.md` |
| `MATN-P1-03` | P1 | اختبار قبول Windows بحساب قياسي (DPAPI / Credential Manager / BitLocker / استعادة `.ceb` كبيرة) | **توصية BitLocker موثّقة — ينتظر جهاز Windows نظيف** | `README-AR.md`, `contract-engine/docs/limits.md`, `contract-engine/docs/adr/ADR-016-storage-boundary-and-pii-inventory.md` |
| `MATN-P1-04` | P1 | الاعتماد القانوني للنصوص وحقوق إعادة توزيع القوالب الـ 17 (والبتّ في الأنواع الـ 9) | **يتطلب مراجعة قانونية خارجية** | `contract-engine/assets/templates/manifest_matn.json`, `contract-engine/docs/library-parity.md` |
| `MATN-P2-01` | P2 | حماية الفرع `main` على GitHub وفرض نجاح فحوص Linux وWindows | **يتطلب إعداد Ruleset في GitHub UI** | `.github/workflows/ci.yml` |
| `MATN-P2-02` | P2 | توضيح وعزل نموذج `service/` عن محرك الإنتاج `contract-engine/core/ce/` وتصحيح عدد القوالب الناقصة (9) | **تم التوثيق** | `service/README.md`, `service/engine.py`, `service/demo.py`, `ARCHITECTURE-BOUNDARIES.md`, `contract-engine/docs/architecture.md` |
| `MATN-P2-03` | P2 | توثيق بوابة إنهاء مسار التراجع `/vanilla-shell` دون حذفه مبكرًا | **تم توثيق خطة الإزالة** | `contract-engine/docs/adr/ADR-019-react-typescript-vite-ui.md` |
| `MATN-P2-04` | P2 | توحيد تقارير المراجعة ووسم تقارير 24 ديسمبر كلقطات تاريخية | **تم التنظيم** | `reviews/2026-12-24-release-readiness.md`, `public/assets/aistudio/Matn-Repository-Audit-2026-12-24_4c91ef59.md` |

## إعداد حماية الفرع `main` المقترح في GitHub (`MATN-P2-01`)

1. تفعيل Branch Ruleset أو Branch Protection على الفرع `main`.
2. منع الدفع المباشر (`Require a pull request before merging`) ومنع `force-push` وحذف الفرع.
3. فرض نجاح فحوص الحالة المطلوبة (Linux `verify` + Windows `windows-build`) قبل السماح بالدمج.
