// Formatting and colour helpers shared across pages.

export const COLORS = {
  ink: '#16181d',
  ink2: '#4a505c',
  muted: '#5d6370',
  primary: '#2f3fd0',
  reject: '#c4291c',
  review: '#a35400',
  reviewNode: '#e7a24a',
  pass: '#1d7a46',
};

export const REC_LABEL = {
  approve: 'Approve',
  recapture: 'Re-capture',
  live_call: 'Live agent call',
  reject: 'Reject',
};

export const REC_COLOR = {
  approve: COLORS.pass,
  recapture: COLORS.primary,
  live_call: COLORS.review,
  reject: COLORS.reject,
};

export const DECISION_DONE = {
  approve: 'Approved',
  approved: 'Approved',
  reject: 'Rejected',
  rejected: 'Rejected',
  recapture: 'Re-capture requested',
  live_call: 'Sent to live call',
};

export const LEVEL_TEXT = { ok: 'OK', warn: 'Medium', bad: 'High', info: 'Info' };
export const LEVEL_COLOR = { ok: COLORS.pass, warn: COLORS.review, bad: COLORS.reject, info: COLORS.ink2 };

export function scoreColor(score) {
  if (score == null || Number.isNaN(score)) return COLORS.muted;
  if (score >= 0.8) return COLORS.reject;
  if (score >= 0.5) return COLORS.review;
  return COLORS.primary;
}

export function fmt(n, digits = 2) {
  if (n == null || Number.isNaN(Number(n))) return '–';
  return Number(n).toFixed(digits);
}

export function signed(n, digits = 2) {
  if (n == null || Number.isNaN(Number(n))) return '–';
  const v = Number(n);
  if (Math.abs(v) < 0.005) return (0).toFixed(digits);
  return (v > 0 ? '+' : '−') + Math.abs(v).toFixed(digits);
}

const IST = { timeZone: 'Asia/Kolkata' };

export function fmtDateTime(iso) {
  if (!iso) return '–';
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return String(iso);
  const date = d.toLocaleDateString('en-GB', { ...IST, day: 'numeric', month: 'short', year: 'numeric' });
  const time = d.toLocaleTimeString('en-GB', { ...IST, hour: '2-digit', minute: '2-digit', hour12: false });
  return `${date}, ${time} IST`;
}

export function fmtTime(iso) {
  if (!iso) return '–';
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return String(iso);
  return d.toLocaleTimeString('en-GB', { ...IST, hour: '2-digit', minute: '2-digit', hour12: false }) + ' IST';
}

export function maskAadhaar(a) {
  const digits = String(a || '').replace(/\D/g, '');
  if (digits.length < 4) return a || '–';
  return `XXXX XXXX ${digits.slice(-4)}`;
}

export function rgbCss(c) {
  if (!Array.isArray(c)) return '#888';
  return `rgb(${c[0]}, ${c[1]}, ${c[2]})`;
}

export function signalBy(session, agent) {
  return (session?.signals || []).find((s) => s.agent === agent) || null;
}

export function levelOf(level) {
  return ['ok', 'warn', 'bad', 'info'].includes(level) ? level : 'info';
}

export function explanationSource(src) {
  const s = String(src || '').toLowerCase();
  return s.includes('gemma') ? 'Drafted by Gemma, figures checked' : 'Template explanation, Gemma offline';
}

export async function sha256Hex(text) {
  try {
    if (!window.crypto?.subtle) return null;
    const buf = await window.crypto.subtle.digest('SHA-256', new TextEncoder().encode(text));
    return [...new Uint8Array(buf)].map((b) => b.toString(16).padStart(2, '0')).join('');
  } catch {
    return null;
  }
}
