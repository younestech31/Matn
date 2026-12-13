-- Independent Matn transaction experiment. SQLite, not a statement about any third party.
-- One run per connection enables referential integrity. The actor is a trusted input to this library.
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS member (
  office        TEXT NOT NULL,
  actor         TEXT NOT NULL,
  permission    TEXT NOT NULL CHECK (permission IN ('writer', 'reader')),
  PRIMARY KEY (office, actor)
);

CREATE TABLE IF NOT EXISTS schema_migrations (
  version     INTEGER PRIMARY KEY CHECK (version > 0),
  description TEXT NOT NULL,
  applied_utc TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
);

CREATE TABLE IF NOT EXISTS draft (
  office        TEXT NOT NULL,
  draft         TEXT NOT NULL,
  head          INTEGER NOT NULL CHECK (head > 0),
  state         TEXT NOT NULL DEFAULT 'DRAFT'
                CHECK (state IN ('DRAFT', 'VALIDATED', 'SIGNED', 'REGISTERED', 'PUBLISHED', 'ARCHIVED')),
  PRIMARY KEY (office, draft),
  FOREIGN KEY (office, draft, head) REFERENCES revision (office, draft, rev)
    DEFERRABLE INITIALLY DEFERRED
);

CREATE TABLE IF NOT EXISTS revision (
  office        TEXT NOT NULL,
  draft         TEXT NOT NULL,
  rev           INTEGER NOT NULL CHECK (rev > 0),
  actor         TEXT NOT NULL,
  actor_id      TEXT NOT NULL DEFAULT '',
  operation     TEXT NOT NULL CHECK (operation IN ('create', 'replace', 'bind', 'restore', 'transition', 'bind_party')),
  state         TEXT NOT NULL DEFAULT 'DRAFT'
                CHECK (state IN ('DRAFT', 'VALIDATED', 'SIGNED', 'REGISTERED', 'PUBLISHED', 'ARCHIVED')),
  project_json  TEXT NOT NULL CHECK (json_valid(project_json)),
  meta_json     TEXT NOT NULL DEFAULT '{}' CHECK (json_valid(meta_json)),
  sha256        TEXT NOT NULL CHECK (length(sha256)=64),
  prev_hash     TEXT NOT NULL DEFAULT '',
  chain_hash    TEXT NOT NULL DEFAULT '',
  ready         INTEGER NOT NULL CHECK (ready IN (0, 1)),
  saved_utc     TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
  PRIMARY KEY (office, draft, rev),
  FOREIGN KEY (office, draft) REFERENCES draft (office, draft)
);

CREATE TABLE IF NOT EXISTS person (
  office       TEXT NOT NULL,
  id           TEXT NOT NULL,
  version      INTEGER NOT NULL CHECK (version > 0),
  kind         TEXT NOT NULL CHECK (kind IN ('individual', 'group', 'company', 'minor', 'representative')),
  name         TEXT NOT NULL,
  payload_json TEXT NOT NULL DEFAULT '{}' CHECK (json_valid(payload_json)),
  updated_utc  TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
  PRIMARY KEY (office, id, version)
);

CREATE TABLE IF NOT EXISTS party_role (
  office         TEXT NOT NULL,
  draft          TEXT NOT NULL,
  role_key       TEXT NOT NULL,
  person_id      TEXT NOT NULL,
  person_version INTEGER NOT NULL,
  snapshot_json  TEXT NOT NULL CHECK (json_valid(snapshot_json)),
  bound_rev      INTEGER NOT NULL,
  PRIMARY KEY (office, draft, role_key),
  FOREIGN KEY (office, draft, bound_rev) REFERENCES revision (office, draft, rev),
  FOREIGN KEY (office, person_id, person_version) REFERENCES person (office, id, version)
);

-- A request ID is scoped to the authenticated principal and office, across all documents.
CREATE TABLE IF NOT EXISTS command_receipt (
  office          TEXT NOT NULL,
  actor           TEXT NOT NULL,
  request_id      TEXT NOT NULL,
  command_sha256  TEXT NOT NULL CHECK (length(command_sha256)=64),
  draft           TEXT NOT NULL,
  rev             INTEGER NOT NULL,
  response_json   TEXT NOT NULL CHECK (json_valid(response_json)),
  accepted_utc    TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
  PRIMARY KEY (office, actor, request_id),
  FOREIGN KEY (office, draft, rev) REFERENCES revision (office, draft, rev)
);

-- The intent is durable once committed. An intent lacking its artifact is eligible for the local worker.
CREATE TABLE IF NOT EXISTS export_job (
  office        TEXT NOT NULL,
  job           TEXT NOT NULL,
  draft         TEXT NOT NULL,
  rev           INTEGER NOT NULL,
  actor         TEXT NOT NULL,
  layout        TEXT NOT NULL,
  renderer_sha  TEXT NOT NULL,
  source_sha    TEXT NOT NULL,
  format        TEXT NOT NULL CHECK (format='docx'),
  created_utc   TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
  PRIMARY KEY (office, job),
  UNIQUE (office, draft, rev, layout, renderer_sha, format),
  FOREIGN KEY (office, draft, rev) REFERENCES revision (office, draft, rev)
);

CREATE TABLE IF NOT EXISTS artifact (
  office       TEXT NOT NULL,
  job          TEXT NOT NULL,
  sha256       TEXT NOT NULL CHECK(length(sha256)=64),
  docx         BLOB NOT NULL CHECK(length(docx)>0),
  rendered_utc TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
  PRIMARY KEY (office, job),
  FOREIGN KEY (office, job) REFERENCES export_job (office, job)
);

CREATE TRIGGER IF NOT EXISTS revision_no_update BEFORE UPDATE ON revision
BEGIN SELECT RAISE(ABORT, 'IMMUTABLE_REVISION'); END;
CREATE TRIGGER IF NOT EXISTS revision_no_delete BEFORE DELETE ON revision
BEGIN SELECT RAISE(ABORT, 'IMMUTABLE_REVISION'); END;
CREATE TRIGGER IF NOT EXISTS enforce_head_increment BEFORE UPDATE OF head ON draft
WHEN NEW.head <> OLD.head+1
BEGIN SELECT RAISE(ABORT, 'INVALID_HEAD'); END;
CREATE TRIGGER IF NOT EXISTS job_no_update BEFORE UPDATE ON export_job
BEGIN SELECT RAISE(ABORT, 'IMMUTABLE_EXPORT_PIN'); END;
CREATE TRIGGER IF NOT EXISTS artifact_no_update BEFORE UPDATE ON artifact
BEGIN SELECT RAISE(ABORT, 'IMMUTABLE_ARTIFACT'); END;
