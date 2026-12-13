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

app.use(express.static(__dirname));
app.use(express.static(rootDir));

app.get('*', (req, res) => {
  const target = fs.existsSync(localHtml) ? localHtml : fallbackHtml;
  if (!fs.existsSync(target)) {
    res.status(404).send('Matn-Editor.html not found. Run python3 build.py first.');
    return;
  }
  res.sendFile(target);
});

app.listen(port, '0.0.0.0', () => {
  console.log(`Matn server running on http://0.0.0.0:${port}`);
});
