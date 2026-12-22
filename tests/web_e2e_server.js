'use strict';

// Dedicated local runner for tests/test_web_e2e.py.
// Shutdown is requested over stdin so the Node parent can close its Python
// child cooperatively and wait for SQLite handles to be released on Windows.
const { createMatnServer } = require('../server');

const host = process.env.HOST || '127.0.0.1';
const port = Number(process.env.PORT || 3000);
const matn = createMatnServer();
matn.ensureWebDist();

const httpServer = matn.app.listen(port, host, () => {
  console.log(`Matn test server running on http://${host}:${port}`);
});

matn.startPythonBridge().catch((err) => {
  console.error('Failed to pre-warm Python bridge:', err.message);
});

let shutdownPromise = null;

function shutdown() {
  if (shutdownPromise) return shutdownPromise;
  shutdownPromise = (async () => {
    const httpClosed = new Promise((resolve) => {
      httpServer.close(resolve);
      if (typeof httpServer.closeAllConnections === 'function') {
        httpServer.closeAllConnections();
      }
    });
    await Promise.all([matn.closeBridge(), httpClosed]);
  })().then(
    () => process.exit(0),
    (err) => {
      console.error('Test server shutdown failed:', err.message);
      process.exit(1);
    },
  );
  return shutdownPromise;
}

let input = '';
process.stdin.setEncoding('utf8');
process.stdin.on('data', (chunk) => {
  input += chunk;
  if (input.includes('MATN_TEST_SHUTDOWN')) {
    void shutdown();
  }
});
