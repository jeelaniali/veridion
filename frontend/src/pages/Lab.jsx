import { useEffect, useRef, useState } from 'react';
import { api } from '../api.js';
import { useAsync, useDocumentTitle } from '../hooks.js';
import { levelOf, scoreColor } from '../util.js';
import Icon from '../components/Icon.jsx';
import { EmptyState, ErrorState, Skeleton, Spinner } from '../components/States.jsx';

const SIZES = [12, 24, 48];
const RUN_ALL_N = 16;

const UNIT_PLURAL = { image: 'images', pair: 'pairs', document: 'documents' };

// ---------- formatting ----------
const isNum = (v) => v != null && v !== '' && !Number.isNaN(Number(v));
const pct = (v) => (isNum(v) ? `${Math.round(Number(v) * 100)}%` : '—');
const auc = (v) => (isNum(v) ? Number(v).toFixed(3) : '—');
const secs = (v) => (isNum(v) ? `${Number(v).toFixed(1)} s` : '—');
const count = (v) => (isNum(v) ? Number(v).toLocaleString('en-US') : '–');
const lower = (s, fallback) => String(s || fallback).toLowerCase();
const newSeed = () => Math.floor(Math.random() * 1_000_000);

function runErrorMessage(e) {
  if (e?.status === 409) return 'This dataset is not downloaded on this machine, so it cannot be run.';
  if (e?.status === 404) return 'The server does not know this dataset. Reload the list and try again.';
  return e?.message || 'The run failed.';
}

// Seconds since `running` became true, for the progress line.
function useElapsed(running) {
  const [t, setT] = useState(0);
  useEffect(() => {
    if (!running) return undefined;
    const start = Date.now();
    setT(0);
    const id = setInterval(() => setT((Date.now() - start) / 1000), 200);
    return () => clearInterval(id);
  }, [running]);
  return t;
}

// ---------- dataset list ----------
function DatasetCard({ ds, selected, disabled, onSelect }) {
  const available = ds.available !== false;
  const c = ds.counts || {};
  return (
    <button
      type="button"
      className="ds-card"
      aria-pressed={selected}
      disabled={!available || disabled}
      onClick={() => onSelect(ds.id)}
    >
      <span className="ds-title">{ds.title || ds.id}</span>
      {ds.tests ? <span className="ds-tests">{ds.tests}</span> : null}
      <span className="ds-meta">
        {ds.detector ? <span>{ds.detector}</span> : null}
        {ds.licence ? <span>{ds.licence}</span> : null}
      </span>
      <span className="ds-foot">
        {available ? (
          <span>
            <span className="num">{count(c.genuine)}</span> {lower(ds.genuine_label, 'genuine')} ·{' '}
            <span className="num">{count(c.attack)}</span> {lower(ds.attack_label, 'attack')}
          </span>
        ) : (
          <span className="ds-missing">
            <Icon name="download" size={14} />
            Not downloaded
          </span>
        )}
      </span>
    </button>
  );
}

function DatasetSkeletons() {
  return Array.from({ length: 4 }).map((_, i) => (
    <div className="ds-card skeleton-card" key={i} aria-hidden="true">
      <Skeleton h={16} w="70%" />
      <Skeleton h={13} w="50%" />
      <Skeleton h={13} w="85%" />
      <Skeleton h={13} w="60%" style={{ marginTop: 8 }} />
    </div>
  ));
}

// ---------- run results ----------
function Figures({ result }) {
  const m = result.metrics || {};
  const figs = [
    { v: pct(m.accuracy), k: 'Accuracy' },
    { v: pct(m.catch_rate), k: 'Attacks caught' },
    { v: pct(m.false_flag_rate), k: 'Genuine wrongly flagged' },
    { v: auc(m.auc), k: 'AUC' },
  ];
  return (
    <section className="panel" aria-label="Run metrics">
      <dl className="lab-figs">
        {figs.map((f) => (
          <div key={f.k}>
            <dt>{f.k}</dt>
            <dd className="num">{f.v}</dd>
          </div>
        ))}
      </dl>
      <p className="lab-figs-meta">
        <span>
          <span className="num">{count(m.n)}</span> scored (<span className="num">{count(m.genuine)}</span> genuine,{' '}
          <span className="num">{count(m.attacks)}</span> attacks)
        </span>
        <span>
          in <span className="num">{secs(result.elapsed_s)}</span>
        </span>
        {result.threshold_label ? <span>{result.threshold_label}</span> : null}
        {result.seed != null ? (
          <span>
            seed <span className="num">{result.seed}</span>
          </span>
        ) : null}
      </p>
    </section>
  );
}

