// Privacy guard for the Live Mirror. While the camera is on, every fetch, XHR and beacon
// from this page is refused and recorded, so no frame can leave the device even by a bug.
// Pure ES module with no browser-only imports, so `node --test` can exercise it.

const NOOP = { active: false, violations: [] };

export function createNetworkGuard(scope = globalThis) {
  const state = { active: false, violations: [] };
  let saved = null;

  function record(kind, target) {
    const entry = { kind, target: String(target ?? ''), at: Date.now() };
    state.violations.push(entry);
    return new Error(`Blocked ${kind} to ${entry.target}: the camera demo never sends data.`);
  }

  function install() {
    if (state.active) return;
    saved = {
      fetch: scope.fetch,
      xhrOpen: scope.XMLHttpRequest?.prototype.open,
      xhrSend: scope.XMLHttpRequest?.prototype.send,
      beacon: scope.navigator?.sendBeacon,
    };
    if (typeof saved.fetch === 'function') {
      scope.fetch = function guardedFetch(input) {
        const url = typeof input === 'string' ? input : input?.url;
        return Promise.reject(record('fetch', url));
      };
    }
    if (saved.xhrOpen && saved.xhrSend) {
      scope.XMLHttpRequest.prototype.open = function guardedOpen(method, url, ...rest) {
        this.__veridionUrl = url;
        return saved.xhrOpen.call(this, method, url, ...rest);
      };
      scope.XMLHttpRequest.prototype.send = function guardedSend() {
        throw record('xhr', this.__veridionUrl);
      };
    }
    if (typeof saved.beacon === 'function') {
      scope.navigator.sendBeacon = function guardedBeacon(url) {
        record('beacon', url);
        return false;
      };
    }
    state.active = true;
  }

  function uninstall() {
    if (!state.active || !saved) return;
    if (saved.fetch) scope.fetch = saved.fetch;
    if (saved.xhrOpen) scope.XMLHttpRequest.prototype.open = saved.xhrOpen;
    if (saved.xhrSend) scope.XMLHttpRequest.prototype.send = saved.xhrSend;
    if (saved.beacon) scope.navigator.sendBeacon = saved.beacon;
    saved = null;
    state.active = false;
  }

  return { state, install, uninstall };
}

// One guard per page. Exposed on window so the e2e run can assert zero violations.
let shared = null;
export function mirrorGuard() {
  if (typeof window === 'undefined') return { ...NOOP, install() {}, uninstall() {} };
  if (!shared) {
    shared = createNetworkGuard(window);
    window.__veridionMirrorGuard = shared.state;
  }
  return shared;
}
