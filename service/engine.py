"""Standalone local command and export prototype (NOT used by the Matn desktop app).

Production Matn runtime uses ``contract-engine/core/ce/service.py`` (``ce.service.Engine``)
and is bridged through ``server/ce_bridge.py``. Keep this module isolated as a reference
experiment used only by ``service/demo.py`` and ``tests/test_engine.py``.

Use one Engine per connection/thread. The calling application is responsible for
establishing Actor independently of command data. The local demo seeds members.
"""

from __future__ import annotations

import base64
import hashlib
import json
import re
import sqlite3
import subprocess
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
LAYOUT = "matn-draft-a4-1"
SCHEMA_VERSION = 2
MAX_REQUEST_BYTES = 2_200_000
ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,79}")
LIFECYCLE_STATES = ("DRAFT", "VALIDATED", "SIGNED", "REGISTERED", "PUBLISHED", "ARCHIVED")
ALLOWED_TRANSITIONS = {
    "DRAFT": ("VALIDATED",),
    "VALIDATED": ("SIGNED", "DRAFT"),
    "SIGNED": ("REGISTERED",),
    "REGISTERED": ("PUBLISHED", "ARCHIVED"),
    "PUBLISHED": ("ARCHIVED",),
    "ARCHIVED": (),
}
PERSON_KINDS = ("individual", "group", "company", "minor", "representative")


def _load_doc_roles() -> dict[str, dict]:
    roles_path = HERE / "vendor" / "doc-roles.json"
    if roles_path.exists():
        data = json.loads(roles_path.read_text("utf-8"))
        return {item["roleId"]: item for item in data if isinstance(item, dict) and "roleId" in item}
    return {
        "ORIGINAL": {"roleId": "ORIGINAL", "requiresNonDraft": False},
        "EXTRACT": {"roleId": "EXTRACT", "requiresNonDraft": False},
        "LAND_REG_EXTRACT": {"roleId": "LAND_REG_EXTRACT", "requiresNonDraft": True},
        "MORTGAGE_INSCRIPTION": {"roleId": "MORTGAGE_INSCRIPTION", "requiresNonDraft": True},
        "BOAL": {"roleId": "BOAL", "requiresNonDraft": True},
        "ENFORCEABLE_COPY": {"roleId": "ENFORCEABLE_COPY", "requiresNonDraft": True},
    }


class Refused(Exception):
    def __init__(self, code: str, **details: Any):
        super().__init__(code)
        self.code = code
        self.details = details


@dataclass(frozen=True)
class Actor:
    office: str
    principal: str


def canonical(data: Any) -> str:
    try:
        encoded = json.dumps(
            data, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False
        )
        encoded.encode("utf-8")
        return encoded
    except (ValueError, TypeError, UnicodeError, RecursionError) as exc:
        raise Refused("INVALID_COMMAND") from exc


def digest(raw: bytes | str) -> str:
    if isinstance(raw, str):
        raw = raw.encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def renderer_fingerprint() -> str:
    # Pin both the rules and the emitter; do not silently rerender archived jobs on changed code.
    sources = [HERE / "bridge.js", HERE / "vendor" / "core.js", HERE / "vendor" / "docx.js"]
    return digest("\n".join(digest(p.read_bytes()) for p in sources))


def checked_id(value: Any) -> str:
    if not isinstance(value, str) or not ID.fullmatch(value):
        raise Refused("INVALID_COMMAND")
    return value


def positive(v: Any) -> bool:
    return type(v) is int and 1 <= v <= 2**31 - 1


def js(**request: Any) -> dict:
    try:
        result = subprocess.run(
            ["node", str(HERE / "bridge.js")],
            input=canonical(request).encode("utf-8"),
            capture_output=True,
            check=True,
            timeout=15,
        )
        data = json.loads(result.stdout)
    except (OSError, subprocess.SubprocessError, ValueError) as exc:
        raise Refused("RENDERER_UNAVAILABLE") from exc
    if data.get("error"):
        raise Refused(data["error"], **data.get("details", {}))
    return data


