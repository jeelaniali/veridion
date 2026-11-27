// Engraving core: height/tone fields and the hidden-line line renderer shared by the hero
// and the scroll scenes. Pure functions over preallocated typed arrays; nothing here
// allocates per frame.
//
// Coordinates: a field is sampled in face units (u, v), where the face spans roughly
// u in [-0.7, 0.7] and v in [-1, 1] (v grows downward). H is depth toward the viewer
// (0..1); T is ink tone (0 = hairline, 1 = the heaviest line), as in intaglio engraving
// where tone is carried by line weight.

// ---------------------------------------------------------------- tunable constants
export const GRID = {
  desktop: { rows: 110, cols: 180 },
  mobile: { rows: 64, cols: 100 },
  low: { rows: 72, cols: 120 },
};

export const LINE = {
  minWidth: 0.5, // px at 1x, the hairline in flat paper
  maxWidthOfSpacing: 0.62, // heaviest line as a share of line spacing
  amplitudeOfHeight: 0.13, // lift of a full-height point, as a share of canvas height
  breath: 0.015, // idle amplitude oscillation
  breathPeriod: 5.2, // seconds
  parallaxShift: 0.22, // horizontal shift per unit depth at full cursor deflection
  pushRadius: 90, // px, cursor push falloff
  pushStrength: 7, // px
  liftSoftness: 10, // rows the beam takes to lift a line fully
  liftOvershoot: 1.5, // back-ease overshoot for the settle
  leftFade: 0.48, // share of canvas width over which line weight fades in from the left
};

// Head and features. [cx, cy, sx, sy, height, tone]
export const FACE = {
  head: { rx: 0.62, ry: 0.86, cy: -0.06, dome: 0.5, edge: 0.22 },
  features: [
    [0, -0.36, 0.42, 0.1, 0.06, 0], // forehead
    [-0.24, -0.27, 0.13, 0.035, 0.07, 0.5], // left brow
    [0.24, -0.27, 0.13, 0.035, 0.07, 0.5], // right brow
    [-0.23, -0.15, 0.1, 0.06, -0.2, 0.42], // left eye socket
    [0.23, -0.15, 0.1, 0.06, -0.2, 0.42], // right eye socket
    [-0.23, -0.15, 0.06, 0.03, 0.09, 0.15], // left eyeball
    [0.23, -0.15, 0.06, 0.03, 0.09, 0.15], // right eyeball
    [-0.225, -0.15, 0.026, 0.024, 0.02, 0.95], // left iris
    [0.225, -0.15, 0.026, 0.024, 0.02, 0.95], // right iris
    [-0.23, -0.2, 0.08, 0.012, 0, 0.45], // left lid crease
    [0.23, -0.2, 0.08, 0.012, 0, 0.45], // right lid crease
    [0, -0.08, 0.055, 0.2, 0.2, 0], // nose bridge
    [0, 0.16, 0.085, 0.07, 0.26, 0], // nose tip
    [-0.075, 0.2, 0.035, 0.025, -0.04, 0.48], // left nostril
    [0.075, 0.2, 0.035, 0.025, -0.04, 0.48], // right nostril
    [-0.33, 0.05, 0.13, 0.14, 0.1, -0.05], // left cheekbone
    [0.33, 0.05, 0.13, 0.14, 0.1, -0.05], // right cheekbone
    [0, 0.33, 0.14, 0.03, 0.09, 0.3], // upper lip
    [0, 0.375, 0.15, 0.012, -0.05, 0.6], // mouth line
    [0, 0.42, 0.12, 0.035, 0.1, 0.22], // lower lip
    [0, 0.62, 0.15, 0.08, 0.12, 0], // chin
    [0, 0.76, 0.24, 0.05, -0.02, 0.32], // under-chin shadow
  ],
  hair: { top: -0.5, tone: 0.42, sideTone: 0.3 },
  body: { neck: [0, 1.02, 0.22, 0.28, 0.22], shoulders: [0, 1.62, 1.05, 0.38, 0.4], tone: 0.2 },
  paperTone: 0.08,
  light: [-0.55, -0.85], // from the upper left
  shading: 2.4,
};

