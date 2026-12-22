"""OPC package helpers: wire a part into a DOCX, and check a DOCX is consistent.

A DOCX is a ZIP of parts bound together by ``[Content_Types].xml`` and ``.rels``
files. Adding a part without both, or losing a namespace that ``mc:Ignorable``
relies on, yields a file Word reports as corrupt even though every part is valid
XML. The insertions here are textual on purpose: re-serialising these parts would
rewrite their default namespace.
"""
from __future__ import annotations

import io
import posixpath
import re
import zipfile
from xml.etree import ElementTree as ET
from xml.sax.saxutils import quoteattr

CONTENT_TYPES_PART = "[Content_Types].xml"
DOCUMENT_PART = "word/document.xml"
DOCUMENT_RELS_PART = "word/_rels/document.xml.rels"

CONTENT_TYPES_NS = "http://schemas.openxmlformats.org/package/2006/content-types"
REL_NS = "http://schemas.openxmlformats.org/package/2006/relationships"
R_NS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
MC_NS = "http://schemas.openxmlformats.org/markup-compatibility/2006"

_WML = "application/vnd.openxmlformats-officedocument.wordprocessingml"


def _append_child(xml: bytes, root: str, child: str) -> bytes:
    """Insert ``child`` as the last child of ``root`` without touching the rest."""
    text = xml.decode("utf-8-sig")
    closing = text.rfind(f"</{root}>")
    if closing >= 0:
        return (text[:closing] + child + text[closing:]).encode("utf-8")
    opened, count = re.subn(rf"<{root}\b([^>]*?)\s*/>\s*$",
                            lambda m: f"<{root}{m.group(1)}>{child}</{root}>", text)
    if not count:
        raise ValueError(f"unexpected {root} part layout")
    return opened.encode("utf-8")


def ensure_part(files: dict[str, bytes], name: str, payload: bytes, kind: str) -> str:
    """Store ``word/<name>`` and declare its content type and relationship.

    ``kind`` is the WordprocessingML part kind (``footer``, ``settings``…).
    Returns the relationship id, reusing the one the document already has.
    """
    files[f"word/{name}"] = payload

    types = ET.fromstring(files[CONTENT_TYPES_PART])
    part_name = f"/word/{name}"
    if not any(el.get("PartName") == part_name
               for el in types.findall(f"{{{CONTENT_TYPES_NS}}}Override")):
        files[CONTENT_TYPES_PART] = _append_child(
            files[CONTENT_TYPES_PART], "Types",
            f"<Override PartName={quoteattr(part_name)} ContentType=\"{_WML}.{kind}+xml\"/>")

    if DOCUMENT_RELS_PART not in files:
        files[DOCUMENT_RELS_PART] = (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            f'<Relationships xmlns="{REL_NS}"></Relationships>').encode()
    rels = ET.fromstring(files[DOCUMENT_RELS_PART]).findall(f"{{{REL_NS}}}Relationship")
    for rel in rels:
        if rel.get("Target") in (name, part_name):
            return rel.get("Id", "")
    taken = {rel.get("Id", "") for rel in rels}
    number = 1
    while f"rIdMatn{number}" in taken:
        number += 1
    rel_id = f"rIdMatn{number}"
    files[DOCUMENT_RELS_PART] = _append_child(
        files[DOCUMENT_RELS_PART], "Relationships",
        f'<Relationship Id="{rel_id}" Type="{R_NS}/{kind}" Target={quoteattr(name)}/>')
    return rel_id


def _root_problems(name: str, data: bytes) -> list[str]:
    """Well-formedness, plus ``mc:Ignorable`` prefixes the root never declares."""
    declared: set[str] = set()
    root_seen = False
    problems: list[str] = []
    try:
        for event, payload in ET.iterparse(io.BytesIO(data), events=("start-ns", "start")):
            if root_seen:
                continue
            if event == "start-ns":
                declared.add(payload[0])
                continue
            root_seen = True
            for prefix in payload.get(f"{{{MC_NS}}}Ignorable", "").split():
                if prefix not in declared:
                    problems.append(f"{name}: undeclared mc:Ignorable prefix {prefix}")
    except ET.ParseError as exc:
        return [f"{name}: malformed XML ({exc})"]
    return problems


def package_problems(docx_bytes: bytes) -> list[str]:
    """Structural defects that make Word refuse or repair the file; ``[]`` if sound."""
    try:
        zin = zipfile.ZipFile(io.BytesIO(docx_bytes))
    except zipfile.BadZipFile:
        return ["not a ZIP archive"]
    with zin:
        names = zin.namelist()
        problems = [f"{name}: duplicate part"
                    for name in sorted({n for n in names if names.count(n) > 1})]
        problems += [f"{required}: missing part"
                     for required in (CONTENT_TYPES_PART, DOCUMENT_PART) if required not in names]
        damaged = zin.testzip()
        if damaged:
            problems.append(f"{damaged}: CRC error")
        if problems:
            return problems
        files = {name: zin.read(name) for name in names if not name.endswith("/")}

    for name, data in files.items():
        if name.endswith((".xml", ".rels")):
            problems += _root_problems(name, data)
    if problems:
        return problems

    types = ET.fromstring(files[CONTENT_TYPES_PART])
    defaults = {el.get("Extension", "").lower()
                for el in types.findall(f"{{{CONTENT_TYPES_NS}}}Default")}
    overrides = {el.get("PartName", "").lstrip("/")
                 for el in types.findall(f"{{{CONTENT_TYPES_NS}}}Override")}
    problems += [f"{name}: content type declared for a missing part"
                 for name in sorted(overrides - set(files))]
    for name in files:
        if name != CONTENT_TYPES_PART and name not in overrides \
                and name.rsplit(".", 1)[-1].lower() not in defaults:
            problems.append(f"{name}: no content type")

    for name, data in files.items():
        if not name.endswith(".rels"):
            continue
        folder, _, leaf = name.rpartition("_rels/")
        ids: set[str] = set()
        for rel in ET.fromstring(data).findall(f"{{{REL_NS}}}Relationship"):
            ids.add(rel.get("Id", ""))
            target = rel.get("Target", "")
            if rel.get("TargetMode") == "External" or not target:
                continue
            path = target.lstrip("/") if target.startswith("/") else posixpath.normpath(folder + target)
            if path not in files:
                problems.append(f"{name}: {rel.get('Id')} points to missing {path}")
        owner = files.get(folder + leaf[: -len(".rels")])
        if owner:
            used = {value for el in ET.fromstring(owner).iter()
                    for attr, value in el.attrib.items() if attr.startswith(f"{{{R_NS}}}")}
            problems += [f"{folder}{leaf[:-5]}: unresolved relationship {rid}"
                         for rid in sorted(used - ids) if rid]
    return problems
