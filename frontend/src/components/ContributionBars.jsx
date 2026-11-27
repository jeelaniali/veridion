import { signed } from '../util.js';

export default function ContributionBars({ contributions }) {
  const list = [...(contributions || [])].sort((a, b) => Math.abs(b.value) - Math.abs(a.value));
  const max = Math.max(0.0001, ...list.map((c) => Math.abs(c.value)));
  return (
    <section className="panel" aria-labelledby="contrib-h">
      <h2 id="contrib-h">What drove the score</h2>
      <p style={{ margin: '4px 0 14px', fontSize: 14, color: 'var(--muted)' }}>
        Contribution of each signal to the risk score. Red raises risk, blue lowers it.
      </p>
      {list.length ? (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
          {list.map((c) => (
            <div className="contrib" key={c.feature}>
              <span>{c.label || c.feature}</span>
              <div className="track">
                <div
                  className="bar"
                  style={{
                    width: `${(Math.abs(c.value) / max) * 100}%`,
                    background: c.value > 0 ? 'var(--reject)' : 'var(--primary)',
                  }}
                />
              </div>
              <span className="num" style={{ textAlign: 'right' }}>
                {signed(c.value)}
              </span>
            </div>
          ))}
        </div>
      ) : (
        <p className="panel-note">No contributions recorded.</p>
      )}
    </section>
  );
}
