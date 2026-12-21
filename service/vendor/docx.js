/* Small, independent, dependency-free Office Open XML writer. Only text and layout are emitted. */
(function (root, factory) {
  const api = factory();
  if (typeof module === 'object' && module.exports) module.exports = api;
  else root.MatnDocx = api;
})(globalThis, function () {
  'use strict';
  const enc = new TextEncoder();
  const crcTable = Array.from({ length: 256 }, (_, n) => {
    let a = n;
    for (let k = 0; k < 8; k++) a = a & 1 ? 0xedb88320 ^ (a >>> 1) : a >>> 1;
    return a >>> 0;
  });
  function crc32(buf) {
    let c = -1;
    for (let i = 0; i < buf.length; i++) c = (c >>> 8) ^ crcTable[(c ^ buf[i]) & 255];
    return (c ^ -1) >>> 0;
  }
  function words(...parts) {
    const a = [];
    for (let v of parts) {
      if (Array.isArray(v)) {
        v = v[0];
        a.push(v & 255, (v >>> 8) & 255, (v >>> 16) & 255, (v >>> 24) & 255);
      } else a.push(v & 255, (v >>> 8) & 255);
    }
    return new Uint8Array(a);
  }
  function concat(xs) {
    const out = new Uint8Array(xs.reduce((a, v) => a + v.length, 0));
    let n = 0;
    for (const x of xs) {
      out.set(x, n);
      n += x.length;
    }
    return out;
  }
  function archive(files) {
    const local = [],
      directory = [];
    let off = 0,
      k = 0;
    for (const [name, text] of Object.entries(files)) {
      const path = enc.encode(name),
        data = enc.encode(text),
        crc = crc32(data);
      const fixed = words(20, 0x800, 0, 0, 0x21, [crc], [data.length], [data.length], path.length, 0);
      const l = concat([words([0x04034b50]), fixed, path, data]);
      local.push(l);
      directory.push(concat([words([0x02014b50], 20), fixed, words(0, 0, 0, [0], [off]), path]));
      off += l.length;
      k++;
    }
    const central = concat(directory);
    return concat([...local, central, words([0x06054b50], 0, 0, k, k, [central.length], [off], 0)]);
  }
  const xml = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>',
    w = 'http://schemas.openxmlformats.org/wordprocessingml/2006/main',
    r = 'http://schemas.openxmlformats.org/officeDocument/2006/relationships';
  const esc = (s) =>
    String(s)
      .replace(/[\x00-\x08\x0B\x0C\x0E-\x1F]/g, '')
      .replace(
        /[&<>"']/g,
        (t) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&apos;' })[t],
      );
  const SEG_RE = /([A-Za-z\u00C0-\u024F][A-Za-z\u00C0-\u024F0-9_.\/:-]*(?:\s+[A-Za-z\u00C0-\u024F0-9_.\/:-]+)*)/g;
  function splitBiDiSegments(line) {
    if (!line) return [{ text: '', rtl: false }];
    const hasArabic = /[\u0600-\u06FF\u0750-\u077F\u08A0-\u08FF]/.test(line);
    if (!hasArabic) return [{ text: line, rtl: false }];
    const out = [];
    for (const part of line.split(SEG_RE)) {
      if (!part) continue;
      const isLatin = /^[A-Za-z\u00C0-\u024F]/.test(part);
      out.push({ text: part, rtl: !isLatin && hasArabic });
    }
    return out.length ? out : [{ text: line, rtl: hasArabic }];
  }
  function run(text, bold = false, sz = 27, color = '142C34', font = 'Arial') {
    const f = esc(font || 'Arial');
    return text
      .split('\n')
      .map((line) =>
        splitBiDiSegments(line)
          .map(
            (seg) =>
              `<w:r><w:rPr><w:rFonts w:ascii="${f}" w:hAnsi="${f}" w:cs="${f}"/>${bold ? '<w:b/><w:bCs/>' : ''}<w:color w:val="${color}"/><w:sz w:val="${sz}"/><w:szCs w:val="${sz}"/>${seg.rtl ? '<w:rtl/>' : ''}<w:lang w:val="fr-FR" w:bidi="ar-DZ"/></w:rPr><w:t xml:space="preserve">${esc(seg.text)}</w:t></w:r>`,
          )
          .join(''),
      )
      .join('<w:r><w:br/></w:r>');
  }
  function para(content, align = 'right', before = 0, after = 90, heading = false) {
    const jc = { right: 'right', center: 'center', left: 'left', justify: 'both' }[align] || 'right';
    return `<w:p><w:pPr>${heading ? '<w:keepNext/><w:keepLines/>' : ''}<w:widowControl/><w:bidi/><w:spacing w:before="${before}" w:after="${after}" w:line="370" w:lineRule="auto"/><w:jc w:val="${jc}"/>${heading ? '<w:outlineLvl w:val="0"/>' : ''}</w:pPr>${content}</w:p>`;
  }
  const LAYOUT_VERSION = 'matn-a4-v1';
  const COPY_PROFILES = {
    standard: {
      id: 'standard',
      label: 'نسخة قياسية',
      banner: '',
      mar: { top: 1134, right: 1191, bottom: 1247, left: 1191 },
    },
    original: {
      id: 'original',
      label: 'نسخة أصلية',
      banner: 'نسخة أصلية للمراجعة',
      mar: { top: 1134, right: 1304, bottom: 1247, left: 1304 },
    },
    extract: {
      id: 'extract',
      label: 'مستخرج مطابق',
      banner: 'مستخرج مطابق للمراجعة',
      mar: { top: 1020, right: 1020, bottom: 1134, left: 1020 },
    },
  };
  function make(snap, options = {}) {
    if (snap.layoutVersion && snap.layoutVersion !== LAYOUT_VERSION) {
      throw new Error('إصدار التخطيط غير مدعوم: ' + snap.layoutVersion);
    }
    const copyRole = options.copyRole || snap.copyRole || 'standard';
    if (!Object.hasOwn(COPY_PROFILES, copyRole)) {
      throw new Error('نوع النسخة غير مدعوم: ' + copyRole);
    }
    const profile = COPY_PROFILES[copyRole];
    const ms = options.masterStyle || snap.masterStyle || null;
    const fontFamily = ms?.fontFamily || 'Arial';
    const headerText = ms?.headerText || '';
    const footerOverride = ms?.footerText || '';
    let v = snap.view;
    const files = {};
    const add = (p, data) => (files[p] = xml + data);
    const hasHeader = Boolean(headerText);
    add(
      '[Content_Types].xml',
      `<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/><Override PartName="/word/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"/><Override PartName="/word/footer1.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.footer+xml"/>${hasHeader ? '<Override PartName="/word/header1.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.header+xml"/>' : ''}</Types>`,
    );
    add(
      '_rels/.rels',
      `<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="${r}/officeDocument" Target="word/document.xml"/></Relationships>`,
    );
    add(
      'word/_rels/document.xml.rels',
      `<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="${r}/styles" Target="styles.xml"/><Relationship Id="rId2" Type="${r}/footer" Target="footer1.xml"/>${hasHeader ? `<Relationship Id="rId3" Type="${r}/header" Target="header1.xml"/>` : ''}</Relationships>`,
    );
    const escFont = esc(fontFamily);
    add(
      'word/styles.xml',
      `<w:styles xmlns:w="${w}"><w:style w:type="paragraph" w:default="1" w:styleId="Normal"><w:name w:val="Normal"/><w:pPr><w:bidi/></w:pPr><w:rPr><w:rFonts w:ascii="${escFont}" w:hAnsi="${escFont}" w:cs="${escFont}"/><w:lang w:val="fr-FR" w:bidi="ar-DZ"/></w:rPr></w:style></w:styles>`,
    );
    const activeBanner = options.banner !== undefined ? options.banner : v.banner !== undefined ? v.banner : profile.banner;
    const notice = activeBanner ? `${activeBanner}   •   ${v.notice}` : v.notice;
    if (hasHeader) {
      add('word/header1.xml', `<w:hdr xmlns:w="${w}">${para(run(headerText, false, 19, '57726E', fontFamily), 'center')}</w:hdr>`);
    }
    const footerLine = footerOverride ? `${footerOverride}   •   ${notice}` : notice;
    add(
      'word/footer1.xml',
      `<w:ftr xmlns:w="${w}">${para(run(footerLine + '   /   صفحة ', false, 19, '57726E', fontFamily) + '<w:fldSimple w:instr="PAGE"><w:r><w:t>1</w:t></w:r></w:fldSimple>', 'center')}</w:ftr>`,
    );
    let content = para(
      run(notice, false, 20, '667B78', fontFamily) +
        run('   •   ' + v.ref, false, 20, '667B78', fontFamily) +
        run('   •   مراجعة ' + snap.revision, false, 20, '667B78', fontFamily),
      'center',
      0,
      80,
    );
    content += para(run(v.title, true, 40, '103F38', fontFamily), 'center', 0, 190, true);
    for (const part of v.sections) {
      content += para(run(part.head, true, 30, '125548', fontFamily), 'right', 170, 40, true);
      content += para(part.runs.map((x) => run(x.text, x.bold, 27, '142C34', fontFamily)).join(''), part.align);
    }
    const m = ms?.mar || profile.mar;
    add(
      'word/document.xml',
      `<w:document xmlns:w="${w}" xmlns:r="${r}"><w:body>${content}<w:sectPr>${hasHeader ? '<w:headerReference w:type="default" r:id="rId3"/>' : ''}<w:footerReference w:type="default" r:id="rId2"/><w:pgSz w:w="11906" w:h="16838"/><w:pgMar w:top="${m.top}" w:right="${m.right}" w:bottom="${m.bottom}" w:left="${m.left}" w:header="510" w:footer="567" w:gutter="0"/><w:bidi/></w:sectPr></w:body></w:document>`,
    );
    return archive(files);
  }
  return {
    make,
    splitBiDiSegments,
    layoutVersion: LAYOUT_VERSION,
    COPY_PROFILES,
    mime: 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
  };
});
