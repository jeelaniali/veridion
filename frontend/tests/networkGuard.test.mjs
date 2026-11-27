// Run with: npm test (node --test). Proves the Live Mirror guard refuses every network
// path while the camera is on and restores them afterwards.
import test from 'node:test';
import assert from 'node:assert/strict';
import { createNetworkGuard } from '../src/components/landing/networkGuard.js';

function fakeScope() {
  const sent = [];
  class XHR {
    open(method, url) {
      this.url = url;
    }
    send(body) {
      sent.push({ kind: 'xhr', url: this.url, body });
    }
  }
  return {
    sent,
    fetch: async (url, init) => {
      sent.push({ kind: 'fetch', url, body: init?.body });
      return { ok: true };
    },
    XMLHttpRequest: XHR,
    navigator: {
      sendBeacon: (url, body) => {
        sent.push({ kind: 'beacon', url, body });
        return true;
      },
    },
  };
}

test('blocks fetch, XHR and beacon while active, with nothing sent', async () => {
  const scope = fakeScope();
  const guard = createNetworkGuard(scope);
  guard.install();
  const frame = new Uint8Array([1, 2, 3]);

  await assert.rejects(scope.fetch('/api/upload', { method: 'POST', body: frame }));
  const xhr = new scope.XMLHttpRequest();
  xhr.open('POST', '/api/frames');
  assert.throws(() => xhr.send(frame));
  assert.equal(scope.navigator.sendBeacon('/api/beacon', frame), false);

  assert.equal(scope.sent.length, 0, 'no request reached the network layer');
  assert.deepEqual(
    guard.state.violations.map((v) => v.kind),
    ['fetch', 'xhr', 'beacon'],
  );
});

test('restores the original network functions on uninstall', async () => {
  const scope = fakeScope();
  const original = scope.fetch;
  const guard = createNetworkGuard(scope);
  guard.install();
  guard.uninstall();
  assert.equal(scope.fetch, original);
  await scope.fetch('/api/health');
  new scope.XMLHttpRequest().send();
  assert.equal(scope.sent.length, 2);
  assert.equal(guard.state.active, false);
});

test('install is idempotent and does not double-wrap', () => {
  const scope = fakeScope();
  const original = scope.fetch;
  const guard = createNetworkGuard(scope);
  guard.install();
  guard.install();
  guard.uninstall();
  assert.equal(scope.fetch, original);
});
