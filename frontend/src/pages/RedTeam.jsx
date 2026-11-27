import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { api } from '../api.js';
import { useAsync, useDocumentTitle } from '../hooks.js';
import Icon from '../components/Icon.jsx';
import { EmptyState, ErrorState, LoadingBlock, Spinner } from '../components/States.jsx';

export default function RedTeam() {
  useDocumentTitle('Red team');
  const navigate = useNavigate();
  const { data, error, loading, reload } = useAsync((signal) => api.scenarios({ signal }), []);
  const [running, setRunning] = useState(null);
  const [runError, setRunError] = useState(null);

  async function run(name) {
    setRunning(name);
    setRunError(null);
    try {
      const s = await api.runScenario(name);
      navigate(`/review/${encodeURIComponent(s.id)}`);
    } catch (e) {
      setRunError({ name, error: e });
      setRunning(null);
    }
  }

  const list = Array.isArray(data) ? data : [];

  return (
    <main className="main">
      <div className="container" style={{ maxWidth: 980 }}>
        <div>
          <h1 className="page-title">Red-team console</h1>
          <p className="page-sub">
            Run a known attack or a genuine control through the full pipeline and open the result as a reviewer would see
            it.
          </p>
        </div>

        <div className="notice cool" role="note">
          <div className="notice-body">
            <Icon name="info" />
            <span>
              Scenarios use simulated liveness telemetry (camera, flash, deepfake, replay and challenge inputs are
              synthetic and tagged Simulated on the evidence page). Document forensics, device, behaviour, link analysis
              and the risk model run for real on the scenario's specimen data.
            </span>
          </div>
        </div>

        <section className="panel" aria-busy={loading}>
          {loading && !data ? <LoadingBlock lines={6} label="Loading scenarios" /> : null}
          {error ? <ErrorState error={error} title="Could not load scenarios" onRetry={reload} /> : null}
          {data && !list.length ? <EmptyState title="No scenarios available">The server returned an empty list.</EmptyState> : null}
          {list.length ? (
            <ul className="scenario-list">
              {list.map((sc) => (
                <li key={sc.name}>
                  <div className="txt">
                    <b>{sc.label || sc.name}</b> <span className="num muted" style={{ fontSize: 13 }}>{sc.name}</span>
                    {sc.description ? <p>{sc.description}</p> : null}
                    {runError?.name === sc.name ? (
                      <p role="alert" style={{ color: 'var(--reject)' }}>Run failed: {runError.error.message}</p>
                    ) : null}
                  </div>
                  <button type="button" className="btn" disabled={running !== null} onClick={() => run(sc.name)}>
                    {running === sc.name ? <Spinner /> : <Icon name="play" />}
                    {running === sc.name ? 'Running…' : 'Run'}
                  </button>
                </li>
              ))}
            </ul>
          ) : null}
        </section>
      </div>
    </main>
  );
}
