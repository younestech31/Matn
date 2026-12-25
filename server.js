/**
 * Optional local HTTP preview & integration bridge for Matn.
 *
 * The official desktop installation runs contract-engine/apps/desktop/web_main.py
 * over local QWebChannel and does NOT require or bundle Node.js or this HTTP server.
 */
const crypto = require('crypto');
const express = require('express');
const fs = require('fs');
const os = require('os');
const path = require('path');
const readline = require('readline');
const { spawn } = require('child_process');

const ALLOWED_CE_METHODS = new Set(require('./server/ce_methods.json'));

const BLOCKED_PREFIXES = [
  '/service',
  '/server',
  '/tests',
  '/app',
  '/public',
  '/contract-engine',
  '/data',
];
const BLOCKED_EXT = /\.(py|sql|sqlite|db|env|lock|ya?ml|js|ts|json|csv|md|txt|sh|docx)$/i;

function timingSafeTextEqual(a, b) {
  const ha = crypto.createHash('sha256').update(String(a), 'utf8').digest();
  const hb = crypto.createHash('sha256').update(String(b), 'utf8').digest();
  return crypto.timingSafeEqual(ha, hb);
}

function hashPasscode(passcode, saltHex) {
  const salt = saltHex ? Buffer.from(saltHex, 'hex') : crypto.randomBytes(16);
  const derived = crypto.scryptSync(String(passcode), salt, 64, { N: 16384, r: 8, p: 1 });
  return { salt: salt.toString('hex'), hash: derived.toString('hex') };
}

function verifyScryptRecord(passcode, record) {
  if (!record || typeof record.salt !== 'string' || typeof record.hash !== 'string') return false;
  const { hash } = hashPasscode(passcode, record.salt);
  const expected = Buffer.from(record.hash, 'hex');
  const actual = Buffer.from(hash, 'hex');
  return expected.length === actual.length && crypto.timingSafeEqual(expected, actual);
}

