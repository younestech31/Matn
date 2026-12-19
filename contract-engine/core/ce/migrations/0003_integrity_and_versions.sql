-- 0003 — سلسلة الترقيم (NUM-01) · إصدارات بعد الاعتماد (VER-02) · مرفقات الوثائق
--        (REQ-DOC-01) · مفتاح ذرّية التصدير (OPS-01)

-- 1) سلسلة بصمات أرقام العقود: كل عقد يحمل بصمة سابقه وبصمته الخاصة.
ALTER TABLE acte ADD COLUMN chain_prev TEXT NOT NULL DEFAULT '';
ALTER TABLE acte ADD COLUMN chain_hash TEXT NOT NULL DEFAULT '';
ALTER TABLE acte ADD COLUMN chain_seq  INTEGER NOT NULL DEFAULT 0;

-- 2) مفتاح طلب مستقل لكل تصدير (Idempotency key)
ALTER TABLE generated_file ADD COLUMN idem_key TEXT NOT NULL DEFAULT '';
CREATE UNIQUE INDEX IF NOT EXISTS ux_generated_idem
    ON generated_file(acte_id, idem_key) WHERE idem_key <> '';

-- 3) مرفقات الوثائق الأصلية: الملف نفسه، بصمته، نوعه، وتاريخ الإرفاق
ALTER TABLE depot_document ADD COLUMN sha256 TEXT NOT NULL DEFAULT '';
ALTER TABLE depot_document ADD COLUMN bytes INTEGER NOT NULL DEFAULT 0;
ALTER TABLE depot_document ADD COLUMN mime TEXT NOT NULL DEFAULT '';
ALTER TABLE depot_document ADD COLUMN original_name TEXT NOT NULL DEFAULT '';
ALTER TABLE depot_document ADD COLUMN attached_at TEXT NOT NULL DEFAULT '';

-- 4) إصدارات المسوّدة بعد الاعتماد: المسوّدة تصبح نسخة مرقّمة، والاعتماد يُربط بها.
--    يُعاد بناء الجدولين لأن القيد UNIQUE(acte_id) يمنع تعدّد الإصدارات.
CREATE TABLE brouillon_v2 (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    acte_id       INTEGER NOT NULL REFERENCES acte(id) ON DELETE CASCADE,
    modele_id     INTEGER REFERENCES act_modele(id),
    markdown      TEXT NOT NULL DEFAULT '',
    direction     TEXT NOT NULL DEFAULT 'RTL',
    frozen        INTEGER NOT NULL DEFAULT 0,
    revision_no   INTEGER NOT NULL DEFAULT 1,
    superseded_by INTEGER REFERENCES brouillon_v2(id),
    reason        TEXT NOT NULL DEFAULT '',
    created_at    TEXT NOT NULL DEFAULT '',
    updated_at    TEXT NOT NULL
);
INSERT INTO brouillon_v2 (id, acte_id, modele_id, markdown, direction, frozen,
                          revision_no, updated_at, created_at)
    SELECT id, acte_id, modele_id, markdown, direction, frozen, 1, updated_at, updated_at
    FROM brouillon;

-- إعادة بناء `brouillon` تُسقط صفوف الجداول التابعة عبر ON DELETE CASCADE،
-- لذلك تُحفظ أولًا ثم تُستعاد (وإلا فُقدت المتغيرات وسجل المراجعات — P0).
CREATE TABLE _brouillon_variable_bak AS SELECT * FROM brouillon_variable;
CREATE TABLE _revision_bak AS SELECT * FROM revision;
DROP TABLE brouillon;
ALTER TABLE brouillon_v2 RENAME TO brouillon;
DELETE FROM brouillon_variable;
INSERT INTO brouillon_variable (id, brouillon_id, name, vtype, value)
    SELECT id, brouillon_id, name, vtype, value FROM _brouillon_variable_bak;
DELETE FROM revision;
INSERT INTO revision (id, brouillon_id, actor, created_at, snapshot_md, diff, reason)
    SELECT id, brouillon_id, actor, created_at, snapshot_md, diff, reason
    FROM _revision_bak;
DROP TABLE _brouillon_variable_bak;
DROP TABLE _revision_bak;
CREATE INDEX IF NOT EXISTS ix_brouillon_acte ON brouillon(acte_id, revision_no);

CREATE TABLE attestation_v2 (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    acte_id     INTEGER NOT NULL REFERENCES acte(id) ON DELETE CASCADE,
    number      TEXT NOT NULL UNIQUE,
    signer      TEXT NOT NULL,
    created_at  TEXT NOT NULL,
    brouillon_sha TEXT NOT NULL,
    docx_sha    TEXT NOT NULL,
    doc_path    TEXT NOT NULL DEFAULT '',
    notes       TEXT NOT NULL DEFAULT '',
    revision_no INTEGER NOT NULL DEFAULT 1,
    superseded_by INTEGER
);
INSERT INTO attestation_v2 (id, acte_id, number, signer, created_at, brouillon_sha,
                            docx_sha, doc_path, notes, revision_no)
    SELECT id, acte_id, number, signer, created_at, brouillon_sha, docx_sha,
           doc_path, notes, 1 FROM attestation;
DROP TABLE attestation;
ALTER TABLE attestation_v2 RENAME TO attestation;
CREATE INDEX IF NOT EXISTS ix_attestation_acte ON attestation(acte_id, revision_no);

-- إعادة إنشاء مشغّلات الثبات على الجدولين الجديدين
CREATE TRIGGER IF NOT EXISTS attestation_no_update
BEFORE UPDATE ON attestation
BEGIN
    SELECT RAISE(ABORT, 'attestation is immutable (REQ-VER-01)');
END;

CREATE TRIGGER IF NOT EXISTS attestation_no_delete
BEFORE DELETE ON attestation
BEGIN
    SELECT RAISE(ABORT, 'attestation is immutable (REQ-VER-01)');
END;
