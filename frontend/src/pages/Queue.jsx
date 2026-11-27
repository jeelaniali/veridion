import { Link, useSearchParams } from 'react-router-dom';
import { api } from '../api.js';
import { useAsync, useDocumentTitle } from '../hooks.js';
import { fmt, scoreColor } from '../util.js';
import { RecPill } from '../components/Pills.jsx';
import { EmptyState, ErrorState, Skeleton } from '../components/States.jsx';

const TABS = [
  { key: 'all', label: 'All', stat: 'pending' },
  { key: 'reject', label: 'Reject', stat: 'reject' },
  { key: 'live_call', label: 'Live call', stat: 'live_call' },
  { key: 'recapture', label: 'Re-capture', stat: 'recapture' },
];

function dueText(m) {
  if (m == null) return '–';
  if (m < 0) return `${Math.abs(Math.round(m))} min late`;
  if (m >= 120) return `${Math.round(m / 60)} h`;
  return `${Math.round(m)} min`;
}

function ClusterBanner({ cluster }) {
  if (!cluster) return null;
  const links = (cluster.links || []).slice(0, 2).map((l) => l.label).filter(Boolean);
  const inQueue = cluster.in_queue ?? cluster.pending;
  return (
    <div className="notice warm">
      <span>
        <b style={{ fontWeight: 600 }}>Cluster {cluster.id}:</b>{' '}
        <span className="num">{cluster.size}</span> applications are linked
        {links.length ? ` through ${links.join(' and ')}` : ''}
        {cluster.risk != null ? (
          <>
            , cluster risk <span className="num">{fmt(cluster.risk)}</span>
          </>
        ) : null}
        .{inQueue != null ? ` ${inQueue} are in this queue.` : ''}
      </span>
      <Link to={`/rings?cluster=${encodeURIComponent(cluster.id)}`} style={{ fontWeight: 500 }}>
        Open in Ring Radar
      </Link>
    </div>
  );
}

function SkeletonRows() {
  return Array.from({ length: 6 }).map((_, i) => (
    <div className="qrow" key={i} aria-hidden="true">
      <Skeleton h={14} w={64} />
      <Skeleton h={14} w="70%" />
      <Skeleton h={14} w="60%" />
      <Skeleton h={14} />
      <Skeleton h={14} w="80%" />
      <Skeleton h={22} w={90} />
      <Skeleton h={14} w={50} style={{ marginLeft: 'auto' }} />
    </div>
  ));
}

export default function Queue() {
  useDocumentTitle('Review queue');
  const [params, setParams] = useSearchParams();
  const filter = TABS.some((t) => t.key === params.get('filter')) ? params.get('filter') : 'all';
  const { data, error, loading, reload } = useAsync((signal) => api.queue(filter, { signal }), [filter]);
  const stats = data?.stats || {};
  const items = data?.items || [];

  return (
    <main className="main">
      <div className="container" style={{ gap: 18 }}>
        <div className="page-head">
          <div>
            <h1 className="page-title">Review queue</h1>
            <p className="page-sub">
              {data ? (
                <>
                  <span className="num">{stats.pending ?? items.length}</span> sessions need a second official before
                  activation. <span className="num">{stats.auto_approved_today ?? 0}</span> were approved automatically
                  today.
                </>
              ) : (
                'Sessions waiting for a second official before activation.'
              )}
            </p>
          </div>
          <div className="tabs" role="tablist" aria-label="Filter by recommendation">
            {TABS.map((t) => (
              <button
                key={t.key}
                type="button"
                role="tab"
                className="tab"
                aria-selected={filter === t.key}
                onClick={() => setParams(t.key === 'all' ? {} : { filter: t.key })}
              >
                {t.label} <span className="num">{stats[t.stat] ?? '–'}</span>
              </button>
            ))}
          </div>
        </div>

        <ClusterBanner cluster={data?.top_cluster} />

        <section className="panel" style={{ padding: 0, overflow: 'hidden' }} aria-busy={loading}>
          {error ? (
            <ErrorState error={error} title="Could not load the queue" onRetry={reload} />
          ) : (
            <div className="qtable" role="table" aria-label="Sessions awaiting review">
              <div className="qrow head" role="row">
                <span role="columnheader">Session</span>
                <span role="columnheader">Applicant</span>
                <span role="columnheader">Product</span>
                <span role="columnheader">Risk</span>
                <span role="columnheader">Top signal</span>
                <span role="columnheader">Recommended</span>
                <span role="columnheader" style={{ textAlign: 'right' }}>Audit due</span>
              </div>
              {loading && !data ? <SkeletonRows /> : null}
              {data && !items.length ? (
                <EmptyState title="Nothing waiting here">
                  {filter === 'all'
                    ? 'Every session has been reviewed. New sessions appear here as applicants finish their live check.'
                    : 'No sessions in this filter right now.'}
                </EmptyState>
              ) : null}
              {items.map((r) => {
                const col = scoreColor(r.score);
                return (
                  <Link className="qrow" role="row" key={r.id} to={`/review/${encodeURIComponent(r.id)}`}
                    style={{ opacity: loading ? 0.6 : 1 }}>
                    <span className="num" role="cell">{r.id}</span>
                    <span role="cell" style={{ fontWeight: 500 }}>{r.name}</span>
                    <span role="cell" style={{ color: 'var(--ink-2)' }}>{r.product}</span>
                    <span role="cell" className="riskbar">
                      <b className="num" style={{ fontWeight: 500, color: col }}>{fmt(r.score)}</b>
                      <span className="track">
                        <span className="fill" style={{ width: `${Math.max(0, Math.min(1, r.score || 0)) * 100}%`, background: col }} />
                      </span>
                    </span>
                    <span role="cell" style={{ color: 'var(--ink-2)' }}>{r.top_signal}</span>
                    <span role="cell"><RecPill rec={r.recommendation} /></span>
                    <span role="cell" className="num" style={{
                      textAlign: 'right',
                      color: r.due_minutes != null && r.due_minutes < 10 ? 'var(--reject)' : 'var(--ink-2)',
                      fontWeight: r.due_minutes != null && r.due_minutes < 10 ? 500 : 400,
                    }}>
                      {dueText(r.due_minutes)}
                    </span>
                  </Link>
                );
              })}
            </div>
          )}
        </section>
        <p style={{ margin: 0, fontSize: 13, color: 'var(--muted)' }}>
          Sample data for the demo. Sorted by audit deadline, then risk.
        </p>
      </div>
    </main>
  );
}
