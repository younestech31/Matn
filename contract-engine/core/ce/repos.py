"""Repository layer — the only place that talks to SQLite.

Every module of the application (core services, UI, tests) uses these classes;
none of them issues raw SQL. This keeps the storage contract small enough to be
replaceable later (see ADR-002) and makes the As-Is → To-Be deltas explicit.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Iterable, Sequence

from .db import Database, sha256_hex, utcnow


# --------------------------------------------------------------------------- #
# generic repository
# --------------------------------------------------------------------------- #
class BaseRepo:
    table: str = ""
    pk: str = "id"

    def __init__(self, db: Database) -> None:
        self.db = db

    def all(self, where: str = "", params: Sequence[Any] = (),
            order: str | None = None) -> list[dict]:
        sql = f"SELECT * FROM {self.table}"
        if where:
            sql += f" WHERE {where}"
        sql += f" ORDER BY {order or self.pk}"
        return [dict(r) for r in self.db.query(sql, params)]

    def get(self, pk_value: Any) -> dict | None:
        row = self.db.query_one(f"SELECT * FROM {self.table} WHERE {self.pk}=?", (pk_value,))
        return dict(row) if row else None

    def find_one(self, where: str, params: Sequence[Any] = ()) -> dict | None:
        row = self.db.query_one(f"SELECT * FROM {self.table} WHERE {where} LIMIT 1", params)
        return dict(row) if row else None

    def find(self, where: str, params: Sequence[Any] = ()) -> list[dict]:
        return [dict(r) for r in self.db.query(
            f"SELECT * FROM {self.table} WHERE {where} ORDER BY {self.pk}", params)]

    def create(self, **data: Any) -> int:
        return self.db.insert(self.table, data)

    def update(self, pk_value: Any, **data: Any) -> None:
        if data:
            self.db.update(self.table, self.pk, pk_value, data)

    def count(self, where: str = "", params: Sequence[Any] = ()) -> int:
        sql = f"SELECT COUNT(*) AS n FROM {self.table}"
        if where:
            sql += f" WHERE {where}"
        return int(self.db.query_one(sql, params)["n"])

    def delete(self, pk_value: Any) -> None:
        self.db.execute(f"DELETE FROM {self.table} WHERE {self.pk}=?", (pk_value,))


# --------------------------------------------------------------------------- #
# entities
# --------------------------------------------------------------------------- #
class OfficeRepo(BaseRepo):
    table = "office"

    def get_office(self) -> dict:
        row = self.get(1)
        if row is None:
            self.db.insert("office", {"id": 1})
            row = self.get(1)
        return row

    def save_office(self, **fields: Any) -> None:
        self.get_office()  # ensure row exists
        self.update(1, **fields)


class SettingsRepo:
    def __init__(self, db: Database) -> None:
        self.db = db

    def get(self, key: str, default: str | None = None) -> str | None:
        return self.db.get_setting(key, default)

    def set(self, key: str, value: str) -> None:
        self.db.set_setting(key, value)

    def get_json(self, key: str, default: Any = None) -> Any:
        return self.db.get_json_setting(key, default)

    def set_json(self, key: str, value: Any) -> None:
        self.db.set_json_setting(key, value)

    # feature flags -----------------------------------------------------------
    def users_enabled(self) -> bool:
        return self.get("users.enabled", "0") == "1"

    def ai_enabled(self) -> bool:
        return self.get("ai.enabled", "0") == "1"

    def ai_consent(self) -> str:
        return self.get("ai.consent", "")


class UserRepo(BaseRepo):
    table = "app_user"


class UserRepo(BaseRepo):
    table = "app_user"

    def by_username(self, username: str) -> dict | None:
        return self.find_one("username=?", (username,))


class RolePermissionRepo(BaseRepo):
    table = "role_permission"


class TypeActeRepo(BaseRepo):
    table = "type_acte"

    def by_label(self, label: str) -> dict | None:
        return self.find_one("label_ar=?", (label,))

    def ensure(self, label: str, group_code: str = "") -> int:
        existing = self.by_label(label)
        if existing:
            return int(existing["id"])
        return self.create(code=None, label_ar=label, group_code=group_code, active=1)


class DocRequiredRepo(BaseRepo):
    table = "doc_required"

    def for_type(self, type_acte_id: int) -> list[dict]:
        return [dict(r) for r in self.db.query(
            "SELECT * FROM doc_required WHERE type_acte_id=? ORDER BY position, id",
            (type_acte_id,))]


class DepotRepo(BaseRepo):
    table = "depot"

    def next_ref(self, year: int) -> int:
        row = self.db.query_one(
            "SELECT COALESCE(MAX(ref_no), 0) AS m FROM depot WHERE year=?", (year,))
        return int(row["m"]) + 1

    def by_state(self, state: str) -> list[dict]:
        return self.find("state=?", (state,))

    def set_state(self, depot_id: int, state: str) -> None:
        self.update(depot_id, state=state)


class FollowupRepo(BaseRepo):
    """سجل متابعة النواقص: إضافة فقط — لا تعديل ولا حذف (بصمة سلوكية للمكتب)."""

    table = "depot_followup"

    def for_depot(self, depot_id: int) -> list[dict]:
        return [dict(r) for r in self.db.query(
            "SELECT * FROM depot_followup WHERE depot_id=? ORDER BY created_at, id",
            (depot_id,))]

    def last_for_depot(self, depot_id: int) -> dict | None:
        row = self.db.query_one(
            "SELECT * FROM depot_followup WHERE depot_id=? "
            "ORDER BY created_at DESC, id DESC LIMIT 1", (depot_id,))
        return dict(row) if row else None

    def all_recent(self, limit: int = 200) -> list[dict]:
        return [dict(r) for r in self.db.query(
            "SELECT * FROM depot_followup ORDER BY created_at DESC, id DESC LIMIT ?",
            (int(limit),))]

    def due(self, on_or_before: str) -> list[dict]:
        """متابعات حُدِّد لها موعد (next_action_at) وحان وقتها."""
        return [dict(r) for r in self.db.query(
            "SELECT * FROM depot_followup WHERE next_action_at<>'' AND next_action_at<=? "
            "ORDER BY next_action_at", (on_or_before,))]


class DepotDocumentRepo(BaseRepo):
    table = "depot_document"

    def for_depot(self, depot_id: int) -> list[dict]:
        return self.find("depot_id=?", (depot_id,))


class ActeRepo(BaseRepo):
    table = "acte"

    def by_depot(self, depot_id: int) -> dict | None:
        return self.find_one("depot_id=?", (depot_id,))

    def next_num(self, year: int, allow_duplicate: bool = False) -> int:
        row = self.db.query_one(
            "SELECT COALESCE(MAX(num), 0) AS m FROM acte WHERE year=?", (year,))
        return int(row["m"]) + 1

    def exists_repertoire(self, year: int, num: int, bis: int = 0) -> bool:
        return self.db.query_one(
            "SELECT 1 FROM acte WHERE year=? AND num=? AND bis=?", (year, num, bis)) is not None

    # -- سلسلة بصمات الترقيم (REQ-NUM-01) ---------------------------------
    def chain_tip(self) -> dict | None:
        return self.db.query_one(
            "SELECT * FROM acte WHERE chain_hash <> '' ORDER BY chain_seq DESC, id DESC "
            "LIMIT 1")

    def chained(self) -> list[dict]:
        return [dict(r) for r in self.db.query(
            "SELECT * FROM acte WHERE chain_hash <> '' ORDER BY chain_seq, id")]


class ModeleRepo(BaseRepo):
    table = "act_modele"

    def for_type(self, type_acte_id: int) -> list[dict]:
        return self.find("type_acte_id=?", (type_acte_id,))


class ClauseRepo(BaseRepo):
    table = "clause"

    def for_modele(self, modele_id: int) -> list[dict]:
        return [dict(r) for r in self.db.query(
            "SELECT * FROM clause WHERE modele_id=? ORDER BY position, id", (modele_id,))]


class BrouillonRepo(BaseRepo):
    table = "brouillon"

    def by_acte(self, acte_id: int) -> dict | None:
        """الإصدار الحالي (غير المُستبدَل) للمسوّدة."""
        return self.find_one("acte_id=? AND superseded_by IS NULL", (acte_id,))

    def versions(self, acte_id: int) -> list[dict]:
        return self.all("acte_id=?", (acte_id,), order="revision_no")

    def latest_revision(self, acte_id: int) -> int:
        row = self.db.query_one(
            "SELECT COALESCE(MAX(revision_no), 0) AS m FROM brouillon WHERE acte_id=?",
            (acte_id,))
        return int(row["m"]) if row else 0

    def open_new_revision(self, acte_id: int, reason: str) -> dict:
        """يفتح إصدارًا جديدًا قابلًا للتعديل، ويُبقي السابق مقفولًا للأبد."""
        previous = self.by_acte(acte_id)
        if previous is None:
            raise ValueError("لا توجد مسوّدة سابقة")
        revision = self.latest_revision(acte_id) + 1
        now = utcnow()
        new_id = self.create(acte_id=acte_id, modele_id=previous["modele_id"],
                             markdown=previous["markdown"],
                             direction=previous["direction"], frozen=0,
                             revision_no=revision, reason=reason,
                             created_at=now, updated_at=now)
        self.update(previous["id"], superseded_by=new_id, frozen=1, updated_at=now)
        for var in self.db.query(
                "SELECT name, vtype, value FROM brouillon_variable WHERE brouillon_id=?",
                (previous["id"],)):
            self.db.insert("brouillon_variable",
                           {"brouillon_id": new_id, "name": var["name"],
                            "vtype": var["vtype"], "value": var["value"]})
        return self.get(new_id)

    def ensure(self, acte_id: int, modele_id: int | None, markdown: str, direction: str = "RTL") -> dict:
        existing = self.by_acte(acte_id)
        if existing:
            return existing
        new_id = self.create(acte_id=acte_id, modele_id=modele_id, markdown=markdown,
                             direction=direction, frozen=0, revision_no=1,
                             created_at=utcnow(), updated_at=utcnow())
        return self.get(new_id)

    def save_markdown(self, brouillon_id: int, markdown: str) -> None:
        b = self.get(brouillon_id)
        if b and b["frozen"]:
            raise PermissionError("draft is frozen after attestation (REQ-VER-01)")
        self.update(brouillon_id, markdown=markdown, updated_at=utcnow())

    def freeze(self, brouillon_id: int) -> None:
        self.update(brouillon_id, frozen=1, updated_at=utcnow())


class BrouillonVariableRepo(BaseRepo):
    table = "brouillon_variable"

    def for_brouillon(self, brouillon_id: int) -> list[dict]:
        return self.find("brouillon_id=?", (brouillon_id,))

    def upsert(self, brouillon_id: int, name: str, vtype: str, value: str) -> None:
        """قيمة المتغيّر بيانات شخصية: تمرّ عبر طبقة التشفير لا عبر SQL خام."""
        self.db.upsert(
            self.table,
            {"brouillon_id": brouillon_id, "name": name, "vtype": vtype, "value": value},
            conflict=("brouillon_id", "name"),
            update=("vtype", "value"))


class RevisionRepo(BaseRepo):
    table = "revision"

    def for_brouillon(self, brouillon_id: int) -> list[dict]:
        return self.find("brouillon_id=?", (brouillon_id,))

    def append(self, brouillon_id: int, actor: str, snapshot_md: str,
               diff: str = "", reason: str = "") -> int:
        return self.create(brouillon_id=brouillon_id, actor=actor, created_at=utcnow(),
                           snapshot_md=snapshot_md, diff=diff, reason=reason)


class AttestationRepo(BaseRepo):
    table = "attestation"

    def by_acte(self, acte_id: int) -> dict | None:
        """الاعتماد الساري = الأعلى إصدارًا (الصفوف السابقة تبقى محفوظة ولا تُعدَّل)."""
        return self.find_one("acte_id=? ORDER BY revision_no DESC, id DESC", (acte_id,))

    def all_for_acte(self, acte_id: int) -> list[dict]:
        return self.all("acte_id=?", (acte_id,), order="revision_no")

    def by_number(self, number: str) -> dict | None:
        return self.find_one("number=?", (number,))


class GeneratedFileRepo(BaseRepo):
    table = "generated_file"

    def for_acte(self, acte_id: int) -> list[dict]:
        return self.find("acte_id=?", (acte_id,))

    def by_uuid(self, uuid: str) -> dict | None:
        return self.find_one("uuid=?", (uuid,))


class IntegrationRepo(BaseRepo):
    table = "integration_ref"

    def for_acte(self, acte_id: int, kind: str | None = None) -> list[dict]:
        if kind:
            return self.find("acte_id=? AND kind=?", (acte_id, kind))
        return self.find("acte_id=?", (acte_id,))


class DeliveryRepo(BaseRepo):
    table = "delivery"

    def for_acte(self, acte_id: int) -> list[dict]:
        return self.find("acte_id=?", (acte_id,))


class ArchiveRepo(BaseRepo):
    table = "archive_item"

    def for_acte(self, acte_id: int) -> list[dict]:
        return self.find("acte_id=?", (acte_id,))


class ArchiveSealRepo(BaseRepo):
    """ختم مستقل لحزمة الأرشيف (ARCH-01) — المرجع الموثوق، لا ملف الـmanifest."""

    table = "archive_seal"

    def by_folder(self, folder: str):
        return self.find_one("folder=?", (folder,))


class NumberingHeadRepo(BaseRepo):
    """نقطة تحقق سلسلة الترقيم لكل سنة (NUM-01)."""

    table = "numbering_head"

    def by_year(self, year: int):
        return self.find_one("year=?", (year,))

    def upsert_year(self, year: int, last_seq: int, last_hash: str) -> None:
        from .db import utcnow
        count = self.count_for_year(year) + 1
        row = self.by_year(year)
        if row is None:
            self.create(year=year, last_seq=last_seq, last_hash=last_hash,
                        acts=count, updated_at=utcnow())
        else:
            self.update(row["id"], last_seq=last_seq, last_hash=last_hash,
                        acts=int(row["acts"]) + 1, updated_at=utcnow())

    def count_for_year(self, year: int) -> int:
        row = self.by_year(year)
        return int(row["acts"]) if row else 0


class TemplateRepo(BaseRepo):
    table = "template_registry"

    def by_key(self, key: str) -> dict | None:
        return self.find_one("key=?", (key,))

    def installed(self) -> list[dict]:
        return self.find("status='INSTALLED'")


# --------------------------------------------------------------------------- #
# audit (append-only + hash chain)
# --------------------------------------------------------------------------- #
class AuditRepo:
    """Append-only audit trail.

    ``entry_hash`` chains the previous entry hash so any silent deletion or
    re-ordering is detectable (REQ-AUD-01 / REQ-NUM-01 spirit).
    """

    def __init__(self, db: Database) -> None:
        self.db = db

    def _last_hash(self) -> str:
        row = self.db.query_one("SELECT entry_hash FROM audit_log ORDER BY id DESC LIMIT 1")
        return row["entry_hash"] if row else "GENESIS"

    def append(self, actor: str, action: str, entity: str = "", entity_id: str | int = "",
               detail: str = "", req_ref: str = "") -> int:
        """يُضيف سطرًا: يُختم أولًا ثم تُحسب البصمة **على المخزَّن**.

        سبب الترتيب: لو حُسبت البصمة على النص الصريح لاحتاج التحقّق إلى فكّ
        التشفير، أي إلى الخزنة مفتوحة — فيصير السجل غير قابل للتحقّق في أخطر
        لحظة (خزنة مقفلة). البصمة على المخزَّن تُتحقّق دائمًا بلا كشف شيء.
        """
        prev = self._last_hash()
        at = utcnow()
        keyring = getattr(self.db, "keyring", None)
        locked = (keyring is not None and getattr(keyring, "configured", False)
                  and not getattr(keyring, "unlocked", False))
        if locked:
            from .crypto import LOCKED_SAFE_ACTIONS, LockedError
            if action not in LOCKED_SAFE_ACTIONS:
                raise LockedError(
                    "لا يمكن تسجيل حدث في السجل والخزنة مقفلة (لا يُكتب نص في عمود مختوم)")
            # الخزنة مقفلة: لا مفتاح لختم التفصيل، فلا يُكتب تفصيل أصلًا — تُحفظ
            # الحادثة نفسها (الاسم والوقت والربط) ويُعلن الحجب في الحقل.
            entity = entity or "locked-vault"
            detail = ""
        row = {"at": at, "actor": actor, "action": action, "entity": entity,
               "entity_id": str(entity_id), "req_ref": req_ref, "detail": detail,
               "prev_hash": prev}
        sealed = self.db.seal_row("audit_log", row)
        payload = (f"{prev}|{at}|{actor}|{action}|{entity}|{entity_id}|"
                   f"{sealed.get('detail', '')}|{req_ref}")
        sealed["entry_hash"] = sha256_hex(payload.encode("utf-8"))
        return self.db.insert_raw("audit_log", sealed)

    def entries(self, limit: int = 200) -> list[dict]:
        return [dict(r) for r in self.db.query(
            "SELECT * FROM audit_log ORDER BY id DESC LIMIT ?", (limit,))]

    def for_entity(self, entity: str, entity_id: str | int) -> list[dict]:
        return [dict(r) for r in self.db.query(
            "SELECT * FROM audit_log WHERE entity=? AND entity_id=? ORDER BY id",
            (entity, str(entity_id)))]

    def verify_chain(self) -> tuple[bool, str]:
        """السلسلة تُتحقّق من القرص كما هو — بلا فكّ تشفير وبلا كشف."""
        prev = "GENESIS"
        for row in self.db.raw_rows("SELECT * FROM audit_log ORDER BY id"):
            payload = (f"{prev}|{row['at']}|{row['actor']}|{row['action']}|{row['entity']}|"
                       f"{row['entity_id']}|{row['detail']}|{row['req_ref']}")
            if sha256_hex(payload.encode("utf-8")) != row["entry_hash"]:
                return False, f"broken chain at id={row['id']}"
            if row["prev_hash"] != prev:
                return False, f"bad prev_hash at id={row['id']}"
            prev = row["entry_hash"]
        return True, "ok"
