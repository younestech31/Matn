const express = require('express');
const path = require('path');

const app = express();
const port = process.env.PORT || 3000;

app.use(express.static(__dirname));

app.get('*', (req, res) => {
  res.sendFile(path.join(__dirname, 'Matn-Editor.html'));
});

app.listen(port, '0.0.0.0', () => {
  console.log(`Matn server running on http://0.0.0.0:${port}`);
});
