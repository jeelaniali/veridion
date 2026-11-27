// useLiveMirror: the camera pipeline for the hero's "Scan me" demo, separate from the
// renderer. It turns webcam frames into a 160x120 depth/tone map on this device and
// nothing else: no upload, no storage, and a network guard while the camera is on.
import { useCallback, useEffect, useReducer, useRef } from 'react';
import { mirrorGuard } from './networkGuard.js';

export const PW = 160;
export const PH = 120;
const FPS = 24;
const SMOOTH = 0.35;
const HIDDEN_STOP_MS = 10_000;
const STABLE_MS = 2000;

// ---------------------------------------------------------------- state machine
// status: idle | requesting | live | scanning | result | error
export const initialMirror = { status: 'idle', reason: null, hint: null, cameraOn: false };

const TRANSITIONS = {
  idle: { REQUEST: 'requesting' },
  requesting: { GRANTED: 'live', FAIL: 'error', STOP: 'idle' },
  live: { SCAN: 'scanning', STOP: 'idle', FAIL: 'error', HINT: 'live' },
  scanning: { SCAN_DONE: 'result', STOP: 'idle', FAIL: 'error' },
  result: { REQUEST: 'requesting', STOP: 'idle', CLOSE: 'idle' },
  error: { REQUEST: 'requesting', STOP: 'idle', CLOSE: 'idle' },
};

export function mirrorReducer(state, action) {
  const next = TRANSITIONS[state.status]?.[action.type];
  if (!next) return state; // illegal transitions are ignored, never half-applied
  switch (action.type) {
    case 'REQUEST':
      return { status: next, reason: null, hint: null, cameraOn: false };
    case 'GRANTED':
      return { status: next, reason: null, hint: 'Center your face', cameraOn: true };
    case 'HINT':
      return state.hint === action.hint ? state : { ...state, hint: action.hint };
    case 'SCAN':
      return { ...state, status: next };
    case 'SCAN_DONE':
      return { status: next, reason: null, hint: null, cameraOn: false };
    case 'FAIL':
      return { status: next, reason: action.reason, hint: null, cameraOn: false };
    default:
      return { status: next, reason: null, hint: null, cameraOn: false };
  }
}

// Plain-language messages for every camera failure, each with the fix.
export const CAMERA_ERRORS = {
  NotAllowedError: {
    title: 'Camera permission was blocked',
    fix: 'Allow the camera for this site from the icon in your address bar, then press Scan me again.',
  },
  NotFoundError: {
    title: 'No camera found',
    fix: 'Connect a camera or try on your phone. The engraved portrait still shows how the check works.',
  },
  NotReadableError: {
    title: 'Your camera is busy',
    fix: 'Another app or tab is using it. Close that app, then press Scan me again.',
  },
  OverconstrainedError: {
    title: 'This camera could not start in a usable mode',
    fix: 'Try a different camera or browser, then press Scan me again.',
  },
  InsecureContext: {
    title: 'The camera needs a secure page',
    fix: 'Open this page over https, or on localhost, then press Scan me again.',
  },
  Unknown: {
    title: 'The camera did not start',
    fix: 'Reload the page and press Scan me again.',
  },
};

function reasonOf(err) {
  const name = err?.name;
  if (name === 'PermissionDeniedError' || name === 'SecurityError') return 'NotAllowedError';
  if (name === 'DevicesNotFoundError') return 'NotFoundError';
  if (name === 'TrackStartError' || name === 'AbortError') return 'NotReadableError';
  if (name === 'ConstraintNotSatisfiedError') return 'OverconstrainedError';
  return CAMERA_ERRORS[name] ? name : 'Unknown';
}

// ---------------------------------------------------------------- frame processing
function makeMaps() {
  const n = PW * PH;
  const mask = new Float32Array(n);
  for (let y = 0; y < PH; y++) {
    for (let x = 0; x < PW; x++) {
      const ex = (x - PW / 2) / (PW * 0.3);
      const ey = (y - PH * 0.47) / (PH * 0.44);
      const e = Math.sqrt(ex * ex + ey * ey);
      const t = Math.min(1, Math.max(0, (1.12 - e) / 0.3));
      mask[y * PW + x] = t * t * (3 - 2 * t);
    }
  }
  return {
    mask,
    lum: new Float32Array(n),
    tmp: new Float32Array(n),
    prev: new Float32Array(n),
    hist: new Uint32Array(256),
    out: { w: PW, h: PH, depth: new Float32Array(n), tone: new Float32Array(n), version: 0 },
  };
}

