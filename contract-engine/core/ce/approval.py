"""Attestation (approval) — the To-Be answer to "which copy was signed?".

As-Is: the reference system records downloads, but nothing freezes a version and
nothing ties the signed paper to a byte sequence (study §3.6, REQ-VER-01/02).

To-Be: an *attestation* row is created on approval and contains
    * the SHA-256 of the draft snapshot,
    * the SHA-256 of the produced DOCX,
    * the signer, the timestamp and a human attestation number,
and the draft is then frozen (edits require a new, audited revision).
Approval is anchored to the depot so a deed can be approved prior to indexing.
"""
from __future__ import annotations

from dataclasses import dataclass

from .db import sha256_hex, utcnow


@dataclass
class AttestationResult:
    number: str
    brouillon_sha: str
    docx_sha: str
    signer: str
    created_at: str


def attestation_number(year: int, num: int, bis: int = 0, revision: int = 1,
                       tag: str = "") -> str:
    """رقم الإشهاد: ATT-2026-D0001 (قبل الفهرسة) أو ATT-2026-0001 · ATT-...-R2."""
    suffix = "" if not bis else f"-{bis}"
    rev = "" if int(revision) <= 1 else f"-R{int(revision)}"
    return f"ATT-{year}-{tag}{num:04d}{suffix}{rev}"


def verify(attestation_row: dict, docx_bytes: bytes) -> bool:
    return sha256_hex(docx_bytes) == attestation_row["docx_sha"]


def verify_snapshot(attestation_row: dict, markdown: str) -> bool:
    return sha256_hex(markdown.encode("utf-8")) == attestation_row["brouillon_sha"]


def hash_markdown(markdown: str) -> str:
    return sha256_hex(markdown.encode("utf-8"))


def build(depot: dict, acte: dict | None, markdown: str, docx_bytes: bytes,
          doc_path: str, signer: str, notes: str = "", revision: int = 1,
          brouillon_id: int | None = None) -> dict:
    """Payload for ``attestation`` table (inserted by the service inside a tx)."""
    if acte is not None:
        number = attestation_number(
            int(acte["year"]), int(acte["num"]),
            int(acte.get("bis") or 0), revision,
        )
        acte_id = int(acte["id"])
    else:
        number = attestation_number(
            int(depot["year"]), int(depot["ref_no"]),
            0, revision, tag="D",
        )
        acte_id = None
    return {
        "depot_id": int(depot["id"]),
        "acte_id": acte_id,
        "brouillon_id": brouillon_id,
        "number": number,
        "revision_no": int(revision),
        "signer": signer,
        "created_at": utcnow(),
        "brouillon_sha": hash_markdown(markdown),
        "docx_sha": sha256_hex(docx_bytes),
        "doc_path": doc_path,
        "notes": notes,
    }
