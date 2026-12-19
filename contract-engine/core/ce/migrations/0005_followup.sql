-- 0005 — متابعة النواقص (المرحلة 1 من خطة المنتج)
--   1) سجل محاولات الاتصال والإشعارات لكل ملف إيداع (لا يُحذف ولا يُعدَّل)
--   2) إعدادات قابل للضبط: حدّ التأخر، ومهلة التذكير، وقناة التذكير الافتراضية
--
-- السجل مرجع سلوكي: «من اتصل بمن، ومتى، وبأي نتيجة، وماذا بعد» — يخدم مباشرة
-- القاعدة الأولى للمنتج: «لا يضيع عقد عند الموثّق».

CREATE TABLE IF NOT EXISTS depot_followup (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    depot_id    INTEGER NOT NULL REFERENCES depot(id) ON DELETE CASCADE,
    kind        TEXT    NOT NULL DEFAULT 'note',   -- call | sms | letter | visit | note
    channel     TEXT    NOT NULL DEFAULT '',       -- هاتف/بريد/حضور… تفصيل القناة
    contact     TEXT    NOT NULL DEFAULT '',       -- الطرف الذي جُرّب الاتصال به
    outcome     TEXT    NOT NULL DEFAULT '',       -- answered | no_answer | promised | sent | other
    note        TEXT    NOT NULL DEFAULT '',
    next_action_at TEXT NOT NULL DEFAULT '',       -- موعد المتابعة التالية (YYYY-MM-DD)
    missing_count INTEGER NOT NULL DEFAULT 0,      -- عدد النواقص لحظة التسجيل
    actor       TEXT    NOT NULL DEFAULT 'local',
    created_at  TEXT    NOT NULL
);

CREATE INDEX IF NOT EXISTS ix_followup_depot ON depot_followup(depot_id, created_at);
CREATE INDEX IF NOT EXISTS ix_followup_next  ON depot_followup(next_action_at);
