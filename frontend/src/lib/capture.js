// Browser capture helpers for the live check: camera, device info, geolocation,
// JPEG frame grabs and the colour-flash test.

import { sha256Hex } from '../util.js';

export class CameraError extends Error {
  constructor(kind, message) {
    super(message);
    this.kind = kind; // denied | missing | unsupported | busy | unknown
  }
}

export async function openCamera() {
  if (!navigator.mediaDevices?.getUserMedia) {
    throw new CameraError(
      'unsupported',
      'This browser cannot open the camera on this page. Camera access needs HTTPS or localhost.',
    );
  }
  try {
    return await navigator.mediaDevices.getUserMedia({
      video: { facingMode: 'user', width: { ideal: 1280 }, height: { ideal: 720 } },
      audio: false,
    });
  } catch (e) {
    const n = e?.name;
    if (n === 'NotAllowedError' || n === 'SecurityError')
      throw new CameraError('denied', 'Camera permission was blocked. Allow the camera in your browser settings to continue.');
    if (n === 'NotFoundError' || n === 'OverconstrainedError' || n === 'DevicesNotFoundError')
      throw new CameraError('missing', 'No camera was found on this device.');
    if (n === 'NotReadableError' || n === 'AbortError')
      throw new CameraError('busy', 'The camera is in use by another app. Close it and try again.');
    throw new CameraError('unknown', e?.message || 'The camera could not be opened.');
  }
}

export function stopStream(stream) {
  stream?.getTracks().forEach((t) => t.stop());
}

export async function collectDevice(stream) {
  const track = stream?.getVideoTracks?.()[0];
  let devices = [];
  try {
    const list = await navigator.mediaDevices.enumerateDevices();
    devices = list.filter((d) => d.kind === 'videoinput').map((d) => d.label || 'Unnamed camera');
  } catch {
    devices = [];
  }
  let settings = {};
  try {
    const s = track?.getSettings?.() || {};
    settings = { width: s.width ?? null, height: s.height ?? null, frameRate: s.frameRate ?? null };
  } catch {
    settings = {};
  }
  let timezone = null;
  try {
    timezone = Intl.DateTimeFormat().resolvedOptions().timeZone;
  } catch {
    timezone = null;
  }
  const info = {
    track_label: track?.label || '',
    devices,
    settings,
    has_capabilities: typeof track?.getCapabilities === 'function',
    frame_intervals: [],
    user_agent: navigator.userAgent,
    platform: navigator.userAgentData?.platform || navigator.platform || '',
    screen: `${window.screen?.width ?? 0}x${window.screen?.height ?? 0}`,
    timezone,
    language: navigator.language || '',
    cores: navigator.hardwareConcurrency ?? null,
    webdriver: navigator.webdriver === true,
    ip: null,
  };
  const stable = JSON.stringify([
    info.user_agent, info.platform, info.screen, info.timezone, info.language, info.cores,
    window.devicePixelRatio, [...devices].sort(), info.track_label,
  ]);
  info.fingerprint = (await sha256Hex(stable)) || fallbackHash(stable);
  return info;
}

function fallbackHash(str) {
  // FNV-1a, used only when crypto.subtle is unavailable (insecure context)
  let h = 0x811c9dc5;
  for (let i = 0; i < str.length; i++) {
    h ^= str.charCodeAt(i);
    h = Math.imul(h, 0x01000193) >>> 0;
  }
  return `fnv1a-${h.toString(16).padStart(8, '0')}`;
}

export function getGeo(timeoutMs = 5000) {
  return new Promise((resolve) => {
    if (!navigator.geolocation) return resolve(null);
    let done = false;
    const finish = (v) => {
      if (!done) {
        done = true;
        resolve(v);
      }
    };
    setTimeout(() => finish(null), timeoutMs + 500);
    navigator.geolocation.getCurrentPosition(
      (p) =>
        finish({
          lat: Number(p.coords.latitude.toFixed(4)),
          lon: Number(p.coords.longitude.toFixed(4)),
          accuracy: Math.round(p.coords.accuracy),
        }),
      () => finish(null),
      { enableHighAccuracy: false, timeout: timeoutMs, maximumAge: 600000 },
    );
  });
}

export function grabJpeg(video, width = 640, quality = 0.8) {
  const vw = video.videoWidth || 640;
  const vh = video.videoHeight || 480;
  const c = document.createElement('canvas');
  c.width = width;
  c.height = Math.round((width * vh) / vw);
  c.getContext('2d').drawImage(video, 0, 0, c.width, c.height);
  return c.toDataURL('image/jpeg', quality);
}

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

export async function grabSeries(video, count, overMs, isCancelled) {
  const out = [];
  const gap = overMs / count;
  for (let i = 0; i < count; i++) {
    if (isCancelled?.()) throw new Error('cancelled');
    await sleep(gap);
    out.push(grabJpeg(video));
  }
  return out;
}

