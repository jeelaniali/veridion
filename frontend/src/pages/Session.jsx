import { Link, useParams } from 'react-router-dom';
import { api } from '../api.js';
import { useAsync, useDocumentTitle } from '../hooks.js';
import { fmtDateTime, signalBy } from '../util.js';
import DecisionPanel from '../components/DecisionPanel.jsx';
import FaceEvidence from '../components/FaceEvidence.jsx';
import FlashChart from '../components/FlashChart.jsx';
import DocumentPanel from '../components/DocumentPanel.jsx';
import DeviceBehaviourPanel from '../components/DeviceBehaviourPanel.jsx';
import ContributionBars from '../components/ContributionBars.jsx';
import AgentTimeline from '../components/AgentTimeline.jsx';
import AuditNote from '../components/AuditNote.jsx';
import SignalList from '../components/SignalList.jsx';
import Icon from '../components/Icon.jsx';
import { ErrorState, LoadingBlock, Skeleton } from '../components/States.jsx';

const LANG = { en: 'English', hi: 'Hindi', ta: 'Tamil' };

function SessionSkeleton() {
  return (
    <>
      <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
        <Skeleton h={34} w="min(360px, 80%)" />
        <Skeleton h={16} w="min(520px, 90%)" />
      </div>
      <div className="split">
        <div className="split-main">
          {[0, 1, 2].map((i) => (
            <section className="panel" key={i}>
              <LoadingBlock lines={5} label="Loading session evidence" />
            </section>
          ))}
        </div>
        <div className="split-side">
          {[0, 1].map((i) => (
            <section className="panel" key={i}>
              <LoadingBlock lines={6} />
            </section>
          ))}
        </div>
      </div>
    </>
  );
}

export default function Session() {
  const { id } = useParams();
  const { data: s, error, loading, reload, setData } = useAsync((signal) => api.session(id, { signal }), [id]);
  useDocumentTitle(s ? `${s.applicant?.name || 'Session'} ${s.id}` : `Session ${id}`);

  const simulated = (s?.signals || []).some((x) => x.simulated);
  const a = s?.applicant || {};

  return (
    <main className="main">
      <div className="container">
        <div className="crumbs">
          <Link to="/review">Review queue</Link> / Session <span className="num">{id}</span>
        </div>

        {loading && !s ? <SessionSkeleton /> : null}
        {error ? (
          <section className="panel">
            <ErrorState
              error={error}
              title={error.status === 404 ? `Session ${id} was not found` : 'Could not load this session'}
              onRetry={error.status === 404 ? undefined : reload}
            />
          </section>
        ) : null}

        {s ? (
          <>
            <section style={{ display: 'flex', flexWrap: 'wrap', gap: 20, alignItems: 'flex-start', justifyContent: 'space-between' }}>
              <div style={{ flex: '1 1 420px' }}>
                <h1 className="page-title">{a.name || 'Unnamed applicant'}</h1>
                <p className="page-sub">
                  {a.product || 'Product not given'} · video KYC started {fmtDateTime(s.created_at)}
                  {a.language ? ` · ${LANG[a.language] || a.language}` : ''} · <span className="num">{s.id}</span>
                  {s.scenario ? (
                    <>
                      {' '}
                      · Red-team scenario <span className="num">{s.scenario}</span>
                    </>
                  ) : null}
                </p>
              </div>
              <DecisionPanel session={s} onDecided={setData} />
            </section>

            {simulated ? (
              <div className="notice warm" role="note">
                <div className="notice-body">
                  <Icon name="info" />
                  <span>
                    <b style={{ fontWeight: 600 }}>Simulated scenario.</b> Signals tagged Simulated were computed from
                    synthetic liveness telemetry, not a live camera. Document forensics ran on a real specimen image.
                  </span>
                </div>
                <Link to="/redteam">Red-team console</Link>
              </div>
            ) : null}

            <div className="split">
              <div className="split-main">
                <FaceEvidence session={s} />
                <FlashChart signal={signalBy(s, 'flash')} />
                <DocumentPanel signal={signalBy(s, 'document')} />
                <DeviceBehaviourPanel device={signalBy(s, 'device')} behaviour={signalBy(s, 'behaviour')} />
                <SignalList signals={s.signals} />
              </div>
              <aside className="split-side" aria-label="Score and audit">
                <ContributionBars contributions={s.contributions} />
                <AgentTimeline timeline={s.timeline} />
                <AuditNote session={s} />
              </aside>
            </div>
          </>
        ) : null}
      </div>
    </main>
  );
}
