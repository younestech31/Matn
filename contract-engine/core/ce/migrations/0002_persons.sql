-- 0002 — persons / vehicles registry (entity tags layer, study §3.4 type ③)
-- The reference system resolves [اللقب] [الاسم] [الهوية] … automatically from
-- this registry instead of asking the user to type them.

CREATE TABLE IF NOT EXISTS person (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    kind         TEXT NOT NULL DEFAULT 'natural' CHECK (kind IN ('natural', 'legal')),
    -- natural person
    first_name   TEXT NOT NULL DEFAULT '',
    last_name    TEXT NOT NULL DEFAULT '',
    father_name  TEXT NOT NULL DEFAULT '',
    mother_name  TEXT NOT NULL DEFAULT '',
    birth_date   TEXT NOT NULL DEFAULT '',
    birth_place  TEXT NOT NULL DEFAULT '',
    id_number    TEXT NOT NULL DEFAULT '',
    id_issued_at TEXT NOT NULL DEFAULT '',
    job          TEXT NOT NULL DEFAULT '',
    nationality  TEXT NOT NULL DEFAULT 'جزائرية',
    address      TEXT NOT NULL DEFAULT '',
    -- legal person
    legal_form   TEXT NOT NULL DEFAULT '',
    legal_name   TEXT NOT NULL DEFAULT '',
    legal_address TEXT NOT NULL DEFAULT '',
    rc_number    TEXT NOT NULL DEFAULT '',
    rc_date      TEXT NOT NULL DEFAULT '',
    nif          TEXT NOT NULL DEFAULT '',
    capital      REAL NOT NULL DEFAULT 0,
    nae          TEXT NOT NULL DEFAULT '',
    created_at   TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS vehicle (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    plate         TEXT NOT NULL DEFAULT '',
    kind          TEXT NOT NULL DEFAULT '',
    category      TEXT NOT NULL DEFAULT '',
    model         TEXT NOT NULL DEFAULT '',
    serial        TEXT NOT NULL DEFAULT '',
    seats         INTEGER NOT NULL DEFAULT 0,
    power         INTEGER NOT NULL DEFAULT 0,
    energy        TEXT NOT NULL DEFAULT '',
    first_use     TEXT NOT NULL DEFAULT '',
    owner_person_id INTEGER REFERENCES person(id) ON DELETE SET NULL
);

CREATE INDEX IF NOT EXISTS idx_person_name ON person(last_name, first_name);