// Optional greyscale depth map in /public. Off by default: a missing file would cost a
// 404 in the console. Set to '/face-depth.png' after adding the file.
export const DEPTH_MAP_URL = null;

// ---------------------------------------------------------------- fields
const gauss = (u, v, cx, cy, sx, sy) => {
  const dx = (u - cx) / sx;
  const dy = (v - cy) / sy;
  return Math.exp(-0.5 * (dx * dx + dy * dy));
};

const smooth = (e0, e1, x) => {
  const t = Math.min(1, Math.max(0, (x - e0) / (e1 - e0)));
  return t * t * (3 - 2 * t);
};

// Writes depth and raw (unshaded) tone for one point into out[0], out[1].
export function faceAt(u, v, out) {
  const { head, features, hair, body } = FACE;
  const ex = u / head.rx;
  const ey = (v - head.cy) / head.ry;
  const e = ex * ex + ey * ey;
  const inside = 1 - smooth(1 - head.edge, 1 + head.edge * 0.3, e);
  let h = Math.sqrt(Math.max(0, 1 - e)) * head.dome;
  let t = 0;
  for (let i = 0; i < features.length; i++) {
    const f = features[i];
    const g = gauss(u, v, f[0], f[1], f[2], f[3]);
    h += g * f[4];
    t += g * f[5];
  }
  h *= inside;
  t *= inside;
  // Hair cap and sides: heavier line weight, slight extra depth.
  const hairCap = smooth(hair.top + 0.12, hair.top - 0.12, v) * smooth(1.1, 0.75, e);
  const hairSide = smooth(0.62, 0.95, e) * smooth(1.15, 0.95, e) * smooth(0.5, 0.1, v);
  t += hairCap * hair.tone + hairSide * hair.sideTone;
  h += hairCap * 0.05;
  // Neck and shoulders, outside the head mask.
  const n = body.neck;
  const s = body.shoulders;
  const b = gauss(u, v, n[0], n[1], n[2], n[3]) * n[4] + gauss(u, v, s[0], s[1], s[2], s[3]) * s[4];
  const bodyMask = smooth(0.55, 0.85, v);
  h += b * bodyMask * (1 - inside * 0.6);
  t += b * bodyMask * body.tone;
  out[0] = Math.min(1, Math.max(0, h));
  out[1] = Math.min(1, Math.max(0, t));
}

// An ID card: a raised slab with a photo window (a small face), data lines and a microtext band.
export function documentAt(u, v, out) {
  const w = 0.95;
  const hh = 0.6;
  const slab = smooth(0.04, -0.02, Math.max(Math.abs(u) - w, Math.abs(v) - hh));
  let h = slab * 0.16;
  let t = slab * 0.06;
  // photo window on the left
  const pu = (u + 0.52) / 0.32;
  const pv = (v + 0.02) / 0.42;
  const inPhoto = smooth(0.06, -0.02, Math.max(Math.abs(pu) - 1, Math.abs(pv) - 1));
  if (inPhoto > 0) {
    faceAt(pu * 0.75, pv * 1.05, out);
    h += inPhoto * (0.06 + out[0] * 0.35);
    t += inPhoto * (0.12 + out[1] * 0.8);
  }
  // data lines on the right
  for (let i = 0; i < 4; i++) {
    const ly = -0.32 + i * 0.2;
    const len = i === 0 ? 0.62 : 0.5 - i * 0.06;
    const inLine = smooth(0.03, 0, Math.abs(v - ly)) * smooth(0.02, -0.02, Math.abs(u - (0.1 + len / 2)) - len / 2);
    h += inLine * slab * 0.06;
    t += inLine * slab * 0.55;
  }
  // microtext band along the bottom edge
  const band = smooth(0.035, 0, Math.abs(v - 0.5)) * slab;
  t += band * (0.25 + 0.25 * Math.sin(u * 120));
  out[0] = Math.min(1, h);
  out[1] = Math.min(1, t);
}

