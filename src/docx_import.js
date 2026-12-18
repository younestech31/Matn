/* Matn — local DOCX reader with unsupported-element warnings and field-preserving diff.
   Zero external dependencies: pure ZIP parser + Web/Node raw deflate decompression. */
(function (root, factory) {
  const deps =
    typeof module === 'object' && module.exports
      ? { C: require('./core.js'), Tree: require('./tree.js') }
      : { C: root.MatnCore, Tree: root.MatnTree };
  const api = factory(deps.C, deps.Tree);
  if (typeof module === 'object' && module.exports) module.exports = api;
  else root.MatnDocxImport = api;
})(globalThis, function (C, Tree) {
  'use strict';

  const dec = new TextDecoder('utf-8');
  const MAX_ZIP_BYTES = 5 * 1024 * 1024;
  const MAX_ENTRY_BYTES = 5 * 1024 * 1024;
  const MAX_TOTAL_BYTES = 20 * 1024 * 1024;
  const MAX_ENTRIES = 512;

  function u16(b, i) {
    return b[i] | (b[i + 1] << 8);
  }
  function u32(b, i) {
    return (b[i] | (b[i + 1] << 8) | (b[i + 2] << 16) | (b[i + 3] << 24)) >>> 0;
  }

  async function inflateRaw(data, limit = MAX_ENTRY_BYTES) {
    if (typeof DecompressionStream === 'function') {
      const ds = new DecompressionStream('deflate-raw');
      const writer = ds.writable.getWriter();
      const reader = ds.readable.getReader();
      const writing = (async () => {
        await writer.write(data);
        await writer.close();
      })();
      const chunks = [];
      let size = 0;
      try {
        while (true) {
          const { value, done } = await reader.read();
          if (done) break;
          size += value.byteLength;
          if (size > limit) {
            await reader.cancel();
            throw new Error('يتجاوز محتوى DOCX الحد المسموح بعد فك الضغط');
          }
          chunks.push(value);
        }
        await writing;
      } catch (error) {
        await writer.abort().catch(() => {});
        await writing.catch(() => {});
        throw error;
      }
      const out = new Uint8Array(size);
      let offset = 0;
      for (const chunk of chunks) {
        out.set(chunk, offset);
        offset += chunk.byteLength;
      }
      return out;
    }
    if (typeof require === 'function') {
      try {
        return new Uint8Array(require('node:zlib').inflateRawSync(data, { maxOutputLength: limit }));
      } catch (error) {
        if (error?.code === 'ERR_BUFFER_TOO_LARGE') throw new Error('يتجاوز محتوى DOCX الحد المسموح بعد فك الضغط');
        throw error;
      }
    }
    throw new Error('المتصفح لا يدعم فك ضغط DEFLATE محليًا');
  }

  async function readZip(raw) {
    const bytes = raw instanceof Uint8Array ? raw : new Uint8Array(raw);
    if (bytes.byteLength > MAX_ZIP_BYTES) throw new Error('يتجاوز ملف DOCX الحد الأقصى البالغ 5 ميغابايت');
    let eocd = -1;
    for (let i = Math.max(0, bytes.length - 65557); i <= bytes.length - 22; i++) {
      if (u32(bytes, i) === 0x06054b50) eocd = i;
    }
    if (eocd < 0) throw new Error('الملف ليس حزمة Word (ZIP) صالحة');
    const totalEntries = u16(bytes, eocd + 10);
    let ptr = u32(bytes, eocd + 16);
    const out = new Map();
    let totalUncompressed = 0;
    if (totalEntries > MAX_ENTRIES) throw new Error('يحتوي DOCX على عدد مفرط من الملفات');
    for (let n = 0; n < totalEntries; n++) {
      if (ptr + 46 > bytes.length || u32(bytes, ptr) !== 0x02014b50) throw new Error('فهرس ZIP معطوب');
      const method = u16(bytes, ptr + 10);
      const compSize = u32(bytes, ptr + 20);
      const uncompressedSize = u32(bytes, ptr + 24);
      const nameLen = u16(bytes, ptr + 28);
      const extraLen = u16(bytes, ptr + 30);
      const commentLen = u16(bytes, ptr + 32);
      const localOff = u32(bytes, ptr + 42);
      const nextPtr = ptr + 46 + nameLen + extraLen + commentLen;
      if (nextPtr > bytes.length || uncompressedSize > MAX_ENTRY_BYTES) throw new Error('يتجاوز أحد محتويات DOCX الحد المسموح');
      const name = dec.decode(bytes.subarray(ptr + 46, ptr + 46 + nameLen));
      ptr = nextPtr;
      if (localOff + 30 > bytes.length || u32(bytes, localOff) !== 0x04034b50) throw new Error('ترويسة ZIP محلية معطوبة');
      const lhNameLen = u16(bytes, localOff + 26);
      const lhExtraLen = u16(bytes, localOff + 28);
      const start = localOff + 30 + lhNameLen + lhExtraLen;
      const end = start + compSize;
      if (end > bytes.length || end < start) throw new Error('بيانات ZIP مبتورة');
      const slice = bytes.subarray(start, end);
      let contents;
      if (method === 0) contents = slice;
      else if (method === 8) contents = await inflateRaw(slice, MAX_ENTRY_BYTES);
      else throw new Error('طريقة ضغط غير مدعومة في DOCX: ' + method);
      if (contents.byteLength !== uncompressedSize) throw new Error('حجم محتوى ZIP لا يطابق الفهرس');
      totalUncompressed += contents.byteLength;
      if (totalUncompressed > MAX_TOTAL_BYTES) throw new Error('يتجاوز مجموع محتويات DOCX الحد المسموح بعد فك الضغط');
      out.set(name, contents);
    }
    return out;
  }

  function decodeXml(s) {
    return String(s ?? '')
      .replace(/&lt;/g, '<')
      .replace(/&gt;/g, '>')
      .replace(/&quot;/g, '"')
      .replace(/&apos;/g, "'")
      .replace(/&#x([0-9a-fA-F]+);/g, (_, h) => String.fromCodePoint(parseInt(h, 16)))
      .replace(/&#(\d+);/g, (_, d) => String.fromCodePoint(parseInt(d, 10)))
      .replace(/&amp;/g, '&');
  }

  function extractParagraphInfo(pXml) {
    const pPrMatch = pXml.match(/<w:pPr\b[^>]*>([\s\S]*?)<\/w:pPr>/);
    const pPr = pPrMatch ? pPrMatch[1] : '';
    const isHeading =
      /<w:outlineLvl\b[^>]*w:val="0"/.test(pPr) ||
      /<w:pStyle\b[^>]*w:val="(?:Heading[1-6]|Title|النوع|عنوان)/i.test(pPr);
    const jcMatch = pPr.match(/<w:jc\b[^>]*w:val="([^"]+)"/);
    const alignMap = { right: 'right', center: 'center', left: 'left', both: 'justify' };
    const align = (jcMatch && alignMap[jcMatch[1]]) || 'right';

    const runs = [];
    const tokenRegex = /<w:r\b[^>]*>([\s\S]*?)<\/w:r>|<w:br\b[^>]*\/>/g;
    let m;
    while ((m = tokenRegex.exec(pXml))) {
      if (m[0].startsWith('<w:br')) {
        runs.push({ text: '\n', bold: false });
        continue;
      }
      const rBody = m[1];
      const rPrMatch = rBody.match(/<w:rPr\b[^>]*>([\s\S]*?)<\/w:rPr>/);
      const rPr = rPrMatch ? rPrMatch[1] : '';
      const bold = /<w:b\b(?![^>]*w:val="(?:0|false)")/.test(rPr);
      let text = '';
      const tRegex = /<w:t\b[^>]*>([\s\S]*?)<\/w:t>|<w:tab\b[^>]*\/>|<w:br\b[^>]*\/>/g;
      let tm;
      while ((tm = tRegex.exec(rBody))) {
        if (tm[0].startsWith('<w:tab')) text += ' ';
        else if (tm[0].startsWith('<w:br')) text += '\n';
        else text += decodeXml(tm[1]);
      }
      if (text) runs.push({ text: Tree.sanitizeText(text), bold });
    }
    const merged = [];
    for (const r of runs) {
      const prev = merged[merged.length - 1];
      if (prev && prev.bold === r.bold) prev.text += r.text;
      else merged.push({ ...r });
    }
    const plain = merged.map((r) => r.text).join('').trim();
    const marked = merged.map((r) => (r.bold && r.text !== '\n' ? '**' + r.text + '**' : r.text)).join('').trim();
    return { isHeading, align, plain, marked };
  }

  function detectUnsupported(files, docXml) {
    const checks = [
      { code: 'table', re: /<w:tbl\b/g, xml: docXml, msg: 'يحتوي الملف على جداول غير مدعومة في مَتْن وسيُستخرج نصّها فقط.' },
      { code: 'footnote', re: /<w:footnoteReference\b/g, xml: docXml, msg: 'يحتوي الملف على حواشٍ سفلية غير مدعومة في المحرر.' },
      { code: 'endnote', re: /<w:endnoteReference\b/g, xml: docXml, msg: 'يحتوي الملف على تعليقات ختامية غير مدعومة في المحرر.' },
      { code: 'drawing', re: /<w:drawing\b|<w:pict\b/g, xml: docXml, msg: 'يحتوي الملف على صور أو أشكال رسومية لن تُستورد.' },
      { code: 'comment', re: /<w:commentRangeStart\b/g, xml: docXml, msg: 'يحتوي الملف على تعليقات مراجعة سيتم تجاهلها.' },
      { code: 'tracked_change', re: /<w:ins\b|<w:del\b/g, xml: docXml, msg: 'يحتوي الملف على تتبع تغييرات (Track Changes) يجب حسمه داخل Word.' },
      { code: 'hyperlink', re: /<w:hyperlink\b/g, xml: docXml, msg: 'يحتوي الملف على روابط تشعبية سيُحتفظ بنصها فقط.' },
      { code: 'word_field', re: /<w:fldSimple\b|<w:instrText\b/g, xml: docXml, msg: 'يحتوي الملف على حقول Word ديناميكية (مثل ترقيم تلقائي) غير مدعومة.' },
    ];
    const warnings = [];
    for (const c of checks) {
      const hits = (c.xml.match(c.re) || []).length;
      if (hits > 0) warnings.push({ code: c.code, count: hits, message: `${c.msg} (${hits})` });
    }
    const extraParts = [...files.keys()].filter(
      (k) => /^word\/(?:header\d*|footnotes|endnotes|comments)\.xml$/.test(k),
    );
    if (extraParts.length) {
      warnings.push({
        code: 'extra_parts',
        count: extraParts.length,
        message: `أجزاء إضافية في الملف (${extraParts.join('، ')}) خارج نطاق الاستيراد.`,
      });
    }
    return warnings;
  }

  async function parseDocx(bytes) {
    const files = await readZip(bytes);
    const docEntry = files.get('word/document.xml');
    if (!docEntry) throw new Error('لا يحتوي الملف على word/document.xml');
    const docXml = dec.decode(docEntry);
    const warnings = detectUnsupported(files, docXml);

    const bodyMatch = docXml.match(/<w:body\b[^>]*>([\s\S]*?)<\/w:body>/);
    const bodyXml = bodyMatch ? bodyMatch[1] : docXml;
    const paras = [];
    const pRegex = /<w:p\b[^>]*>[\s\S]*?<\/w:p>/g;
    let pm;
    while ((pm = pRegex.exec(bodyXml))) {
      const info = extractParagraphInfo(pm[0]);
      if (info.plain) paras.push(info);
    }

    const sections = [];
    let current = null;
    for (let i = 0; i < paras.length; i++) {
      const p = paras[i];
      // Skip Matn export top banner / document title if it's clearly a Matn-generated header
      if (i === 0 && /مراجعة\s+\d+/.test(p.plain) && p.plain.includes('•')) continue;
      if (p.isHeading) {
        const cleanTitle = Tree.cleanHeading(p.plain.replace(/^البند\s+[^\·•]+\s*[·•]\s*/, '')).slice(0, 150);
        if (!cleanTitle) continue;
        if (current && !current.bodyLines.length && sections.length === 0 && i <= 2) {
          // Document title preceding clauses
          current = { title: cleanTitle, bodyLines: [], align: 'right' };
        } else {
          if (current && current.bodyLines.length) sections.push(current);
          current = { title: cleanTitle, bodyLines: [], align: p.align };
        }
        continue;
      }
      if (!current) current = { title: 'بند مستورد 1', bodyLines: [], align: p.align };
      current.bodyLines.push(p.marked);
      current.align = p.align;
    }
    if (current && (current.bodyLines.length || !sections.length)) sections.push(current);

    const docStyle = extractDocStyle(files, docXml);
    return {
      warnings,
      docStyle,
      sections: sections.map((s, idx) => ({
        title: s.title || `بند مستورد ${idx + 1}`,
        text: s.bodyLines.join('\n') || s.title,
        align: s.align || 'right',
      })),
    };
  }

  function extractDocStyle(files, docXml) {
    const styleEntry = files.get('word/styles.xml');
    const styleXml = styleEntry ? dec.decode(styleEntry) : '';
    const fontMatch =
      styleXml.match(/<w:rFonts\b[^>]*\bw:cs="([^"]+)"/) ||
      styleXml.match(/<w:rFonts\b[^>]*\bw:ascii="([^"]+)"/) ||
      docXml.match(/<w:rFonts\b[^>]*\bw:cs="([^"]+)"/) ||
      docXml.match(/<w:rFonts\b[^>]*\bw:ascii="([^"]+)"/);
    const marMatch = docXml.match(/<w:pgMar\b[^>]*>/);
    const readAttr = (tag, attr) => {
      if (!tag) return null;
      const m = tag.match(new RegExp(`\\b${attr}="(\\d+)"`));
      return m ? Number(m[1]) : null;
    };
    const headerKey = [...files.keys()].find((k) => /^word\/header\d*\.xml$/.test(k));
    const footerKey = [...files.keys()].find((k) => /^word\/footer\d*\.xml$/.test(k));
    const extractPartText = (key) => {
      if (!key) return '';
      const xml = dec.decode(files.get(key));
      const parts = [];
      const pm = xml.match(/<w:p\b[^>]*>[\s\S]*?<\/w:p>/g) || [];
      for (const p of pm) {
        const info = extractParagraphInfo(p);
        if (info.plain) parts.push(info.plain);
      }
      return parts.join(' · ').slice(0, 180);
    };
    const style = {};
    if (fontMatch && fontMatch[1]) style.fontFamily = fontMatch[1].slice(0, 80);
    if (marMatch) {
      const top = readAttr(marMatch[0], 'w:top');
      const right = readAttr(marMatch[0], 'w:right');
      const bottom = readAttr(marMatch[0], 'w:bottom');
      const left = readAttr(marMatch[0], 'w:left');
      if (top && right && bottom && left) style.mar = { top, right, bottom, left };
    }
    const headerText = extractPartText(headerKey);
    if (headerText) style.headerText = headerText;
    const footerText = extractPartText(footerKey);
    if (footerText) style.footerText = footerText;
    return style;
  }

  function restoreFieldTokens(importedText, originalSection, fields, allSections = []) {
    const origText = originalSection?.text || '';
    const origSlots = C.slots(origText);
    const origRefs = typeof C.clauseRefs === 'function' ? C.clauseRefs(origText) : [];
    if (!origSlots.length && !origRefs.length) return { text: importedText, preserved: [], lost: [] };
    const dict = new Map((fields || []).map((f) => [f.id, f]));
    let text = importedText;
    const preserved = [];
    const lost = [];
    const seenKeys = [...new Set(origSlots.map((s) => s.key))];
    for (const key of seenKeys) {
      const f = dict.get(key);
      if (!f) continue;
      const renderedVal = C.norm(f.value) ? C.format(f) : f.required ? '[' + f.label + ']' : '—';
      const safeMatch = renderedVal.startsWith('[') || (renderedVal !== '—' && renderedVal.length >= 2);
      if (safeMatch && text.includes(renderedVal)) {
        text = text.split(renderedVal).join('{{' + key + '}}');
        preserved.push(key);
      } else {
        lost.push(key);
      }
    }
    const secIdx = new Map((allSections || []).map((s, idx) => [s.id, idx]));
    const seenRefs = [...new Set(origRefs.map((r) => r.targetId))];
    for (const targetId of seenRefs) {
      const idx = secIdx.get(targetId);
      if (idx === undefined) continue;
      const renderedRef = C.prefix(idx);
      const token = `{{ref.${targetId}}}`;
      if (text.split(renderedRef).length - 1 === 1 && origText.split(token).length - 1 === 1) {
        text = text.split(renderedRef).join(token);
        preserved.push('ref.' + targetId);
      }
    }
    return { text, preserved, lost };
  }

  function diffAgainstDoc(doc, parsed) {
    const oldSecs = doc.sections || [];
    const usedOld = new Set();
    const diffs = [];
    const imported = parsed.sections || [];

    for (let i = 0; i < imported.length; i++) {
      const inc = imported[i];
      const normTitle = C.label(inc.title);
      let match = oldSecs.find((o) => !usedOld.has(o.id) && C.label(o.title) === normTitle);
      if (!match && oldSecs[i] && !usedOld.has(oldSecs[i].id)) match = oldSecs[i];

      if (!match) {
        diffs.push({
          status: 'added',
          sid: 's' + C.id(),
          title: inc.title,
          oldText: '',
          newText: inc.text,
          align: inc.align,
          preservedFields: [],
          lostFields: [],
        });
        continue;
      }

      usedOld.add(match.id);
      const restored = restoreFieldTokens(inc.text, match, doc.fields, oldSecs);
      const status =
        C.label(match.title) === normTitle && restored.text === match.text ? 'unchanged' : 'modified';
      diffs.push({
        status,
        sid: match.id,
        oldTitle: match.title,
        title: inc.title,
        oldText: match.text,
        newText: restored.text,
        align: inc.align || match.align,
        preservedFields: restored.preserved,
        lostFields: restored.lost,
      });
    }

    for (const o of oldSecs) {
      if (!usedOld.has(o.id)) {
        diffs.push({
          status: 'removed',
          sid: o.id,
          oldTitle: o.title,
          title: o.title,
          oldText: o.text,
          newText: '',
          align: o.align,
          preservedFields: [],
          lostFields: [...new Set(C.slots(o.text).map((x) => x.key))],
        });
      }
    }

    return {
      warnings: parsed.warnings || [],
      diffs,
      changedCount: diffs.filter((d) => d.status !== 'unchanged').length,
      lostFieldCount: diffs.reduce((acc, d) => acc + d.lostFields.length, 0),
    };
  }

  function applyImportDiff(doc, diffReport, options = {}) {
    const next = C.clone(doc);
    const oldById = new Map((doc.sections || []).map((s) => [s.id, s]));
    const nextSections = [];
    for (const d of diffReport.diffs) {
      if (d.status === 'removed') continue;
      const oldSec = oldById.get(d.sid);
      const item = {
        id: d.sid,
        title: d.title,
        text: d.newText,
        align: d.align || 'right',
      };
      if (oldSec?.clauseCode) item.clauseCode = oldSec.clauseCode;
      nextSections.push(item);
    }
    if (!nextSections.length) throw new Error('لا يمكن استيراد مستند بلا بنود.');
    next.sections = nextSections;
    if (options.applyDocStyle && options.docStyle && Object.keys(options.docStyle).length) {
      next.docStyle = C.clone(options.docStyle);
    }
    return C.cleanProject(next);
  }

  return {
    readZip,
    parseDocx,
    diffAgainstDoc,
    applyImportDiff,
  };
});