def validate_command(cmd: dict) -> None:
    schemas = {
        "create": ({"project"}, set()),
        "replace": ({"expected", "project"}, set()),
        "bind": ({"expected", "entries"}, {"clear"}),
        "restore": ({"expected", "fromRevision"}, set()),
        "export": ({"expected"}, set()),
    }
    if type(cmd) is not dict or not isinstance(cmd.get("op"), str) or cmd.get("op") not in schemas:
        raise Refused("INVALID_COMMAND")
    checked_id(cmd.get("draft"))
    required, optional = schemas[cmd["op"]]
    required = required | {"draft", "op"}
    if not required <= cmd.keys() or not cmd.keys() <= required | optional:
        raise Refused("INVALID_COMMAND")
    if "expected" in cmd and not positive(cmd["expected"]):
        raise Refused("INVALID_COMMAND")
    if "fromRevision" in cmd and not positive(cmd["fromRevision"]):
        raise Refused("INVALID_COMMAND")
    if "project" in cmd and type(cmd["project"]) is not dict:
        raise Refused("INVALID_PROJECT")
    if cmd["op"] == "bind":
        batch, clear = cmd["entries"], cmd.get("clear", [])
        if (
            not isinstance(batch, list)
            or len(batch) > 2500
            or not isinstance(clear, list)
            or len(clear) > 350
        ):
            raise Refused("INVALID_COMMAND")
        for entry in batch:
            if (
                not isinstance(entry, dict)
                or set(entry) != {"key", "value"}
                or not isinstance(entry["value"], str)
                or len(entry["value"]) > 400
            ):
                raise Refused("INVALID_COMMAND")
            checked_id(entry["key"])
        for key in clear:
            checked_id(key)


