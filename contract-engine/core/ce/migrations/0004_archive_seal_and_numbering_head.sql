-- 0004 — ختم مستقل لحزم الأرشيف (ARCH-01) + نقطة تحقق لسلسلة الترقيم (NUM-01)
--
-- ختم الأرشيف: بصمة manifest محفوظة في القاعدة، فلا يكفي العبث بالملف نفسه.
CREATE TABLE IF NOT EXISTS archive_seal (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    acte_id         INTEGER NOT NULL REFERENCES acte(id) ON DELETE CASCADE,
    folder          TEXT NOT NULL UNIQUE,
    manifest_sha256 TEXT NOT NULL,
    files           INTEGER NOT NULL DEFAULT 0,
    created_at      TEXT NOT NULL,
    note            TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS ix_archive_seal_acte ON archive_seal(acte_id);

-- نقطة تحقق سلسلة الترقيم: آخر تسلسل وبصمته وعدد العقود. حذف آخر عقد
-- (أو أي عقد) يجعل القاعدة والشيك بوينت مختلفين => كشف فوري.
CREATE TABLE IF NOT EXISTS numbering_head (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    year        INTEGER NOT NULL UNIQUE,
    last_seq    INTEGER NOT NULL DEFAULT 0,
    last_hash   TEXT NOT NULL DEFAULT '',
    acts        INTEGER NOT NULL DEFAULT 0,
    updated_at  TEXT NOT NULL DEFAULT ''
);
