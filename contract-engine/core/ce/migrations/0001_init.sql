-- Contract Engine — schema v1
-- Derived from the As-Is data model reconstructed in the study
-- (depot, acte, type_acte, act_modele, clause, brouillon, revision, generated_file, persons).
-- Deviations from As-Is are marked with the REQ id that motivates them.

PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS meta (
    key   TEXT PRIMARY KEY,
    value TEXT
);

CREATE TABLE IF NOT EXISTS office (
    id          INTEGER PRIMARY KEY CHECK (id = 1),
    name_ar     TEXT NOT NULL DEFAULT '',
    name_fr     TEXT NOT NULL DEFAULT '',
    addr_ar     TEXT NOT NULL DEFAULT '',
    addr_fr     TEXT NOT NULL DEFAULT '',
    wilaya      TEXT NOT NULL DEFAULT '',
    baladia     TEXT NOT NULL DEFAULT '',
    tasjil_office TEXT NOT NULL DEFAULT '',
    tel         TEXT NOT NULL DEFAULT '',
    fax         TEXT NOT NULL DEFAULT '',
    mail        TEXT NOT NULL DEFAULT '',
    letters_ar  TEXT NOT NULL DEFAULT '',
    letters_fr  TEXT NOT NULL DEFAULT '',
    num_pattern TEXT NOT NULL DEFAULT '{num}/{year}',
    num_pad     INTEGER NOT NULL DEFAULT 0,
    allow_duplicate INTEGER NOT NULL DEFAULT 0
);