// A phone, upright: slab, recessed screen, camera dot, side button.
export function phoneAt(u, v, out) {
  const w = 0.42;
  const hh = 0.86;
  const r = 0.12;
  const qx = Math.max(Math.abs(u) - (w - r), 0);
  const qy = Math.max(Math.abs(v) - (hh - r), 0);
  const d = Math.hypot(qx, qy) - r;
  const slab = smooth(0.03, -0.02, d);
  const sd = Math.max(Math.abs(u) - (w - 0.06), Math.abs(v + 0.02) - (hh - 0.14));
  const screen = smooth(0.02, -0.01, sd);
  const cam = gauss(u, v, 0, -hh + 0.07, 0.018, 0.018);
  const btn = smooth(0.02, 0, Math.abs(u - w - 0.015)) * smooth(0.02, -0.01, Math.abs(v + 0.3) - 0.12);
  out[0] = Math.min(1, slab * 0.34 - screen * 0.1 + cam * 0.08 + btn * 0.12);
  out[1] = Math.min(1, slab * 0.32 + screen * -0.12 + cam * 0.9 + btn * 0.4);
}

// Fills H and T for a grid laid over a w x h canvas. `frame` places face units on the
// canvas: centre (cx, cy) in px and `scale` px per face unit.
export function sampleField(fn, rows, cols, w, h, frame, H, T) {
  const tmp = [0, 0];
  for (let r = 0; r < rows; r++) {
    const y = ((r + 0.5) / rows) * h;
    const v = (y - frame.cy) / frame.scale;
    for (let c = 0; c < cols; c++) {
      const x = (c / (cols - 1)) * w;
      const u = (x - frame.cx) / frame.scale;
      fn(u, v, tmp);
      H[r * cols + c] = tmp[0];
      T[r * cols + c] = tmp[1];
    }
  }
  shade(rows, cols, H, T, w / cols);
}

// Adds directional-light shading from the depth gradient to the raw tone, the way an
// engraver thickens lines on the side turned away from the light.
export function shade(rows, cols, H, T, cellPx) {
  const [lx, ly] = FACE.light;
  const k = FACE.shading * Math.max(1, 40 / cellPx) * 0.25;
  for (let r = 0; r < rows; r++) {
    const r0 = Math.max(0, r - 1);
    const r1 = Math.min(rows - 1, r + 1);
    for (let c = 0; c < cols; c++) {
      const c0 = Math.max(0, c - 1);
      const c1 = Math.min(cols - 1, c + 1);
      const i = r * cols + c;
      const dx = (H[r * cols + c1] - H[r * cols + c0]) * (cols / 60);
      const dy = (H[r1 * cols + c] - H[r0 * cols + c]) * (rows / 40);
      const away = dx * lx + dy * ly; // positive when the slope faces the light
      const t = T[i] + FACE.paperTone + Math.max(-0.2, Math.min(0.5, -away * k)) * Math.min(1, H[i] * 6);
      T[i] = Math.min(1, Math.max(0, t));
    }
  }
}

// ---------------------------------------------------------------- renderer
const backOut = (x, s) => {
  const t = x - 1;
  return 1 + (s + 1) * t * t * t + s * t * t;
};

// Lift of a row from the beam: 0 before the beam reaches it, eased to 1 behind it with a
// small overshoot. beamY and baseY in px; spacing in px.
export function liftFor(baseY, beamY, spacing) {
  const d = (beamY - baseY) / (spacing * LINE.liftSoftness);
  if (d <= 0) return 0;
  if (d >= 1) return 1;
  return backOut(d, LINE.liftOvershoot);
}