// Mean luminance, contrast, centre-of-detail and motion decide the hint.
function hintFrom(stats) {
  if (stats.mean < 0.22 || stats.contrast < 0.18) return 'Move closer to light';
  if (Math.abs(stats.cx) > 0.16 || Math.abs(stats.cy) > 0.2 || stats.coverage < 0.25) return 'Center your face';
  if (stats.motion > 0.06) return 'Hold still';
  return 'Looks good';
}

function processFrame(img, m, frozen) {
  const { lum, tmp, prev, hist, mask, out } = m;
  const n = PW * PH;
  const d = img.data;
  hist.fill(0);
  let sum = 0;
  for (let i = 0, p = 0; i < n; i++, p += 4) {
    const l = (d[p] * 0.2126 + d[p + 1] * 0.7152 + d[p + 2] * 0.0722) / 255;
    lum[i] = l;
    sum += l;
    hist[(l * 255) | 0]++;
  }
  // 2nd and 98th percentile auto-levels
  let acc = 0;
  let lo = 0;
  let hi = 255;
  const a = n * 0.02;
  const b = n * 0.98;
  for (let k = 0; k < 256; k++) {
    acc += hist[k];
    if (acc < a) lo = k;
    if (acc < b) hi = k;
  }
  const lo01 = lo / 255;
  const span = Math.max(0.04, (hi - lo) / 255);
  // light separable blur ([1 2 1] / 4), horizontal then vertical
  for (let y = 0; y < PH; y++) {
    const row = y * PW;
    for (let x = 0; x < PW; x++) {
      const l = lum[row + Math.max(0, x - 1)];
      const r = lum[row + Math.min(PW - 1, x + 1)];
      tmp[row + x] = (l + 2 * lum[row + x] + r) * 0.25;
    }
  }
  let motion = 0;
  let wsum = 0;
  let wx = 0;
  let wy = 0;
  let inside = 0;
  for (let y = 0; y < PH; y++) {
    const up = Math.max(0, y - 1) * PW;
    const dn = Math.min(PH - 1, y + 1) * PW;
    const row = y * PW;
    for (let x = 0; x < PW; x++) {
      const i = row + x;
      const v = (tmp[up + x] + 2 * tmp[i] + tmp[dn + x]) * 0.25;
      const s = Math.min(1, Math.max(0, (v - lo01) / span));
      motion += Math.abs(s - prev[i]);
      prev[i] = s;
      // detail energy (gradient) weights where the face probably is
      if (x > 0 && y > 0) {
        const g = Math.abs(s - lum[i - 1]) + Math.abs(s - lum[i - PW]);
        wsum += g;
        wx += g * (x / PW - 0.5);
        wy += g * (y / PH - 0.5);
        if (mask[i] > 0.5) inside += g;
      }
      lum[i] = s;
      if (!frozen) {
        const mk = mask[i];
        out.depth[i] += (s * mk - out.depth[i]) * SMOOTH;
        out.tone[i] += ((1 - s) * 0.85 * mk + 0.04 - out.tone[i]) * SMOOTH;
      }
    }
  }
  if (!frozen) out.version++;
  return {
    mean: sum / n,
    contrast: span,
    motion: motion / n,
    cx: wsum ? wx / wsum : 0,
    cy: wsum ? wy / wsum : 0,
    coverage: wsum ? inside / wsum : 0,
  };
}