function Thumbs({ item, unit }) {
  const thumbs = (item.thumbs || []).filter(Boolean);
  const alt = (i) => `${item.truth_label || item.truth || 'Sample'} ${unit}${thumbs.length > 1 ? `, image ${i + 1}` : ''}`;
  if (!thumbs.length) {
    return (
      <div className="lab-thumbs">
        <span className="lab-thumb empty">
          <Icon name="cameraOff" size={20} />
        </span>
      </div>
    );
  }
  if (thumbs.length > 1) {
    return (
      <div className="lab-thumbs pair">
        <img className="lab-thumb" src={thumbs[0]} alt={alt(0)} loading="lazy" />
        <span className="vs" aria-hidden="true">vs</span>
        <img className="lab-thumb" src={thumbs[1]} alt={alt(1)} loading="lazy" />
      </div>
    );
  }
  return (
    <div className={`lab-thumbs${unit === 'document' ? ' doc' : ''}`}>
      <img className="lab-thumb" src={thumbs[0]} alt={alt(0)} loading="lazy" />
    </div>
  );
}

function ResultCard({ item, unit, open, onToggle }) {
  const score = isNum(item.score) ? Math.max(0, Math.min(1, Number(item.score))) : null;
  const col = scoreColor(score);
  const detailId = `lab-detail-${item.id}`;
  const flagged = item.verdict === 'flag';
  return (
    <li className={`lab-card${item.correct ? '' : ' wrong'}`}>
      <button type="button" className="lab-card-btn" aria-expanded={open} aria-controls={detailId} onClick={onToggle}>
        <Thumbs item={item} unit={unit} />
        <span className="lab-chips">
          <span className="lab-chip-row">
            <span className="k">Truth</span>
            <span className={`pill ${item.truth === 'attack' ? 'live_call' : 'neutral'}`}>
              {item.truth_label || item.truth}
            </span>
          </span>
          <span className="lab-chip-row">
            <span className="k">Veridion</span>
            <span className={`pill ${flagged ? 'reject' : 'approve'}`}>{item.verdict_label || item.verdict}</span>
          </span>
        </span>
        <span className={`lab-mark ${item.correct ? 'ok' : 'bad'}`}>
          <Icon name={item.correct ? 'check' : 'x'} size={14} />
          {item.correct ? 'Correct' : 'Wrong'}
        </span>
        <span className="riskbar lab-score">
          <span className="track">
            <span className="fill" style={{ width: `${(score ?? 0) * 100}%`, background: col }} />
          </span>
          <b className="num" style={{ color: col }}>{item.score_label ?? (score != null ? score.toFixed(2) : '–')}</b>
        </span>
        <span className="lab-more">{open ? 'Hide details' : 'Show details'}</span>
      </button>
      {open ? (
        <div className="lab-detail" id={detailId}>
          {item.summary ? <p>{item.summary}</p> : null}
          {(item.details || []).map((d, i) => (
            <div className="check-row" key={`${d.k}-${i}`}>
              <b>{d.k}</b>
              <span className={`v lvl ${levelOf(d.level)}`} style={{ fontWeight: d.level === 'info' ? 400 : 600 }}>
                {d.v}
              </span>
            </div>
          ))}
          {!item.summary && !(item.details || []).length ? <p className="muted">No further detail for this item.</p> : null}
        </div>
      ) : null}
    </li>
  );
}

