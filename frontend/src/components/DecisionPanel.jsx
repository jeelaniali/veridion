import { useState } from 'react';
import { Link } from 'react-router-dom';
import { api } from '../api.js';
import { DECISION_DONE, fmt, fmtTime, REC_COLOR, REC_LABEL, scoreColor } from '../util.js';
import Icon from './Icon.jsx';
import { Spinner } from './States.jsx';

const ACTIONS = [
  { decision: 'approve', label: 'Approve', cls: '' },
  { decision: 'recapture', label: 'Ask to re-capture', cls: '' },
  { decision: 'reject', label: 'Reject', cls: 'reject' },
];

export default function DecisionPanel({ session, onDecided }) {
  const [busy, setBusy] = useState(null);
  const [error, setError] = useState(null);
  const rec = session.recommendation || {};
  const decision = session.decision;
  const iv = Array.isArray(rec.interval) ? rec.interval : null;
  const half = iv ? (iv[1] - iv[0]) / 2 : null;

  async function decide(d) {
    setBusy(d);
    setError(null);
    try {
      const updated = await api.decide(session.id, d);
      onDecided(updated);
    } catch (e) {
      setError(e);
    } finally {
      setBusy(null);
    }
  }

  return (
    <div className="decision-box" aria-label="Decision">
      <div style={{ display: 'flex', alignItems: 'baseline', gap: 10, flexGrow: 1 }}>
        <span className="bigscore" style={{ color: scoreColor(rec.score) }}>
          {fmt(rec.score)}
        </span>
        <span style={{ fontSize: 14, color: 'var(--muted)' }}>
          risk{half != null ? <span className="num"> ±{fmt(half)}</span> : null}
          {iv ? (
            <span className="num">
              {' '}
              ({fmt(iv[0])}–{fmt(iv[1])})
            </span>
          ) : null}
          <br />
          Recommended: <b style={{ color: REC_COLOR[rec.decision] || 'inherit' }}>{REC_LABEL[rec.decision] || '–'}</b>
        </span>
      </div>

      {decision ? (
        <div style={{ display: 'flex', alignItems: 'center', gap: 8, fontSize: 14 }} role="status">
          <Icon name="lock" />
          <span>
            <b style={{ fontWeight: 600 }}>
              {DECISION_DONE[decision.decision] || decision.decision} by {decision.reviewer}
            </b>
            <span className="muted">
              , {fmtTime(decision.at)}
              {decision.signed ? ', audit note signed' : ''}
            </span>
          </span>
        </div>
      ) : (
        <div className="btn-row">
          {ACTIONS.map((a) => (
            <button
              key={a.decision}
              type="button"
              className={`btn ${a.cls}`}
              disabled={busy !== null}
              onClick={() => decide(a.decision)}
            >
              {busy === a.decision ? <Spinner /> : null}
              {a.label}
            </button>
          ))}
        </div>
      )}

      <Link to={`/review/${encodeURIComponent(session.id)}/report`} className="icon-link" style={{ fontSize: 14 }}>
        <Icon name="download" />
        Audit report
      </Link>

      {error ? (
        <p role="alert" style={{ margin: 0, width: '100%', fontSize: 14, color: 'var(--reject)' }}>
          Decision not saved: {error.message}
        </p>
      ) : null}
      {rec.reason ? (
        <p style={{ margin: 0, width: '100%', fontSize: 14, color: 'var(--muted)' }}>{rec.reason}</p>
      ) : null}
    </div>
  );
}