// ---------------------------------------------------------------- hook
export function useLiveMirror({ rootRef, reducedMotion }) {
  const [state, dispatch] = useReducer(mirrorReducer, initialMirror);
  const statusRef = useRef(state.status);
  statusRef.current = state.status;
  const maps = useRef(null);
  if (!maps.current) maps.current = makeMaps();
  const source = useRef(maps.current.out);
  const stream = useRef(null);
  const video = useRef(null);
  const raf = useRef(0);
  const frozen = useRef(false);
  const stableSince = useRef(0);
  const hiddenTimer = useRef(0);
  const onAutoScan = useRef(null);

  const release = useCallback(() => {
    cancelAnimationFrame(raf.current);
    raf.current = 0;
    if (stream.current) {
      stream.current.getTracks().forEach((t) => t.stop());
      stream.current = null;
    }
    if (video.current) {
      video.current.pause();
      video.current.srcObject = null;
      video.current.removeAttribute('src');
      video.current = null;
    }
    clearTimeout(hiddenTimer.current);
    stableSince.current = 0;
    mirrorGuard().uninstall();
    if (typeof window !== 'undefined') window.__veridionMirrorTracks = 0;
  }, []);

  const stop = useCallback(() => {
    release();
    dispatch({ type: 'STOP' });
  }, [release]);

  const loop = useCallback(() => {
    const v = video.current;
    const canvas = document.createElement('canvas');
    canvas.width = PW;
    canvas.height = PH;
    const ctx = canvas.getContext('2d', { willReadFrequently: true });
    let last = 0;
    const step = (now) => {
      raf.current = requestAnimationFrame(step);
      if (now - last < 1000 / FPS || !v || v.readyState < 2) return;
      last = now;
      // mirrored, cover-cropped to 4:3
      const vw = v.videoWidth;
      const vh = v.videoHeight;
      const srcW = Math.min(vw, (vh * PW) / PH);
      const srcH = Math.min(vh, (vw * PH) / PW);
      ctx.setTransform(-1, 0, 0, 1, PW, 0);
      ctx.drawImage(v, (vw - srcW) / 2, (vh - srcH) / 2, srcW, srcH, 0, 0, PW, PH);
      const stats = processFrame(ctx.getImageData(0, 0, PW, PH), maps.current, frozen.current);
      if (statusRef.current === 'live') {
        const hint = hintFrom(stats);
        dispatch({ type: 'HINT', hint });
        if (hint === 'Looks good') {
          if (!stableSince.current) stableSince.current = now;
          else if (now - stableSince.current > STABLE_MS) {
            stableSince.current = 0;
            onAutoScan.current?.();
          }
        } else stableSince.current = 0;
      }
    };
    raf.current = requestAnimationFrame(step);
  }, []);

  const start = useCallback(async () => {
    if (statusRef.current === 'requesting' || statusRef.current === 'live' || statusRef.current === 'scanning') return;
    dispatch({ type: 'REQUEST' });
    if (!window.isSecureContext || !navigator.mediaDevices?.getUserMedia) {
      dispatch({ type: 'FAIL', reason: window.isSecureContext ? 'NotFoundError' : 'InsecureContext' });
      return;
    }
    mirrorGuard().install();
    try {
      const s = await navigator.mediaDevices.getUserMedia({
        video: { facingMode: 'user', width: { ideal: 640 }, height: { ideal: 480 } },
        audio: false,
      });
      if (statusRef.current !== 'requesting') {
        // stopped while the prompt was open
        s.getTracks().forEach((t) => t.stop());
        mirrorGuard().uninstall();
        return;
      }
      stream.current = s;
      window.__veridionMirrorTracks = s.getTracks().length;
      const v = document.createElement('video');
      v.muted = true;
      v.playsInline = true;
      v.srcObject = s;
      video.current = v;
      await v.play();
      maps.current.out.depth.fill(0);
      maps.current.out.tone.fill(0);
      frozen.current = false;
      dispatch({ type: 'GRANTED' });
      loop();
    } catch (err) {
      release();
      dispatch({ type: 'FAIL', reason: reasonOf(err) });
    }
  }, [loop, release]);

  const beginScan = useCallback(() => {
    if (statusRef.current !== 'live') return;
    frozen.current = true;
    dispatch({ type: 'SCAN' });
  }, []);

  // Scan finished: the frozen engraving stays on screen, the camera turns off.
  const finishScan = useCallback(() => {
    release();
    dispatch({ type: 'SCAN_DONE' });
  }, [release]);

  const close = useCallback(() => {
    release();
    dispatch({ type: 'CLOSE' });
  }, [release]);

  onAutoScan.current = beginScan;

  // Exit paths: Esc, leaving the hero, tab hidden > 10 s, pagehide, unmount (route change).
  useEffect(() => {
    const active = () => ['requesting', 'live', 'scanning'].includes(statusRef.current);
    const onKey = (e) => {
      if (e.key === 'Escape' && active()) stop();
    };
    const onVis = () => {
      clearTimeout(hiddenTimer.current);
      if (document.hidden && active()) hiddenTimer.current = setTimeout(stop, HIDDEN_STOP_MS);
    };
    const onHide = () => release();
    window.addEventListener('keydown', onKey);
    document.addEventListener('visibilitychange', onVis);
    window.addEventListener('pagehide', onHide);
    let io = null;
    if (rootRef?.current) {
      io = new IntersectionObserver(([e]) => {
        if (!e.isIntersecting && active()) stop();
      });
      io.observe(rootRef.current);
    }
    return () => {
      window.removeEventListener('keydown', onKey);
      document.removeEventListener('visibilitychange', onVis);
      window.removeEventListener('pagehide', onHide);
      io?.disconnect();
    };
  }, [rootRef, stop, release]);

  useEffect(() => release, [release]);

  return { state, source, start, stop, beginScan, finishScan, close, reducedMotion };
}
