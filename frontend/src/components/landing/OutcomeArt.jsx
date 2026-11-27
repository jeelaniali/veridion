// Small engraved illustrations for the four outcomes: a field of horizontal lines that
// bends around one motif, drawn in the page's single 1.5px stroke style.
import { useMemo } from 'react';
import { epitrochoid } from './guilloche.js';

const W = 160;
const H = 112;

// Horizontal engraving lines displaced by a bump function, so the motif reads as relief.
function lines(bump, count = 15) {
  const out = [];
  for (let i = 0; i < count; i++) {
    const y0 = 8 + (i * (H - 16)) / (count - 1);
    let d = '';
    for (let x = 0; x <= W; x += 4) {
      const y = y0 - bump(x, y0);
      d += `${x ? 'L' : 'M'}${x} ${y.toFixed(1)}`;
    }
    out.push(d);
  }
  return out;
}

const g = (x, y, cx, cy, s) => Math.exp(-((x - cx) ** 2 + (y - cy) ** 2) / (2 * s * s));

const ART = {
  approved: {
    bump: (x, y) => g(x, y, 80, 56, 22) * 9,
    motif: () => [
      { d: epitrochoid({ R: 18, r: 3, d: 10, cx: 80, cy: 56, steps: 260 }), cls: 'm-ink' },
      { d: 'M70 57l7 7 14-15', cls: 'm-ok' },
    ],
  },
  retake: {
    // the left half is jittery, the right half settles
    bump: (x, y) => (x < 80 ? Math.sin(x * 0.9 + y) * 2.2 * (1 - x / 80) : 0) + g(x, y, 104, 56, 18) * 6,
    motif: () => [{ d: 'M90 56a14 14 0 1 0 4.1-9.9M94 40v6.5h6.5', cls: 'm-ink' }],
  },
  review: {
    bump: (x, y) => g(x, y, 80, 50, 13) * 7 + g(x, y, 80, 92, 26) * 6,
    motif: () => [
      { d: 'M48 26h64a4 4 0 0 1 4 4v52a4 4 0 0 1-4 4H48a4 4 0 0 1-4-4V30a4 4 0 0 1 4-4z', cls: 'm-ink' },
      { d: 'M116 46l14-8v36l-14-8', cls: 'm-ink' },
    ],
  },
  human: {
    bump: (x, y) => g(x, y, 56, 46, 11) * 7 + g(x, y, 56, 90, 22) * 6,
    motif: () => [
      { d: 'M56 32a10 10 0 1 1 0 20a10 10 0 1 1 0-20M38 84c3-14 33-14 36 0', cls: 'm-ink' },
      { d: 'M92 30h34v46H92zM99 42h20M99 50h20M99 58h12', cls: 'm-ink' },
    ],
  },
};

export function OutcomeArt({ kind }) {
  const art = ART[kind];
  const field = useMemo(() => lines(art.bump), [art]);
  const motif = useMemo(() => art.motif(), [art]);
  return (
    <svg className="outcome-art" viewBox={`0 0 ${W} ${H}`} aria-hidden="true" focusable="false">
      <g className="o-lines">
        {field.map((d, i) => (
          <path key={i} d={d} pathLength="1" style={{ transitionDelay: `${i * 25}ms` }} />
        ))}
      </g>
      <g className="o-motif">
        {motif.map((m, i) => (
          <path key={i} d={m.d} className={m.cls} pathLength="1" style={{ transitionDelay: `${400 + i * 160}ms` }} />
        ))}
      </g>
    </svg>
  );
}
