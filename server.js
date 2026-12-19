const express = require('express');
const fs = require('fs');
const path = require('path');
const readline = require('readline');
const { spawn, execFileSync } = require('child_process');

const app = express();
const port = process.env.PORT || 3000;

const webBuildScript = path.join(__dirname, 'web', 'build_web.py');
const webDistPath = path.join(__dirname, 'web', 'dist', 'index.html');
const legacyEditorPath = path.join(__dirname, 'Matn-Editor.html');
const bridgeScript = path.join(__dirname, 'server', 'ce_bridge.py');
const dataDir = process.env.CE_DATA_DIR || path.join(__dirname, 'data', 'ce');

function ensureWebDist() {
  if (fs.existsSync(webDistPath)) return true;
  try {
    const out = execFileSync('python3', [webBuildScript], {
      cwd: __dirname,
      encoding: 'utf8',
    });
    if (out && out.trim()) console.log(out.trim());
    return fs.existsSync(webDistPath);
  } catch (err) {
    console.error('Failed to build web/dist/index.html:', err.message);
    return false;
  }
}

const BLOCKED_PREFIXES = [
  '/service',
  '/server',
  '/tests',
  '/specs',
  '/handbook',
  '/record',
  '/app',
  '/src',
  '/public',
  '/contract-engine',
  '/data',
  '/matn-comparison',
];
const BLOCKED_EXT = /\.(py|sql|sqlite|db|env|lock|ya?ml|js|ts|json|csv|md|txt|sh|docx)$/i;

// ---------------------------------------------------------------------------
// Persistent Python bridge worker (stdio JSON-lines — zero extra Python deps)
// ---------------------------------------------------------------------------
let pyProc = null;
let pyReady = null;
let nextId = 1;
const pending = new Map();

function rejectAllPending(err) {
  for (const [, entry] of pending) {
    entry.reject(err);
  }
  pending.clear();
}

function startPythonBridge() {
  if (pyReady) return pyReady;
  pyReady = new Promise((resolve, reject) => {
    const proc = spawn('python3', [bridgeScript, '--data-dir', dataDir], {
      cwd: __dirname,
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

// ---------------------------------------------------------------------------
// Middleware & API routes
// ---------------------------------------------------------------------------
app.use(express.json({ limit: '15mb' }));

app.post('/api/ce', async (req, res) => {
  const method = req.body && typeof req.body.method === 'string' ? req.body.method.trim() : '';
  const params = req.body && req.body.params && typeof req.body.params === 'object' ? req.body.params : {};
  if (!method || !/^[a-z0-9_]+$/i.test(method)) {
    res.status(400).json({ ok: false, error: 'اسم عملية غير صالح' });
    return;
  }
  try {
    const reply = await callEngine(method, params);
    res.json(reply);
  } catch (err) {
    res.status(500).json({ ok: false, error: err.message || 'خطأ في الاتصال بمحرك Python' });
  }
});

app.use((req, res, next) => {
  if (req.path === '/api/ce') return next();
  const cleanPath = decodeURIComponent(req.path || '/');
  if (
    cleanPath.includes('..') ||
    cleanPath.split('/').some((seg) => seg.startsWith('.')) ||
    BLOCKED_PREFIXES.some((p) => cleanPath === p || cleanPath.startsWith(p + '/')) ||
    (cleanPath !== '/Matn-Editor.html' && BLOCKED_EXT.test(cleanPath))
  ) {
    res.status(403).type('text/plain').send('Forbidden');
    return;
  }
  next();
});

app.get(['/', '/index.html'], (req, res) => {
  if (!ensureWebDist()) {
    res.status(500).type('text/plain').send('Failed to build web/dist/index.html via python3 web/build_web.py.');
    return;
  }
  res.setHeader('Cache-Control', 'no-store');
  res.sendFile(webDistPath);
});

app.get(['/legacy', '/Matn-Editor.html'], (req, res) => {
  if (!fs.existsSync(legacyEditorPath)) {
    res.status(404).type('text/plain').send('Matn-Editor.html not found.');
    return;
  }
  res.setHeader('Cache-Control', 'no-store');
  res.sendFile(legacyEditorPath);
});

app.get('*', (req, res) => {
  if (!ensureWebDist()) {
    res.status(500).type('text/plain').send('Failed to build web/dist/index.html via python3 web/build_web.py.');
    return;
  }
  res.setHeader('Cache-Control', 'no-store');
  res.sendFile(webDistPath);
});

ensureWebDist();

startPythonBridge()
  .then(() => {
    console.log(`contract-engine bridge ready (data dir: ${dataDir})`);
  })
  .catch((err) => {
    console.error('Failed to pre-warm Python bridge:', err.message);
  });

app.listen(port, '0.0.0.0', () => {
  console.log(`Matn server running on http://0.0.0.0:${port}`);
});

process.on('SIGINT', () => {
  if (pyProc) pyProc.kill();
  process.exit(0);
});
process.on('SIGTERM', () => {
  if (pyProc) pyProc.kill();
  process.exit(0);
});
