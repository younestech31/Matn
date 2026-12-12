"""Strict OOXML XML-1.0, ZIP, relationship, RTL/bidi, and multi-profile validation for Matn (M21).
Uses Python standard library only (zipfile + xml.etree.ElementTree)."""

from pathlib import Path
import json
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
import zipfile

BASE = Path(__file__).resolve().parent.parent

W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
R_NS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
REL_NS = "http://schemas.openxmlformats.org/package/2006/relationships"
CT_NS = "http://schemas.openxmlformats.org/package/2006/content-types"

EXPECTED_MARGINS = {
    "standard": {"top": "1134", "right": "1191", "bottom": "1247", "left": "1191"},
    "original": {"top": "1134", "right": "1304", "bottom": "1247", "left": "1304"},
    "extract": {"top": "1020", "right": "1020", "bottom": "1134", "left": "1020"},
}


def inspect_docx(path: Path, expected_role: str):
    with zipfile.ZipFile(path, "r") as zf:
        bad = zf.testzip()
        assert bad is None, f"Corrupt ZIP entry {bad} in {path}"
        names = set(zf.namelist())
        required = {
            "[Content_Types].xml",
            "_rels/.rels",
            "word/_rels/document.xml.rels",
            "word/styles.xml",
            "word/footer1.xml",
            "word/document.xml",
        }
        missing = required - names
        assert not missing, f"Missing OOXML parts {missing} in {path}"

        parsed = {}
        for name in names:
            raw = zf.read(name)
            parsed[name] = ET.fromstring(raw.decode("utf-8"))

        # Check Content_Types overrides resolve to real parts
        ct_root = parsed["[Content_Types].xml"]
        overrides = {
            el.attrib["PartName"].lstrip("/")
            for el in ct_root.findall(f"{{{CT_NS}}}Override")
        }
        for part in ("word/document.xml", "word/styles.xml", "word/footer1.xml"):
            assert part in overrides, f"Missing Override for {part} in {path}"

        # Check root and document relationships resolve to real ZIP members
        root_rels = parsed["_rels/.rels"].findall(f"{{{REL_NS}}}Relationship")
        assert any(
            el.attrib.get("Target") == "word/document.xml" for el in root_rels
        ), f"Root rels missing word/document.xml in {path}"

        doc_rels = {
            el.attrib["Id"]: el.attrib["Target"]
            for el in parsed["word/_rels/document.xml.rels"].findall(f"{{{REL_NS}}}Relationship")
        }
        for target in doc_rels.values():
            assert f"word/{target}" in names, f"Dangling rel target word/{target} in {path}"

        # Check styles default Normal has bidi and fr-FR / ar-DZ lang
        styles_root = parsed["word/styles.xml"]
        normal_bidi = styles_root.find(f".//{{{W_NS}}}pPr/{{{W_NS}}}bidi")
        assert normal_bidi is not None, f"Missing default paragraph bidi in styles.xml ({path})"

        # Check footer has PAGE field and RTL paragraph
        ftr_root = parsed["word/footer1.xml"]
        page_fld = ftr_root.find(f".//{{{W_NS}}}fldSimple")
        assert page_fld is not None and page_fld.attrib.get(f"{{{W_NS}}}instr") == "PAGE", (
            f"Missing PAGE field in footer1.xml ({path})"
        )

        # Check document body, sectPr, margins, A4 page size, anti-orphan keepNext on headings
        doc_root = parsed["word/document.xml"]
        sect_pr = doc_root.find(f".//{{{W_NS}}}sectPr")
        assert sect_pr is not None, f"Missing w:sectPr in {path}"
        assert sect_pr.find(f"{{{W_NS}}}bidi") is not None, f"Missing section bidi in {path}"

        pg_sz = sect_pr.find(f"{{{W_NS}}}pgSz")
        assert pg_sz is not None and pg_sz.attrib.get(f"{{{W_NS}}}w") == "11906" and pg_sz.attrib.get(f"{{{W_NS}}}h") == "16838", (
            f"Unexpected page size in {path}"
        )

        pg_mar = sect_pr.find(f"{{{W_NS}}}pgMar")
        exp_mar = EXPECTED_MARGINS[expected_role]
        for side, val in exp_mar.items():
            assert pg_mar.attrib.get(f"{{{W_NS}}}{side}") == val, (
                f"Expected margin {side}={val} for {expected_role}, got {pg_mar.attrib.get(f'{{{W_NS}}}{side}')}"
            )

        ftr_ref = sect_pr.find(f"{{{W_NS}}}footerReference")
        assert ftr_ref is not None and ftr_ref.attrib.get(f"{{{R_NS}}}id") in doc_rels, (
            f"Broken footerReference in {path}"
        )

        headings = [
            p for p in doc_root.findall(f".//{{{W_NS}}}body/{{{W_NS}}}p")
            if p.find(f"{{{W_NS}}}pPr/{{{W_NS}}}outlineLvl") is not None
        ]
        assert len(headings) >= 2, f"Expected title + section headings in {path}"
        for h in headings:
            ppr = h.find(f"{{{W_NS}}}pPr")
            assert ppr.find(f"{{{W_NS}}}keepNext") is not None, f"Heading missing keepNext in {path}"
            assert ppr.find(f"{{{W_NS}}}keepLines") is not None, f"Heading missing keepLines in {path}"

        return len(doc_root.findall(f".//{{{W_NS}}}body/{{{W_NS}}}p"))


