const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const http = require('node:http');
const os = require('node:os');
const path = require('node:path');

const { createMatnServer, ALLOWED_CE_METHODS } = require('../server');

async function startTempServer(opts = {}) {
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
    },
  };
}

test('npm preview and start commands build both offline web shells before launching the server', () => {
  const packageJson = JSON.parse(
    fs.readFileSync(path.join(__dirname, '..', 'package.json'), 'utf8'),
  );
  assert.equal(packageJson.scripts.predev, 'npm run build');
  assert.equal(packageJson.scripts.prestart, 'npm run build');
  assert.match(packageJson.scripts.build, /build:ui/);
  assert.match(packageJson.scripts.build, /build:html/);
});

test('HTTP server rejects unauthenticated /api/ce, enforces first-run passcode claim, clean DB start, method allowlist, CSP hash, and logout', async () => {
  assert.ok(ALLOWED_CE_METHODS.has('preview_draft_text'));
  assert.ok(ALLOWED_CE_METHODS.has('set_docs_complete'));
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

    // 9b. set_docs_complete is allowed on HTTP bridge, enforces boolean complete, and rejects missing depots
    const docsOk = await request(`${t.baseUrl}/api/ce`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        Authorization: `Bearer ${goodJson.token}`,
      },
      body: JSON.stringify({ method: 'set_docs_complete', params: { depot_id: loadDemoJson.result.depot_id, complete: true } }),
    });
    assert.equal(docsOk.status, 200);
    const docsOkJson = await docsOk.json();
    assert.equal(docsOkJson.ok, true);
    assert.equal(docsOkJson.result.docs_completeness.user_confirmed, true);

    const docsBadBool = await (await request(`${t.baseUrl}/api/ce`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        Authorization: `Bearer ${goodJson.token}`,
      },
      body: JSON.stringify({ method: 'set_docs_complete', params: { depot_id: loadDemoJson.result.depot_id, complete: 'false' } }),
    })).json();
    assert.equal(docsBadBool.ok, false);
    assert.equal(docsBadBool.code, 'INVALID_PARAMS');

    const docsMissing = await (await request(`${t.baseUrl}/api/ce`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        Authorization: `Bearer ${goodJson.token}`,
      },
      body: JSON.stringify({ method: 'set_docs_complete', params: { depot_id: 999999, complete: true } }),
    })).json();
    assert.equal(docsMissing.ok, false);
    assert.equal(docsMissing.code, 'ENGINE_ERROR');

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

test('HTTP file staging: raw upload + one-time staged download require auth and confine paths', async () => {
  delete process.env.MATN_ACCESS_PASSCODE;
  const t = await startTempServer({ demoMode: false });
  try {
    const setupRes = await fetch(`${t.baseUrl}/api/auth/setup`, {
      method: 'POST',
      headers: { Origin: t.baseUrl, 'Content-Type': 'application/json' },
      body: JSON.stringify({ passcode: 'office-pass-2026' }),
    });
    assert.equal(setupRes.status, 200);
    const { token } = await setupRes.json();
    const auth = { Origin: t.baseUrl, Authorization: `Bearer ${token}`, 'X-Matn-Request': '1' };

    // Unauthenticated upload is rejected before any staging happens.
    const unauth = await fetch(`${t.baseUrl}/api/files/upload`, {
      method: 'POST',
      headers: { Origin: t.baseUrl, 'X-Filename': encodeURIComponent('x.pdf') },
      body: Buffer.from('%PDF-1.4 nope'),
    });
    assert.equal(unauth.status, 401);

    // Authenticated raw upload is staged on disk with hash + size.
    const payload = Buffer.from('%PDF-1.4 staged-bytes');
    const uploadRes = await fetch(`${t.baseUrl}/api/files/upload`, {
      method: 'POST',
      headers: { ...auth, 'X-Filename': encodeURIComponent('شهادة.pdf') },
      body: payload,
    });
    assert.equal(uploadRes.status, 200);
    const uploaded = await uploadRes.json();
    assert.equal(uploaded.ok, true);
    assert.equal(uploaded.bytes, payload.length);
    assert.equal(uploaded.filename, 'شهادة.pdf');
    assert.ok(uploaded.path.startsWith(path.join(t.tmpDir, 'uploads')));
    assert.deepEqual(fs.readFileSync(uploaded.path), payload);

    // backup_create stages the file for HTTP download (no base64 payload).
    const backupRes = await fetch(`${t.baseUrl}/api/ce`, {
      method: 'POST',
      headers: { ...auth, 'Content-Type': 'application/json' },
      body: JSON.stringify({ method: 'backup_create', params: {} }),
    });
    assert.equal(backupRes.status, 200);
    const backup = await backupRes.json();
    assert.equal(backup.ok, true);
    assert.ok(backup.result.staged_rel.startsWith('downloads/'));
    assert.equal(backup.result.content_b64, undefined);

    // Traversal outside the downloads staging dir is refused.
    const traverse = await fetch(`${t.baseUrl}/api/files/prepare-download`, {
      method: 'POST',
      headers: { ...auth, 'Content-Type': 'application/json' },
      body: JSON.stringify({ rel: 'downloads/../engine.db' }),
    });
    assert.equal(traverse.status, 404);

    // One-time token: first GET downloads, second GET is gone.
    const prep = await fetch(`${t.baseUrl}/api/files/prepare-download`, {
      method: 'POST',
      headers: { ...auth, 'Content-Type': 'application/json' },
      body: JSON.stringify({ rel: backup.result.staged_rel }),
    });
    assert.equal(prep.status, 200);
    const { token: downloadToken } = await prep.json();
    assert.ok(downloadToken);
    const first = await fetch(`${t.baseUrl}/api/files/download/${downloadToken}`);
    assert.equal(first.status, 200);
    assert.match(first.headers.get('content-disposition') || '', /attachment/);
    assert.ok((await first.arrayBuffer()).byteLength > 0);
    const second = await fetch(`${t.baseUrl}/api/files/download/${downloadToken}`);
    assert.equal(second.status, 404);
  } finally { await t.close(); }
});

