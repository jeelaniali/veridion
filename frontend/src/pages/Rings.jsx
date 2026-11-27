import { useMemo, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { api } from '../api.js';
import { useAsync, useDocumentTitle, useToast } from '../hooks.js';
import { fmt, scoreColor } from '../util.js';
import RingGraph, { appTone, KIND_NAME } from '../components/RingGraph.jsx';
import Toast from '../components/Toast.jsx';
import { EmptyState, ErrorState, LoadingBlock, Skeleton } from '../components/States.jsx';

const TONE_TEXT = {
  reject: 'Pending, recommended reject.',
  review: 'Pending, sent to review.',
  opened: 'Account already opened before the cluster was found. Recommend freeze and re-KYC.',
};
const TONE_DOT = { reject: '#c4291c', review: '#e7a24a', opened: '#fff' };

function Dot({ tone }) {
  return (
    <i aria-hidden="true" style={{
      width: 10, height: 10, borderRadius: '50%', display: 'inline-block', flex: 'none',
      background: TONE_DOT[tone], border: tone === 'opened' ? '2px solid #16181d' : 'none', boxSizing: 'border-box',
    }} />
  );
}

export default function Rings() {
  useDocumentTitle('Ring Radar');
  const [params, setParams] = useSearchParams();
  const { data, error, loading, reload } = useAsync((signal) => api.graph({ signal }), []);
  const [selected, setSelected] = useState(null);
  const [toast, showToast] = useToast();

  const nodes = data?.nodes || [];
  const edges = data?.edges || [];
  const clusters = useMemo(() => [...(data?.clusters || [])].sort((a, b) => (b.size || 0) - (a.size || 0)), [data]);

  const wanted = params.get('cluster');
  const cluster =
    clusters.find((c) => c.id === wanted) || clusters.find((c) => c.id === 'C-7') || clusters[0] || null;

  const byId = useMemo(() => new Map(nodes.map((n) => [n.id, n])), [nodes]);

  const focusIds = useMemo(() => {
    const ids = new Set();
    if (!cluster) return ids;
    (cluster.members || []).forEach((m) => ids.add(m));
    nodes.forEach((n) => n.cluster === cluster.id && ids.add(n.id));
    const apps = new Set([...ids].filter((i) => byId.get(i)?.kind === 'app'));
    edges.forEach((e) => {
      if (apps.has(e.source)) ids.add(e.target);
      if (apps.has(e.target)) ids.add(e.source);
    });
    return ids;
  }, [cluster, nodes, edges, byId]);

  const members = (cluster?.members || []).map((m) => byId.get(m)).filter((n) => n && n.kind === 'app');
  const selNode = byId.get(selected) || members[0] || null;
  const selNeighbours = selNode
    ? edges
        .filter((e) => e.source === selNode.id || e.target === selNode.id)
        .map((e) => byId.get(e.source === selNode.id ? e.target : e.source))
        .filter(Boolean)
    : [];

  const links = cluster?.links || [];
  const linkKinds = links.map((l) => (KIND_NAME[l.kind] || l.kind || '').toLowerCase()).filter(Boolean);

  return (
    <main className="main">
      <div className="container" style={{ gap: 18 }}>
        <div className="page-head">
          <div>
            <h1 className="page-title">
              {cluster ? `Cluster ${cluster.id}: ${cluster.size ?? members.length} linked applications` : 'Ring Radar'}
            </h1>
            <p className="page-sub">
              {cluster
                ? `${linkKinds.length ? `Linked by shared ${linkKinds.join(', ')}.` : 'Linked by shared attributes.'} ${
                    cluster.opened ? `${cluster.opened} account${cluster.opened === 1 ? ' was' : 's were'} already opened before the link was found.` : ''
                  }`
                : 'Applications that share devices, phone numbers, networks or ID photos, grouped into communities.'}
            </p>
          </div>
          {clusters.length > 1 ? (
            <label style={{ display: 'flex', flexDirection: 'column', gap: 4, fontSize: 14, fontWeight: 500, minWidth: 220 }}>
              Cluster
              <select className="field" value={cluster?.id || ''} onChange={(e) => { setParams({ cluster: e.target.value }); setSelected(null); }}>
                {clusters.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.id}: {c.size} apps, risk {fmt(c.risk)}
                  </option>
                ))}
              </select>
            </label>
          ) : null}
        </div>

        {error ? (
          <section className="panel"><ErrorState error={error} title="Could not load the link graph" onRetry={reload} /></section>
        ) : null}

        {loading && !data ? (
          <div className="split">
            <section className="panel split-main"><Skeleton h={420} /></section>
            <aside className="split-side"><section className="panel"><LoadingBlock lines={7} label="Loading Ring Radar" /></section></aside>
          </div>
        ) : null}

        {data && !nodes.length ? (
          <section className="panel"><EmptyState icon="graph" title="No linked applications yet">The graph fills as sessions are submitted.</EmptyState></section>
        ) : null}

        {data && nodes.length ? (
          <div className="split">
            <section className="panel split-main" style={{ padding: 16 }}>
              <div className="legend">
                <span><i style={{ borderRadius: '50%', background: '#c4291c' }} />Pending, reject</span>
                <span><i style={{ borderRadius: '50%', background: '#e7a24a' }} />Pending, review</span>
                <span><i style={{ borderRadius: '50%', background: '#fff', border: '3px solid #16181d', boxSizing: 'border-box' }} />Account already opened</span>
                <span><i style={{ borderRadius: 3, background: '#16181d' }} />Shared link</span>
              </div>
              <RingGraph
                nodes={nodes}
                edges={edges}
                focusIds={focusIds}
                selectedId={selNode?.id}
                onSelect={setSelected}
                label={cluster ? `Network of applications in cluster ${cluster.id}` : 'Network of linked applications'}
              />
              <p style={{ margin: '8px 0 0', fontSize: 13, color: 'var(--muted)' }}>
                Sample data. Select any node to inspect it; nodes outside the chosen cluster are faded.
              </p>
            </section>

            <aside className="split-side" aria-label="Cluster details">
              {cluster ? (
                <section className="panel">
                  <div style={{ display: 'flex', alignItems: 'baseline', gap: 10 }}>
                    <span className="bigscore" style={{ color: scoreColor(cluster.risk) }}>{fmt(cluster.risk)}</span>
                    <span style={{ fontSize: 14, color: 'var(--muted)' }}>
                      cluster risk, Louvain community of <span className="num">{cluster.size}</span> applications
                    </span>
                  </div>
                  <h2 style={{ margin: '18px 0 8px', fontSize: 16 }}>What links them</h2>
                  {links.length ? (
                    <ul className="member-list" style={{ maxHeight: 'none' }}>
                      {links.map((l, i) => (
                        <li key={i}>
                          <span><b style={{ fontWeight: 600 }}>{KIND_NAME[l.kind] || l.kind}</b> {l.label}</span>
                          <span className="num" style={{ whiteSpace: 'nowrap', color: 'var(--ink-2)' }}>{l.count} apps</span>
                        </li>
                      ))}
                    </ul>
                  ) : <p className="panel-note">No link summary.</p>}

                  <h2 style={{ margin: '18px 0 8px', fontSize: 16 }}>Members</h2>
                  <ul className="member-list">
                    {members.map((m) => {
                      const tone = appTone(m);
                      return (
                        <li key={m.id}>
                          <button type="button" className="link-btn" onClick={() => setSelected(m.id)}
                            aria-pressed={selNode?.id === m.id}
                            style={{ display: 'inline-flex', alignItems: 'center', gap: 8, textAlign: 'left', fontWeight: selNode?.id === m.id ? 600 : 400 }}>
                            <Dot tone={tone} />
                            <span className="num">{m.id}</span> {m.name}
                          </button>
                          <span className="num" style={{ color: scoreColor(m.risk) }}>{fmt(m.risk)}</span>
                        </li>
                      );
                    })}
                  </ul>
                  <div className="btn-row" style={{ marginTop: 16 }}>
                    <button type="button" className="btn primary"
                      onClick={() => showToast(`${members.length || cluster.size} applications from ${cluster.id} queued for review`)}>
                      Send all {members.length || cluster.size} to review
                    </button>
                  </div>
                </section>
              ) : null}

              {selNode ? (
                <section className="panel" aria-live="polite">
                  <h2 style={{ margin: '0 0 6px', fontSize: 16 }}>
                    Selected: <span className="num">{selNode.kind === 'app' ? selNode.id : selNode.label || selNode.id}</span>
                  </h2>
                  {selNode.kind === 'app' ? (
                    <>
                      <p style={{ margin: 0, fontSize: 15 }}>{selNode.name || 'Unnamed applicant'}</p>
                      <p style={{ margin: '6px 0 0', fontSize: 14, color: 'var(--muted)' }}>
                        {TONE_TEXT[appTone(selNode)]} Risk <span className="num">{fmt(selNode.risk)}</span>.
                        {selNeighbours.length ? ` Shares ${selNeighbours.map((n) => n.label || n.id).join(', ')}.` : ''}
                      </p>
                      <Link to={`/review/${encodeURIComponent(selNode.id)}`} style={{ display: 'inline-block', marginTop: 12, fontWeight: 500 }}>
                        Open session evidence
                      </Link>
                    </>
                  ) : (
                    <>
                      <p style={{ margin: 0, fontSize: 15 }}>{KIND_NAME[selNode.kind] || selNode.kind}</p>
                      <p style={{ margin: '6px 0 0', fontSize: 14, color: 'var(--muted)' }}>
                        Shared by <span className="num">{selNeighbours.length}</span> application{selNeighbours.length === 1 ? '' : 's'}
                        {selNeighbours.length ? `: ${selNeighbours.map((n) => n.id).join(', ')}` : ''}.
                      </p>
                    </>
                  )}
                </section>
              ) : null}
            </aside>
          </div>
        ) : null}
      </div>
      <Toast message={toast} />
    </main>
  );
}