// Draws one engraving. Lines go from the farthest (top) to the nearest (bottom); each
// line first erases everything below it (hidden-line occlusion on a transparent canvas)
// and is then filled as a ribbon whose width follows tone.
//
// o: { rows, cols, w, h, H, T, amp, ink, lift(r, baseY) -> 0..1, alpha(r) -> 0..1,
//      spacingScale, ys, ws (Float32Array(cols) scratch), point(r, c, x, y, depth) -> mutate P }
export function drawEngraving(ctx, o) {
  const { rows, cols, w, h, H, T, ys, ws, xs } = o;
  const spacing = (h / rows) * (o.spacingScale || 1);
  const top = o.top ?? (h - spacing * rows) / 2;
  const maxW = Math.max(LINE.minWidth, spacing * LINE.maxWidthOfSpacing) * (o.weight ?? 1);
  const minW = LINE.minWidth * (o.weight ?? 1);
  const fadeW = w * (o.leftFade ?? LINE.leftFade);
  const P = o.P || { x: 0, y: 0 };
  ctx.fillStyle = o.ink;
  for (let r = 0; r < rows; r++) {
    const baseY = o.rowY ? o.rowY(r, top + (r + 0.5) * spacing) : top + (r + 0.5) * spacing;
    if (baseY < -spacing * 4 || baseY > h + spacing * 20) continue;
    const lift = o.lift ? o.lift(r, baseY) : 1;
    const a = o.alpha ? o.alpha(r) : 1;
    for (let c = 0; c < cols; c++) {
      const i = r * cols + c;
      const x = (c / (cols - 1)) * w;
      const depth = H[i] * lift;
      P.x = x;
      P.y = baseY - depth * o.amp;
      if (o.point) o.point(r, c, P, depth, baseY);
      xs[c] = P.x;
      ys[c] = P.y;
      const env = fadeW > 0 ? Math.min(1, 0.12 + x / fadeW) : 1;
      ws[c] = (minW + (maxW - minW) * T[i] * (0.35 + 0.65 * Math.min(1, lift + 0.15))) * env;
    }
    // occlusion: erase the region below this line's top edge
    ctx.globalCompositeOperation = 'destination-out';
    ctx.beginPath();
    ctx.moveTo(xs[0], ys[0] - ws[0] / 2);
    for (let c = 1; c < cols; c++) ctx.lineTo(xs[c], ys[c] - ws[c] / 2);
    ctx.lineTo(w + 2, h + 2);
    ctx.lineTo(-2, h + 2);
    ctx.closePath();
    ctx.fill();
    // ribbon
    if (a <= 0.001) continue;
    ctx.globalCompositeOperation = 'source-over';
    ctx.globalAlpha = a;
    ctx.beginPath();
    ctx.moveTo(xs[0], ys[0] - ws[0] / 2);
    for (let c = 1; c < cols; c++) ctx.lineTo(xs[c], ys[c] - ws[c] / 2);
    for (let c = cols - 1; c >= 0; c--) ctx.lineTo(xs[c], ys[c] + ws[c] / 2);
    ctx.closePath();
    ctx.fill();
    ctx.globalAlpha = 1;
  }
  ctx.globalCompositeOperation = 'source-over';
}

// Recolours existing ink inside a horizontal band (the scan beam's tint).
export function tintBand(ctx, w, y0, y1, color) {
  ctx.save();
  ctx.globalCompositeOperation = 'source-atop';
  ctx.fillStyle = color;
  ctx.fillRect(0, y0, w, y1 - y0);
  ctx.restore();
}

export function makeBuffers(rows, cols) {
  return {
    rows,
    cols,
    H: new Float32Array(rows * cols),
    T: new Float32Array(rows * cols),
    xs: new Float32Array(cols),
    ys: new Float32Array(cols),
    ws: new Float32Array(cols),
  };
}

// Places the face on a canvas: right of centre on wide canvases, centred on narrow ones.
export function faceFrame(w, h, narrow) {
  // Narrow: the face sits high, leaving the lower third for the callout list.
  const scale = narrow ? Math.min(h * 0.25, w * 0.4) : h * 0.335;
  return { cx: narrow ? w * 0.5 : w * 0.6, cy: narrow ? h * 0.4 : h * 0.53, scale };
}