-- REQ-ROLE-01: users/roles schema is ready but disabled (enabled flags default 0).
CREATE TABLE IF NOT EXISTS app_user (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    username      TEXT NOT NULL UNIQUE,
    display_name  TEXT NOT NULL DEFAULT '',
    password_hash TEXT NOT NULL DEFAULT '',
    role          TEXT NOT NULL DEFAULT 'editor',
    enabled       INTEGER NOT NULL DEFAULT 0,
    created_at    TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS role_permission (
    role       TEXT NOT NULL,
    permission TEXT NOT NULL,
    PRIMARY KEY (role, permission)
);

CREATE TABLE IF NOT EXISTS type_acte (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    code       TEXT UNIQUE,
    label_ar   TEXT NOT NULL UNIQUE,
    group_code TEXT NOT NULL DEFAULT '',
    active     INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS doc_required (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    type_acte_id  INTEGER NOT NULL REFERENCES type_acte(id) ON DELETE CASCADE,
    label         TEXT NOT NULL,
    mandatory     INTEGER NOT NULL DEFAULT 1,
    position      INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS depot (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    ref_no        INTEGER NOT NULL,
    year          INTEGER NOT NULL,
    received_at   TEXT NOT NULL,
    party1        TEXT NOT NULL,
    party2        TEXT NOT NULL DEFAULT '',
    phone1        TEXT DEFAULT '',
    phone2        TEXT DEFAULT '',
    type_acte_id  INTEGER REFERENCES type_acte(id),
    declared_value REAL NOT NULL DEFAULT 0,
    priority      INTEGER NOT NULL DEFAULT 0,
    assigned_to   TEXT DEFAULT '',
    note          TEXT DEFAULT '',
    complete      INTEGER NOT NULL DEFAULT 0,
    signature_at  TEXT,
    state         TEXT NOT NULL DEFAULT 'DEPOSIT',
    created_at    TEXT NOT NULL,
    UNIQUE (year, ref_no)
);

CREATE TABLE IF NOT EXISTS depot_document (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    depot_id    INTEGER NOT NULL REFERENCES depot(id) ON DELETE CASCADE,
    label       TEXT NOT NULL,
    stored_uuid TEXT NOT NULL DEFAULT '',
    received    INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS acte (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    depot_id     INTEGER NOT NULL UNIQUE REFERENCES depot(id) ON DELETE CASCADE,
    num          INTEGER NOT NULL,
    year         INTEGER NOT NULL,
    act_date     TEXT NOT NULL,
    pages        INTEGER NOT NULL DEFAULT 1,
    copies       INTEGER NOT NULL DEFAULT 1,
    type_acte_id INTEGER REFERENCES type_acte(id),
    value2       REAL NOT NULL DEFAULT 0,
    monthly      REAL NOT NULL DEFAULT 0,
    months       INTEGER NOT NULL DEFAULT 0,
    repertoire   TEXT NOT NULL DEFAULT '',
    bis          INTEGER NOT NULL DEFAULT 0,
    state        TEXT NOT NULL DEFAULT 'INDEXED',
    created_at   TEXT NOT NULL,
    UNIQUE (year, num, bis)
);

CREATE TABLE IF NOT EXISTS act_modele (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    type_acte_id INTEGER NOT NULL REFERENCES type_acte(id) ON DELETE CASCADE,
    label        TEXT NOT NULL,
    markdown     TEXT NOT NULL DEFAULT '',
    direction    TEXT NOT NULL DEFAULT 'RTL',
    source       TEXT NOT NULL DEFAULT '',
    created_at   TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS clause (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    modele_id      INTEGER NOT NULL REFERENCES act_modele(id) ON DELETE CASCADE,
    position       INTEGER NOT NULL,
    title          TEXT NOT NULL,
    body           TEXT NOT NULL,
    include_default INTEGER NOT NULL DEFAULT 1,
    UNIQUE (modele_id, position)
);

-- REQ-DATA-01: the draft is keyed by the *acte* id (not by the depot id as in As-Is).
CREATE TABLE IF NOT EXISTS brouillon (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    acte_id    INTEGER NOT NULL UNIQUE REFERENCES acte(id) ON DELETE CASCADE,
    modele_id  INTEGER REFERENCES act_modele(id),
    markdown   TEXT NOT NULL DEFAULT '',
    direction  TEXT NOT NULL DEFAULT 'RTL',
    frozen     INTEGER NOT NULL DEFAULT 0,   -- REQ-VER-01
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS brouillon_variable (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    brouillon_id INTEGER NOT NULL REFERENCES brouillon(id) ON DELETE CASCADE,
    name         TEXT NOT NULL,
    vtype        TEXT NOT NULL DEFAULT 'text',
    value        TEXT NOT NULL DEFAULT '',
    UNIQUE (brouillon_id, name)
);

CREATE TABLE IF NOT EXISTS revision (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    brouillon_id INTEGER NOT NULL REFERENCES brouillon(id) ON DELETE CASCADE,
    actor        TEXT NOT NULL,
    created_at   TEXT NOT NULL,
    snapshot_md  TEXT NOT NULL,
    diff         TEXT NOT NULL DEFAULT '',
    reason       TEXT NOT NULL DEFAULT ''
);

-- REQ-VER-01 / VER-02: immutable attestation (approval) record.
CREATE TABLE IF NOT EXISTS attestation (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    acte_id       INTEGER NOT NULL UNIQUE REFERENCES acte(id) ON DELETE RESTRICT,
    number        TEXT NOT NULL UNIQUE,
    signer        TEXT NOT NULL,
    created_at    TEXT NOT NULL,
    brouillon_sha TEXT NOT NULL,
    docx_sha      TEXT NOT NULL,
    doc_path      TEXT NOT NULL,
    notes         TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS generated_file (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    acte_id       INTEGER NOT NULL REFERENCES acte(id) ON DELETE CASCADE,
    doc_type      TEXT NOT NULL,
    uuid          TEXT NOT NULL UNIQUE,
    rel_path      TEXT NOT NULL,
    original_name TEXT NOT NULL DEFAULT '',
    bytes         INTEGER NOT NULL DEFAULT 0,
    sha256        TEXT NOT NULL DEFAULT '',
    template_key  TEXT NOT NULL DEFAULT '',
    unresolved    INTEGER NOT NULL DEFAULT 0,
    attested      INTEGER NOT NULL DEFAULT 0,
    created_at    TEXT NOT NULL,
    created_by    TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS integration_ref (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    acte_id    INTEGER NOT NULL REFERENCES acte(id) ON DELETE CASCADE,
    kind       TEXT NOT NULL CHECK (kind IN ('registration', 'publication')),
    ref_no     TEXT NOT NULL DEFAULT '',
    ref_date   TEXT NOT NULL DEFAULT '',
    office_name TEXT NOT NULL DEFAULT '',
    tax        REAL NOT NULL DEFAULT 0,
    note       TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS delivery (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    acte_id     INTEGER NOT NULL REFERENCES acte(id) ON DELETE CASCADE,
    doc_kind    TEXT NOT NULL,
    ref_no      TEXT NOT NULL DEFAULT '',
    recipient   TEXT NOT NULL DEFAULT '',
    delivered_at TEXT NOT NULL,
    state       TEXT NOT NULL DEFAULT 'DELIVERED',
    note        TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS archive_item (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    acte_id    INTEGER NOT NULL REFERENCES acte(id) ON DELETE CASCADE,
    folder     TEXT NOT NULL,
    rel_path   TEXT NOT NULL,
    sha256     TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS template_registry (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    key            TEXT NOT NULL UNIQUE,
    label          TEXT NOT NULL,
    group_name     TEXT NOT NULL DEFAULT '',
    doc_type       TEXT NOT NULL DEFAULT '',
    reference_path TEXT NOT NULL DEFAULT '',
    file_name      TEXT NOT NULL DEFAULT '',
    bytes          INTEGER NOT NULL DEFAULT 0,
    file_sha256    TEXT NOT NULL DEFAULT '',
    status         TEXT NOT NULL DEFAULT 'PENDING',
    installed_at   TEXT
);

CREATE TABLE IF NOT EXISTS settings (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

-- REQ-AUD-01: append-only audit trail with a hash chain.
CREATE TABLE IF NOT EXISTS audit_log (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    at         TEXT NOT NULL,
    actor      TEXT NOT NULL,
    action     TEXT NOT NULL,
    entity     TEXT NOT NULL DEFAULT '',
    entity_id  TEXT NOT NULL DEFAULT '',
    req_ref    TEXT NOT NULL DEFAULT '',
    detail     TEXT NOT NULL DEFAULT '',
    prev_hash  TEXT NOT NULL DEFAULT '',
    entry_hash TEXT NOT NULL DEFAULT ''
);

CREATE TRIGGER IF NOT EXISTS audit_log_no_update
BEFORE UPDATE ON audit_log
BEGIN SELECT RAISE(ABORT, 'audit_log is append-only (REQ-AUD-01)'); END;

CREATE TRIGGER IF NOT EXISTS audit_log_no_delete
BEFORE DELETE ON audit_log
BEGIN SELECT RAISE(ABORT, 'audit_log is append-only (REQ-AUD-01)'); END;

CREATE TRIGGER IF NOT EXISTS attestation_no_update
BEFORE UPDATE ON attestation
BEGIN SELECT RAISE(ABORT, 'attestation is immutable (REQ-VER-01)'); END;

CREATE TRIGGER IF NOT EXISTS attestation_no_delete
BEFORE DELETE ON attestation
BEGIN SELECT RAISE(ABORT, 'attestation is immutable (REQ-VER-01)'); END;

CREATE INDEX IF NOT EXISTS idx_depot_state ON depot(state);
CREATE INDEX IF NOT EXISTS idx_generated_acte ON generated_file(acte_id);
CREATE INDEX IF NOT EXISTS idx_integration_acte ON integration_ref(acte_id);
