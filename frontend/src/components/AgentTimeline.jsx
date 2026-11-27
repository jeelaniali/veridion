import { fmt, LEVEL_COLOR, levelOf } from '../util.js';

export default function AgentTimeline({ timeline }) {
  const items = timeline || [];
  return (
    <section className="panel" aria-labelledby="tl-h">
      <div className="panel-head" style={{ marginBottom: 8 }}>
        <h2 id="tl-h">Agent timeline</h2>
        <span style={{ fontSize: 13, color: 'var(--muted)' }}>Confidence per agent</span>
      </div>
      {items.length ? (
        <ol className="timeline">
          {items.map((a, i) => (
            <li key={i}>
              <span className="num muted">{a.t}</span>
              <i className="dot" aria-hidden="true" style={{ background: LEVEL_COLOR[levelOf(a.level)] }} />
              <span>
                <b style={{ fontWeight: 600 }}>{a.name}</b> {a.what}
              </span>
              <span className="num" style={{ textAlign: 'right', color: 'var(--ink-2)' }}>
                {fmt(a.confidence)}
              </span>
            </li>
          ))}
        </ol>
      ) : (
        <p className="panel-note">No agent steps recorded.</p>
      )}
    </section>
  );
}