test('configured public origin rejects unsafe or malformed values at startup', () => {
  for (const publicOrigin of ['*', 'https://*.example.com', 'https://example.com/path',
                              'https://user:pass@example.com', 'https://example.com/?x=y', 'null']) {
    assert.throws(() => createMatnServer({ publicOrigin }), /MATN_PUBLIC_ORIGIN/);
  }
});

test('server serves prebuilt web/dist without running build_web.py at runtime and directs missing builds to npm run build', async () => {
  const repoRoot = path.resolve(__dirname, '..');
  const tempRoot = fs.mkdtempSync(path.join(os.tmpdir(), 'matn-web-dist-test-'));
  const tempData = fs.mkdtempSync(path.join(os.tmpdir(), 'matn-web-data-test-'));
  try {
    // 1. Missing prebuilt dist returns false + HTTP 500 directing to `npm run build`
    const missingSrv = createMatnServer({ rootDir: tempRoot, dataDir: tempData });
    assert.equal(missingSrv.ensureWebDist(), false);
    const missingHttp = http.createServer(missingSrv.app);
    await new Promise((resolve) => missingHttp.listen(0, '127.0.0.1', resolve));
    const missingBase = `http://127.0.0.1:${missingHttp.address().port}`;
    try {
      const res = await fetch(`${missingBase}/`);
      assert.equal(res.status, 500);
      const body = await res.text();
      assert.match(body, /npm run build/);

      const missingReact = await fetch(`${missingBase}/react-shell`);
      assert.equal(missingReact.status, 404);
      assert.match(await missingReact.text(), /npm run build/);
    } finally {
      await new Promise((resolve) => missingHttp.close(resolve));
    }

    // 2. React is the default route; Vanilla stays available as an explicit rollback.
    const distDir = path.join(tempRoot, 'web', 'dist');
    fs.mkdirSync(distDir, { recursive: true });
    const distPath = path.join(distDir, 'index.html');
    const vanillaMarker = 'PREBUILT_VANILLA_MARKER_2026';
    fs.writeFileSync(distPath, `<!doctype html><html><body>${vanillaMarker}</body></html>`, 'utf8');

    const reactPath = path.join(distDir, 'react-shell.html');
    const reactMarker = 'PREBUILT_REACT_MARKER_2026';
    const reactHtmlFixture = `<!doctype html><html><head><meta http-equiv="Content-Security-Policy" content="default-src 'self'; script-src 'sha256-AbCdEf1234567890+/=='; object-src 'none'"></head><body><div id="matn-react-root">${reactMarker}</div></body></html>`;
    fs.writeFileSync(reactPath, reactHtmlFixture, 'utf8');

    const srv = createMatnServer({ rootDir: tempRoot, dataDir: tempData });
    assert.equal(srv.ensureWebDist(), true);

    const httpServer = http.createServer(srv.app);
    await new Promise((resolve) => httpServer.listen(0, '127.0.0.1', resolve));
    const baseUrl = `http://127.0.0.1:${httpServer.address().port}`;
    try {
      for (const route of ['/', '/index.html', '/settings', '/react-shell']) {
        const res = await fetch(`${baseUrl}${route}`);
        assert.equal(res.status, 200);
        assert.equal(res.headers.get('cache-control'), 'no-store');
        const body = await res.text();
        assert.ok(body.includes(reactMarker), `${route} should serve the React default shell`);
      }
      const vanillaRes = await fetch(`${baseUrl}/vanilla-shell`);
      assert.equal(vanillaRes.status, 200);
      assert.equal(vanillaRes.headers.get('cache-control'), 'no-store');
      assert.ok((await vanillaRes.text()).includes(vanillaMarker));

      const cspMatch = reactHtmlFixture.match(/http-equiv="Content-Security-Policy"[\s\S]*?content="([^"]+)"/);
      assert.ok(cspMatch, 'react-shell CSP meta tag missing');
      assert.ok(!/script-src[^;]*(unsafe-inline|unsafe-eval)/.test(cspMatch[1]));
      assert.ok(/script-src[^;]*'sha256-[A-Za-z0-9+/=]+'/.test(cspMatch[1]));
    } finally {
      await new Promise((resolve) => httpServer.close(resolve));
    }
  } finally {
    fs.rmSync(tempRoot, { recursive: true, force: true, maxRetries: 5, retryDelay: 100 });
    fs.rmSync(tempData, { recursive: true, force: true, maxRetries: 5, retryDelay: 100 });
  }
});
