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
    const cspMatch = html.match(/http-equiv="Content-Security-Policy"[\\s\\S]*?content="([^"]+)"/);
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
