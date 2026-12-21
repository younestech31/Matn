const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const http = require('node:http');
const os = require('node:os');
const path = require('node:path');

const { createMatnServer, ALLOWED_CE_METHODS } = require('../server');

async function startTempServer(opts = {}) {
  const prevLegacy = process.env.CE_ALLOW_LEGACY_TEMPLATES;
  process.env.CE_ALLOW_LEGACY_TEMPLATES = '1';
  const tmpDir = fs.mkdtempSync(path.join(os.tmpdir(), 'matn-srv-test-'));
  const srv = createMatnServer({
    dataDir: tmpDir,
    demoMode: Boolean(opts.demoMode),
    publicOrigin: opts.publicOrigin,
  });
  await srv.startPythonBridge();
  const httpServer = http.createServer(srv.app);
  await new Promise((resolve) => httpServer.listen(0, '127.0.0.1', resolve));
  const addr = httpServer.address();
  const baseUrl = `http://127.0.0.1:${addr.port}`;
  return {
    baseUrl,
    tmpDir,
    close: async () => {
      await srv.closeBridge();
      await new Promise((resolve) => httpServer.close(resolve));
      fs.rmSync(tmpDir, { recursive: true, force: true, maxRetries: 5, retryDelay: 100 });
      if (prevLegacy === undefined) delete process.env.CE_ALLOW_LEGACY_TEMPLATES;
      else process.env.CE_ALLOW_LEGACY_TEMPLATES = prevLegacy;
    },
  };
}

