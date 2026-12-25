const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const http = require('node:http');
const os = require('node:os');
const path = require('node:path');

const { createMatnServer } = require('../server');

test('HTTP Bridge defaults to React and keeps authenticated HTTP bridge flow working', async () => {
  const reactShellDist = path.resolve(__dirname, '..', 'web', 'dist', 'react-shell.html');
  assert.ok(fs.existsSync(reactShellDist), 'Run `npm run build` first to produce web/dist/react-shell.html');

  const savedPassEnv = process.env.MATN_ACCESS_PASSCODE;
  delete process.env.MATN_ACCESS_PASSCODE;

  const tmpDir = fs.mkdtempSync(path.join(os.tmpdir(), 'matn-react-http-'));
  const srv = createMatnServer({ dataDir: tmpDir, demoMode: false });
  await srv.startPythonBridge();
  const httpServer = http.createServer(srv.app);
  await new Promise((resolve) => httpServer.listen(0, '127.0.0.1', resolve));
  const baseUrl = `http://127.0.0.1:${httpServer.address().port}`;
  const req = (p, opts = {}) =>
    fetch(`${baseUrl}${p}`, {
      ...opts,
      headers: { Origin: baseUrl, 'X-Matn-Request': '1', ...(opts.headers || {}) },
    });

  try {
    // 1. The default browser route and explicit React alias both serve the production React shell.
    const pageRes = await req('/');
    assert.equal(pageRes.status, 200);
    assert.equal(pageRes.headers.get('cache-control'), 'no-store');
    const html = await pageRes.text();
    assert.ok(html.includes('id="matn-react-root"'));
    const reactAlias = await req('/react-shell');
    assert.equal(reactAlias.status, 200);
    assert.ok((await reactAlias.text()).includes('id="matn-react-root"'));
    const cspMatch = html.match(/http-equiv="Content-Security-Policy"[\s\S]*?content="([^"]+)"/);
    assert.ok(cspMatch, 'CSP meta tag missing on the default React route');
    assert.ok(!/script-src[^;]*(unsafe-inline|unsafe-eval)/.test(cspMatch[1]));
    assert.ok(/script-src[^;]*'sha256-[A-Za-z0-9+/=]+'/.test(cspMatch[1]));

    // 2. Auth status requires first-run setup; /api/ce rejects unauthenticated calls
    const statusBefore = await (await req('/api/auth/status')).json();
    assert.equal(statusBefore.needsSetup, true);
    assert.equal(statusBefore.authenticated, false);

    const blocked = await req('/api/ce', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ method: 'meta', params: {} }),
    });
    assert.equal(blocked.status, 401);

    // 3. Setup passcode returns Bearer token
    const setupRes = await req('/api/auth/setup', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ passcode: 'office-react-2026' }),
    });
    assert.equal(setupRes.status, 200);
    const { ok: setupOk, token } = await setupRes.json();
    assert.equal(setupOk, true);
    assert.ok(token && token.includes('.'));

    // 4. Call Python meta over /api/ce using Bearer token
    const metaRes = await req('/api/ce', {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        Authorization: `Bearer ${token}`,
      },
      body: JSON.stringify({ method: 'meta', params: {} }),
    });
    assert.equal(metaRes.status, 200);
    const metaJson = await metaRes.json();
    assert.equal(metaJson.ok, true);
    assert.equal(metaJson.result.contract.api_version, '1.0');
    assert.ok(Array.isArray(metaJson.result.states) && metaJson.result.states.length > 0);

    // 5. Logout invalidates the Bearer token
    const logoutRes = await req('/api/auth/logout', {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        Authorization: `Bearer ${token}`,
      },
      body: '{}',
    });
    assert.equal(logoutRes.status, 200);

    const afterLogout = await req('/api/ce', {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        Authorization: `Bearer ${token}`,
      },
      body: JSON.stringify({ method: 'meta', params: {} }),
    });
    assert.equal(afterLogout.status, 401);
  } finally {
    await srv.closeBridge();
    await new Promise((resolve) => httpServer.close(resolve));
    fs.rmSync(tmpDir, { recursive: true, force: true, maxRetries: 5, retryDelay: 100 });
    if (savedPassEnv !== undefined) {
      process.env.MATN_ACCESS_PASSCODE = savedPassEnv;
    }
  }
});

