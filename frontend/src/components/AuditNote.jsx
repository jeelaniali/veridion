import { Link } from 'react-router-dom';
import { explanationSource } from '../util.js';
import RefText from './RefText.jsx';

export default function AuditNote({ session }) {
  const ex = session.explanation || {};
  const cluster = session.cluster;
  return (
    <section className="panel" aria-labelledby="note-h">
      <div className="panel-head">
        <h2 id="note-h">Audit note</h2>
        <span style={{ fontSize: 13, color: 'var(--muted)' }}>{explanationSource(ex.source)}</span>
      </div>
      {ex.text ? (
        <p style={{ margin: '12px 0 0', fontSize: 15, lineHeight: 1.6 }}>
          <RefText text={ex.text} />
        </p>
      ) : (
        <p className="panel-note">No explanation was generated.</p>
      )}
      {ex.counterfactual ? (
        <p style={{ margin: '10px 0 0', fontSize: 14, color: 'var(--muted)' }}>{ex.counterfactual}</p>
      ) : null}
      <div style={{ display: 'flex', flexWrap: 'wrap', gap: '4px 20px', marginTop: 10 }}>
        <Link className="icon-link" to={`/review/${encodeURIComponent(session.id)}/report`}>
          Open audit report
        </Link>
        {cluster ? (
          <Link className="icon-link" to={`/rings?cluster=${encodeURIComponent(cluster.id)}`}>
            Open cluster {cluster.id} in Ring Radar
          </Link>
        ) : null}
      </div>
    </section>
  );
}
