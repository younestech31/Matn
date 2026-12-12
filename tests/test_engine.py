"""A real file-backed SQLite database per test. No HTTP/third-party service."""

from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch
import sys, sqlite3, json, io, zipfile, threading, unittest, tempfile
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


if __name__ == "__main__":
    unittest.main(verbosity=2)
