(function (g) {
  'use strict';
  const a = {
    folder:
      'M3 7V5a2 2 0 0 1 2-2h5l2.5 3H19a2 2 0 0 1 2 2v2 M3 7v11a2 2 0 0 0 2 2h13a2 2 0 0 0 2-1.6l2-8a1 1 0 0 0-1-1.3H7a2 2 0 0 0-2 1.6L3.3 18',
    check: 'm5 12 4.3 4.5L19 7',
    done: 'm3 12 4 4 10-10m-5 9 2.3 2.3L22 9',
    checkCircle: 'M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0Z M8.5 12l2.3 2.5 4.9-5',
    dot: 'M13 12a1 1 0 1 0-2 0 1 1 0 1 0 2 0Z',
    next: 'm14.5 6-6 6 6 6',
    prev: 'm9.5 6 6 6-6 6',
    down: 'm6 9 6 6 6-6',
    up: 'm6 15 6-6 6 6',
    arrowUp: 'M12 20V4m-6 6 6-6 6 6',
    arrowDown: 'M12 4v16m6-6-6 6-6-6',
    clock: 'M3 12a9 9 0 1 0 2.6-6.4L3 8M3 3v5h5m4 0v5l3.5 2',
    download: 'M12 3v12m-5-5 5 5 5-5M4 15v4a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-4',
    upload: 'M12 16V3m-5 5 5-5 5 5M4 15v4a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-4',
    eye: 'M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7S2 12 2 12Z M15 12a3 3 0 1 1-6 0 3 3 0 1 1 6 0Z',
    doc: 'M6 3h8l5 5v11a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2Zm7 0v6h6M8 13h7M8 17h5',
    pen: 'm15 5 4 4M4 20l1-5L16 4c1.5-1.5 2.6-1.5 4 0s1.5 2.5 0 4L9 19l-5 1Z',
    list: 'M4 6h12M4 12h12M4 18h12M20 6h.1M20 12h.1M20 18h.1',
    listCheck: 'M3 6h10M3 12h10M3 18h10m3-13 2 2 3-4m-5 9 2 2 3-4m-5 8 2 2 3-4',
    plus: 'M12 5v14M5 12h14',
    minus: 'M5 12h14',
    close: 'M6 6l12 12M6 18 18 6',
    search: 'M17.5 10.5A7 7 0 1 1 3.5 10.5a7 7 0 1 1 14 0Zm-2 5 5.4 5.4',
    link: 'm10 13 4-4M8.8 8.8l3-3A4.7 4.7 0 1 1 18.4 12l-3 3M15.2 15.2l-3 3A4.7 4.7 0 1 1 5.6 12l3-3',
    undo: 'M9 5 4 10l5 5m-5-5h10c4.5 0 6 2.5 6 5.3S18 20 14 20h-3',
    redo: 'm15 5 5 5-5 5m5-5H10c-4.5 0-6 2.5-6 5.3S6 20 10 20h3',
    right: 'M3 5h18M9 10h12M3 15h18M9 20h12',
    left: 'M3 5h18M3 10h12M3 15h18M3 20h12',
    center: 'M3 5h18M7 10h10M3 15h18M7 20h10',
    justify: 'M3 5h18M3 10h18M3 15h18M3 20h18',
    bold: 'M7 12h7a4 4 0 1 0 0-8H7Zm0 0h8a4 4 0 1 1 0 8H7Z',
    code: 'm7 7-5 5 5 5m10-10 5 5-5 5m-3-14-4 18',
    braces:
      'M8 3H7a2 2 0 0 0-2 2v5l-2 2 2 2v5a2 2 0 0 0 2 2h1M16 3h1a2 2 0 0 1 2 2v5l2 2-2 2v5a2 2 0 0 1-2 2h-1',
    field: 'M5 5h14a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V7a2 2 0 0 1 2-2Zm2 4h5M7 12h9M7 15h7',
    more: 'M6 12a.8.8 0 1 1-1.6 0 .8.8 0 1 1 1.6 0Zm6.8 0a.8.8 0 1 1-1.6 0 .8.8 0 1 1 1.6 0Zm6.8 0a.8.8 0 1 1-1.6 0 .8.8 0 1 1 1.6 0Z',
    grid: 'M4 4h6v6H4z M14 4h6v6h-6z M4 14h6v6H4z M14 14h6v6h-6z',
    copy: 'M8 8h11a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2h-9a2 2 0 0 1-2-2ZM15 5V3H5a2 2 0 0 0-2 2v10h2',
    trash: 'M3 6h18M9 6V3h6v3M5 6l1 13a2 2 0 0 0 2 2h8a2 2 0 0 0 2-2l1-13m-9 4v7m4-7v7',
    print:
      'M6 9V3h12v6M6 18H4a2 2 0 0 1-2-2v-5a2 2 0 0 1 2-2h16a2 2 0 0 1 2 2v5a2 2 0 0 1-2 2h-2M6 14h12v7H6zM17 12h1',
    help: 'M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0ZM9 9a3 3 0 1 1 4.8 2.4c-1.5 1.2-1.8 1.1-1.8 2.6m0 3h.01',
    warn: 'M3 18 10.4 4.8c.8-1.4 2.4-1.4 3.2 0L21 18a2 2 0 0 1-1.7 3H4.7A2 2 0 0 1 3 18ZM12 9v5m0 3h.01',
    save: 'M4 3h12l5 5v11a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 1-2ZM7 3v6h9V3M7 21v-8h10v8',
    scales: 'M12 3v17m-4 1h8M4 6h16M5 6l-4 8a5 5 0 0 0 8 0L5 6Zm14 0-4 8a5 5 0 0 0 8 0l-4-8Z',
    house: 'M3 11l9-8 9 8M5 10v10h14V10M10 20v-7h4v7',
    users:
      'M15 8a4 4 0 1 1-8 0 4 4 0 1 1 8 0ZM3 21v-2a5 5 0 0 1 5-5h5a5 5 0 0 1 5 5v2M18 5a3.7 3.7 0 0 1 0 7m.5 3c2 .6 3 1.8 3 4v1',
    date: 'M5 5h14a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V7a2 2 0 0 1 2-2ZM8 3v4m8-4v4M3 10h18M8 14h.1M12 14h.1M16 14h.1m-8 3h.1m4 0h.1',
    coins: 'M3 10h18v11H3zm1-4h16M7 3h10m-3 12.5a2 2 0 1 1-4 0 2 2 0 1 1 4 0ZM6 15h.1M18 15h.1',
    settings:
      'M4 7h8m4 0h4M4 17h3m4 0h9M16 7a2 2 0 1 1-4 0 2 2 0 1 1 4 0ZM11 17a2 2 0 1 1-4 0 2 2 0 1 1 4 0Z',
    resize: 'M9 4H4v5M15 4h5v5M4 15v5h5M20 15v5h-5',
    swap: 'M4 7h15l-4-4M20 17H5l4 4',
  };
  g.ic = (name, size = 18) =>
    `<svg class="ic" width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="${name === 'bold' ? 2.6 : 1.8}" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="${a[name] || a.dot}"/></svg>`;
})(globalThis);
