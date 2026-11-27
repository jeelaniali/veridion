// Parametric guilloche curves (epitrochoids), the rosette and band line-work of the page.
// Returns SVG path data; computed once per mount, never per frame.

export function epitrochoid({ R, r, d, cx = 0, cy = 0, phase = 0, steps = 720, turns }) {
  const k = (R + r) / r;
  const loops = turns ?? r / gcd(Math.round(R), Math.round(r));
  const n = Math.max(steps, Math.round(steps * loops));
  let s = '';
  for (let i = 0; i <= n; i++) {
    const t = (i / n) * Math.PI * 2 * loops + phase;
    const x = cx + (R + r) * Math.cos(t) - d * Math.cos(k * t);
    const y = cy + (R + r) * Math.sin(t) - d * Math.sin(k * t);
    s += `${i ? 'L' : 'M'}${x.toFixed(2)} ${y.toFixed(2)}`;
  }
  return s;
}

function gcd(a, b) {
  return b ? gcd(b, a % b) : Math.abs(a) || 1;
}

// Three layered curves with different phases, scaled to fit radius `size`.
export function rosette(size) {
  const s = size / 100;
  return [
    epitrochoid({ R: 60 * s, r: 5 * s, d: 32 * s, phase: 0, steps: 900 }),
    epitrochoid({ R: 48 * s, r: 4 * s, d: 30 * s, phase: Math.PI / 12, steps: 900 }),
    epitrochoid({ R: 33 * s, r: 3 * s, d: 22 * s, phase: Math.PI / 7, steps: 700 }),
  ];
}

// A horizontal guilloche band: interleaved sine waves, for the footer.
export function band(width, height, waves = 6, period = 64) {
  const out = [];
  for (let w = 0; w < waves; w++) {
    const ph = (w / waves) * Math.PI * 2;
    let s = '';
    for (let x = 0; x <= width; x += 4) {
      const y = height / 2 + Math.sin((x / period) * Math.PI * 2 + ph) * (height * 0.38) * Math.sin((x / (period * 7)) * Math.PI + ph * 0.3);
      s += `${x ? 'L' : 'M'}${x} ${y.toFixed(2)}`;
    }
    out.push(s);
  }
  return out;
}
