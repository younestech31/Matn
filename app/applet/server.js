import express from 'express';
import fs from 'fs';
import path from 'path';
import { fileURLToPath } from 'url';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const rootDir = path.resolve(__dirname, '../..');
const localHtml = path.join(__dirname, 'Matn-Editor.html');
const fallbackHtml = path.join(rootDir, 'Matn-Editor.html');

const app = express();
const port = process.env.PORT || 3000;

const BLOCKED_PREFIXES = ['/service', '/tests', '/specs', '/handbook', '/record', '/app', '/src', '/public'];
const BLOCKED_EXT = /\.(py|sql|sqlite|db|env|lock|ya?ml|js|ts|json|csv|md|txt|sh)$/i;

app.use((req, res, next) => {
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

app.get('*', (req, res) => {
  const target = fs.existsSync(localHtml) ? localHtml : fallbackHtml;
  if (!fs.existsSync(target)) {
    res.status(404).type('text/plain').send('Matn-Editor.html not found. Run python3 build.py first.');
    return;
  }
  res.setHeader('Cache-Control', 'no-store');
  res.sendFile(target);
});

app.listen(port, '0.0.0.0', () => {
  console.log(`Matn server running on http://0.0.0.0:${port}`);
});