function createMatnServer(options = {}) {
  const rootDir = options.rootDir || __dirname;
  const vanillaShellPath = options.webDistPath || path.join(rootDir, 'web', 'dist', 'index.html');
  const reactShellPath = options.reactShellPath || path.join(path.dirname(vanillaShellPath), 'react-shell.html');
  const bridgeScript = path.join(rootDir, 'server', 'ce_bridge.py');
  const dataDir = options.dataDir || process.env.CE_DATA_DIR || path.join(rootDir, 'data', 'ce');
  const workingCopiesDir = options.workingCopiesDir || path.join(os.homedir(), 'Documents', 'Matn', 'نسخ العمل');
  const accessFilePath = path.join(dataDir, '.access.json');
  const demoMode = options.demoMode != null
    ? Boolean(options.demoMode)
    : ['1', 'true', 'yes'].includes(String(process.env.MATN_DEMO_MODE || '0').trim().toLowerCase());

  // Explicit public origin for reverse proxies which do not preserve Host or
  // Fetch Metadata. A single exact origin is accepted; never trust forwarded headers.
  const configuredOrigin = String(options.publicOrigin ?? process.env.MATN_PUBLIC_ORIGIN ?? '').trim();
  let publicOrigin = '';
  if (configuredOrigin) {
    try {
      const parsed = new URL(configuredOrigin);
      if (!['http:', 'https:'].includes(parsed.protocol) || parsed.username || parsed.password ||
          parsed.hostname.includes('*') || parsed.pathname !== '/' || parsed.search || parsed.hash || parsed.origin === 'null') {
        throw new Error('invalid origin');
      }
      publicOrigin = parsed.origin;
    } catch (_err) {
      throw new Error('MATN_PUBLIC_ORIGIN must be one exact HTTP(S) origin without a path, query, credentials or wildcard');
    }
  }

  const sessionSecret = process.env.MATN_SESSION_SECRET
    ? Buffer.from(process.env.MATN_SESSION_SECRET, 'utf8')
    : crypto.randomBytes(32);

  const sessions = new Map(); // tokenHash -> { createdAt, expiresAt }
  const downloadTokens = new Map(); // one-time token -> { absPath, expiresAt }
  const MAX_UPLOAD_BYTES = 64 * 1024 * 1024; // mirror of ce_bridge.MAX_FILE_BYTES
  const authFailures = new Map(); // ip -> { count, resetAt }
  const SESSION_TTL_MS = 12 * 60 * 60 * 1000;

  function defaultWebShellPath() {
    return fs.existsSync(reactShellPath) ? reactShellPath : vanillaShellPath;
  }

  function ensureWebDist() {
    const selectedShell = defaultWebShellPath();
    if (fs.existsSync(selectedShell)) {
      return true;
    }
    console.error(
      `Missing prebuilt web bundle: ${selectedShell}. Start with "npm start" or "npm run dev" (both build React and Vanilla bundles first), or run "npm run build" before invoking server.js directly.`,
    );
    return false;
  }

  function getEnvPasscode() {
    return typeof process.env.MATN_ACCESS_PASSCODE === 'string'
      ? process.env.MATN_ACCESS_PASSCODE.trim()
      : '';
  }

  function readClaimedAccess() {
    if (!fs.existsSync(accessFilePath)) return null;
    try {
      const parsed = JSON.parse(fs.readFileSync(accessFilePath, 'utf8'));
      if (parsed && parsed.scheme === 'scrypt-v1' && parsed.salt && parsed.hash) {
        return parsed;
      }
      return null;
    } catch (_err) {
      return null;
    }
  }

  function authState() {
    const envPass = getEnvPasscode();
    const claimed = readClaimedAccess();
    return {
      envConfigured: envPass.length > 0,
      claimed: claimed !== null,
      needsSetup: envPass.length === 0 && claimed === null,
    };
  }

  function signSessionToken() {
    const rawId = crypto.randomBytes(24).toString('base64url');
    const sig = crypto.createHmac('sha256', sessionSecret).update(rawId).digest('base64url');
    const token = `${rawId}.${sig}`;
    const tokenHash = crypto.createHash('sha256').update(token).digest('hex');
    const now = Date.now();
    sessions.set(tokenHash, { createdAt: now, expiresAt: now + SESSION_TTL_MS });
    return token;
  }

  function extractBearer(req) {
    const auth = req.get('authorization') || '';
    if (!auth.startsWith('Bearer ')) return '';
    return auth.slice(7).trim();
  }

  function verifyBearerToken(token) {
    if (!token || !token.includes('.')) return false;
    const [rawId, sig] = token.split('.');
    if (!rawId || !sig) return false;
    const expectedSig = crypto.createHmac('sha256', sessionSecret).update(rawId).digest('base64url');
    if (!timingSafeTextEqual(sig, expectedSig)) return false;
    const tokenHash = crypto.createHash('sha256').update(token).digest('hex');
    const rec = sessions.get(tokenHash);
    if (!rec) return false;
    if (Date.now() > rec.expiresAt) {
      sessions.delete(tokenHash);
      return false;
    }
    return true;
  }

  function revokeBearerToken(token) {
    if (!token) return;
    const tokenHash = crypto.createHash('sha256').update(token).digest('hex');
    sessions.delete(tokenHash);
  }

  function checkRateLimit(req) {
    const key = req.socket.remoteAddress || 'local';
    const now = Date.now();
    const entry = authFailures.get(key);
    if (!entry || now > entry.resetAt) return true;
    return entry.count < 8;
  }

  function recordAuthFailure(req) {
    const key = req.socket.remoteAddress || 'local';
    const now = Date.now();
    const entry = authFailures.get(key);
    if (!entry || now > entry.resetAt) {
      authFailures.set(key, { count: 1, resetAt: now + 5 * 60 * 1000 });
    } else {
      entry.count += 1;
    }
  }

  function clearAuthFailures(req) {
    authFailures.delete(req.socket.remoteAddress || 'local');
  }

  // Persistent Python bridge worker (stdio JSON-lines)
  let pyProc = null;
  let pyReady = null;
  let nextId = 1;
  const pending = new Map();

  function rejectAllPending(err) {
    for (const [, entry] of pending) entry.reject(err);
    pending.clear();
  }

  function startPythonBridge() {
    if (pyReady) return pyReady;
    pyReady = new Promise((resolve, reject) => {
      const bridgeArgs = [bridgeScript, '--data-dir', dataDir];
      if (demoMode) bridgeArgs.push('--demo');
      const proc = spawn('python3', bridgeArgs, {
        cwd: rootDir,
        stdio: ['pipe', 'pipe', 'pipe'],
      });
      pyProc = proc;
      let settled = false;

      const rl = readline.createInterface({ input: proc.stdout });
      rl.on('line', (line) => {
        let msg;
        try {
          msg = JSON.parse(line);
        } catch (_err) {
          return;
        }
        if (!settled && msg && msg.ready) {
          settled = true;
          resolve();
          return;
        }
        const entry = pending.get(msg.id);
        if (entry) {
          pending.delete(msg.id);
          entry.resolve(msg);
        }
      });

      proc.stderr.on('data', (chunk) => {
        process.stderr.write(`[ce-bridge] ${chunk}`);
      });

      proc.on('exit', (code) => {
        const err = new Error(`توقف محرك Python (code ${code})`);
        if (!settled) {
          settled = true;
          reject(err);
        }
        rejectAllPending(err);
        pyProc = null;
        pyReady = null;
      });
    });
    return pyReady;
  }

  async function callEngine(method, params) {
    await startPythonBridge();
    return new Promise((resolve, reject) => {
      const id = nextId++;
      const timer = setTimeout(() => {
        pending.delete(id);
        reject(new Error('انتهت مهلة الاستجابة من محرك Python'));
      }, 30000);
      pending.set(id, {
        resolve: (msg) => {
          clearTimeout(timer);
          resolve(msg);
        },
        reject: (err) => {
          clearTimeout(timer);
          reject(err);
        },
      });
      pyProc.stdin.write(JSON.stringify({ id, method, params: params || {} }) + '\n');
    });
  }

  function closeBridge() {
    if (!pyProc) return Promise.resolve();
    const proc = pyProc;
    pyProc = null;
    pyReady = null;
    // Windows: التامين غير فوري — يجب انتظار خروج العملية قبل حذف ملفاتها
    // (قفل SQLite يمنع rmSync على ويندوز). الحلقة تُغلق عند 'exit' أو بمهلة أمان.
    return new Promise((resolve) => {
      let settled = false;
      const finish = () => {
        if (settled) return;
        settled = true;
        clearTimeout(killGuard);
        clearTimeout(safetyGuard);
        resolve();
      };
      const killGuard = setTimeout(() => {
        // A healthy bridge exits when stdin reaches EOF. Force-kill only if it
        // cannot complete graceful Engine/SQLite cleanup within the deadline.
        if (proc.exitCode === null && !proc.killed) proc.kill();
      }, 10000);
      const safetyGuard = setTimeout(finish, 15000);
      proc.once('exit', finish);
      if (proc.stdin && !proc.stdin.destroyed && proc.exitCode === null) {
        proc.stdin.once('error', () => {
          if (proc.exitCode === null && !proc.killed) proc.kill();
        });
        proc.stdin.end();
      } else if (proc.exitCode === null && !proc.killed) {
        proc.kill();
      }
    });
  }

  const app = express();
  app.disable('x-powered-by');
  // Never trust client-supplied proxy headers for authentication or origin checks.
  app.set('trust proxy', false);

  // Security headers (no wildcard CORS)
  app.use((req, res, next) => {
    res.setHeader('X-Content-Type-Options', 'nosniff');
    res.setHeader('Referrer-Policy', 'no-referrer');
    res.setHeader('Cross-Origin-Resource-Policy', 'same-origin');
    next();
  });

  app.use(express.json({ limit: '15mb' }));

  // Same-origin enforcement for API POST requests
  function verifySameOrigin(req, res, next) {
    const origin = req.get('origin');
    try {
      if (!origin) throw new Error('missing origin');
      const parsed = new URL(origin);
      const host = (req.get('host') || '').trim().toLowerCase();
      if (!['http:', 'https:'].includes(parsed.protocol) || parsed.origin !== origin || !host) {
        throw new Error('invalid origin');
      }
      const hostMatches = parsed.host.toLowerCase() === host;
      // A reverse proxy may replace Host. Browsers control Sec-Fetch-Site and
      // forbid cross-origin scripts from setting it. The custom header prevents
      // ordinary forms from using this fallback. Never trust X-Forwarded-Host.
      const proxiedSameOriginBrowser = req.get('sec-fetch-site') === 'same-origin' &&
        req.get('x-matn-request') === '1';
      const configuredOriginMatches = publicOrigin && parsed.origin === publicOrigin;
      if (!hostMatches && !proxiedSameOriginBrowser && !configuredOriginMatches) {
        throw new Error('origin mismatch');
      }
    } catch (_err) {
      res.status(403).json({ ok: false, error: 'مصدر الطلب مفقود أو غير مصرّح به' });
      return;
    }
    next();
  }

  // Auth routes (single-machine local office unlock / first-run passcode setup)
  app.get('/api/auth/status', (req, res) => {
    const st = authState();
    const token = extractBearer(req);
    res.setHeader('Cache-Control', 'no-store');
    res.json({
      ok: true,
      required: true,
      envConfigured: st.envConfigured,
      claimed: st.claimed,
      needsSetup: st.needsSetup,
      authenticated: verifyBearerToken(token),
    });
  });

  app.post('/api/auth/setup', verifySameOrigin, (req, res) => {
    if (!checkRateLimit(req)) {
      res.status(429).json({ ok: false, error: 'محاولات متكررة كثيرة — انتظر قليلًا' });
      return;
    }
    const st = authState();
    if (!st.needsSetup) {
      res.status(409).json({ ok: false, error: 'تم إعداد كلمة مرور المكتب مسبقًا' });
      return;
    }
    const passcode = req.body && typeof req.body.passcode === 'string' ? req.body.passcode : '';
    if (passcode.length < 12 || passcode.length > 128) {
      res.status(400).json({ ok: false, error: 'يجب أن تتكون كلمة المرور من 12 إلى 128 محرفًا' });
      return;
    }
    try {
      fs.mkdirSync(dataDir, { recursive: true });
      const { salt, hash } = hashPasscode(passcode);
      const record = {
        scheme: 'scrypt-v1',
        salt,
        hash,
        createdAt: new Date().toISOString(),
      };
      fs.writeFileSync(accessFilePath, JSON.stringify(record, null, 2), { flag: 'wx', mode: 0o600 });
      clearAuthFailures(req);
      const token = signSessionToken();
      res.json({ ok: true, token });
    } catch (err) {
      if (err && err.code === 'EEXIST') {
        res.status(409).json({ ok: false, error: 'تم إعداد كلمة مرور المكتب مسبقًا' });
        return;
      }
      res.status(500).json({ ok: false, error: 'تعذّر حفظ إعدادات الأمان المحلية' });
    }
  });

  app.post('/api/auth/login', verifySameOrigin, (req, res) => {
    if (!checkRateLimit(req)) {
      res.status(429).json({ ok: false, error: 'تم حظر المحاولات مؤقتًا لكثرة الأخطاء — انتظر 5 دقائق' });
      return;
    }
    const st = authState();
    if (st.needsSetup) {
      res.status(409).json({ ok: false, error: 'لم تُعد كلمة مرور محلية بعد — أنشئها أولًا', needsSetup: true });
      return;
    }
    const passcode = req.body && typeof req.body.passcode === 'string' ? req.body.passcode : '';
    if (!passcode) {
      res.status(400).json({ ok: false, error: 'أدخل كلمة المرور' });
      return;
    }
    const envPass = getEnvPasscode();
    let valid = false;
    if (envPass) {
      valid = timingSafeTextEqual(passcode, envPass);
    } else {
      const record = readClaimedAccess();
      valid = verifyScryptRecord(passcode, record);
    }
    if (!valid) {
      recordAuthFailure(req);
      res.status(401).json({ ok: false, error: 'كلمة المرور غير صحيحة' });
      return;
    }
    clearAuthFailures(req);
    const token = signSessionToken();
    res.json({ ok: true, token });
  });

  app.post('/api/auth/logout', verifySameOrigin, (req, res) => {
    revokeBearerToken(extractBearer(req));
    res.json({ ok: true });
  });

  // Protected RPC bridge (requires authenticated session + explicit method allowlist)
  app.post('/api/ce', verifySameOrigin, async (req, res) => {
    const token = extractBearer(req);
    if (!verifyBearerToken(token)) {
      res.status(401).json({ ok: false, error: 'الجلسة غير مفتوحة — أدخل كلمة المرور أولًا', authRequired: true });
      return;
    }
    const method = req.body && typeof req.body.method === 'string' ? req.body.method.trim() : '';
    const rawParams = req.body && req.body.params !== undefined ? req.body.params : {};
    if (
      !method ||
      !/^[a-z0-9_]+$/i.test(method) ||
      !ALLOWED_CE_METHODS.has(method)
    ) {
      res.status(403).json({ ok: false, error: `عملية غير مصرّح بها: ${method || '?'}` });
      return;
    }
    if (!rawParams || typeof rawParams !== 'object' || Array.isArray(rawParams)) {
      res.status(400).json({ ok: false, error: 'معاملات غير صالحة' });
      return;
    }
    try {
      const reply = await callEngine(method, rawParams);
      res.json(reply);
    } catch (err) {
      res.status(500).json({ ok: false, error: err.message || 'خطأ في الاتصال بمحرك Python' });
    }
  });

  // Path-based file staging for the HTTP transport (the desktop transport
  // uses native Qt dialogs + direct paths and never touches these routes).
  // JavaScript never reads file bytes: the browser streams the picked File
  // as the raw upload body; Python then reads the staged file by path, and
  // downloads are served from Python-staged files via one-time tokens.
  app.post('/api/files/upload', verifySameOrigin, (req, res) => {
    if (!verifyBearerToken(extractBearer(req))) {
      res.status(401).json({ ok: false, error: 'الجلسة غير مفتوحة — أدخل كلمة المرور أولًا', authRequired: true });
      return;
    }
    const uploadsDir = path.join(dataDir, 'uploads');
    fs.mkdirSync(uploadsDir, { recursive: true });
    let filename = 'upload.bin';
    try {
      filename = path.basename(decodeURIComponent(req.get('x-filename') || filename)) || filename;
    } catch (_err) { /* keep default name */ }
    const dest = path.join(uploadsDir, crypto.randomUUID());
    const hash = crypto.createHash('sha256');
    const ws = fs.createWriteStream(dest);
    let bytes = 0;
    let failed = false;
    const cleanup = () => { try { fs.rmSync(dest, { force: true }); } catch (_e) { /* ignore */ } };
    req.on('data', (chunk) => {
      if (failed) return;
      bytes += chunk.length;
      if (bytes > MAX_UPLOAD_BYTES) {
        failed = true;
        ws.destroy();
        cleanup();
        res.status(413).json({ ok: false, error: 'حجم الملف يتجاوز الحد الأقصى المسموح (64 MiB)' });
        req.destroy();
        return;
      }
      hash.update(chunk);
      ws.write(chunk);
    });
    req.on('end', () => {
      if (failed) return;
      ws.end(() => {
        res.setHeader('Cache-Control', 'no-store');
        res.json({ ok: true, path: dest, filename, bytes, sha256: hash.digest('hex') });
      });
    });
    req.on('error', () => {
      failed = true;
      ws.destroy();
      cleanup();
      if (!res.headersSent) res.status(400).json({ ok: false, error: 'تعذّر استلام الملف' });
    });
  });

  app.post('/api/files/prepare-download', verifySameOrigin, (req, res) => {
    if (!verifyBearerToken(extractBearer(req))) {
      res.status(401).json({ ok: false, error: 'الجلسة غير مفتوحة — أدخل كلمة المرور أولًا', authRequired: true });
      return;
    }
    const rel = req.body && typeof req.body.rel === 'string' ? req.body.rel : '';
    const downloadsDir = path.resolve(path.join(dataDir, 'downloads'));
    const absPath = path.resolve(path.join(dataDir, rel));
    if (!rel || (absPath !== downloadsDir && !absPath.startsWith(downloadsDir + path.sep))
      || !fs.existsSync(absPath) || !fs.statSync(absPath).isFile()) {
      res.status(404).json({ ok: false, error: 'الملف المرحّل غير موجود' });
      return;
    }
    const now = Date.now();
    for (const [token, entry] of downloadTokens) {
      if (entry.expiresAt < now) downloadTokens.delete(token);
    }
    const token = crypto.randomBytes(32).toString('base64url');
    downloadTokens.set(token, { absPath, expiresAt: now + 5 * 60 * 1000 });
    res.setHeader('Cache-Control', 'no-store');
    res.json({ ok: true, token });
  });

  app.get('/api/files/download/:token', (req, res) => {
    const entry = downloadTokens.get(req.params.token);
    if (!entry || entry.expiresAt < Date.now() || !fs.existsSync(entry.absPath)) {
      if (req.method === 'GET') downloadTokens.delete(req.params.token);
      res.status(404).type('text/plain').send('رابط التنزيل منتهٍ أو غير صالح');
      return;
    }
    if (req.method === 'GET') {
      downloadTokens.delete(req.params.token); // one-time, whatever happens next
    }
    res.setHeader('Cache-Control', 'no-store');
    res.download(entry.absPath, path.basename(entry.absPath));
  });

  // === [HTTP PREVIEW ONLY — NOT PART OF PRODUCTION DESKTOP (PySide6/QWebChannel)] ===
  // Lets browser preview users (including sandboxed iframes) list and explicitly
  // download working copies and staged exports using the same Bearer auth and
  // one-time download tokens, without exposing absolute paths or touching Qt/Python.
  const PREVIEW_EXPORT_EXT = /\.(docx|pdf|zip|ceb|json|csv|txt)$/i;
  const PREVIEW_EXPORT_MAX_ITEMS = 50;

  function resolvePreviewExportRoot(kind) {
    if (kind === 'working_copy') return path.resolve(workingCopiesDir);
    if (kind === 'staged_download') return path.resolve(path.join(dataDir, 'downloads'));
    return null;
  }

  function collectPreviewExports(kind, rootDirPath, out) {
    if (!rootDirPath || !fs.existsSync(rootDirPath)) return;
    let realRoot;
    try {
      realRoot = fs.realpathSync(rootDirPath);
    } catch (_err) {
      return;
    }
    function walk(currentDir, depth) {
      if (depth > 5 || out.length >= PREVIEW_EXPORT_MAX_ITEMS) return;
      let entries;
      try {
        entries = fs.readdirSync(currentDir, { withFileTypes: true });
      } catch (_err) {
        return;
      }
      for (const entry of entries) {
        if (out.length >= PREVIEW_EXPORT_MAX_ITEMS) return;
        if (!entry.name || entry.name.startsWith('.')) continue;
        const full = path.join(currentDir, entry.name);
        let realFull;
        try {
          realFull = fs.realpathSync(full);
        } catch (_err) {
          continue;
        }
        if (realFull !== realRoot && !realFull.startsWith(realRoot + path.sep)) continue;
        let stat;
        try {
          stat = fs.statSync(realFull);
        } catch (_err) {
          continue;
        }
        if (stat.isDirectory()) {
          walk(realFull, depth + 1);
        } else if (stat.isFile() && PREVIEW_EXPORT_EXT.test(entry.name)) {
          const rel = path.relative(realRoot, realFull).split(path.sep).join('/');
          out.push({
            id: `${kind}:${rel}`,
            kind,
            rel,
            filename: entry.name,
            size: stat.size,
            mtime: stat.mtime.toISOString(),
          });
        }
      }
    }
    walk(realRoot, 0);
  }

  // POST (not GET) because browsers omit the Origin header on same-origin GETs,
  // and verifySameOrigin enforces an exact Origin check for API RPC endpoints.
  app.post('/api/files/preview-exports', verifySameOrigin, (req, res) => {
    if (!verifyBearerToken(extractBearer(req))) {
      res.status(401).json({ ok: false, error: 'الجلسة غير مفتوحة — أدخل كلمة المرور أولًا', authRequired: true });
      return;
    }
    const items = [];
    collectPreviewExports('staged_download', resolvePreviewExportRoot('staged_download'), items);
    collectPreviewExports('working_copy', resolvePreviewExportRoot('working_copy'), items);
    items.sort((a, b) => (a.mtime < b.mtime ? 1 : -1));
    res.setHeader('Cache-Control', 'no-store');
    res.setHeader('X-Matn-Preview-Only', '1');
    res.json({ ok: true, previewOnly: true, items: items.slice(0, PREVIEW_EXPORT_MAX_ITEMS) });
  });

  app.post('/api/files/preview-exports/prepare', verifySameOrigin, (req, res) => {
    if (!verifyBearerToken(extractBearer(req))) {
      res.status(401).json({ ok: false, error: 'الجلسة غير مفتوحة — أدخل كلمة المرور أولًا', authRequired: true });
      return;
    }
    const kind = req.body && typeof req.body.kind === 'string' ? req.body.kind : '';
    const rel = req.body && typeof req.body.rel === 'string' ? req.body.rel : '';
    const rootDirPath = resolvePreviewExportRoot(kind);
    if (!rootDirPath || !rel || path.isAbsolute(rel) || rel.includes('\0') || rel.split(/[\\/]/).some((s) => s === '..' || s.startsWith('.'))) {
      res.status(400).json({ ok: false, error: 'طلب غير صالح' });
      return;
    }
    if (!fs.existsSync(rootDirPath)) {
      res.status(404).json({ ok: false, error: 'الملف غير موجود' });
      return;
    }
    let realRoot;
    let realTarget;
    try {
      realRoot = fs.realpathSync(rootDirPath);
      realTarget = fs.realpathSync(path.resolve(realRoot, rel));
    } catch (_err) {
      res.status(404).json({ ok: false, error: 'الملف غير موجود' });
      return;
    }
    if (realTarget === realRoot || !realTarget.startsWith(realRoot + path.sep) || !PREVIEW_EXPORT_EXT.test(realTarget)) {
      res.status(403).json({ ok: false, error: 'المسار خارج نطاق ملفات المعاينة' });
      return;
    }
    let stat;
    try {
      stat = fs.statSync(realTarget);
    } catch (_err) {
      res.status(404).json({ ok: false, error: 'الملف غير موجود' });
      return;
    }
    if (!stat.isFile()) {
      res.status(404).json({ ok: false, error: 'الملف غير موجود' });
      return;
    }
    const now = Date.now();
    for (const [token, entry] of downloadTokens) {
      if (entry.expiresAt < now) downloadTokens.delete(token);
    }
    const token = crypto.randomBytes(32).toString('base64url');
    downloadTokens.set(token, { absPath: realTarget, expiresAt: now + 5 * 60 * 1000 });
    res.setHeader('Cache-Control', 'no-store');
    res.setHeader('X-Matn-Preview-Only', '1');
    res.json({
      ok: true,
      previewOnly: true,
      token,
      filename: path.basename(realTarget),
      url: `/api/files/download/${encodeURIComponent(token)}`,
    });
  });
  // === [END HTTP PREVIEW ONLY] ===

  app.use((req, res, next) => {
    if (req.path === '/api/ce' || req.path.startsWith('/api/auth/') || req.path.startsWith('/api/files/')) return next();
    const cleanPath = decodeURIComponent(req.path || '/');
    if (
      cleanPath.includes('..') ||
      cleanPath.split('/').some((seg) => seg.startsWith('.')) ||
      BLOCKED_PREFIXES.some((p) => cleanPath === p || cleanPath.startsWith(p + '/')) ||
      BLOCKED_EXT.test(cleanPath)
    ) {
      res.status(403).type('text/plain').send('Forbidden');
      return;
    }
    next();
  });

  function serveWebDist(_req, res) {
    if (!ensureWebDist()) {
      res
        .status(500)
        .type('text/plain; charset=utf-8')
        .send('Missing prebuilt React and Vanilla web bundles. Start with "npm start" or "npm run dev" to build them automatically, or run "npm run build" before invoking server.js directly.');
      return;
    }
    res.setHeader('Cache-Control', 'no-store');
    res.sendFile(defaultWebShellPath());
  }

  function serveReactShell(_req, res) {
    if (!fs.existsSync(reactShellPath)) {
      res
        .status(404)
        .type('text/plain; charset=utf-8')
        .send('Missing prebuilt web/dist/react-shell.html. Start with "npm start" or "npm run dev", or run "npm run build" before invoking server.js directly.');
      return;
    }
    res.setHeader('Cache-Control', 'no-store');
    res.sendFile(reactShellPath);
  }

  function serveVanillaShell(_req, res) {
    if (!fs.existsSync(vanillaShellPath)) {
      res
        .status(404)
        .type('text/plain; charset=utf-8')
        .send('Missing prebuilt Vanilla fallback web/dist/index.html.');
      return;
    }
    res.setHeader('Cache-Control', 'no-store');
    res.sendFile(vanillaShellPath);
  }

  // React is the default browser/preview shell; Vanilla remains an explicit rollback route.
  app.get(['/', '/index.html'], serveWebDist);
  app.get(['/react-shell', '/react-shell.html'], serveReactShell);
  app.get(['/vanilla-shell', '/vanilla-shell.html'], serveVanillaShell);

  app.get('*', serveWebDist);

  return { app, ensureWebDist, startPythonBridge, closeBridge, dataDir };
}

