"""A real file-backed SQLite database per test. No HTTP/third-party service."""

from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch
import sys, sqlite3, json, io, zipfile, threading, unittest, tempfile, copy, hashlib
from xml.etree import ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "service"))
from engine import Actor, Engine, Refused, digest


class TestEngine(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.file = Path(self.temp.name) / "test.sqlite"
        self.store = Engine(self.file)
        self.addCleanup(self.store.close)
        self.a = Actor("A", "author")
        self.b = Actor("B", "author")
        self.readonly = Actor("A", "reader")
        self.store.db.executemany(
            "INSERT INTO member VALUES(?,?,?)",
            [
                ("A", "author", "writer"),
                ("B", "author", "writer"),
                ("A", "reader", "reader"),
                ("A", "other", "writer"),
            ],
        )
        self.sale = json.loads((ROOT / "examples" / "sale.matn.json").read_text("utf-8"))
        self.initial = self.cmd("start", op="create", project=self.sale)

    def cmd(self, uid, actor=None, **body):
        return self.store.handle(actor or self.a, uid, {"draft": "D", **body})

    def count(self, name):
        assert name in {"revision", "artifact", "command_receipt", "export_job", "draft"}
        return self.store.db.execute("SELECT COUNT(*) FROM " + name).fetchone()[0]

    def bind(self, uid="apply", value="قيمة جديدة", expected=1):
        return self.cmd(uid, op="bind", expected=expected, entries=[{"key": "seller", "value": value}])

    def test_01_office_isolation_and_reader(self):
        with self.assertRaisesRegex(Refused, "NOT_FOUND"):
            self.store.read(self.b, "D")
        self.assertEqual(self.store.read(self.readonly, "D")["project"], self.sale)
        with self.assertRaisesRegex(Refused, "FORBIDDEN"):
            self.cmd("read", self.readonly, op="export", expected=1)
        with self.assertRaisesRegex(Refused, "FORBIDDEN"):
            self.store.read(Actor("A", "not-a-member"), "D")
        self.cmd("start", self.b, op="create", project=self.sale)
        self.bind()
        self.assertEqual(self.store.read(self.b, "D")["rev"], 1)
        self.assertEqual(self.store.read(self.a, "D")["rev"], 2)

    def test_02_replay_precedes_revision_check_but_never_permission(self):
        first = self.bind()
        again = self.bind()
        self.assertEqual(first, again)
        self.assertEqual(self.count("revision"), 2)
        self.assertEqual(self.count("command_receipt"), 2)
        self.store.db.execute(
            "UPDATE member SET permission='reader' WHERE office='A' AND actor='author'"
        )
        with self.assertRaisesRegex(Refused, "FORBIDDEN"):
            self.bind()

    def test_03_same_key_other_payload_rejected_and_stale_not_written(self):
        self.bind()
        with self.assertRaisesRegex(Refused, "KEY_REUSE"):
            self.bind(value="محتوى آخر")
        with self.assertRaisesRegex(Refused, "STALE") as e:
            self.bind(uid="another")
        self.assertEqual(e.exception.details["head"], 2)
        self.assertEqual(self.count("command_receipt"), 2)

    def test_04_equivalent_document_skips_revision_not_receipt(self):
        self.sale["document"] = {
            key: self.sale["document"][key] for key in reversed(self.sale["document"])
        }
        result = self.cmd("n1", op="replace", expected=1, project=self.sale)
        self.assertFalse(result["changed"])
        self.assertEqual(result["rev"], 1)
        self.assertEqual(self.count("command_receipt"), 2)

    def test_05_conflicts_and_invalid_proposals_roll_back_entire_group(self):
        one = [{"key": "buyer", "value": "قيمة سليمة"}]
        with self.assertRaisesRegex(Refused, "CONFLICT") as ctx:
            self.cmd(
                "c",
                op="bind",
                expected=1,
                entries=one + [{"key": "seller", "value": v} for v in ["أ", "ب"]],
            )
        self.assertEqual(ctx.exception.details["keys"], ["seller"])
        with self.assertRaisesRegex(Refused, "INVALID_VALUE"):
            self.cmd("e", op="bind", expected=1, entries=one + [{"key": "price", "value": "-5"}])
        self.assertEqual(self.store.read(self.a, "D")["project"], self.sale)
        self.assertEqual(self.count("command_receipt"), 1)

    def test_06_empty_proposal_no_op_explicit_clear_prevents_export(self):
        self.assertFalse(self.bind(uid="e", value="   ")["changed"])
        updated = self.cmd("clear", op="bind", expected=1, entries=[], clear=["seller"])
        self.assertFalse(updated["ready"])
        self.assertEqual(updated["errorCount"], 1)
        with self.assertRaisesRegex(Refused, "NOT_READY"):
            self.cmd("ex", op="export", expected=2)
        self.assertEqual(self.count("export_job"), 0)

    def test_07_restore_appends_and_keeps_old_revision(self):
        edit = self.bind()
        restored = self.cmd("back", op="restore", expected=2, fromRevision=1)
        self.assertEqual(restored["rev"], 3)
        self.assertEqual(restored["sha256"], self.initial["sha256"])
        self.assertEqual(self.store.read(self.a, "D", 2)["sha256"], edit["sha256"])

    def test_08_transaction_receipt_failure_cannot_advance_head(self):
        self.store.db.execute(
            "CREATE TRIGGER fail_test BEFORE INSERT ON command_receipt BEGIN SELECT RAISE(ABORT,'simulation'); END;"
        )
        with self.assertRaisesRegex(sqlite3.IntegrityError, "simulation"):
            self.bind()
        self.assertEqual(self.store.read(self.a, "D")["rev"], 1)
        self.assertEqual(self.count("revision"), 1)
        self.assertEqual(self.count("command_receipt"), 1)
        self.store.db.execute("DROP TRIGGER fail_test")
        self.assertEqual(self.bind()["rev"], 2)

    def test_09_immutable_revision_and_forward_only_head(self):
        self.bind()
        for sql in [
            "UPDATE revision SET ready=0",
            "DELETE FROM revision WHERE rev=1",
            "UPDATE draft SET head=1 WHERE office='A'",
        ]:
            with self.assertRaises(sqlite3.IntegrityError):
                self.store.db.execute(sql)
        self.assertEqual(self.store.read(self.a, "D")["rev"], 2)
        self.assertEqual(list(self.store.db.execute("PRAGMA foreign_key_check")), [])

    def test_10_concurrent_connections_one_wins_one_stale(self):
        start = threading.Barrier(2)

        def write(name):
            engine = Engine(self.file)
            try:
                start.wait(timeout=8)
                actor = Actor("A", name)
                return engine.handle(
                    actor,
                    name,
                    {
                        "draft": "D",
                        "op": "bind",
                        "entries": [{"key": "seller", "value": name}],
                        "expected": 1,
                    },
                )["rev"]
            except Refused as e:
                return e.code
            finally:
                engine.close()

        with ThreadPoolExecutor(2) as pool:
            results = list(pool.map(write, ["author", "other"]))
        self.assertCountEqual(results, [2, "STALE"])
        self.assertEqual(self.count("revision"), 2)

    def test_11_deduplicated_intent_and_artifact_and_access(self):
        pin = self.cmd("export1", op="export", expected=1)
        same = self.cmd("export2", op="export", expected=1)
        self.assertEqual(pin, same)
        self.assertEqual(self.count("export_job"), 1)
        self.assertEqual(self.count("artifact"), 0)
        with self.assertRaisesRegex(Refused, "PENDING"):
            self.store.artifact(self.a, pin["job"])
        a = self.store.render_job("A", pin["job"])
        b = self.store.render_job("A", pin["job"])
        self.assertEqual(a, b)
        self.assertEqual(self.count("artifact"), 1)
        self.assertEqual(digest(self.store.artifact(self.readonly, pin["job"])), a)
        with self.assertRaisesRegex(Refused, "NOT_FOUND"):
            self.store.artifact(self.b, pin["job"])

    def test_12_worker_always_renders_pinned_revision_not_latest_head(self):
        pin = self.cmd("ex", op="export", expected=1)
        self.bind()
        self.assertEqual(self.store.read(self.a, "D")["rev"], 2)
        with self.assertRaisesRegex(Refused, "STALE"):
            self.cmd("late", op="export", expected=1)
        self.store.render_job("A", pin["job"])
        raw = self.store.artifact(self.a, pin["job"])
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            self.assertIsNone(z.testzip())
            doc = ET.fromstring(z.read("word/document.xml"))
            body = "".join(doc.itertext())
        self.assertIn("مراجعة 1", body)
        self.assertEqual(body.count("سمير نوري"), 3)
        self.assertNotIn("قيمة جديدة", body)

    def test_13_renderer_version_mismatch_is_not_silently_substituted(self):
        pin = self.cmd("ex", op="export", expected=1)
        with patch("engine.renderer_fingerprint", return_value="new-renderer"):
            with self.assertRaisesRegex(Refused, "VERSION_UNAVAILABLE"):
                self.store.render_job("A", pin["job"])
        self.assertEqual(self.count("artifact"), 0)

    def test_14_bad_command_or_project_does_not_create_receipts(self):
        for kwargs in [
            dict(op="bind", expected=1, entries=[{"value": "not enough"}]),
            dict(op="restore", expected=1, fromRevision=False),
            dict(op="export", expected=1, office="B"),
            dict(op="replace", expected=1, project={"version": 1}),
        ]:
            with self.assertRaises(Refused):
                self.cmd("bad", **kwargs)
        self.assertEqual(self.count("command_receipt"), 1)
        self.assertEqual(self.count("revision"), 1)

    def test_15_fresh_connection_finds_committed_receipt_after_lost_response(self):
        first = self.bind()
        reopened = Engine(self.file)
        try:
            again = reopened.handle(
                self.a,
                "apply",
                dict(
                    draft="D",
                    op="bind",
                    expected=1,
                    entries=[{"key": "seller", "value": "قيمة جديدة"}],
                ),
            )
        finally:
            reopened.close()
        self.assertEqual(again, first)
        self.assertEqual(self.count("revision"), 2)

    def test_16_fresh_worker_finds_persistent_intent_after_program_exit(self):
        job = self.cmd("ex", op="export", expected=1)["job"]
        other = Engine(self.file)
        try:
            sha = other.render_job("A", job)
        finally:
            other.close()
        self.assertEqual(digest(self.store.artifact(self.a, job)), sha)

    def test_17_revision_chain_hashes_and_verify_chain(self):
        self.bind("u1", "بائع أول", expected=1)
        self.bind("u2", "بائع ثان", expected=2)
        res = self.store.verify_chain(self.a, "D")
        self.assertTrue(res["ok"])
        self.assertEqual(res["checked"], 3)
        self.assertEqual(res["state"], "DRAFT")
        rows = self.store.db.execute(
            "SELECT rev, prev_hash, chain_hash FROM revision WHERE office='A' AND draft='D' ORDER BY rev"
        ).fetchall()
        self.assertEqual(rows[0]["prev_hash"], "0" * 64)
        self.assertEqual(rows[1]["prev_hash"], rows[0]["chain_hash"])
        self.assertEqual(rows[2]["prev_hash"], rows[1]["chain_hash"])

    def test_18_lifecycle_transition_and_draft_export_guard(self):
        with self.assertRaisesRegex(Refused, "DRAFT_EXPORT_FORBIDDEN"):
            self.store.export_check(self.a, "D", "ENFORCEABLE_COPY", "final")
        with self.assertRaisesRegex(Refused, "DRAFT_EXPORT_FORBIDDEN"):
            self.store.export_check(self.a, "D", "ORIGINAL", "final")
        ok_extract = self.store.export_check(self.a, "D", "EXTRACT", "draft")
        self.assertTrue(ok_extract["ok"])

        # Illegal skip DRAFT -> SIGNED must fail
        with self.assertRaisesRegex(Refused, "INVALID_TRANSITION"):
            self.store.transition(self.a, "D", "SIGNED", expected=1)

        t1 = self.store.transition(self.a, "D", "VALIDATED", expected=1, note="مصادقة")
        self.assertEqual(t1["rev"], 2)
        self.assertEqual(t1["state"], "VALIDATED")
        self.assertTrue(self.store.export_check(self.a, "D", "ENFORCEABLE_COPY", "final")["ok"])
        t2 = self.store.transition(self.a, "D", "SIGNED", expected=2, note="توقيع")
        self.assertEqual(t2["rev"], 3)
        self.assertTrue(self.store.verify_chain(self.a, "D")["ok"])

    def test_18a_signed_content_is_frozen_but_lifecycle_transitions_are_allowed(self):
        self.store.transition(self.a, "D", "VALIDATED", expected=1)
        self.store.transition(self.a, "D", "SIGNED", expected=2)
        changed = copy.deepcopy(self.sale)
        changed["document"]["title"] = "عنوان معدل بعد التوقيع"
        with self.assertRaisesRegex(Refused, "FROZEN"):
            self.cmd("after-sign", op="replace", expected=3, project=changed)
        self.assertEqual(self.store._head("A", "D"), 3)
        self.store.transition(self.a, "D", "REGISTERED", expected=3)
        self.store.transition(self.a, "D", "PUBLISHED", expected=4)
        self.store.transition(self.a, "D", "ARCHIVED", expected=5)
        changed["document"]["title"] = "عنوان معدل بعد الأرشفة"
        with self.assertRaisesRegex(Refused, "FROZEN"):
            self.cmd("after-archive", op="replace", expected=6, project=changed)
        self.assertEqual(self.store.verify_chain(self.a, "D")["state"], "ARCHIVED")

    def test_18b_content_edit_invalidates_validation_and_not_ready_cannot_validate(self):
        self.store.transition(self.a, "D", "VALIDATED", expected=1)
        changed = copy.deepcopy(self.sale)
        changed["document"]["title"] = "صياغة معدلة"
        result = self.cmd("edit-validated", op="replace", expected=2, project=changed)
        self.assertTrue(result["changed"])
        self.assertEqual(self.store.verify_chain(self.a, "D")["state"], "DRAFT")
        self.assertEqual(self.store.db.execute("SELECT state FROM draft WHERE office='A' AND draft='D'").fetchone()[0], "DRAFT")
        incomplete = copy.deepcopy(self.sale)
        next(field for field in incomplete["document"]["fields"] if field["id"] == "seller")["value"] = ""
        self.cmd("incomplete", op="replace", expected=3, project=incomplete)
        with self.assertRaisesRegex(Refused, "NOT_READY"):
            self.store.transition(self.a, "D", "VALIDATED", expected=4)

    def test_19_reader_refused_all_writes_transitions_and_party_binding(self):
        with self.assertRaisesRegex(Refused, "FORBIDDEN"):
            self.cmd("r-bind", self.readonly, op="bind", expected=1, entries=[{"key": "seller", "value": "x"}])
        with self.assertRaisesRegex(Refused, "FORBIDDEN"):
            self.store.transition(self.readonly, "D", "VALIDATED", expected=1)
        with self.assertRaisesRegex(Refused, "FORBIDDEN"):
            self.store.register_person(self.readonly, "p-ro", "individual", "قارئ")
        with self.assertRaisesRegex(Refused, "FORBIDDEN"):
            self.store.bind_party(self.readonly, "D", "seller", "p-ro", expected=1)

    def test_20_person_and_party_role_snapshots_stay_isolated_across_versions(self):
        p1 = self.store.register_person(
            self.a, "person-1", "individual", "كريم بن علي", {"nationalId": "1001"}
        )
        self.assertEqual(p1["version"], 1)
        bound = self.store.bind_party(self.a, "D", "seller", "person-1", expected=1)
        self.assertEqual(bound["rev"], 2)
        self.assertEqual(bound["snapshot"]["name"], "كريم بن علي")

        p2 = self.store.register_person(
            self.a, "person-1", "individual", "كريم بن علي المحدّث", {"nationalId": "2002"}
        )
        self.assertEqual(p2["version"], 2)
        snap = self.store.read(self.a, "D", rev=2)["project"]["document"]["partyRoles"]["seller"]
        self.assertEqual(snap["version"], 1)
        self.assertEqual(snap["name"], "كريم بن علي")
        self.assertTrue(self.store.verify_chain(self.a, "D")["ok"])

    def test_21_verify_chain_detects_tampered_revision_table(self):
        self.bind("c1", "اسم معدل", expected=1)
        self.store.db.execute("DROP TRIGGER revision_no_update")
        self.store.db.execute(
            "UPDATE revision SET chain_hash=? WHERE office='A' AND draft='D' AND rev=1",
            ("f" * 64,),
        )
        check = self.store.verify_chain(self.a, "D")
        self.assertFalse(check["ok"])
        self.assertEqual(check["brokenAtRev"], 1)

    def test_22_migrates_legacy_v1_database_with_backup_and_chain_backfill(self):
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "legacy-v1.sqlite3"
            conn = sqlite3.connect(db_path, isolation_level=None)
            conn.executescript(
                """
                PRAGMA foreign_keys = ON;
                CREATE TABLE member (
                  office TEXT NOT NULL,
                  actor TEXT NOT NULL,
                  permission TEXT NOT NULL CHECK (permission IN ('writer', 'reader')),
                  PRIMARY KEY (office, actor)
                );
                CREATE TABLE draft (
                  office TEXT NOT NULL,
                  draft TEXT NOT NULL,
                  head INTEGER NOT NULL CHECK (head > 0),
                  PRIMARY KEY (office, draft),
                  FOREIGN KEY (office, draft, head) REFERENCES revision (office, draft, rev)
                    DEFERRABLE INITIALLY DEFERRED
                );
                CREATE TABLE revision (
                  office TEXT NOT NULL,
                  draft TEXT NOT NULL,
                  rev INTEGER NOT NULL CHECK (rev > 0),
                  actor TEXT NOT NULL,
                  operation TEXT NOT NULL CHECK (operation IN ('create', 'replace', 'bind', 'restore')),
                  project_json TEXT NOT NULL CHECK (json_valid(project_json)),
                  sha256 TEXT NOT NULL CHECK (length(sha256)=64),
                  ready INTEGER NOT NULL CHECK (ready IN (0, 1)),
                  saved_utc TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
                  PRIMARY KEY (office, draft, rev),
                  FOREIGN KEY (office, draft) REFERENCES draft (office, draft)
                );
                CREATE TABLE command_receipt (
                  office TEXT NOT NULL,
                  actor TEXT NOT NULL,
                  request_id TEXT NOT NULL,
                  command_sha256 TEXT NOT NULL CHECK (length(command_sha256)=64),
                  draft TEXT NOT NULL,
                  rev INTEGER NOT NULL,
                  response_json TEXT NOT NULL CHECK (json_valid(response_json)),
                  accepted_utc TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
                  PRIMARY KEY (office, actor, request_id),
                  FOREIGN KEY (office, draft, rev) REFERENCES revision (office, draft, rev)
                );
                CREATE TABLE export_job (
                  office TEXT NOT NULL,
                  job TEXT NOT NULL,
                  draft TEXT NOT NULL,
                  rev INTEGER NOT NULL,
                  actor TEXT NOT NULL,
                  layout TEXT NOT NULL,
                  renderer_sha TEXT NOT NULL,
                  source_sha TEXT NOT NULL,
                  format TEXT NOT NULL CHECK (format='docx'),
                  created_utc TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
                  PRIMARY KEY (office, job),
                  FOREIGN KEY (office, draft, rev) REFERENCES revision (office, draft, rev)
                );
                CREATE TABLE artifact (
                  office TEXT NOT NULL,
                  job TEXT NOT NULL,
                  sha256 TEXT NOT NULL CHECK(length(sha256)=64),
                  docx BLOB NOT NULL CHECK(length(docx)>0),
                  rendered_utc TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
                  PRIMARY KEY (office, job),
                  FOREIGN KEY (office, job) REFERENCES export_job (office, job)
                );
                CREATE TRIGGER revision_no_update BEFORE UPDATE ON revision
                BEGIN SELECT RAISE(ABORT, 'IMMUTABLE_REVISION'); END;
                CREATE TRIGGER revision_no_delete BEFORE DELETE ON revision
                BEGIN SELECT RAISE(ABORT, 'IMMUTABLE_REVISION'); END;
                PRAGMA user_version = 1;
                """
            )
            proj1 = self.store.read(self.a, "D")["project"]
            p1_json = json.dumps(proj1, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
            p1_sha = hashlib.sha256(p1_json.encode("utf-8")).hexdigest()
            proj2 = copy.deepcopy(proj1)
            proj2["document"]["title"] = "عقد محدث في الإصدار الأول"
            p2_json = json.dumps(proj2, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
            p2_sha = hashlib.sha256(p2_json.encode("utf-8")).hexdigest()

            conn.execute("INSERT INTO member VALUES ('A', 'author', 'writer')")
            conn.execute("BEGIN")
            conn.execute("INSERT INTO draft (office, draft, head) VALUES ('A', 'D', 2)")
            conn.execute(
                "INSERT INTO revision (office, draft, rev, actor, operation, project_json, sha256, ready) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                ("A", "D", 1, "author", "create", p1_json, p1_sha, 1),
            )
            conn.execute(
                "INSERT INTO revision (office, draft, rev, actor, operation, project_json, sha256, ready) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                ("A", "D", 2, "author", "replace", p2_json, p2_sha, 1),
            )
            conn.execute("COMMIT")
            conn.close()

            migrated = Engine(db_path)
            try:
                bak_path = Path(str(db_path) + ".pre-v2.bak")
                self.assertTrue(bak_path.exists(), "expected automatic .pre-v2.bak before migration")
                bak_conn = sqlite3.connect(bak_path)
                bak_ver = bak_conn.execute("PRAGMA user_version").fetchone()[0]
                bak_conn.close()
                self.assertEqual(bak_ver, 1)

                user_ver = migrated.db.execute("PRAGMA user_version").fetchone()[0]
                self.assertEqual(user_ver, 2)
                chain = migrated.verify_chain(self.a, "D")
                self.assertTrue(chain["ok"])
                self.assertEqual(chain["checked"], 2)
                self.assertEqual(migrated.read(self.a, "D")["project"]["document"]["title"], "عقد محدث في الإصدار الأول")

                # Must accept new v2 'transition' operation & immutable trigger must remain active
                tr = migrated.transition(self.a, "D", "VALIDATED", expected=2, note="بعد الترحيل")
                self.assertEqual(tr["rev"], 3)
                self.assertEqual(tr["state"], "VALIDATED")
                self.assertTrue(migrated.verify_chain(self.a, "D")["ok"])
                with self.assertRaisesRegex(sqlite3.DatabaseError, "IMMUTABLE_REVISION"):
                    migrated.db.execute("UPDATE revision SET sha256='0' WHERE office='A' AND draft='D' AND rev=1")
            finally:
                migrated.close()

    def test_23_migration_failure_rolls_back_atomically(self):
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "rollback-v1.sqlite3"
            conn = sqlite3.connect(db_path, isolation_level=None)
            conn.executescript(
                """
                PRAGMA foreign_keys = ON;
                CREATE TABLE member (
                  office TEXT NOT NULL,
                  actor TEXT NOT NULL,
                  permission TEXT NOT NULL CHECK (permission IN ('writer', 'reader')),
                  PRIMARY KEY (office, actor)
                );
                CREATE TABLE draft (
                  office TEXT NOT NULL,
                  draft TEXT NOT NULL,
                  head INTEGER NOT NULL CHECK (head > 0),
                  PRIMARY KEY (office, draft),
                  FOREIGN KEY (office, draft, head) REFERENCES revision (office, draft, rev)
                    DEFERRABLE INITIALLY DEFERRED
                );
                CREATE TABLE revision (
                  office TEXT NOT NULL,
                  draft TEXT NOT NULL,
                  rev INTEGER NOT NULL CHECK (rev > 0),
                  actor TEXT NOT NULL,
                  operation TEXT NOT NULL CHECK (operation IN ('create', 'replace', 'bind', 'restore')),
                  project_json TEXT NOT NULL CHECK (json_valid(project_json)),
                  sha256 TEXT NOT NULL CHECK (length(sha256)=64),
                  ready INTEGER NOT NULL CHECK (ready IN (0, 1)),
                  saved_utc TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
                  PRIMARY KEY (office, draft, rev),
                  FOREIGN KEY (office, draft) REFERENCES draft (office, draft)
                );
                CREATE TABLE schema_migrations (
                  version INTEGER PRIMARY KEY CHECK (version > 0),
                  description TEXT NOT NULL,
                  applied_utc TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
                );
                CREATE TRIGGER abort_migration_test BEFORE INSERT ON schema_migrations
                BEGIN SELECT RAISE(ABORT, 'SIMULATED_MIGRATION_FAILURE'); END;
                PRAGMA user_version = 1;
                """
            )
            proj1 = self.store.read(self.a, "D")["project"]
            p1_json = json.dumps(proj1, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
            p1_sha = hashlib.sha256(p1_json.encode("utf-8")).hexdigest()
            conn.execute("INSERT INTO member VALUES ('A', 'author', 'writer')")
            conn.execute("BEGIN")
            conn.execute("INSERT INTO draft (office, draft, head) VALUES ('A', 'D', 1)")
            conn.execute(
                "INSERT INTO revision (office, draft, rev, actor, operation, project_json, sha256, ready) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                ("A", "D", 1, "author", "create", p1_json, p1_sha, 1),
            )
            conn.execute("COMMIT")
            conn.close()

            with self.assertRaisesRegex(sqlite3.DatabaseError, "SIMULATED_MIGRATION_FAILURE"):
                Engine(db_path)

            verify_conn = sqlite3.connect(db_path)
            try:
                self.assertEqual(verify_conn.execute("PRAGMA user_version").fetchone()[0], 1)
                draft_cols = {r[1] for r in verify_conn.execute("PRAGMA table_info(draft)").fetchall()}
                self.assertNotIn("state", draft_cols)
                rev_count = verify_conn.execute("SELECT COUNT(*) FROM revision").fetchone()[0]
                self.assertEqual(rev_count, 1)
            finally:
                verify_conn.close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