class Engine:
    def __init__(self, filename: Path | str = ":memory:"):
        self._filename = filename
        self.db = sqlite3.connect(filename, isolation_level=None, timeout=10.0)
        try:
            self.db.row_factory = sqlite3.Row
            self.db.executescript((HERE / "schema.sql").read_text("utf-8"))
            self._migrate_if_needed()
        except BaseException:
            # فشل التهيئة/الترحيل: أغلق الاتصال قبل إعادة الرمي — وإلا يبقى
            # الملف مقفلًا على Windows فلا يُحذف مجلد البيانات المؤقت.
            self.db.close()
            raise

    def close(self) -> None:
        self.db.close()

    def _is_file_backed(self) -> bool:
        raw = str(self._filename)
        return raw != ":memory:" and not raw.startswith("file::memory:")

    def create_backup(self, dest: Path | str) -> Path:
        target = Path(dest)
        target.parent.mkdir(parents=True, exist_ok=True)
        tmp = target.with_name(target.name + ".tmp")
        if tmp.exists():
            tmp.unlink()
        dst = sqlite3.connect(tmp, isolation_level=None, timeout=10.0)
        try:
            self.db.backup(dst)
        finally:
            dst.close()
        tmp.replace(target)
        return target

    def _table_columns(self, table: str) -> set[str]:
        rows = self.db.execute(f"PRAGMA table_info({table})").fetchall()
        return {row["name"] for row in rows}

    def _migrate_if_needed(self) -> None:
        version = int(self.db.execute("PRAGMA user_version").fetchone()[0])
        if version > SCHEMA_VERSION:
            raise Refused(
                "UNSUPPORTED_SCHEMA_VERSION", version=version, supported=SCHEMA_VERSION
            )

        draft_cols = self._table_columns("draft")
        rev_cols = self._table_columns("revision")
        rev_sql_row = self.db.execute(
            "SELECT sql FROM sqlite_master WHERE type='table' AND name='revision'"
        ).fetchone()
        rev_sql = rev_sql_row["sql"] if rev_sql_row and rev_sql_row["sql"] else ""
        needs_v2_upgrade = (
            "state" not in draft_cols
            or "chain_hash" not in rev_cols
            or "prev_hash" not in rev_cols
            or "meta_json" not in rev_cols
            or "actor_id" not in rev_cols
            or "state" not in rev_cols
            or "'transition'" not in rev_sql
        )

        if version == SCHEMA_VERSION and not needs_v2_upgrade:
            return

        if not needs_v2_upgrade and version == 0:
            with self.transaction():
                self.db.execute(
                    "INSERT OR IGNORE INTO schema_migrations (version, description) VALUES (?, ?)",
                    (SCHEMA_VERSION, "v2-lifecycle-chain-parties-migrations"),
                )
                self.db.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
            return

        if self._is_file_backed():
            bak_path = Path(str(self._filename) + ".pre-v2.bak")
            if not bak_path.exists():
                self.create_backup(bak_path)

        self.db.execute("PRAGMA foreign_keys = OFF")
        try:
            with self.transaction():
                if "state" not in draft_cols:
                    self.db.execute(
                        "ALTER TABLE draft ADD COLUMN state TEXT NOT NULL DEFAULT 'DRAFT' "
                        "CHECK (state IN ('DRAFT', 'VALIDATED', 'SIGNED', 'REGISTERED', 'PUBLISHED', 'ARCHIVED'))"
                    )

                self.db.execute("DROP TRIGGER IF EXISTS revision_no_update")
                self.db.execute("DROP TRIGGER IF EXISTS revision_no_delete")
                self.db.execute("DROP TABLE IF EXISTS revision_v2")
                self.db.execute(
                    """
                    CREATE TABLE revision_v2 (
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
                    )
                    """
                )

                old_rows = self.db.execute(
                    "SELECT * FROM revision ORDER BY office ASC, draft ASC, rev ASC"
                ).fetchall()
                prev_by_doc: dict[tuple[str, str], str] = {}
                for row in old_rows:
                    key = (row["office"], row["draft"])
                    prev_hash = prev_by_doc.get(key, "0" * 64)
                    actor_id = (
                        row["actor_id"]
                        if "actor_id" in row.keys() and row["actor_id"]
                        else row["actor"]
                    )
                    state = (
                        row["state"]
                        if "state" in row.keys() and row["state"]
                        else "DRAFT"
                    )
                    meta_json = (
                        row["meta_json"]
                        if "meta_json" in row.keys() and row["meta_json"]
                        else "{}"
                    )
                    chain_hash = self._compute_chain_hash(
                        prev_hash, row["sha256"], meta_json, state
                    )
                    saved_utc = (
                        row["saved_utc"]
                        if "saved_utc" in row.keys() and row["saved_utc"]
                        else "1970-01-01T00:00:00.000Z"
                    )
                    self.db.execute(
                        """
                        INSERT INTO revision_v2 (
                          office,draft,rev,actor,actor_id,operation,state,
                          project_json,meta_json,sha256,prev_hash,chain_hash,ready,saved_utc
                        ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                        """,
                        (
                            row["office"],
                            row["draft"],
                            row["rev"],
                            row["actor"],
                            actor_id,
                            row["operation"],
                            state,
                            row["project_json"],
                            meta_json,
                            row["sha256"],
                            prev_hash,
                            chain_hash,
                            row["ready"],
                            saved_utc,
                        ),
                    )
                    prev_by_doc[key] = chain_hash

                self.db.execute("DROP TABLE revision")
                self.db.execute("ALTER TABLE revision_v2 RENAME TO revision")
                self.db.execute(
                    "CREATE TRIGGER revision_no_update BEFORE UPDATE ON revision "
                    "BEGIN SELECT RAISE(ABORT, 'IMMUTABLE_REVISION'); END"
                )
                self.db.execute(
                    "CREATE TRIGGER revision_no_delete BEFORE DELETE ON revision "
                    "BEGIN SELECT RAISE(ABORT, 'IMMUTABLE_REVISION'); END"
                )

                fk_errors = self.db.execute("PRAGMA foreign_key_check").fetchall()
                if fk_errors:
                    raise Refused("MIGRATION_FK_ERROR")

                self.db.execute(
                    "INSERT OR IGNORE INTO schema_migrations (version, description) VALUES (?, ?)",
                    (SCHEMA_VERSION, "v1-to-v2-lifecycle-chain-parties"),
                )
                self.db.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
        finally:
            self.db.execute("PRAGMA foreign_keys = ON")

    @contextmanager
    def transaction(self):
        self.db.execute("BEGIN IMMEDIATE")
        try:
            yield
            self.db.execute("COMMIT")
        except BaseException:
            if self.db.in_transaction:
                self.db.rollback()
            raise

    def _get(self, sql: str, params: tuple):
        return self.db.execute(sql, params).fetchone()

    def _check(self, actor: Actor, write: bool = False) -> None:
        row = self._get(
            "SELECT permission FROM member WHERE office=? AND actor=?", (actor.office, actor.principal)
        )
        if not row:
            raise Refused("FORBIDDEN")
        if write and row["permission"] == "reader":
            raise Refused("FORBIDDEN")
        if write and row["permission"] != "writer":
            raise Refused("FORBIDDEN")

    def _head(self, office: str, draft: str) -> int:
        row = self._get("SELECT head FROM draft WHERE office=? AND draft=?", (office, draft))
        return row["head"] if row else 0

    def _revision(self, office: str, draft: str, rev: int):
        row = self._get(
            "SELECT * FROM revision WHERE office=? AND draft=? AND rev=?", (office, draft, rev)
        )
        if not row:
            raise Refused("NOT_FOUND")
        if digest(row["project_json"]) != row["sha256"]:
            raise Refused("CHECKSUM")
        return row

    def read(self, actor: Actor, draft: str, rev: int | None = None) -> dict:
        self._check(actor)
        if rev is None:
            rev = self._head(actor.office, draft)
        row = self._revision(actor.office, draft, rev)
        return {
            "draft": draft,
            "rev": rev,
            "project": json.loads(row["project_json"]),
            "sha256": row["sha256"],
            "ready": bool(row["ready"]),
        }

    def handle(self, actor: Actor, request_id: str, command: dict) -> dict:
        checked_id(request_id)
        validate_command(command)
        raw = canonical(command)
        if len(raw.encode("utf-8")) > MAX_REQUEST_BYTES:
            raise Refused("TOO_LARGE")
        command_sha = digest(raw)
        scope = (actor.office, actor.principal, request_id)
        # Permission is checked before returning even an old response. A replay of a
        # successful request must be found BEFORE the expected-head comparison.
        with self.transaction():
            self._check(actor, write=True)
            receipt = self._get(
                "SELECT * FROM command_receipt WHERE office=? AND actor=? AND request_id=?", scope
            )
            if receipt:
                if receipt["command_sha256"] != command_sha:
                    raise Refused("KEY_REUSE")
                return json.loads(receipt["response_json"])
            draft = command["draft"]
            op = command["op"]
            head = self._head(actor.office, draft)
            if op == "create" and head:
                raise Refused("ALREADY_EXISTS")
            if op != "create" and not head:
                raise Refused("NOT_FOUND")
            if head != command.get("expected", 0):
                raise Refused("STALE", head=head)
            if op == "export":
                response = self._pin(actor, draft, head)
            else:
                response = self._write(actor, command, head)
            self.db.execute(
                "INSERT INTO command_receipt (office,actor,request_id,command_sha256,draft,rev,response_json) VALUES(?,?,?,?,?,?,?)",
                scope + (command_sha, draft, response["rev"], canonical(response)),
            )
            return response

    def _compute_chain_hash(self, prev_hash: str, sha: str, meta_json: str, state: str) -> str:
        meta_sha = digest(canonical(json.loads(meta_json or "{}")))
        return digest(f"{prev_hash}:{sha}:{meta_sha}:{state}")

    def _write(self, actor: Actor, cmd: dict, head: int) -> dict:
        office = actor.office
        draft = cmd["draft"]
        op = cmd["op"]
        prior = self._revision(office, draft, head) if head else None
        prior_state = prior["state"] if prior else "DRAFT"
        prior_meta_json = prior["meta_json"] if prior else "{}"
        if op == "bind":
            checked = js(
                op=op,
                project=json.loads(prior["project_json"]),
                entries=cmd["entries"],
                clear=cmd.get("clear", []),
            )
        elif op == "restore":
            old = self._revision(office, draft, cmd["fromRevision"])
            checked = js(op="check", project=json.loads(old["project_json"]))
        else:
            checked = js(op="check", project=cmd["project"])
        snapshot = canonical(checked["project"])
        sha = digest(snapshot)
        changed = not prior or prior["sha256"] != sha
        if changed and prior_state in ("SIGNED", "REGISTERED", "PUBLISHED", "ARCHIVED"):
            raise Refused("FROZEN", state=prior_state)
        if changed and prior_state == "VALIDATED":
            prior_meta = json.loads(prior_meta_json or "{}")
            log = prior_meta.get("stateLog")
            if not isinstance(log, list):
                log = []
            log.append({
                "from": "VALIDATED",
                "to": "DRAFT",
                "actor": actor.principal,
                "note": "content edit invalidated validation",
            })
            prior_meta["status"] = "DRAFT"
            prior_meta["stateLog"] = log
            prior_meta_json = canonical(prior_meta)
            prior_state = "DRAFT"
        new_rev = head + int(changed)
        if changed:
            prev_hash = prior["chain_hash"] if prior else ("0" * 64)
            chain_hash = self._compute_chain_hash(prev_hash, sha, prior_meta_json, prior_state)
            if not head:
                self.db.execute(
                    "INSERT INTO draft(office,draft,head,state) VALUES(?,?,1,?)",
                    (office, draft, prior_state),
                )
            self.db.execute(
                "INSERT INTO revision (office,draft,rev,actor,actor_id,operation,state,project_json,meta_json,sha256,prev_hash,chain_hash,ready) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (
                    office,
                    draft,
                    new_rev,
                    actor.principal,
                    actor.principal,
                    op,
                    prior_state,
                    snapshot,
                    prior_meta_json,
                    sha,
                    prev_hash,
                    chain_hash,
                    int(checked["ready"]),
                ),
            )
            if head:
                cur = self.db.execute(
                    "UPDATE draft SET head=?, state=? WHERE office=? AND draft=? AND head=?",
                    (new_rev, prior_state, office, draft, head),
                )
                if cur.rowcount != 1:
                    raise Refused("STALE", head=self._head(office, draft))
        return {
            "draft": draft,
            "rev": new_rev,
            "changed": changed,
            "sha256": sha,
            "ready": checked["ready"],
            "errorCount": checked["errorCount"],
            "noteCount": checked["noteCount"],
        }

    def verify_chain(self, actor_or_office: Actor | str, draft: str) -> dict:
        if isinstance(actor_or_office, Actor):
            self._check(actor_or_office)
            office = actor_or_office.office
        else:
            office = actor_or_office
        checked_id(draft)
        rows = self.db.execute(
            "SELECT rev, project_json, sha256, state, prev_hash, chain_hash, meta_json FROM revision WHERE office=? AND draft=? ORDER BY rev ASC",
            (office, draft),
        ).fetchall()
        if not rows:
            raise Refused("NOT_FOUND")
        prev_chain = "0" * 64
        for idx, row in enumerate(rows):
            if digest(row["project_json"]) != row["sha256"]:
                return {"ok": False, "brokenAtRev": row["rev"], "reason": "CONTENT_CHECKSUM"}
            if row["prev_hash"] != prev_chain:
                return {"ok": False, "brokenAtRev": row["rev"], "reason": "BROKEN_PREV_HASH"}
            expected_chain = self._compute_chain_hash(
                row["prev_hash"], row["sha256"], row["meta_json"], row["state"]
            )
            if row["chain_hash"] != expected_chain:
                return {"ok": False, "brokenAtRev": row["rev"], "reason": "BROKEN_CHAIN_HASH"}
            prev_chain = row["chain_hash"]
        return {
            "ok": True,
            "checked": len(rows),
            "tailHash": rows[-1]["chain_hash"],
            "state": rows[-1]["state"],
        }

    def transition(
        self, actor: Actor, draft: str, target_state: str, expected: int, note: str = ""
    ) -> dict:
        checked_id(draft)
        if target_state not in LIFECYCLE_STATES or not positive(expected):
            raise Refused("INVALID_COMMAND")
        with self.transaction():
            self._check(actor, write=True)
            head = self._head(actor.office, draft)
            if not head:
                raise Refused("NOT_FOUND")
            if head != expected:
                raise Refused("STALE", head=head)
            prior = self._revision(actor.office, draft, head)
            current = prior["state"]
            if current == target_state:
                return {
                    "draft": draft,
                    "rev": head,
                    "state": current,
                    "changed": False,
                    "sha256": prior["sha256"],
                    "chainHash": prior["chain_hash"],
                }
            if target_state in ("VALIDATED", "SIGNED") and not prior["ready"]:
                raise Refused("NOT_READY", state=current, target=target_state)
            if target_state not in ALLOWED_TRANSITIONS.get(current, ()):
                raise Refused("INVALID_TRANSITION", current=current, target=target_state)
            meta = json.loads(prior["meta_json"] or "{}")
            log = meta.get("stateLog")
            if not isinstance(log, list):
                log = []
            log.append({"from": current, "to": target_state, "actor": actor.principal, "note": note})
            meta["status"] = target_state
            meta["stateLog"] = log
            meta_json = canonical(meta)
            new_rev = head + 1
            prev_hash = prior["chain_hash"]
            chain_hash = self._compute_chain_hash(prev_hash, prior["sha256"], meta_json, target_state)
            self.db.execute(
                "INSERT INTO revision (office,draft,rev,actor,actor_id,operation,state,project_json,meta_json,sha256,prev_hash,chain_hash,ready) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (
                    actor.office,
                    draft,
                    new_rev,
                    actor.principal,
                    actor.principal,
                    "transition",
                    target_state,
                    prior["project_json"],
                    meta_json,
                    prior["sha256"],
                    prev_hash,
                    chain_hash,
                    prior["ready"],
                ),
            )
            cur = self.db.execute(
                "UPDATE draft SET head=?, state=? WHERE office=? AND draft=? AND head=?",
                (new_rev, target_state, actor.office, draft, head),
            )
            if cur.rowcount != 1:
                raise Refused("STALE", head=self._head(actor.office, draft))
            return {
                "draft": draft,
                "rev": new_rev,
                "state": target_state,
                "changed": True,
                "sha256": prior["sha256"],
                "chainHash": chain_hash,
            }

    def export_check(
        self, actor: Actor, draft: str, document_role: str = "ORIGINAL", mode: str = "draft"
    ) -> dict:
        self._check(actor)
        checked_id(draft)
        roles = _load_doc_roles()
        role = roles.get(document_role)
        if not role:
            raise Refused("INVALID_COMMAND")
        head = self._head(actor.office, draft)
        if not head:
            raise Refused("NOT_FOUND")
        row = self._revision(actor.office, draft, head)
        state = row["state"]
        if state == "DRAFT" and (role.get("requiresNonDraft") or mode == "final"):
            raise Refused("DRAFT_EXPORT_FORBIDDEN", state=state, role=document_role, mode=mode)
        if not row["ready"]:
            raise Refused("NOT_READY")
        return {
            "ok": True,
            "draft": draft,
            "rev": row["rev"],
            "state": state,
            "role": document_role,
            "mode": mode,
        }

    def register_person(
        self, actor: Actor, person_id: str, kind: str, name: str, payload: dict | None = None
    ) -> dict:
        checked_id(person_id)
        if kind not in PERSON_KINDS or not isinstance(name, str) or not name.strip():
            raise Refused("INVALID_COMMAND")
        payload_json = canonical(payload or {})
        with self.transaction():
            self._check(actor, write=True)
            row = self._get(
                "SELECT COALESCE(MAX(version), 0) AS v FROM person WHERE office=? AND id=?",
                (actor.office, person_id),
            )
            version = int(row["v"]) + 1
            self.db.execute(
                "INSERT INTO person (office,id,version,kind,name,payload_json) VALUES(?,?,?,?,?,?)",
                (actor.office, person_id, version, kind, name.strip(), payload_json),
            )
            return {
                "office": actor.office,
                "id": person_id,
                "version": version,
                "kind": kind,
                "name": name.strip(),
            }

    def bind_party(
        self,
        actor: Actor,
        draft: str,
        role_key: str,
        person_id: str,
        expected: int,
        person_version: int | None = None,
    ) -> dict:
        checked_id(draft)
        checked_id(role_key)
        checked_id(person_id)
        if not positive(expected):
            raise Refused("INVALID_COMMAND")
        with self.transaction():
            self._check(actor, write=True)
            head = self._head(actor.office, draft)
            if not head:
                raise Refused("NOT_FOUND")
            if head != expected:
                raise Refused("STALE", head=head)
            prior = self._revision(actor.office, draft, head)
            if person_version is None:
                prow = self._get(
                    "SELECT * FROM person WHERE office=? AND id=? ORDER BY version DESC LIMIT 1",
                    (actor.office, person_id),
                )
            else:
                prow = self._get(
                    "SELECT * FROM person WHERE office=? AND id=? AND version=?",
                    (actor.office, person_id, person_version),
                )
            if not prow:
                raise Refused("NOT_FOUND")
            snapshot = {
                "partyId": prow["id"],
                "version": prow["version"],
                "kind": prow["kind"],
                "name": prow["name"],
                "payload": json.loads(prow["payload_json"]),
            }
            proj = json.loads(prior["project_json"])
            roles_map = proj["document"].get("partyRoles")
            if not isinstance(roles_map, dict):
                roles_map = {}
            roles_map[role_key] = snapshot
            proj["document"]["partyRoles"] = roles_map
            checked = js(op="check", project=proj)
            new_snapshot_json = canonical(checked["project"])
            sha = digest(new_snapshot_json)
            new_rev = head + 1
            prev_hash = prior["chain_hash"]
            chain_hash = self._compute_chain_hash(
                prev_hash, sha, prior["meta_json"], prior["state"]
            )
            self.db.execute(
                "INSERT INTO revision (office,draft,rev,actor,actor_id,operation,state,project_json,meta_json,sha256,prev_hash,chain_hash,ready) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (
                    actor.office,
                    draft,
                    new_rev,
                    actor.principal,
                    actor.principal,
                    "bind_party",
                    prior["state"],
                    new_snapshot_json,
                    prior["meta_json"],
                    sha,
                    prev_hash,
                    chain_hash,
                    int(checked["ready"]),
                ),
            )
            cur = self.db.execute(
                "UPDATE draft SET head=? WHERE office=? AND draft=? AND head=?",
                (new_rev, actor.office, draft, head),
            )
            if cur.rowcount != 1:
                raise Refused("STALE", head=self._head(actor.office, draft))
            snap_json = canonical(snapshot)
            self.db.execute(
                """
                INSERT INTO party_role (office,draft,role_key,person_id,person_version,snapshot_json,bound_rev)
                VALUES(?,?,?,?,?,?,?)
                ON CONFLICT(office,draft,role_key) DO UPDATE SET
                  person_id=excluded.person_id,
                  person_version=excluded.person_version,
                  snapshot_json=excluded.snapshot_json,
                  bound_rev=excluded.bound_rev
                """,
                (actor.office, draft, role_key, prow["id"], prow["version"], snap_json, new_rev),
            )
            return {
                "draft": draft,
                "rev": new_rev,
                "roleKey": role_key,
                "personId": prow["id"],
                "personVersion": prow["version"],
                "snapshot": snapshot,
                "sha256": sha,
                "chainHash": chain_hash,
            }

    def _pin(self, actor: Actor, draft: str, head: int) -> dict:
        r = self._revision(actor.office, draft, head)
        if not r["ready"]:
            raise Refused("NOT_READY")
        renderer = renderer_fingerprint()
        source = r["sha256"]
        job = digest(canonical([actor.office, draft, head, source, LAYOUT, renderer, "docx"]))
        self.db.execute(
            "INSERT INTO export_job(office,job,draft,rev,actor,layout,renderer_sha,source_sha,format) VALUES(?,?,?,?,?,?,?,?,?) ON CONFLICT(office,job) DO NOTHING",
            (actor.office, job, draft, head, actor.principal, LAYOUT, renderer, source, "docx"),
        )
        return {
            "draft": draft,
            "rev": head,
            "job": job,
            "sha256": source,
            "layout": LAYOUT,
            "renderer": renderer,
            "format": "docx",
        }

    def render_job(self, office: str, job: str) -> str:
        """Trusted local worker. Takes a pinned job ID, never a mutable 'current' pointer."""
        scope = (office, job)
        pin = self._get("SELECT * FROM export_job WHERE office=? AND job=?", scope)
        if not pin:
            raise Refused("NOT_FOUND")
        existing = self._get("SELECT sha256 FROM artifact WHERE office=? AND job=?", scope)
        if existing:
            return existing["sha256"]
        if pin["renderer_sha"] != renderer_fingerprint() or pin["layout"] != LAYOUT:
            raise Refused("VERSION_UNAVAILABLE")
        r = self._revision(office, pin["draft"], pin["rev"])
        if pin["source_sha"] != r["sha256"]:
            raise Refused("CHECKSUM")
        data = js(
            op="render", draft=pin["draft"], rev=pin["rev"], project=json.loads(r["project_json"])
        )
        raw = base64.b64decode(data["bytes"], validate=True)
        sha = digest(raw)
        with self.transaction():
            self.db.execute(
                "INSERT INTO artifact (office,job,sha256,docx) VALUES(?,?,?,?) ON CONFLICT(office,job) DO NOTHING",
                scope + (sha, raw),
            )
            actual = self._get("SELECT sha256 FROM artifact WHERE office=? AND job=?", scope)
            if actual["sha256"] != sha:
                raise Refused("NONDETERMINISTIC_RENDER")
        return sha

    def artifact(self, actor: Actor, job: str) -> bytes:
        self._check(actor)
        scope = (actor.office, job)
        if not self._get("SELECT 1 FROM export_job WHERE office=? AND job=?", scope):
            raise Refused("NOT_FOUND")
        row = self._get("SELECT docx,sha256 FROM artifact WHERE office=? AND job=?", scope)
        if not row:
            raise Refused("PENDING")
        if digest(row["docx"]) != row["sha256"]:
            raise Refused("CHECKSUM")
        return row["docx"]
