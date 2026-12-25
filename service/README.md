# محرك مرجعي تجريبي مستقل (`service/`)

> **تنبيه معماري مهم:** هذا المجلد **ليس** محرك الإنتاج الذي يعتمد عليه تطبيق **مَتْن (Matn)**.

| المسار | الدور الفعلي |
| :--- | :--- |
| `contract-engine/core/ce/` (`ce.service.Engine`) | **محرك الإنتاج الوحيد** المستخدم في تطبيق سطح المكتب (`PySide6` + `QWebEngineView` + `QWebChannel`) وفي جسر المعاينة (`server/ce_bridge.py`). |
| `service/` (`service/engine.py`, `service/schema.sql`, `service/demo.py`) | **نموذج أولي / تجربة مرجعية مستقلة** لها مخطط SQLite ونموذج مسودات ومستخدمين مختلفان عن التطبيق الحقيقي. يُستخدم فقط لتشغيل `service/demo.py` واختباراته الخاصة (`tests/test_engine.py`). |

لا تُضف ميزات أو إصلاحات لبرنامج مَتْن الفعلي داخل `service/`، ولا تخلط بين مخطط `service/schema.sql` ومخطط قاعدة بيانات المكتب في `contract-engine/core/ce/`.