test('HTTP preview exports endpoints require auth, confine paths, omit raw paths, and issue one-time tokens', async () => {
  const savedPassEnv = process.env.MATN_ACCESS_PASSCODE;
  delete process.env.MATN_ACCESS_PASSCODE;

  const tmpDir = fs.mkdtempSync(path.join(os.tmpdir(), 'matn-preview-exports-'));
  const wcDir = path.join(tmpDir, 'working-copies');
  const dataDir = path.join(tmpDir, 'ce-data');
  const subWc = path.join(wcDir, '2026', '1-2026');
  fs.mkdirSync(subWc, { recursive: true });
  fs.mkdirSync(path.join(dataDir, 'downloads', 'job1'), { recursive: true });
  fs.writeFileSync(path.join(subWc, 'نسخة العمل.docx'), Buffer.from('WC_DOCX_CONTENT'));
  fs.writeFileSync(path.join(dataDir, 'downloads', 'job1', 'export.pdf'), Buffer.from('PDF_BYTES'));
  fs.writeFileSync(path.join(subWc, 'secret.db'), Buffer.from('SHOULD_NOT_LIST'));
  fs.writeFileSync(path.join(tmpDir, 'outside.docx'), Buffer.from('OUTSIDE'));

  const srv = createMatnServer({ dataDir, workingCopiesDir: wcDir, demoMode: false });
  const httpServer = http.createServer(srv.app);
  await new Promise((resolve) => httpServer.listen(0, '127.0.0.1', resolve));
  const baseUrl = `http://127.0.0.1:${httpServer.address().port}`;
  const req = (p, opts = {}) =>
    fetch(`${baseUrl}${p}`, {
      ...opts,
      headers: { Origin: baseUrl, 'X-Matn-Request': '1', ...(opts.headers || {}) },
    });

  try {
    // Missing Origin on POST must be rejected by verifySameOrigin (no CSRF weakening)
    const missingOrigin = await fetch(`${baseUrl}/api/files/preview-exports`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: '{}',
    });
    assert.equal(missingOrigin.status, 403);

    // Unauthenticated POST with valid Origin must return 401
    assert.equal(
      (await req('/api/files/preview-exports', { method: 'POST', body: '{}' })).status,
      401,
    );

    const setupRes = await req('/api/auth/setup', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ passcode: 'preview-pass-2026' }),
    });
    const { token } = await setupRes.json();
    const authHeaders = { Authorization: `Bearer ${token}`, 'Content-Type': 'application/json' };

    const listRes = await req('/api/files/preview-exports', {
      method: 'POST',
      headers: authHeaders,
      body: '{}',
    });
    assert.equal(listRes.status, 200);
    assert.equal(listRes.headers.get('x-matn-preview-only'), '1');
    const listJson = await listRes.json();
    assert.equal(listJson.ok, true);
    assert.equal(listJson.previewOnly, true);
    assert.equal(listJson.items.length, 2);
    assert.ok(listJson.items.every((item) => !JSON.stringify(item).includes(tmpDir)));
    assert.ok(listJson.items.every((item) => !item.filename.endsWith('.db')));

    const badTraversal = await req('/api/files/preview-exports/prepare', {
      method: 'POST',
      headers: authHeaders,
      body: JSON.stringify({ kind: 'working_copy', rel: '../../outside.docx' }),
    });
    assert.equal(badTraversal.status, 400);

    const badDb = await req('/api/files/preview-exports/prepare', {
      method: 'POST',
      headers: authHeaders,
      body: JSON.stringify({ kind: 'working_copy', rel: '2026/1-2026/secret.db' }),
    });
    assert.equal(badDb.status, 403);

    const prepRes = await req('/api/files/preview-exports/prepare', {
      method: 'POST',
      headers: authHeaders,
      body: JSON.stringify({ kind: 'working_copy', rel: '2026/1-2026/نسخة العمل.docx' }),
    });
    assert.equal(prepRes.status, 200);
    assert.equal(prepRes.headers.get('x-matn-preview-only'), '1');
    const prepJson = await prepRes.json();
    assert.ok(prepJson.url.startsWith('/api/files/download/'));

    // Real browser download navigation omits Origin; HEAD preflight must not burn the token
    const headRes = await fetch(`${baseUrl}${prepJson.url}`, { method: 'HEAD' });
    assert.equal(headRes.status, 200);
    assert.match(headRes.headers.get('content-disposition') || '', /attachment/);

    const firstGet = await fetch(`${baseUrl}${prepJson.url}`);
    assert.equal(firstGet.status, 200);
    assert.equal(firstGet.headers.get('cache-control'), 'no-store');
    assert.match(firstGet.headers.get('content-disposition') || '', /attachment/);
    assert.match(firstGet.headers.get('content-disposition') || '', /UTF-8''/);
    assert.equal(await firstGet.text(), 'WC_DOCX_CONTENT');

    const secondGet = await fetch(`${baseUrl}${prepJson.url}`);
    assert.equal(secondGet.status, 404);
  } finally {
    await srv.closeBridge();
    await new Promise((resolve) => httpServer.close(resolve));
    fs.rmSync(tmpDir, { recursive: true, force: true, maxRetries: 5, retryDelay: 100 });
    if (savedPassEnv !== undefined) {
      process.env.MATN_ACCESS_PASSCODE = savedPassEnv;
    }
  }
});