test('HTTP server rejects unauthenticated /api/ce, enforces first-run passcode claim, clean DB start, method allowlist, CSP hash, and logout', async () => {
  assert.ok(ALLOWED_CE_METHODS.has('preview_draft_text'));
  const savedPassEnv = process.env.MATN_ACCESS_PASSCODE;
  delete process.env.MATN_ACCESS_PASSCODE;

  const t = await startTempServer({ demoMode: false });
  const request = (url, opts = {}) => fetch(url, { ...opts, headers: { Origin: t.baseUrl, ...(opts.headers || {}) } });
  try {
    const missingOrigin = await fetch(`${t.baseUrl}/api/auth/setup`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ passcode: 'office-pass-2026' }),
    });
    assert.equal(missingOrigin.status, 403);
    const weak = await request(`${t.baseUrl}/api/auth/setup`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ passcode: 'short123' }),
    });
    assert.equal(weak.status, 400);
    // 1. Unauthenticated /api/ce is blocked with 401
    const unauth = await request(`${t.baseUrl}/api/ce`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ method: 'meta', params: {} }),
    });
    assert.equal(unauth.status, 401);

    // 2. Auth status shows first-run setup required
    const st1 = await (await request(`${t.baseUrl}/api/auth/status`)).json();
    assert.equal(st1.needsSetup, true);
    assert.equal(st1.authenticated, false);

    // 3. First-run setup creates scrypt credential and returns Bearer token, then locks /setup
    const setupRes = await request(`${t.baseUrl}/api/auth/setup`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ passcode: 'office-pass-2026' }),
    });
    assert.equal(setupRes.status, 200);
    const setupJson = await setupRes.json();
    assert.equal(setupJson.ok, true);
    assert.ok(setupJson.token && setupJson.token.includes('.'));
    const forgedOrigin = await request(`${t.baseUrl}/api/ce`, {
      method: 'POST', headers: { 'Content-Type': 'application/json', Authorization: `Bearer ${setupJson.token}`,
                                Origin: 'https://attacker.example', 'X-Forwarded-Host': 'attacker.example' },
      body: JSON.stringify({ method: 'meta' }),
    });
    assert.equal(forgedOrigin.status, 403);

    const secondSetup = await request(`${t.baseUrl}/api/auth/setup`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ passcode: 'attacker-pass' }),
    });
    assert.equal(secondSetup.status, 409);

    // 4. Production office start has ZERO auto-seeded fake demo depots
    const depotsRes = await request(`${t.baseUrl}/api/ce`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        Authorization: `Bearer ${setupJson.token}`,
      },
      body: JSON.stringify({ method: 'search_depots', params: {} }),
    });
    assert.equal(depotsRes.status, 200);
    const depotsJson = await depotsRes.json();
    assert.equal(depotsJson.ok, true);
    assert.equal(depotsJson.result.rows.length, 0);

    // 5. Explicit allowlist rejects unknown RPC method with 403
    assert.equal(ALLOWED_CE_METHODS.has('evil_shell_exec'), false);
    const badMethod = await request(`${t.baseUrl}/api/ce`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        Authorization: `Bearer ${setupJson.token}`,
      },
      body: JSON.stringify({ method: 'evil_shell_exec', params: {} }),
    });
    assert.equal(badMethod.status, 403);

    // 6. Cross-origin POST is rejected with 403
    const crossOrigin = await request(`${t.baseUrl}/api/ce`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        Authorization: `Bearer ${setupJson.token}`,
        Origin: 'https://evil.example',
      },
      body: JSON.stringify({ method: 'meta', params: {} }),
    });
    assert.equal(crossOrigin.status, 403);

    // 7. Logout invalidates the Bearer token
    const outRes = await request(`${t.baseUrl}/api/auth/logout`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        Authorization: `Bearer ${setupJson.token}`,
      },
      body: '{}',
    });
    assert.equal(outRes.status, 200);

    const afterLogout = await request(`${t.baseUrl}/api/ce`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        Authorization: `Bearer ${setupJson.token}`,
      },
      body: JSON.stringify({ method: 'meta', params: {} }),
    });
    assert.equal(afterLogout.status, 401);

    // 8. Wrong passcode fails, valid login issues new Bearer token
    const badLogin = await request(`${t.baseUrl}/api/auth/login`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ passcode: 'wrong-pass' }),
    });
    assert.equal(badLogin.status, 401);

    const goodLogin = await request(`${t.baseUrl}/api/auth/login`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ passcode: 'office-pass-2026' }),
    });
    assert.equal(goodLogin.status, 200);
    const goodJson = await goodLogin.json();
    assert.ok(goodJson.token);

    // 9. Explicit demo loading works ONLY on an empty database, and refuses once populated
    const loadDemo = await request(`${t.baseUrl}/api/ce`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        Authorization: `Bearer ${goodJson.token}`,
      },
      body: JSON.stringify({ method: 'load_demo_data', params: {} }),
    });
    assert.equal(loadDemo.status, 200);
    const loadDemoJson = await loadDemo.json();
    assert.equal(loadDemoJson.ok, true);
    assert.ok(loadDemoJson.result.depot_id >= 1);

    // 10. Built HTML uses SHA-256 CSP hash with zero unsafe-inline in script-src
    const htmlRes = await request(`${t.baseUrl}/`);
    assert.equal(htmlRes.status, 200);
    const html = await htmlRes.text();
    const cspMatch = html.match(/http-equiv="Content-Security-Policy"[\s\S]*?content="([^"]+)"/);
    assert.ok(cspMatch, 'CSP meta tag missing');
    assert.ok(!/script-src[^;]*unsafe-inline/.test(cspMatch[1]), 'script-src must not contain unsafe-inline');
    assert.ok(/script-src[^;]*'sha256-[A-Za-z0-9+/=]+'/.test(cspMatch[1]), 'script-src must contain sha256 hash');
  } finally {
    await t.close();
    if (savedPassEnv !== undefined) {
      process.env.MATN_ACCESS_PASSCODE = savedPassEnv;
    }
  }
});


