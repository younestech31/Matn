const assert = require('node:assert/strict');
const fs = require('node:fs');
const test = require('node:test');
const vm = require('node:vm');

function loadBridge(channelObjects) {
  const context = {
    clearTimeout() {},
    setTimeout(fn) {
      queueMicrotask(fn);
      return 1;
    },
  };
  context.globalThis = context;
  context.qt = { webChannelTransport: {} };
  context.QWebChannel = function (_transport, ready) {
    ready({ objects: channelObjects });
  };
  vm.runInNewContext(
    fs.readFileSync('web/js/bridge.js', 'utf8'),
    context,
    { filename: 'bridge.js' },
  );
  return context.CE;
}

test('QWebChannel async result is recovered through the polling callback', async () => {
  const result = JSON.stringify({
    ok: true,
    api_version: '1.0',
    result: { contract: { api_version: '1.0' } },
  });
  const bridge = loadBridge({
    ceBridge: {
      responseReady: { connect() {} },
      invokeAsync() {},
      pollAsyncResponse(_requestId, callback) {
        callback(result);
      },
    },
  });

  const meta = await bridge.call('meta', {});
  assert.equal(meta.contract.api_version, '1.0');
});

test('QWebChannel synchronous fallback uses the slot result callback', async () => {
  const result = JSON.stringify({
    ok: true,
    api_version: '1.0',
    result: { contract: { api_version: '1.0' } },
  });
  const bridge = loadBridge({
    ceBridge: {
      invoke(_payload, callback) {
        callback(result);
      },
    },
  });

  const meta = await bridge.call('meta', {});
  assert.equal(meta.contract.api_version, '1.0');
});
