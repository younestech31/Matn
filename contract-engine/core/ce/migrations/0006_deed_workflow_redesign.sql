-- 0006 — إعادة تصميم دورة عمل العقد:
--   1) التحرير والمراجعة المبدئية على الإيداع قبل الفهرسة (brouillon.depot_id)
--   2) نسخة عمل للمراجعة وبصمتها قبل الاعتماد (working_copy_*)
--   3) فصل الاعتماد عن الفهرسة مع فرض قاعدة الاتجاه الواحد: is_indexed => is_approved
--   4) تواريخ الإمضاء المرتّبة (signing_date) وقاعدة الاختيار القابلة للتهيئة

-- 1) أعمدة الاعتماد والفهرسة وقاعدة تاريخ الإمضاء في الإيداع
ALTER TABLE depot ADD COLUMN is_approved INTEGER NOT NULL DEFAULT 0;
ALTER TABLE depot ADD COLUMN approved_at TEXT NOT NULL DEFAULT '';
ALTER TABLE depot ADD COLUMN is_indexed INTEGER NOT NULL DEFAULT 0;
ALTER TABLE depot ADD COLUMN indexed_at TEXT NOT NULL DEFAULT '';
ALTER TABLE depot ADD COLUMN signing_date_rule TEXT NOT NULL DEFAULT '';

-- تعبئة الأعمدة للسجلات السابقة دون المساس ببياناتها
UPDATE depot SET state = 'DRAFTED' WHERE state = 'REVIEW';

UPDATE depot
SET is_approved = 1,
    approved_at = COALESCE(
        (SELECT MAX(att.created_at) FROM attestation att
         JOIN acte a ON a.id = att.acte_id
         WHERE a.depot_id = depot.id),
        created_at
    )
WHERE state IN ('APPROVED','EXPORTED','REGISTERED','PUBLISHED','DELIVERED','ARCHIVED')
   OR EXISTS (
       SELECT 1 FROM attestation att
       JOIN acte a ON a.id = att.acte_id
       WHERE a.depot_id = depot.id
   );

UPDATE depot
SET is_indexed = 1,
    indexed_at = COALESCE(
        (SELECT a.created_at FROM acte a WHERE a.depot_id = depot.id),
        created_at
    )
WHERE is_approved = 1
  AND EXISTS (SELECT 1 FROM acte a WHERE a.depot_id = depot.id);

-- 2) إعادة بناء جدول المسوّدات ليُربط بالإيداع أساسًا، مع إبقاء acte_id اختياريًا
CREATE TABLE _brouillon_variable_bak AS SELECT * FROM brouillon_variable;
CREATE TABLE _revision_bak AS SELECT * FROM revision;

CREATE TABLE brouillon_v3 (
    id                       INTEGER PRIMARY KEY AUTOINCREMENT,
    depot_id                 INTEGER NOT NULL REFERENCES depot(id) ON DELETE CASCADE,
    acte_id                  INTEGER REFERENCES acte(id) ON DELETE SET NULL,
    modele_id                INTEGER REFERENCES act_modele(id),
    markdown                 TEXT NOT NULL DEFAULT '',
    direction                TEXT NOT NULL DEFAULT 'RTL',
    frozen                   INTEGER NOT NULL DEFAULT 0,
    revision_no              INTEGER NOT NULL DEFAULT 1,
    superseded_by            INTEGER REFERENCES brouillon_v3(id),
    reason                   TEXT NOT NULL DEFAULT '',
    working_copy_fingerprint TEXT NOT NULL DEFAULT '',
    working_copy_docx_sha    TEXT NOT NULL DEFAULT '',
    working_copy_at          TEXT NOT NULL DEFAULT '',
    created_at               TEXT NOT NULL DEFAULT '',
    updated_at               TEXT NOT NULL
);

INSERT INTO brouillon_v3 (
    id, depot_id, acte_id, modele_id, markdown, direction, frozen,
    revision_no, superseded_by, reason, created_at, updated_at
)
SELECT
    b.id,
    a.depot_id,
    b.acte_id,
    b.modele_id,
    b.markdown,
    b.direction,
    b.frozen,
    b.revision_no,
    b.superseded_by,
    b.reason,
    b.created_at,
    b.updated_at
FROM brouillon b
JOIN acte a ON a.id = b.acte_id;

DROP TABLE brouillon;
ALTER TABLE brouillon_v3 RENAME TO brouillon;

DELETE FROM brouillon_variable;
INSERT INTO brouillon_variable (id, brouillon_id, name, vtype, value)
    SELECT id, brouillon_id, name, vtype, value FROM _brouillon_variable_bak;

DELETE FROM revision;
INSERT INTO revision (id, brouillon_id, actor, created_at, snapshot_md, diff, reason)
    SELECT id, brouillon_id, actor, created_at, snapshot_md, diff, reason
    FROM _revision_bak;

DROP TABLE _brouillon_variable_bak;
DROP TABLE _revision_bak;

CREATE INDEX IF NOT EXISTS ix_brouillon_depot ON brouillon(depot_id, revision_no);
CREATE INDEX IF NOT EXISTS ix_brouillon_acte  ON brouillon(acte_id, revision_no);

-- 3) إعادة بناء جدول الاعتماد الثابت ليُربط بالإيداع وبالمسوّدة المعتمدة
CREATE TABLE attestation_v3 (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    depot_id      INTEGER NOT NULL REFERENCES depot(id) ON DELETE RESTRICT,
    acte_id       INTEGER REFERENCES acte(id) ON DELETE SET NULL,
    brouillon_id  INTEGER REFERENCES brouillon(id),
    number        TEXT NOT NULL UNIQUE,
    signer        TEXT NOT NULL,
    created_at    TEXT NOT NULL,
    brouillon_sha TEXT NOT NULL,
    docx_sha      TEXT NOT NULL,
    doc_path      TEXT NOT NULL DEFAULT '',
    notes         TEXT NOT NULL DEFAULT '',
    revision_no   INTEGER NOT NULL DEFAULT 1,
    superseded_by INTEGER
);