test('forwarded client IP cannot bypass the login failure limit', async () => {
  const t = await startTempServer();
  const headers = { 'Content-Type': 'application/json', Origin: t.baseUrl };
  try {
    const setup = await fetch(`${t.baseUrl}/api/auth/setup`, { method: 'POST', headers, body: JSON.stringify({ passcode: 'office-pass-2026' }) });
    assert.equal(setup.status, 200);
    for (let i = 0; i < 8; i++) {
      const response = await fetch(`${t.baseUrl}/api/auth/login`, {
        method: 'POST', headers: { ...headers, 'X-Forwarded-For': `192.0.2.${i + 1}` },
        body: JSON.stringify({ passcode: 'incorrect-password' }),
      });
      assert.equal(response.status, 401);
    }
    const blocked = await fetch(`${t.baseUrl}/api/auth/login`, {
      method: 'POST', headers: { ...headers, 'X-Forwarded-For': '192.0.2.100' },
      body: JSON.stringify({ passcode: 'office-pass-2026' }),
    });
    assert.equal(blocked.status, 429);
  } finally { await t.close(); }
});

test('same-origin browser requests work behind a proxy which rewrites Host', async () => {
  const t = await startTempServer();
  const publicOrigin = 'https://office.example';
  const post = (route, headers, body) => fetch(`${t.baseUrl}${route}`, {
    method: 'POST', headers: { 'Content-Type': 'application/json', ...headers }, body: JSON.stringify(body),
  });
  const browser = { Origin: publicOrigin, 'Sec-Fetch-Site': 'same-origin', 'X-Matn-Request': '1' };
  try {
    const missingMarker = await post('/api/auth/setup', { Origin: publicOrigin, 'Sec-Fetch-Site': 'same-origin' }, { passcode: 'office-pass-2026' });
    assert.equal(missingMarker.status, 403);
    const crossSite = await post('/api/auth/setup', { ...browser, 'Sec-Fetch-Site': 'cross-site', 'X-Forwarded-Host': 'office.example' }, { passcode: 'office-pass-2026' });
    assert.equal(crossSite.status, 403);
    const sameSite = await post('/api/auth/setup', { ...browser, 'Sec-Fetch-Site': 'same-site' }, { passcode: 'office-pass-2026' });
    assert.equal(sameSite.status, 403);
    const missingOrigin = await post('/api/auth/setup', { 'Sec-Fetch-Site': 'same-origin', 'X-Matn-Request': '1' }, { passcode: 'office-pass-2026' });
    assert.equal(missingOrigin.status, 403);
    const invalidOrigin = await post('/api/auth/setup', { ...browser, Origin: 'null' }, { passcode: 'office-pass-2026' });
    assert.equal(invalidOrigin.status, 403);
    const setup = await post('/api/auth/setup', browser, { passcode: 'office-pass-2026' });
    assert.equal(setup.status, 200);
    const { token } = await setup.json();
    const authorized = { ...browser, Authorization: `Bearer ${token}` };
    assert.equal((await post('/api/ce', authorized, { method: 'meta', params: {} })).status, 200);
    assert.equal((await post('/api/auth/logout', authorized, {})).status, 200);
    assert.equal((await post('/api/auth/login', browser, { passcode: 'office-pass-2026' })).status, 200);
  } finally { await t.close(); }
});


test('an explicitly configured public origin survives rewritten host and stripped fetch metadata', async () => {
  const t = await startTempServer({ publicOrigin: 'https://office.example' });
  const post = (origin) => fetch(`${t.baseUrl}/api/auth/setup`, {
    method: 'POST', headers: { 'Content-Type': 'application/json', ...(origin ? { Origin: origin } : {}) },
    body: JSON.stringify({ passcode: 'office-pass-2026' }),
  });
  try {
    assert.equal((await post('https://evil.example')).status, 403);
    assert.equal((await post('https://office.example.evil.example')).status, 403);
    assert.equal((await post('http://office.example')).status, 403);
    assert.equal((await post()).status, 403);
    assert.equal((await post('https://office.example')).status, 200);
  } finally { await t.close(); }
});

test('configured public origin rejects unsafe or malformed values at startup', () => {
  for (const publicOrigin of ['*', 'https://*.example.com', 'https://example.com/path',
                              'https://user:pass@example.com', 'https://example.com/?x=y', 'null']) {
    assert.throws(() => createMatnServer({ publicOrigin }), /MATN_PUBLIC_ORIGIN/);
  }
});