export async function downscaleImageFile(file, maxDim = 1400) {
  const url = await new Promise((resolve, reject) => {
    const r = new FileReader();
    r.onload = () => resolve(r.result);
    r.onerror = () => reject(new Error('The file could not be read.'));
    r.readAsDataURL(file);
  });
  const img = await new Promise((resolve, reject) => {
    const i = new Image();
    i.onload = () => resolve(i);
    i.onerror = () => reject(new Error('That file is not an image this browser can open.'));
    i.src = url;
  });
  const scale = Math.min(1, maxDim / Math.max(img.naturalWidth, img.naturalHeight));
  const c = document.createElement('canvas');
  c.width = Math.round(img.naturalWidth * scale);
  c.height = Math.round(img.naturalHeight * scale);
  c.getContext('2d').drawImage(img, 0, 0, c.width, c.height);
  return c.toDataURL('image/jpeg', 0.9);
}

/**
 * Starts sampling the mean RGB of the central face region (x 35-65 %, y 30-70 %) of
 * every video frame, on the performance.now() clock. Returns { stop() -> {samples, intervals} }.
 */
export function startSampler(video) {
  const c = document.createElement('canvas');
  c.width = 64;
  c.height = 48;
  const ctx = c.getContext('2d', { willReadFrequently: true });
  const X0 = Math.round(64 * 0.35);
  const X1 = Math.round(64 * 0.65);
  const Y0 = Math.round(48 * 0.3);
  const Y1 = Math.round(48 * 0.7);
  const samples = [];
  const intervals = [];
  let running = true;
  let lastFrameT = null;

  const measure = (t) => {
    ctx.drawImage(video, 0, 0, 64, 48);
    const d = ctx.getImageData(X0, Y0, X1 - X0, Y1 - Y0).data;
    let r = 0;
    let g = 0;
    let b = 0;
    const n = d.length / 4;
    for (let i = 0; i < d.length; i += 4) {
      r += d[i];
      g += d[i + 1];
      b += d[i + 2];
    }
    samples.push({ t: Math.round(t * 10) / 10, r: +(r / n).toFixed(2), g: +(g / n).toFixed(2), b: +(b / n).toFixed(2) });
  };

  const useRvfc = typeof video.requestVideoFrameCallback === 'function';
  if (useRvfc) {
    const onFrame = (now, meta) => {
      if (!running) return;
      const ft = Number.isFinite(meta?.captureTime) && meta.captureTime > 0 ? meta.captureTime : now;
      if (lastFrameT != null) intervals.push(Math.round((ft - lastFrameT) * 100) / 100);
      lastFrameT = ft;
      measure(now);
      video.requestVideoFrameCallback(onFrame);
    };
    video.requestVideoFrameCallback(onFrame);
  } else {
    let lastMediaTime = -1;
    const onRaf = (now) => {
      if (!running) return;
      // only sample when the video has advanced to a new frame
      if (video.currentTime !== lastMediaTime) {
        lastMediaTime = video.currentTime;
        if (lastFrameT != null) intervals.push(Math.round((now - lastFrameT) * 100) / 100);
        lastFrameT = now;
        measure(now);
      }
      requestAnimationFrame(onRaf);
    };
    requestAnimationFrame(onRaf);
  }

  return {
    stop() {
      running = false;
      return { samples, intervals, method: useRvfc ? 'requestVideoFrameCallback' : 'requestAnimationFrame' };
    },
  };
}

/**
 * Plays the server's flash schedule by setting `el`'s background on rAF ticks.
 * Records the actual t0/t1 of every flash on the performance.now() clock.
 */
export function playFlashes(el, schedule, { onFlash, restColor = '', isCancelled } = {}) {
  return new Promise((resolve, reject) => {
    const actual = [];
    let i = -1;
    let segStart = 0;
    const apply = (k, now) => {
      const c = schedule[k].color;
      el.style.background = `rgb(${c[0]}, ${c[1]}, ${c[2]})`;
      const lum = (0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]) / 255;
      el.style.color = lum > 0.6 ? '#16181d' : '#ffffff';
      actual.push({ t0: Math.round(now * 10) / 10, t1: null, color: c });
      segStart = now;
      onFlash?.(k);
    };
    const tick = () => {
      if (isCancelled?.()) {
        el.style.background = '';
        el.style.color = '';
        reject(new Error('cancelled'));
        return;
      }
      const now = performance.now();
      if (i === -1) {
        i = 0;
        apply(0, now);
      } else if (now - segStart >= schedule[i].ms) {
        actual[i].t1 = Math.round(now * 10) / 10;
        i += 1;
        if (i >= schedule.length) {
          el.style.background = restColor;
          el.style.color = '';
          resolve(actual);
          return;
        }
        apply(i, now);
      }
      requestAnimationFrame(tick);
    };
    requestAnimationFrame(tick);
  });
}

export { sleep };
