"""Local command and export experiment. No server, login service or network.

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
MAX_REQUEST_BYTES = 2_200_000
ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,79}")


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
    sources = [HERE / "bridge.js", HERE.parent / "src/core.js", HERE.parent / "src/docx.js"]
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
        self.db = sqlite3.connect(filename, isolation_level=None, timeout=10.0)
        self.db.row_factory = sqlite3.Row
        self.db.executescript((HERE / "schema.sql").read_text("utf-8"))

    def close(self) -> None:
        self.db.close()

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
        if not row or (write and row["permission"] != "writer"):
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

    def _write(self, actor: Actor, cmd: dict, head: int) -> dict:
        office = actor.office
        draft = cmd["draft"]
        op = cmd["op"]
        prior = self._revision(office, draft, head) if head else None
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
        new_rev = head + int(changed)
        if changed:
            if not head:
                self.db.execute("INSERT INTO draft(office,draft,head) VALUES(?,?,1)", (office, draft))
            self.db.execute(
                "INSERT INTO revision (office,draft,rev,actor,operation,project_json,sha256,ready) VALUES(?,?,?,?,?,?,?,?)",
                (office, draft, new_rev, actor.principal, op, snapshot, sha, int(checked["ready"])),
            )
            if head:
                cur = self.db.execute(
                    "UPDATE draft SET head=? WHERE office=? AND draft=? AND head=?",
                    (new_rev, office, draft, head),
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
