"""Optional structural validation of proposed contracts and their friction with the local engine."""

from pathlib import Path
import json, sys
import yaml
from jsonschema import Draft202012Validator
from openapi_spec_validator import validate

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE / "service"))
from engine import Actor, Engine


def read(path):
    return json.loads(path.read_text("utf-8"))


if __name__ == "__main__":
    spec = yaml.safe_load((BASE / "specs/matn.openapi.yaml").read_text("utf-8"))
    validate(spec)
    project = read(BASE / "specs/project.schema.json")
    Draft202012Validator.check_schema(project)
    originals = sorted((BASE / "examples").glob("*.matn.json"))
    for file in originals:
        Draft202012Validator(project).validate(read(file))
    print("OK: OpenAPI 3.1 design, JSON Schema 2020-12,", len(originals), "portable examples")

    def check(kind, payload):
        schema = {"$ref": "#/components/schemas/" + kind, "components": spec["components"]}
        Draft202012Validator(schema).validate(payload)

    actor = Actor("A", "spec")
    s = Engine()
    s.db.execute("INSERT INTO member VALUES ('A','spec','writer')")
    sale = read(BASE / "examples/sale.matn.json")
    demo = [
        {"op": "create", "draft": "D", "project": sale},
        {"op": "replace", "draft": "D", "expected": 1, "project": sale},
        {"op": "bind", "draft": "D", "expected": 1, "entries": [{"key": "seller", "value": "تجريبي"}]},
        {"op": "restore", "draft": "D", "expected": 2, "fromRevision": 1},
        {"op": "export", "draft": "D", "expected": 3},
    ]
    for i, cmd in enumerate(demo):
        check("Command", cmd)
        reply = s.handle(actor, "request-" + str(i), cmd)
        check("ExportPin" if cmd["op"] == "export" else "WriteReceipt", reply)
    check("Snapshot", s.read(actor, "D"))
    s.close()
    print(
        "OK: five command shapes, five local receipts and a read result matched the proposed schemas. No HTTP server was used."
    )