if (require.main === module) {
  const port = Number(process.env.PORT || 3000);
  const host = process.env.HOST || '127.0.0.1';
  const srv = createMatnServer();
  if (!srv.ensureWebDist()) {
    console.error('Matn web UI bundle is missing; run "npm run build" first. HTTP UI routes will return 500.');
  }
  srv.startPythonBridge()
    .then(() => {
      console.log(`contract-engine bridge ready (data dir: ${srv.dataDir})`);
    })
    .catch((err) => {
      console.error('Failed to pre-warm Python bridge:', err.message);
    });

  const httpServer = srv.app.listen(port, host, () => {
    console.log(`Matn server running on http://${host}:${port}`);
  });

  let shutdownPromise = null;
  const shutdown = () => {
    if (shutdownPromise) return shutdownPromise;
    shutdownPromise = (async () => {
      const httpClosed = new Promise((resolve) => {
        httpServer.close(resolve);
        if (typeof httpServer.closeAllConnections === 'function') {
          httpServer.closeAllConnections();
        }
      });
      await Promise.all([srv.closeBridge(), httpClosed]);
    })().then(
      () => process.exit(0),
      (err) => {
        console.error('Matn shutdown failed:', err.message);
        process.exit(1);
      },
    );
    return shutdownPromise;
  };

  process.on('SIGINT', shutdown);
  process.on('SIGTERM', shutdown);
}

module.exports = { createMatnServer, ALLOWED_CE_METHODS };
