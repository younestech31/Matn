import express from 'express';
import path from 'path';
import { fileURLToPath } from 'url';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);

const app = express();
const port = process.env.PORT || 3000;

app.use(express.static(__dirname));

app.get('*', (req, res) => {
  res.sendFile(path.join(__dirname, 'Matn-Editor.html'));
});

app.listen(port, '0.0.0.0', () => {
  console.log(`Matn server running on http://0.0.0.0:${port}`);
});