INSERT INTO attestation_v3 (
    id, depot_id, acte_id, brouillon_id, number, signer, created_at,
    brouillon_sha, docx_sha, doc_path, notes, revision_no, superseded_by
)
SELECT
    att.id,
    a.depot_id,
    att.acte_id,
    (SELECT b.id FROM brouillon b
     WHERE b.depot_id = a.depot_id AND b.revision_no = att.revision_no
     ORDER BY b.id DESC LIMIT 1),
    att.number,
    att.signer,
    att.created_at,
    att.brouillon_sha,
    att.docx_sha,
    att.doc_path,
    att.notes,
    att.revision_no,
    att.superseded_by
FROM attestation att
JOIN acte a ON a.id = att.acte_id;

DROP TABLE attestation;
ALTER TABLE attestation_v3 RENAME TO attestation;

CREATE INDEX IF NOT EXISTS ix_attestation_depot ON attestation(depot_id, revision_no);
CREATE INDEX IF NOT EXISTS ix_attestation_acte  ON attestation(acte_id, revision_no);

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

-- 4) إعادة بناء جدول الملفات المولَّدة ليُخزّن نسخ العمل قبل الفهرسة أيضًا
DROP INDEX IF EXISTS idx_generated_acte;
DROP INDEX IF EXISTS ux_generated_idem;

CREATE TABLE generated_file_v2 (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    depot_id      INTEGER NOT NULL REFERENCES depot(id) ON DELETE CASCADE,
    acte_id       INTEGER REFERENCES acte(id) ON DELETE SET NULL,
    doc_type      TEXT NOT NULL,
    mode          TEXT NOT NULL DEFAULT 'official',
    uuid          TEXT NOT NULL UNIQUE,
    rel_path      TEXT NOT NULL,
    original_name TEXT NOT NULL DEFAULT '',
    bytes         INTEGER NOT NULL DEFAULT 0,
    sha256        TEXT NOT NULL DEFAULT '',
    template_key  TEXT NOT NULL DEFAULT '',
    unresolved    INTEGER NOT NULL DEFAULT 0,
    attested      INTEGER NOT NULL DEFAULT 0,
    created_at    TEXT NOT NULL,
    created_by    TEXT NOT NULL DEFAULT '',
    idem_key      TEXT NOT NULL DEFAULT ''
);

INSERT INTO generated_file_v2 (
    id, depot_id, acte_id, doc_type, mode, uuid, rel_path, original_name,
    bytes, sha256, template_key, unresolved, attested, created_at, created_by, idem_key
)
SELECT
    gf.id, a.depot_id, gf.acte_id, gf.doc_type, 'official', gf.uuid, gf.rel_path,
    gf.original_name, gf.bytes, gf.sha256, gf.template_key, gf.unresolved,
    gf.attested, gf.created_at, gf.created_by, gf.idem_key
FROM generated_file gf
JOIN acte a ON a.id = gf.acte_id;

DROP TABLE generated_file;
ALTER TABLE generated_file_v2 RENAME TO generated_file;

CREATE INDEX IF NOT EXISTS ix_generated_depot ON generated_file(depot_id);
CREATE INDEX IF NOT EXISTS idx_generated_acte  ON generated_file(acte_id);
CREATE UNIQUE INDEX IF NOT EXISTS ux_generated_idem
    ON generated_file(depot_id, idem_key) WHERE idem_key <> '';

-- 5) جدول تواريخ الإمضاء المرتّبة لكل ملف إيداع
CREATE TABLE IF NOT EXISTS signing_date (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    depot_id      INTEGER NOT NULL REFERENCES depot(id) ON DELETE CASCADE,
    seq           INTEGER NOT NULL,
    signed_at     TEXT NOT NULL,
    party_label   TEXT NOT NULL DEFAULT '',
    note          TEXT NOT NULL DEFAULT '',
    is_designated INTEGER NOT NULL DEFAULT 0,
    created_at    TEXT NOT NULL,
    UNIQUE (depot_id, seq)
);
CREATE INDEX IF NOT EXISTS ix_signing_date_depot ON signing_date(depot_id, seq);

INSERT INTO signing_date (depot_id, seq, signed_at, party_label, note, is_designated, created_at)
SELECT a.depot_id, 1, a.act_date, 'الإمضاء المسجل', '', 1, a.created_at
FROM acte a
WHERE a.act_date <> '';

-- 6) فرض قاعدة الاتجاه الواحد: لا فهرسة دون اعتماد
CREATE TRIGGER IF NOT EXISTS depot_indexed_requires_approved_ins
BEFORE INSERT ON depot
WHEN NEW.is_indexed = 1 AND NEW.is_approved = 0
BEGIN
    SELECT RAISE(ABORT, 'invariant violation: is_indexed requires is_approved=1');
END;

CREATE TRIGGER IF NOT EXISTS depot_indexed_requires_approved_upd
BEFORE UPDATE OF is_indexed, is_approved ON depot
WHEN NEW.is_indexed = 1 AND NEW.is_approved = 0
BEGIN
    SELECT RAISE(ABORT, 'invariant violation: is_indexed requires is_approved=1');
END;

CREATE TRIGGER IF NOT EXISTS acte_requires_approved_ins
BEFORE INSERT ON acte
WHEN COALESCE((SELECT is_approved FROM depot WHERE id = NEW.depot_id), 0) = 0
BEGIN
    SELECT RAISE(ABORT, 'invariant violation: cannot index acte before approval');
END;
