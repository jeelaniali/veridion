import { useMemo } from 'react';

const VB_W = 820;
const VB_H = 600;
const PAD_X = 170;
const PAD_Y = 60;

export const KIND_MARK = { device: 'D', ip: 'IP', phone: 'P', photo: 'ID', email: '@' };
export const KIND_NAME = { device: 'Device', ip: 'IP block', phone: 'Phone', photo: 'ID photo', app: 'Application' };

// Maps a backend status string to one of: reject | review | opened.
export function appTone(node) {
  const s = String(node.status || '').toLowerCase();
  if (/approv|open|activ/.test(s)) return 'opened';
  if (/reject/.test(s)) return 'reject';
  if (/live|recap|review|call/.test(s)) return 'review';
  return (node.risk ?? 0) >= 0.7 ? 'reject' : 'review';
}

const FILL = {
  reject: { fill: '#c4291c', stroke: '#c4291c' },
  review: { fill: '#e7a24a', stroke: '#e7a24a' },
  opened: { fill: '#ffffff', stroke: '#16181d' },
};

function useLayout(nodes, focusIds) {
  return useMemo(() => {
    const pts = nodes.filter((n) => Number.isFinite(n.x) && Number.isFinite(n.y));
    const box = (list) => {
      if (!list.length) return null;
      const xs = list.map((n) => n.x);
      const ys = list.map((n) => n.y);
      return { x0: Math.min(...xs), x1: Math.max(...xs), y0: Math.min(...ys), y1: Math.max(...ys) };
    };
    const fit = (b) => {
      const w = Math.max(b.x1 - b.x0, 1e-6);
      const h = Math.max(b.y1 - b.y0, 1e-6);
      return Math.min((VB_W - 2 * PAD_X) / w, (VB_H - 2 * PAD_Y) / h);
    };
    const all = box(pts);
    if (!all) return () => ({ x: VB_W / 2, y: VB_H / 2 });
    const focus = box(pts.filter((n) => focusIds.has(n.id))) || all;
    const scale = focus === all ? fit(all) : Math.min(fit(focus), fit(all) * 12);
    const cx = (focus.x0 + focus.x1) / 2;
    const cy = (focus.y0 + focus.y1) / 2;
    return (n) => ({ x: VB_W / 2 + (n.x - cx) * scale, y: VB_H / 2 + (n.y - cy) * scale });
  }, [nodes, focusIds]);
}

export default function RingGraph({ nodes, edges, focusIds, selectedId, onSelect, label }) {
  const place = useLayout(nodes, focusIds);
  const byId = useMemo(() => new Map(nodes.map((n) => [n.id, n])), [nodes]);
  const hasFocus = focusIds.size > 0;
  const inFocus = (id) => !hasFocus || focusIds.has(id);

  const keyed = (n) => (e) => {
    if (e.key === 'Enter' || e.key === ' ') {
      e.preventDefault();
      onSelect(n.id);
    }
  };

  // draw faded first, focused last so they sit on top
  const ordered = [...nodes].sort((a, b) => Number(inFocus(a.id)) - Number(inFocus(b.id)));

  return (
    <svg className="graph-svg" viewBox={`0 0 ${VB_W} ${VB_H}`} role="group" aria-label={label}>
      <g>
        {edges.map((e, i) => {
          const a = byId.get(e.source);
          const b = byId.get(e.target);
          if (!a || !b) return null;
          const pa = place(a);
          const pb = place(b);
          const on = inFocus(a.id) && inFocus(b.id);
          const strong = e.kind === 'device' || a.kind === 'device' || b.kind === 'device';
          return (
            <line key={i} x1={pa.x} y1={pa.y} x2={pb.x} y2={pb.y}
              stroke={strong ? '#16181d' : '#9ea3ad'} strokeWidth={strong ? 2 : 1.5}
              opacity={on ? (strong ? 0.55 : 0.5) : 0.08} />
          );
        })}
      </g>
      {ordered.map((n) => {
        const p = place(n);
        const on = inFocus(n.id);
        const sel = n.id === selectedId;
        const name = n.kind === 'app' ? `${n.id}${n.name ? `, ${n.name}` : ''}` : `${KIND_NAME[n.kind] || n.kind} ${n.label || n.id}`;
        if (n.kind === 'app') {
          const tone = FILL[appTone(n)];
          return (
            <g key={n.id} className="gnode" role="button" tabIndex={on ? 0 : -1} aria-label={name} aria-pressed={sel}
              onClick={() => onSelect(n.id)} onKeyDown={keyed(n)} opacity={on ? 1 : 0.18} transform={`translate(${p.x} ${p.y})`}>
              <circle className="hit" r="20" />
              <circle className="focus-ring" r="21" fill="none" stroke="transparent" />
              {sel ? <circle r="20" fill="none" stroke="#2f3fd0" strokeWidth="2.5" /> : null}
              <circle className="shape" r="12.5" fill={tone.fill} stroke={tone.stroke} strokeWidth="3" />
              {on ? (
                <text y="32" textAnchor="middle" fontFamily="Geist Mono, ui-monospace, monospace" fontSize="13" fill="#16181d"
                  stroke="#fff" strokeWidth="4" paintOrder="stroke" strokeLinejoin="round">
                  {n.id}
                </text>
              ) : null}
            </g>
          );
        }
        const mark = KIND_MARK[n.kind] || String(n.kind || '?').slice(0, 2).toUpperCase();
        return (
          <g key={n.id} className="gnode" role="button" tabIndex={on ? 0 : -1} aria-label={name} aria-pressed={sel}
            onClick={() => onSelect(n.id)} onKeyDown={keyed(n)} opacity={on ? 1 : 0.18} transform={`translate(${p.x} ${p.y})`}>
            <rect className="hit" x="-22" y="-22" width="44" height="44" />
            <rect className="focus-ring" x="-23" y="-23" width="46" height="46" rx="11" fill="none" stroke="transparent" />
            {sel ? <rect x="-23" y="-23" width="46" height="46" rx="11" fill="none" stroke="#2f3fd0" strokeWidth="2.5" /> : null}
            <rect className="shape" x="-18" y="-18" width="36" height="36" rx="8" fill="#16181d" stroke="#16181d" strokeWidth="0" />
            <text textAnchor="middle" dy="0.35em" fontSize="13" fontWeight="600" fill="#fff" fontFamily="Geist, system-ui, sans-serif">
              {mark}
            </text>
            {on && n.label ? (
              <text x="24" dy="0.35em" fontSize="13" fontWeight="600" fill="#16181d" stroke="#fff" strokeWidth="4"
                paintOrder="stroke" strokeLinejoin="round" fontFamily="Geist, system-ui, sans-serif">
                {n.label}
              </text>
            ) : null}
          </g>
        );
      })}
    </svg>
  );
}
