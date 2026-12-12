/* Matn — pure tree document model and atomic-node transactions. No DOM, network or persistence. */
(function (root, factory) {
  const api = factory();
  if (typeof module === 'object' && module.exports) module.exports = api;
  else root.MatnTree = api;
})(globalThis, function () {
  'use strict';
  const TOKEN_SPLIT = /(\{\{[A-Za-z][A-Za-z0-9_.-]{0,79}\}\}|\*\*)/g;
  const FIELD_REF = /^\{\{([A-Za-z][A-Za-z0-9_.-]{0,79})\}\}$/;
  const ILLEGAL_XML = /[\u0000-\u0008\u000b\u000c\u000e-\u001f\uFFFE\uFFFF\uD800-\uDFFF]/gu;

  function sanitizeText(raw) {
    return String(raw ?? '')
      .replace(/\r\n?/g, '\n')
      .replace(/\t/g, ' ')
      .replace(ILLEGAL_XML, '');
  }

  function cleanHeading(raw) {
    return sanitizeText(raw)
      .replace(/\n+/g, ' ')
      .replace(/ {2,}/g, ' ')
      .normalize('NFC');
  }

  function cloneNode(n) {
    return n.type === 'field'
      ? { type: 'field', key: n.key, bold: !!n.bold }
      : { type: 'text', text: n.text, bold: !!n.bold };
  }

  function normalizeInlines(nodes) {
    const out = [];
    for (const node of nodes || []) {
      if (!node) continue;
      if (node.type === 'field') {
        if (typeof node.key === 'string' && /^[A-Za-z][A-Za-z0-9_.-]{0,79}$/.test(node.key)) {
          out.push({ type: 'field', key: node.key, bold: !!node.bold });
        }
        continue;
      }
      if (node.type === 'text') {
        const text = String(node.text ?? '');
        if (!text) continue;
        const bold = !!node.bold;
        const prev = out[out.length - 1];
        if (prev && prev.type === 'text' && prev.bold === bold) prev.text += text;
        else out.push({ type: 'text', text, bold });
      }
    }
    return out;
  }

  function normalize(tree) {
    const paras = Array.isArray(tree?.children) && tree.children.length ? tree.children : [{ type: 'paragraph', children: [] }];
    return {
      type: 'section',
      children: paras.map((p) => ({
        type: 'paragraph',
        children: normalizeInlines(p.children),
      })),
    };
  }

  function parse(text) {
    const clean = String(text ?? '').replace(/\r\n?/g, '\n');
    const paragraphs = [[]];
    let bold = false;
    for (const part of clean.split(TOKEN_SPLIT)) {
      if (!part) continue;
      if (part === '**') {
        bold = !bold;
        continue;
      }
      const m = part.match(FIELD_REF);
      if (m) {
        paragraphs[paragraphs.length - 1].push({ type: 'field', key: m[1], bold });
        continue;
      }
      const lines = part.split('\n');
      for (let i = 0; i < lines.length; i++) {
        if (i > 0) paragraphs.push([]);
        if (lines[i]) paragraphs[paragraphs.length - 1].push({ type: 'text', text: lines[i], bold });
      }
    }
    return {
      type: 'section',
      children: paragraphs.map((nodes) => ({ type: 'paragraph', children: normalizeInlines(nodes) })),
    };
  }

  function serialize(tree) {
    const normTree = normalize(tree);
    return normTree.children
      .map((p) => {
        const groups = [];
        for (const n of p.children) {
          const piece = n.type === 'field' ? '{{' + n.key + '}}' : n.text;
          const prev = groups[groups.length - 1];
          if (prev && prev.bold === n.bold) prev.text += piece;
          else groups.push({ bold: n.bold, text: piece });
        }
        return groups.map((g) => (g.bold ? '**' + g.text + '**' : g.text)).join('');
      })
      .join('\n');
  }

  function inlineLength(n) {
    return n.type === 'field' ? 1 : n.text.length;
  }

  function paragraphLength(p) {
    let total = 0;
    for (const n of p.children) total += inlineLength(n);
    return total;
  }

  function paragraphSpans(tree) {
    const spans = [];
    let pos = 0;
    for (let i = 0; i < tree.children.length; i++) {
      const p = tree.children[i];
      const len = paragraphLength(p);
      spans.push({ index: i, start: pos, end: pos + len, len, node: p });
      pos += len + 1;
    }
    return { spans, total: Math.max(0, pos - 1) };
  }

  function length(tree) {
    return paragraphSpans(tree).total;
  }

  function clampOffset(tree, offset) {
    const total = length(tree);
    const n = Number(offset);
    if (!Number.isFinite(n)) return 0;
    return Math.max(0, Math.min(total, Math.trunc(n)));
  }

  function locate(spans, offset) {
    for (const s of spans) {
      if (offset <= s.end) return { pIndex: s.index, local: offset - s.start, span: s };
    }
    const last = spans[spans.length - 1];
    return { pIndex: last.index, local: last.len, span: last };
  }

  function splitInlinesAt(nodes, offset) {
    const left = [];
    const right = [];
    let pos = 0;
    for (const n of nodes) {
      const len = inlineLength(n);
      const end = pos + len;
      if (end <= offset) {
        left.push(cloneNode(n));
      } else if (pos >= offset) {
        right.push(cloneNode(n));
      } else if (n.type === 'text') {
        const cut = offset - pos;
        if (cut > 0) left.push({ type: 'text', text: n.text.slice(0, cut), bold: n.bold });
        if (cut < len) right.push({ type: 'text', text: n.text.slice(cut), bold: n.bold });
      } else {
        // Atomic field node cannot be split internally; snap before or after.
        if (offset - pos <= 0) right.push(cloneNode(n));
        else left.push(cloneNode(n));
      }
      pos = end;
    }
    return { left: normalizeInlines(left), right: normalizeInlines(right) };
  }

  function sliceInlines(nodes, from, to) {
    if (from >= to) return [];
    const out = [];
    let pos = 0;
    for (const n of nodes) {
      const len = inlineLength(n);
      const end = pos + len;
      if (end > from && pos < to) {
        if (n.type === 'field') {
          if (pos >= from && end <= to) out.push(cloneNode(n));
        } else {
          const a = Math.max(0, from - pos);
          const b = Math.min(len, to - pos);
          if (a < b) out.push({ type: 'text', text: n.text.slice(a, b), bold: n.bold });
        }
      }
      pos = end;
    }
    return normalizeInlines(out);
  }

  function inlineStyleAt(tree, offset) {
    const { spans } = paragraphSpans(tree);
    const { span, local } = locate(spans, clampOffset(tree, offset));
    const { left, right } = splitInlinesAt(span.node.children, local);
    const prev = left[left.length - 1];
    if (prev) return { bold: !!prev.bold };
    const next = right[0];
    return { bold: !!(next && next.bold && local > 0) };
  }

  function slice(tree, from, to) {
    const normTree = normalize(tree);
    const a = clampOffset(normTree, Math.min(from, to));
    const b = clampOffset(normTree, Math.max(from, to));
    if (a >= b) return { type: 'fragment', paragraphs: [[]] };
    const { spans } = paragraphSpans(normTree);
    const paragraphs = [];
    for (const s of spans) {
      if (s.end >= a && s.start <= b) {
        const localA = Math.max(0, a - s.start);
        const localB = Math.min(s.len, b - s.start);
        paragraphs.push(sliceInlines(s.node.children, localA, localB));
      }
    }
    return { type: 'fragment', paragraphs: paragraphs.length ? paragraphs : [[]] };
  }

  function fragmentLength(fragment) {
    const paras = fragment?.paragraphs || [[]];
    let total = 0;
    for (const p of paras) {
      for (const n of p) total += inlineLength(n);
    }
    return total + Math.max(0, paras.length - 1);
  }

  function slicePlain(fragment, formatField) {
    const paras = fragment?.paragraphs || [[]];
    return paras
      .map((p) =>
        p
          .map((n) => (n.type === 'field' ? String(formatField ? formatField(n.key) : '[' + n.key + ']') : n.text))
          .join(''),
      )
      .join('\n');
  }

  function deleteRange(tree, from, to, direction = 'backward') {
    const normTree = normalize(tree);
    const total = length(normTree);
    let a = clampOffset(normTree, Math.min(from, to));
    let b = clampOffset(normTree, Math.max(from, to));
    if (a === b) {
      if (direction === 'backward') {
        if (a <= 0) return { tree: normTree, from: 0, to: 0, changed: false };
        a -= 1;
      } else {
        if (b >= total) return { tree: normTree, from: total, to: total, changed: false };
        b += 1;
      }
    }
    const { spans } = paragraphSpans(normTree);
    const startLoc = locate(spans, a);
    const endLoc = locate(spans, b);
    const left = splitInlinesAt(startLoc.span.node.children, startLoc.local).left;
    const right = splitInlinesAt(endLoc.span.node.children, endLoc.local).right;
    const merged = { type: 'paragraph', children: normalizeInlines([...left, ...right]) };
    const nextChildren = [
      ...normTree.children.slice(0, startLoc.pIndex),
      merged,
      ...normTree.children.slice(endLoc.pIndex + 1),
    ];
    const nextTree = normalize({ type: 'section', children: nextChildren });
    return {
      tree: nextTree,
      from: a,
      to: a,
      changed: serialize(nextTree) !== serialize(normTree),
    };
  }

  function insertFragment(tree, from, to, fragment, allowedKeys = null) {
    const normTree = normalize(tree);
    let base = normTree;
    let pos = clampOffset(normTree, Math.min(from, to));
    const end = clampOffset(normTree, Math.max(from, to));
    if (pos < end) {
      const del = deleteRange(normTree, pos, end);
      base = del.tree;
      pos = del.from;
    }
    const rawParas = Array.isArray(fragment?.paragraphs) && fragment.paragraphs.length ? fragment.paragraphs : [[]];
    const paras = rawParas.map((p) => {
      const cleaned = [];
      for (const n of p) {
        if (!n) continue;
        if (n.type === 'field') {
          if (!allowedKeys || allowedKeys.has(n.key)) cleaned.push({ type: 'field', key: n.key, bold: !!n.bold });
        } else if (n.type === 'text') {
          const t = sanitizeText(n.text).replace(/\n/g, '');
          if (t) cleaned.push({ type: 'text', text: t, bold: !!n.bold });
        }
      }
      return normalizeInlines(cleaned);
    });
    const { spans } = paragraphSpans(base);
    const loc = locate(spans, pos);
    const { left, right } = splitInlinesAt(loc.span.node.children, loc.local);
    let inserted;
    if (paras.length === 1) {
      inserted = [{ type: 'paragraph', children: normalizeInlines([...left, ...paras[0], ...right]) }];
    } else {
      inserted = [
        { type: 'paragraph', children: normalizeInlines([...left, ...paras[0]]) },
        ...paras.slice(1, -1).map((p) => ({ type: 'paragraph', children: p })),
        { type: 'paragraph', children: normalizeInlines([...paras[paras.length - 1], ...right]) },
      ];
    }
    const nextChildren = [
      ...base.children.slice(0, loc.pIndex),
      ...inserted,
      ...base.children.slice(loc.pIndex + 1),
    ];
    const nextTree = normalize({ type: 'section', children: nextChildren });
    const nextPos = pos + fragmentLength({ paragraphs: paras });
    return {
      tree: nextTree,
      from: nextPos,
      to: nextPos,
      changed: serialize(nextTree) !== serialize(normTree),
    };
  }

  function insertText(tree, from, to, rawText) {
    const normTree = normalize(tree);
    const a = clampOffset(normTree, Math.min(from, to));
    const b = clampOffset(normTree, Math.max(from, to));
    let inherit = inlineStyleAt(normTree, a).bold;
    if (a < b) {
      const { spans } = paragraphSpans(normTree);
      const loc = locate(spans, a);
      const { right } = splitInlinesAt(loc.span.node.children, loc.local);
      if (right.length) inherit = !!right[0].bold;
    }
    const cleaned = sanitizeText(rawText);
    const lines = cleaned.split('\n');
    const paragraphs = lines.map((line, i) =>
      line ? [{ type: 'text', text: line, bold: i === 0 ? inherit : false }] : [],
    );
    return insertFragment(normTree, a, b, { type: 'fragment', paragraphs });
  }

  function insertField(tree, from, to, key) {
    const normTree = normalize(tree);
    const pos = clampOffset(normTree, Math.min(from, to));
    const inherit = inlineStyleAt(normTree, pos).bold;
    const allowed = new Set([key]);
    return insertFragment(
      normTree,
      from,
      to,
      { type: 'fragment', paragraphs: [[{ type: 'field', key, bold: inherit }]] },
      allowed,
    );
  }

  function toggleBold(tree, from, to) {
    const normTree = normalize(tree);
    const a = clampOffset(normTree, Math.min(from, to));
    const b = clampOffset(normTree, Math.max(from, to));
    if (a >= b) return { tree: normTree, from: a, to: b, changed: false };
    const { spans } = paragraphSpans(normTree);
    let hasContent = false;
    let allBold = true;
    for (const s of spans) {
      if (s.end <= a || s.start >= b) continue;
      const localA = Math.max(0, a - s.start);
      const localB = Math.min(s.len, b - s.start);
      if (localA >= localB) continue;
      for (const n of sliceInlines(s.node.children, localA, localB)) {
        hasContent = true;
        if (!n.bold) allBold = false;
      }
    }
    if (!hasContent) return { tree: normTree, from: a, to: b, changed: false };
    const targetBold = !allBold;
    const nextChildren = spans.map((s) => {
      if (s.end <= a || s.start >= b) return s.node;
      const localA = Math.max(0, a - s.start);
      const localB = Math.min(s.len, b - s.start);
      if (localA >= localB) return s.node;
      const head = splitInlinesAt(s.node.children, localA).left;
      const mid = sliceInlines(s.node.children, localA, localB).map((n) => ({ ...n, bold: targetBold }));
      const tail = splitInlinesAt(s.node.children, localB).right;
      return { type: 'paragraph', children: normalizeInlines([...head, ...mid, ...tail]) };
    });
    const nextTree = normalize({ type: 'section', children: nextChildren });
    return {
      tree: nextTree,
      from: a,
      to: b,
      changed: serialize(nextTree) !== serialize(normTree),
    };
  }

  return {
    parse,
    serialize,
    normalize,
    length,
    clampOffset,
    sanitizeText,
    cleanHeading,
    inlineStyleAt,
    slice,
    slicePlain,
    deleteRange,
    insertFragment,
    insertText,
    insertField,
    toggleBold,
  };
});