function Results({ result, running }) {
  const [onlyMistakes, setOnlyMistakes] = useState(false);
  const [open, setOpen] = useState(() => new Set());
  const items = Array.isArray(result.items) ? result.items : [];
  const mistakes = items.filter((it) => !it.correct).length;
  const shown = onlyMistakes ? items.filter((it) => !it.correct) : items;
  const unit = result.dataset?.unit || 'image';

  function toggle(id) {
    setOpen((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  }

  return (
    <section className="panel" aria-label="Scored items" style={{ opacity: running ? 0.55 : 1 }}>
      <div className="panel-head">
        <h2>
          Scored {UNIT_PLURAL[unit] || 'items'} <span className="num muted" style={{ fontWeight: 400 }}>{items.length}</span>
        </h2>
        <label className="lab-toggle">
          <input type="checkbox" checked={onlyMistakes} onChange={(e) => setOnlyMistakes(e.target.checked)} />
          Show only mistakes <span className="num">({mistakes})</span>
        </label>
      </div>
      {!items.length ? (
        <EmptyState title="No items came back">The server finished the run but returned no scored items.</EmptyState>
      ) : !shown.length ? (
        <EmptyState icon="check" title="No mistakes in this sample">
          Veridion got every item right. Draw a new random sample to test it again.
        </EmptyState>
      ) : (
        <ul className="lab-grid">
          {shown.map((it, i) => (
            <ResultCard key={it.id ?? i} item={it} unit={unit} open={open.has(it.id ?? i)} onToggle={() => toggle(it.id ?? i)} />
          ))}
        </ul>
      )}
    </section>
  );
}

// ---------- run all ----------
function RunAll({ datasets }) {
  const [state, setState] = useState({ data: null, error: null, running: false, at: null });
  const elapsed = useElapsed(state.running);
  const anyAvailable = datasets.some((d) => d.available !== false);

  async function runAll() {
    setState((s) => ({ ...s, error: null, running: true }));
    try {
      const data = await api.runAllDatasets(RUN_ALL_N);
      setState({ data, error: null, running: false, at: new Date() });
    } catch (e) {
      setState((s) => ({ ...s, error: e, running: false }));
    }
  }

  const rows = Array.isArray(state.data?.results) ? state.data.results : [];

  return (
    <section className="panel" aria-busy={state.running}>
      <div className="panel-head" style={{ alignItems: 'center' }}>
        <div>
          <h2>Run all datasets</h2>
          <p className="panel-note" style={{ margin: '4px 0 0' }}>
            Draws <span className="num">{RUN_ALL_N}</span> fresh items from every downloaded dataset and scores them in one
            pass. The table is the summary for the slides.
          </p>
        </div>
        <button type="button" className="btn" onClick={runAll} disabled={state.running || !anyAvailable}>
          {state.running ? <Spinner /> : <Icon name="play" />}
          {state.running ? 'Running…' : rows.length ? 'Run all again' : 'Run all datasets'}
        </button>
      </div>

      {state.running ? (
        <p className="lab-progress" role="status">
          Scoring every dataset, <span className="num">{elapsed.toFixed(0)} s</span> so far. This can take a minute.
        </p>
      ) : null}
      {state.error ? <ErrorState error={state.error} title="The combined run failed" onRetry={runAll} /> : null}

      {rows.length ? (
        <div className="scroll-x lab-table" style={{ opacity: state.running ? 0.55 : 1 }}>
          <table className="data">
            <thead>
              <tr>
                <th scope="col">Dataset</th>
                <th scope="col">Tests</th>
                <th scope="col">Detector</th>
                <th scope="col" className="r">n</th>
                <th scope="col" className="r">Accuracy</th>
                <th scope="col" className="r">Attacks caught</th>
                <th scope="col" className="r">Genuine wrongly flagged</th>
                <th scope="col" className="r">AUC</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((r, i) => {
                const d = r.dataset || {};
                const m = r.metrics || {};
                return (
                  <tr key={d.id ?? i}>
                    <th scope="row">{d.title || d.id || '–'}</th>
                    <td>{d.tests || '–'}</td>
                    <td>{d.detector || '–'}</td>
                    <td className="num r">{count(m.n)}</td>
                    <td className="num r">{pct(m.accuracy)}</td>
                    <td className="num r">{pct(m.catch_rate)}</td>
                    <td className="num r">{pct(m.false_flag_rate)}</td>
                    <td className="num r">{auc(m.auc)}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      ) : null}
      {state.data && !rows.length && !state.running ? (
        <EmptyState title="No datasets were run">None of the datasets are downloaded on this machine.</EmptyState>
      ) : null}
      {rows.length && state.at ? (
        <p className="panel-note" style={{ margin: '10px 0 0' }}>
          Random sample of <span className="num">{RUN_ALL_N}</span> per dataset, run at{' '}
          <span className="num">{state.at.toLocaleTimeString('en-GB', { hour: '2-digit', minute: '2-digit' })}</span>.
          AUC is blank when a sample holds only one class.
        </p>
      ) : null}
    </section>
  );
}

// ---------- page ----------
export default function Lab() {
  useDocumentTitle('Dataset lab');
  const { data, error, loading, reload } = useAsync((signal) => api.datasets({ signal }), []);
  const datasets = Array.isArray(data) ? data : [];

  const [selectedId, setSelectedId] = useState(null);
  const [n, setN] = useState(24);
  const [seeds, setSeeds] = useState({}); // dataset id -> seed for the current sample
  const [results, setResults] = useState({}); // dataset id -> last run response
  const [run, setRun] = useState({ id: null, error: null });
  const seq = useRef(0);
  const running = run.id !== null;
  const elapsed = useElapsed(running);

  // Pick the first downloaded dataset once the list arrives.
  useEffect(() => {
    if (selectedId || !datasets.length) return;
    const first = datasets.find((d) => d.available !== false);
    if (first) setSelectedId(first.id);
  }, [datasets, selectedId]);

  const selected = datasets.find((d) => d.id === selectedId) || null;
  const result = selected ? results[selected.id] : null;
  const runError = run.error && run.error.id === selectedId ? run.error.error : null;

  async function runSample(fresh) {
    if (!selected) return;
    const id = selected.id;
    const seed = fresh || seeds[id] == null ? newSeed() : seeds[id];
    setSeeds((s) => ({ ...s, [id]: seed }));
    const mine = ++seq.current;
    setRun({ id, error: null });
    try {
      const res = await api.runDataset(id, n, seed);
      if (mine !== seq.current) return;
      setResults((r) => ({ ...r, [id]: { ...res, seed, n } }));
      setRun({ id: null, error: null });
    } catch (e) {
      if (mine !== seq.current) return;
      setRun({ id: null, error: { id, error: e } });
    }
  }

  const unit = selected?.unit || 'image';

  return (
    <main className="main">
      <div className="container" style={{ maxWidth: 1180 }}>
        <div>
          <h1 className="page-title">Dataset lab</h1>
          <p className="page-sub">
            Run Veridion's real detectors on public research datasets, live. Every run draws a fresh random sample.
          </p>
        </div>

        <div className="notice cool" role="note">
          <div className="notice-body">
            <Icon name="lock" />
            <span>
              Research datasets stored only on this machine. Real faces are biometric data: do not screenshot them into
              slides or share them.
            </span>
          </div>
        </div>

        <section className="panel" aria-busy={loading} aria-label="Datasets">
          <div className="panel-head" style={{ marginBottom: 14 }}>
            <h2>Datasets</h2>
            {datasets.length ? (
              <span className="panel-note">
                <span className="num">{datasets.filter((d) => d.available !== false).length}</span> of{' '}
                <span className="num">{datasets.length}</span> downloaded
              </span>
            ) : null}
          </div>
          {error ? <ErrorState error={error} title="Could not load the datasets" onRetry={reload} /> : null}
          {!error && data && !datasets.length ? (
            <EmptyState title="No datasets registered">
              The server has no research datasets set up. Add one on the backend, then reload this page.
            </EmptyState>
          ) : null}
          {!error && (loading || datasets.length) ? (
            <div className="ds-grid" role="group" aria-label="Choose a dataset">
              {loading && !data ? <DatasetSkeletons /> : null}
              {datasets.map((ds) => (
                <DatasetCard
                  key={ds.id}
                  ds={ds}
                  selected={ds.id === selectedId}
                  disabled={running}
                  onSelect={setSelectedId}
                />
              ))}
            </div>
          ) : null}
          {data && datasets.length && !datasets.some((d) => d.available !== false) ? (
            <p className="panel-note" style={{ margin: '12px 0 0' }}>
              None of these datasets are downloaded on this machine yet, so there is nothing to run.
            </p>
          ) : null}
        </section>

        {selected ? (
          <section className="panel lab-runbar" aria-label={`Run ${selected.title || selected.id}`}>
            <div className="lab-runbar-txt">
              <h2>{selected.title || selected.id}</h2>
              <p>
                {selected.tests ? <>{selected.tests} with {selected.detector || 'the matching detector'}. </> : null}
                {selected.source ? <>Source: {selected.source}. </> : null}
                {selected.url ? (
                  <a href={selected.url} target="_blank" rel="noreferrer">
                    Dataset page
                  </a>
                ) : null}
              </p>
              {selected.note ? <p>{selected.note}</p> : null}
            </div>
            <div className="lab-controls">
              <div className="seg" role="group" aria-label={`Sample size, in ${UNIT_PLURAL[unit] || 'items'}`}>
                {SIZES.map((s) => (
                  <button key={s} type="button" aria-pressed={n === s} disabled={running} onClick={() => setN(s)}>
                    <span className="num">{s}</span>
                  </button>
                ))}
              </div>
              <button type="button" className="btn blue" disabled={running} onClick={() => runSample(false)}>
                {running ? <Spinner /> : <Icon name="play" />}
                {running ? 'Running…' : 'Run sample'}
              </button>
              {result ? (
                <button type="button" className="btn" disabled={running} onClick={() => runSample(true)}>
                  <Icon name="refresh" />
                  New random sample
                </button>
              ) : null}
            </div>
            {running ? (
              <p className="lab-progress" role="status">
                Scoring <span className="num">{n}</span> {UNIT_PLURAL[unit] || 'items'} with{' '}
                {selected.detector || 'the detector'}, <span className="num">{elapsed.toFixed(0)} s</span> so far.
              </p>
            ) : null}
            {runError ? (
              <div className="notice bad lab-runerr" role="alert">
                <div className="notice-body">
                  <Icon name="alert" />
                  <span>Run failed. {runErrorMessage(runError)}</span>
                </div>
                {runError.status !== 409 && runError.status !== 404 ? (
                  <button type="button" className="btn small" onClick={() => runSample(false)}>
                    <Icon name="refresh" />
                    Try again
                  </button>
                ) : null}
              </div>
            ) : null}
          </section>
        ) : null}

        {selected && !result && !running && !runError ? (
          <section className="panel">
            <EmptyState icon="play" title="No run yet">
              Pick a sample size and press Run sample. Veridion scores a random draw of genuine and attack{' '}
              {UNIT_PLURAL[unit] || 'items'} and shows where it was right and wrong.
            </EmptyState>
          </section>
        ) : null}

        {selected && !result && running ? (
          <section className="panel" aria-hidden="true">
            <div className="lab-grid skeletons">
              {Array.from({ length: Math.min(n, 8) }).map((_, i) => (
                <div key={i} className="lab-card">
                  <Skeleton h={140} />
                  <Skeleton h={22} w="70%" style={{ marginTop: 10 }} />
                  <Skeleton h={22} w="60%" style={{ marginTop: 6 }} />
                  <Skeleton h={8} style={{ marginTop: 10 }} />
                </div>
              ))}
            </div>
          </section>
        ) : null}

        {result ? (
          <>
            <Figures result={result} />
            <Results key={`${selected.id}-${result.seed}-${result.n}`} result={result} running={running} />
          </>
        ) : null}

        {data && datasets.length ? <RunAll datasets={datasets} /> : null}
      </div>
    </main>
  );
}