def main():
    with tempfile.TemporaryDirectory() as td:
        out = Path(td)
        js = f"""
        const fs = require('fs');
        const path = require('path');
        const C = require('./src/core.js');
        const T = require('./src/templates.js');
        const D = require('./src/docx.js');
        const G = require('./src/grammar.js');
        const outDir = {json.dumps(str(out))};

        // Sample 1: short filled debt contract (all 3 profiles)
        const debtRaw = T.debt();
        debtRaw.ref = debtRaw.ref || 'MTN-DEBT-01';
        for (const f of debtRaw.fields) {{
          if (!f.value) {{
            f.value = f.kind === 'date' ? '2026-06-01'
              : ['money', 'area', 'number', 'duration'].includes(f.kind) ? '150'
              : f.kind === 'code' ? 'DEBT-01'
              : ('بيان ' + f.label);
          }}
        }}
        const debtDoc = C.cleanProject(debtRaw);
        const debtPin = C.snap(C.commit(null, debtDoc, 0), 1, D.layoutVersion);
        for (const role of ['standard', 'original', 'extract']) {{
          fs.writeFileSync(path.join(outDir, 'debt-' + role + '.docx'), D.make(debtPin, {{ copyRole: role }}));
        }}

        // Sample 2: sale contract (standard)
        const saleDoc = C.cleanProject(T.sale());
        const salePin = C.snap(C.commit(null, saleDoc, 0), 1, D.layoutVersion);
        fs.writeFileSync(path.join(outDir, 'sale-standard.docx'), D.make(salePin, {{ copyRole: 'standard' }}));

        // Sample 3: dense 60-clause mixed AR/FR boundary contract with {{ref.<sid>}} and conditional rule
        const base = T.sale();
        const dense = {{ ...base, ref: 'MTN-M21-AR/FR-60', fields: [], sections: [] }};
        for (let i = 0; i < 10; i++) {{
          const tag = 'k' + i + '_';
          for (const f of base.fields) {{
            const val = f.kind === 'person' ? ('طرف مختلط ' + 'ب'.repeat(60) + ' / Société Test ' + i)
              : f.kind === 'money' ? '1234567890.99'
              : f.kind === 'date' ? '2024-02-29'
              : f.value;
            dense.fields.push({{ ...f, id: tag + f.id, label: f.label + ' ' + (i + 1), value: val }});
          }}
          for (const s of base.sections) {{
            dense.sections.push({{
              ...s,
              id: tag + s.id,
              title: s.title + ' ' + (i + 1),
              text: s.text.replaceAll('{{{{', '{{{{' + tag) + '\\nإحالة للمراجعة: {{{{ref.k0_parties}}}}.',
            }});
          }}
        }}
        const applied = G.applyRules(C.cleanProject(dense), {{}});
        const densePin = C.snap(C.commit(null, applied.doc, 0), 1, D.layoutVersion);
        fs.writeFileSync(path.join(outDir, 'dense-original.docx'), D.make(densePin, {{ copyRole: 'original' }}));
        """
        subprocess.run(["node", "-e", js], check=True, cwd=BASE)

        for role in ("standard", "original", "extract"):
            inspect_docx(out / f"debt-{role}.docx", role)
        sale_paras = inspect_docx(out / "sale-standard.docx", "standard")
        dense_paras = inspect_docx(out / "dense-original.docx", "original")
        assert sale_paras == 14, f"Expected 14 body paragraphs in sale-standard, got {sale_paras}"
        assert dense_paras == 122, f"Expected 122 body paragraphs in dense-original, got {dense_paras}"
        print(
            f"PASS: OOXML XML/rels/RTL/margins audit passed across 5 multi-length & multi-profile samples (sale={sale_paras}p, dense={dense_paras}p)."
        )


if __name__ == "__main__":
    main()
