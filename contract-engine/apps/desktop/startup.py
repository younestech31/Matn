"""منطق الإقلاع بلا واجهة: فتح الخزنة والقفل عند الترك.

يعيش هنا لا في `main.py` لأنه منطق يُختبر بلا PySide6: بيئة التشغيل الآلي
(لقطات، فحوص، خدمة) تحتاج قرارًا واضحًا: هل تُفتح الخزنة؟ ومتى تُقفل؟
"""
from __future__ import annotations

import os


def unlock_at_launch(engine, environ=None, prompt=None) -> bool:
    """فتح الخزنة عند الإقلاع: البيئة أولًا ثم الحوار.

    * ``CE_PASSPHRASE`` موجودة ⇒ تُستعمل، وإن كانت خاطئة يُرفض الإقلاع بلا
      حوار صامت (التشغيل الآلي لا يملك من يجيب).
    * لا توجد ⇒ يُسأل الموظّف؛ ``prompt`` يعيد النصّ أو ``None`` للإلغاء.
    * الخزنة غير مقفلة ⇒ لا شيء يُفعل.
    """
    environ = os.environ if environ is None else environ
    if not engine.locked:
        return True
    value = (environ.get("CE_PASSPHRASE") or "").strip()
    if value:
        try:
            engine.unlock_encryption(value)
            return True
        except Exception:  # noqa: BLE001 - الفشل يعني: لا إقلاع
            return False
    if prompt is None:
        return False
    answer = prompt()
    if answer is None:
        return False
    try:
        engine.unlock_encryption(answer)
        return True
    except Exception:  # noqa: BLE001
        return False


def idle_should_lock(last_activity: float | None, now: float, minutes: int) -> bool:
    """هل مضى وقت الترك المطلوب؟ (0 = معطّل، ولا نشاط مسجَّل = لا قفل)."""
    if not minutes or int(minutes) <= 0:
        return False
    if last_activity is None:
        return False
    return (now - last_activity) >= int(minutes) * 60


def should_offer_wizard(engine, environ=None) -> bool:
    """هل يُعرض معالج الإعداد الأول؟ (لا هوية مكتملة، ولا تخطٍّ صريح)."""
    environ = os.environ if environ is None else environ
    if (environ.get("CE_SKIP_WIZARD") or "").strip():
        return False
    try:
        return not engine.identity_status()["complete"]
    except Exception:  # noqa: BLE001 - معالج لا يُسقط برنامجًا
        return False
