import { useEffect, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { api, REVIEWER, reportPdfUrl } from '../api.js';
import { useAsync, useDocumentTitle } from '../hooks.js';
import {
  DECISION_DONE, explanationSource, fmt, fmtDateTime, fmtTime, maskAadhaar, REC_COLOR, REC_LABEL, sha256Hex, signed, signalBy,
} from '../util.js';
import FlashMark from '../components/FlashMark.jsx';
import Icon from '../components/Icon.jsx';
import RefText from '../components/RefText.jsx';
import { SimTag } from '../components/Pills.jsx';
import { ErrorState, LoadingBlock, Spinner } from '../components/States.jsx';

const DECISION_TINT = {
  approve: ['#e6f3ec', '#1d7a46', '#14532f'],
  reject: ['#fbe9e7', '#c4291c', '#7a1d14'],
  recapture: ['#eceffd', '#2f3fd0', '#1f2b9e'],
};

function effectOf(signal, contributions) {
  const keys = Object.keys(signal.features || {});
  if (!keys.length) return null;
  const hits = (contributions || []).filter((c) => keys.includes(c.feature));
  if (!hits.length) return null;
  return hits.reduce((a, c) => a + c.value, 0);
}

function useEvidenceHashes(session) {
  const [hashes, setHashes] = useState([]);
  useEffect(() => {
    if (!session) return undefined;
    let live = true;
    const f = session.frames || {};
    const doc = signalBy(session, 'document');
    const items = [
      ['ID photo crop', f.id_face],
      ['Selfie frame', f.selfie],
      ['Challenge frame', f.challenge],
      ['ELA heatmap of ID document', doc?.evidence?.ela_heatmap],
    ].filter(([, v]) => v);
    Promise.all(items.map(async ([k, v]) => [k, await sha256Hex(v)])).then((r) => live && setHashes(r));
    return () => {
      live = false;
    };
  }, [session]);
  return hashes;
}

function SignBar({ session, onSigned }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const rec = session.recommendation?.decision;
  const canAuto = ['approve', 'reject', 'recapture'].includes(rec);

  async function sign() {
    setBusy(true);
    setError(null);
    try {
      onSigned(await api.decide(session.id, rec, 'Signed from audit report'));
    } catch (e) {
      setError(e);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="no-print" style={{ display: 'flex', flexWrap: 'wrap', justifyContent: 'space-between', alignItems: 'center', gap: 12 }}>
      <Link to={`/review/${encodeURIComponent(session.id)}`} className="icon-link" style={{ fontSize: 14, fontWeight: 400 }}>
        <Icon name="back" />
        Back to session {session.id}
      </Link>
      <div className="btn-row">
        {session.decision ? null : canAuto ? (
          <button type="button" className="btn" onClick={sign} disabled={busy}>
            {busy ? <Spinner /> : <Icon name="lock" />}
            Sign and lock as {REC_LABEL[rec]}
          </button>
        ) : (
          <Link className="btn" to={`/review/${encodeURIComponent(session.id)}`}>
            Choose a decision to sign
          </Link>
        )}
        <a className="btn primary" href={reportPdfUrl(session.id)} download>
          <Icon name="download" />
          Download PDF
        </a>
      </div>
      {error ? (
        <p role="alert" style={{ margin: 0, width: '100%', color: 'var(--reject)', fontSize: 14 }}>
          Not signed: {error.message}
        </p>
      ) : null}
    </div>
  );
}

export default function Report() {
  const { id } = useParams();
  const { data: s, error, loading, reload, setData } = useAsync((signal) => api.session(id, { signal }), [id]);
  useDocumentTitle(`Report ${id}`);
  const hashes = useEvidenceHashes(s);

  if (loading && !s) {
    return (
      <main className="main">
        <div className="report-wrap">
          <article className="report">
            <LoadingBlock lines={10} label="Loading report" />
          </article>
        </div>
      </main>
    );
  }
  if (error) {
    return (
      <main className="main">
        <div className="report-wrap">
          <section className="panel">
            <ErrorState error={error} title="Could not build this report" onRetry={reload}>
              <Link to="/review">Back to the review queue</Link>
            </ErrorState>
          </section>
        </div>
      </main>
    );
  }
  if (!s) return null;

  const rec = s.recommendation || {};
  const d = s.decision;
  const a = s.applicant || {};
  const tint = DECISION_TINT[d?.decision] || ['#f4f4f1', '#16181d', '#5d6370'];
  const ex = s.explanation || {};
  const iv = rec.interval || [];
  const now = new Date().toISOString();

  return (
    <main className="main">
      <div className="report-wrap">
        <SignBar session={s} onSigned={setData} />

        <article className="report" aria-label={`Identity verification report for session ${s.id}`}>
          <header className="report-head">
            <div>
              <div style={{ display: 'flex', alignItems: 'center', gap: 8, fontWeight: 600, fontSize: 15 }}>
                <FlashMark small />
                Veridion
              </div>
              <h1 style={{ margin: '10px 0 0', fontSize: 26, fontWeight: 600, letterSpacing: '-0.02em', lineHeight: 1.2 }}>
                Identity verification report
              </h1>
              <p style={{ margin: '4px 0 0', color: 'var(--muted)' }}>Concurrent audit of a video-KYC session under RBI V-CIP</p>
            </div>
            <dl>
              <dt>Report</dt>
              <dd className="num">VR-{s.id}</dd>
              <dt>Session</dt>
              <dd className="num">{s.id}</dd>
              <dt>Session started</dt>
              <dd>{fmtDateTime(s.created_at)}</dd>
              <dt>Generated</dt>
              <dd>{fmtDateTime(now)}</dd>
              <dt>Institution</dt>
              <dd>Demo Bank</dd>
            </dl>
          </header>

          <section className="summary-tiles">
            <div className="tile" style={{ background: tint[0] }}>
              <div className="k" style={{ color: tint[2] }}>Final decision</div>
              <div className="v" style={{ color: tint[1] }}>{d ? DECISION_DONE[d.decision] || d.decision : 'Not yet decided'}</div>
              <div className="k" style={{ color: tint[2] }}>{d ? `by ${d.reviewer}, ${fmtTime(d.at)}` : `Awaiting ${REVIEWER}`}</div>
            </div>
            <div className="tile">
              <div className="k">Identity-risk score</div>
              <div className="v num" style={{ fontWeight: 500 }}>{fmt(rec.score)}</div>
              <div className="k">{iv.length === 2 ? `Interval ${fmt(iv[0])} to ${fmt(iv[1])}` : 'No interval'}</div>
            </div>
            <div className="tile">
              <div className="k">System recommendation</div>
              <div className="v" style={{ color: REC_COLOR[rec.decision] }}>{REC_LABEL[rec.decision] || '–'}</div>
              <div className="k">
                {d ? (d.decision === rec.decision ? 'Reviewer agreed' : 'Reviewer overrode the recommendation') : 'Pending review'}
              </div>
            </div>
          </section>

          <section>
            <h2>Applicant</h2>
            <p style={{ margin: 0 }}>
              {a.name || '–'} (sample) · {a.product || '–'} · DOB <span className="num">{a.dob || '–'}</span> · Aadhaar{' '}
              <span className="num">{maskAadhaar(a.aadhaar)}</span> · PAN <span className="num">{a.pan || '–'}</span>
              {s.scenario ? <> · Red-team scenario <span className="num">{s.scenario}</span></> : null}
            </p>
          </section>

          <section>
            <h2>Signals and their effect on the score</h2>
            <div className="scroll-x">
              <table style={{ width: '100%', borderCollapse: 'collapse', minWidth: 600 }}>
                <thead>
                  <tr>
                    <th>Ref</th>
                    <th>Signal</th>
                    <th>Finding</th>
                    <th style={{ textAlign: 'right' }}>Confidence</th>
                    <th style={{ textAlign: 'right' }}>Effect</th>
                  </tr>
                </thead>
                <tbody>
                  {(s.signals || []).map((sig) => {
                    const eff = effectOf(sig, s.contributions);
                    return (
                      <tr key={sig.id || sig.agent}>
                        <td className="num">{sig.id}</td>
                        <td style={{ fontWeight: 500 }}>
                          {sig.name}
                          {sig.simulated ? <SimTag /> : null}
                        </td>
                        <td>{sig.summary}</td>
                        <td className="num" style={{ textAlign: 'right' }}>{fmt(sig.confidence)}</td>
                        <td className="num" style={{
                          textAlign: 'right', whiteSpace: 'nowrap',
                          color: eff == null || Math.abs(eff) < 0.005 ? 'var(--muted)' : eff > 0 ? 'var(--reject)' : 'var(--primary)',
                        }}>
                          {eff == null ? '–' : signed(eff)}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </section>

          <section>
            <h2>Explanation</h2>
            <p style={{ margin: 0 }}>{ex.text ? <RefText text={ex.text} /> : 'No explanation was generated.'}</p>
            {ex.counterfactual ? <p style={{ margin: '8px 0 0' }}>{ex.counterfactual}</p> : null}
            <p style={{ margin: '8px 0 0', color: 'var(--muted)' }}>
              {explanationSource(ex.source)}
              {String(ex.source || '').toLowerCase().includes('gemma')
                ? ` (${ex.source}, on-prem), from the signal values above. The model did not make the decision.`
                : '. Written from a fixed template using the signal values above.'}
            </p>
          </section>

          <section style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(260px, 1fr))', gap: 24 }}>
            <div>
              <h2>Evidence kept</h2>
              {hashes.length ? (
                <ul style={{ margin: 0, paddingLeft: 18 }}>
                  {hashes.map(([k, h]) => (
                    <li key={k}>
                      {k}, <span className="num">{h ? `sha256 ${h.slice(0, 4)}…${h.slice(-4)}` : 'hash unavailable'}</span>
                    </li>
                  ))}
                </ul>
              ) : (
                <p style={{ margin: 0, color: 'var(--muted)' }}>No image evidence stored for this session.</p>
              )}
            </div>
            <div>
              <h2>Methods used</h2>
              <ul style={{ margin: 0, paddingLeft: 18 }}>
                {(s.signals || []).map((sig) => (
                  <li key={sig.id || sig.agent}>
                    {sig.name}: {sig.method || 'not stated'}
                  </li>
                ))}
                <li>Explanations: {ex.source || 'template'}</li>
              </ul>
            </div>
          </section>

          <section className="tile" style={{ color: 'var(--ink-2)', fontSize: 14 }}>
            All processing ran on the bank's own servers; no applicant data was sent to a third party. Evidence hashes are
            SHA-256 of the stored images. Records are kept as the PMLA record-keeping rules require.
          </section>

          <footer style={{ display: 'flex', flexWrap: 'wrap', justifyContent: 'space-between', alignItems: 'flex-end', gap: 20, borderTop: '1px solid #e6e6e2', paddingTop: 16 }}>
            <div>
              <div style={{ fontSize: 13, color: 'var(--muted)' }}>Concurrent auditor</div>
              <div style={{ fontSize: 16, fontWeight: 600 }}>{d?.reviewer || REVIEWER}, Demo Bank KYC operations</div>
            </div>
            <div className={`stamp${d ? ' signed' : ''}`}>{d ? `Signed and locked ${fmtTime(d.at)}` : 'Awaiting signature'}</div>
          </footer>
        </article>
        <p style={{ margin: 0, fontSize: 13, color: 'var(--muted)' }}>
          Sample report. All people and IDs are specimens invented for the demo.
        </p>
      </div>
    </main>
  );
}
