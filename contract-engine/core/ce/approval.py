"""Attestation (approval) — the To-Be answer to "which copy was signed?".

As-Is: the reference system records downloads, but nothing freezes a version and
nothing ties the signed paper to a byte sequence (study §3.6, REQ-VER-01/02).

To-Be: an *attestation* row is created on approval and contains
    * the SHA-256 of the draft snapshot,
    * the SHA-256 of the produced DOCX,
    * the signer, the timestamp and a human attestation number,
and the draft is then frozen (edits require a new, audited revision).
"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass

from .db import sha256_hex, utcnow


@dataclass
class AttestationResult:
    number: str
    brouillon_sha: str
    docx_sha: str
    signer: str
    created_at: str


def attestation_number(year: int, num: int, bis: int = 0, revision: int = 1) -> str:
    """رقم الإشهاد: ATT-2026-0001 (الإصدار الأول) · ATT-2026-0001-R2 (إصدار لاحق)."""
    suffix = "" if not bis else f"-{bis}"
    rev = "" if int(revision) <= 1 else f"-R{int(revision)}"
    return f"ATT-{year}-{num:04d}{suffix}{rev}"


def verify(attestation_row: dict, docx_bytes: bytes) -> bool:
    return sha256_hex(docx_bytes) == attestation_row["docx_sha"]


def verify_snapshot(attestation_row: dict, markdown: str) -> bool:
    return sha256_hex(markdown.encode("utf-8")) == attestation_row["brouillon_sha"]


def hash_markdown(markdown: str) -> str:
    return sha256_hex(markdown.encode("utf-8"))


def build(acte: dict, markdown: str, docx_bytes: bytes, doc_path: str,
          signer: str, notes: str = "", revision: int = 1) -> dict:
    """Payload for ``attestation`` table (inserted by the service inside a tx)."""
    return {
        "acte_id": acte["id"],
        "number": attestation_number(int(acte["year"]), int(acte["num"]),
                                     int(acte.get("bis") or 0), revision),
        "revision_no": int(revision),
        "signer": signer,
        "created_at": utcnow(),
        "brouillon_sha": hash_markdown(markdown),
        "docx_sha": sha256_hex(docx_bytes),
        "doc_path": doc_path,
        "notes": notes,
    }
