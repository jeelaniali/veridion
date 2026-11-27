import { fmt, rgbCss } from '../util.js';
import { SimTag } from './Pills.jsx';

const W = 800;

function dominant(color) {
  if (!Array.isArray(color)) return 0;
  let best = 0;
  for (let i = 1; i < 3; i++) if (color[i] > color[best]) best = i;
  return best;
}

function activeAt(schedule, t) {
  for (let i = schedule.length - 1; i >= 0; i--) if (t >= schedule[i].t0) return schedule[i];
  return null;
}

// Flash-response evidence: what the screen sent, how the skin colour responded, and a
// chromaticity line for the dominant channel of whichever flash was on screen at that moment.
export default function FlashChart({ signal }) {
  const ev = signal?.evidence || {};
  const schedule = (ev.schedule || []).filter((s) => s && s.t0 != null && s.t1 != null);
  const response = (ev.response || []).filter((p) => p && p.t != null);

  const lag = ev.lag_ms;
  const title =
    !signal
      ? 'Flash-response timing'
      : lag != null && Number.isFinite(lag)
        ? `Flash-response timing: skin lags the screen by ${Math.round(lag)} ms`
        : 'Flash-response timing';

  if (!signal || schedule.length === 0) {
    return (
      <section className="panel" aria-labelledby="flash-h">
        <h2 id="flash-h">{title}</h2>
        <p className="panel-note" style={{ margin: '8px 0 0' }}>
          {signal ? signal.summary : 'No flash data was recorded for this session.'}
        </p>
      </section>
    );
  }

  const t0 = schedule[0].t0 - 150;
  const t1 = schedule[schedule.length - 1].t1 + 300;
  const span = Math.max(1, t1 - t0);
  const x = (t) => ((t - t0) / span) * W;
  const pts = response.filter((p) => p.t >= t0 && p.t <= t1);

  // per-channel min-max so the measured strip shows the colour shift clearly
  const ch = ['r', 'g', 'b'];
  const lo = ch.map((c) => Math.min(...pts.map((p) => p[c])));
  const hi = ch.map((c) => Math.max(...pts.map((p) => p[c])));
  const stretch = (p) =>
    ch.map((c, i) => Math.round(hi[i] - lo[i] < 1e-6 ? 128 : ((p[c] - lo[i]) / (hi[i] - lo[i])) * 255));

  // dominant-channel chromaticity line
  const series = pts
    .map((p) => {
      const s = activeAt(schedule, p.t);
      if (!s) return null;
      const sum = p.r + p.g + p.b;
      if (sum <= 0) return null;
      return { t: p.t, v: [p.r, p.g, p.b][dominant(s.color)] / sum };
    })
    .filter(Boolean);
  const vMin = series.length ? Math.min(...series.map((s) => s.v)) : 0;
  const vMax = series.length ? Math.max(...series.map((s) => s.v)) : 1;
  const pad = (vMax - vMin) * 0.12 || 0.01;
  const H = 120;
  const y = (v) => H - 8 - ((v - (vMin - pad)) / (vMax - vMin + 2 * pad)) * (H - 16);
  const path = series.map((s, i) => `${i ? 'L' : 'M'}${x(s.t).toFixed(1)},${y(s.v).toFixed(1)}`).join('');

  const ticks = [];
  const stepMs = span > 2400 ? 500 : 250;
  for (let t = 0; t <= span; t += stepMs) ticks.push(t);

  const segW = (p, i) => {
    const next = pts[i + 1];
    return Math.max(1, x(next ? next.t : p.t + 33) - x(p.t));
  };

  return (
    <section className="panel" aria-labelledby="flash-h">
      <div className="panel-head">
        <h2 id="flash-h">
          {title}
          {signal.simulated ? <SimTag /> : null}
        </h2>
        <span className="panel-note">{signal.summary}</span>
      </div>

      <div className="flash-rows">
        <div className="flash-row">
          <span>Screen sends</span>
          <svg viewBox={`0 0 ${W} 30`} preserveAspectRatio="none" width="100%" height="30" role="img"
            aria-label={`${schedule.length} colour flashes sent by the screen`} style={{ borderRadius: 4, background: '#f2f2ef' }}>
            {schedule.map((s, i) => (
              <rect key={i} x={x(s.t0)} y="0" width={Math.max(1, x(s.t1) - x(s.t0))} height="30" fill={rgbCss(s.color)} />
            ))}
          </svg>
        </div>
        <div className="flash-row">
          <span>Skin response</span>
          {pts.length ? (
            <svg viewBox={`0 0 ${W} 30`} preserveAspectRatio="none" width="100%" height="30" role="img"
              aria-label="Measured face colour, contrast-stretched" style={{ borderRadius: 4, background: '#f2f2ef' }}>
              {pts.map((p, i) => (
                <rect key={i} x={x(p.t)} y="0" width={segW(p, i) + 0.5} height="30" fill={rgbCss(stretch(p))} />
              ))}
            </svg>
          ) : (
            <span className="muted">No face samples recorded</span>
          )}
        </div>
        <div className="flash-row">
          <span>
            Chromaticity
            <br />
            <span className="muted" style={{ fontSize: 13 }}>dominant channel</span>
          </span>
          <svg viewBox={`0 0 ${W} ${H}`} preserveAspectRatio="none" width="100%" height={H} role="img"
            aria-label="Line of the face's dominant-channel chromaticity over time" style={{ background: '#fafaf8', borderRadius: 4 }}>
            {schedule.map((s, i) => (
              <line key={i} x1={x(s.t0)} x2={x(s.t0)} y1="0" y2={H} stroke="#d9dbd6" strokeWidth="1" vectorEffect="non-scaling-stroke" />
            ))}
            {path ? <path d={path} fill="none" stroke="#16181d" strokeWidth="2" vectorEffect="non-scaling-stroke" strokeLinejoin="round" /> : null}
          </svg>
        </div>
        <div className="flash-row" style={{ fontSize: 13, color: 'var(--muted)' }}>
          <span />
          <div className="num" style={{ position: 'relative', height: 18 }}>
            {ticks.map((t) => (
              <span key={t} style={{ position: 'absolute', left: `${(t / span) * 100}%`, transform: t === 0 ? 'none' : 'translateX(-50%)' }}>
                {(t / 1000).toFixed(stepMs < 500 ? 2 : 1)} s
              </span>
            ))}
          </div>
        </div>
      </div>

      <div className="flash-figs">
        <span>Lag <b className="num">{lag != null ? `${Math.round(lag)} ms` : '–'}</b></span>
        <span>Jitter <b className="num">{ev.jitter_ms != null ? `${fmt(ev.jitter_ms, 1)} ms` : '–'}</b></span>
        <span>Amplitude <b className="num">{fmt(ev.amplitude, 3)}</b></span>
        <span>Flashes <b className="num">{schedule.length}</b></span>
        <span>Frames sampled <b className="num">{response.length}</b></span>
      </div>
      {signal.method ? <p className="panel-note" style={{ margin: '8px 0 0' }}>Method: {signal.method}</p> : null}
    </section>
  );
}
