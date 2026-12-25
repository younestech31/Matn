"""Self-contained fictional demo for the standalone prototype in service/engine.py (not production ce.service.Engine)."""

from pathlib import Path
import argparse, json
from engine import Actor, Engine, Refused


def demo(out=None):
    db = Engine()
    actor = Actor("office-A", "writer-1")
    draft = "draft-1"
    db.db.execute("INSERT INTO member VALUES (?,?,?)", (actor.office, actor.principal, "writer"))
    sale = json.loads(
        (Path(__file__).resolve().parents[1] / "examples" / "sale.matn.json").read_text("utf-8")
    )
    invoke = lambda key, **payload: db.handle(actor, key, dict(draft=draft, **payload))
    created = invoke("start", op="create", project=sale)
    pin = invoke("export-first", op="export", expected=created["rev"])
    print("Created and pinned revision:", created["rev"])
    try:
        invoke(
            "proposal-conflict",
            op="bind",
            expected=1,
            entries=[
                {"key": "seller", "value": "اختبار ألف"},
                {"key": "seller", "value": "اختبار باء"},
            ],
        )
    except Refused as e:
        print("Different proposals:", e.code, "; head:", db.read(actor, draft)["rev"])
    cmd = dict(op="bind", expected=1, entries=[{"key": "seller", "value": "اختبار باء"}])
    new = invoke("apply-once", **cmd)
    print(
        "Changed head:",
        new["rev"],
        "; identical retry returns cached result:",
        new == invoke("apply-once", **cmd),
    )
    try:
        invoke("old-head", **cmd)
    except Refused as e:
        print("Another writer based on rev 1:", e.code)
    sha = db.render_job(actor.office, pin["job"])
    data = db.artifact(actor, pin["job"])
    print(
        f"Produced the earlier pinned revision {pin['rev']} after head became {new['rev']} ({len(data)} bytes)."
    )
    print("DOCX SHA-256:", sha)
    if out:
        with Path(out).open("xb") as handle:
            handle.write(data)
    db.close()


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, help="new path to store the sample DOCX; never overwrites")
    demo(p.parse_args().out)
