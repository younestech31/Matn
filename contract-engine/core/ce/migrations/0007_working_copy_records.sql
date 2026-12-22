-- 0007 — إدارة دورة حياة نسخة العمل المحلية (ملف عمل حي واحد لكل عقد وقالب)
-- هذا الترحيل تراكمي فقط ولا يحذف أو يعدّل أي سجل في generated_file أو brouillon أو الأصول الرسمية.

CREATE TABLE IF NOT EXISTS working_copy (
    id                 INTEGER PRIMARY KEY AUTOINCREMENT,
    depot_id           INTEGER NOT NULL REFERENCES depot(id) ON DELETE CASCADE,
    template_key       TEXT NOT NULL DEFAULT 'acte',
    revision_no        INTEGER NOT NULL DEFAULT 1,
    rel_path           TEXT NOT NULL,
    file_sha256        TEXT NOT NULL,
    draft_fingerprint  TEXT NOT NULL,
    file_bytes         INTEGER NOT NULL DEFAULT 0,
    status             TEXT NOT NULL DEFAULT 'up_to_date',
    last_generated_at  TEXT NOT NULL,
    updated_at         TEXT NOT NULL,
    UNIQUE(depot_id, template_key)
);

CREATE INDEX IF NOT EXISTS ix_working_copy_depot ON working_copy(depot_id);
