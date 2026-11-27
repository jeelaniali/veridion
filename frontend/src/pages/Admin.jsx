import { useCallback, useEffect, useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import { api } from '../api.js';
import { useDocumentTitle, useToast } from '../hooks.js';
import { DECISION_DONE, fmt, fmtDateTime, fmtTime, scoreColor } from '../util.js';
import { PRODUCTS } from '../components/applicant/DetailsStep.jsx';
import { RecPill } from '../components/Pills.jsx';
import Icon from '../components/Icon.jsx';
import Toast from '../components/Toast.jsx';
import { EmptyState, ErrorState, Skeleton, Spinner } from '../components/States.jsx';

const REFRESH_MS = 10000;

const STATUS = {
  invited: { label: 'Invited', cls: 'neutral' },
  in_progress: { label: 'In progress', cls: 'recapture' },
  submitted: { label: 'Submitted', cls: 'approve' },
};

const TABS = [
  { key: 'all', label: 'All', count: (c) => c.total },
  { key: 'invited', label: 'Invited', count: (c) => c.invited },
  { key: 'in_progress', label: 'In progress', count: (c) => c.in_progress },
  { key: 'submitted', label: 'Submitted', count: (c) => c.submitted },
];

function StatusPill({ row }) {
  if (!row.active) return <span className="pill reject">Deactivated</span>;
  const s = STATUS[row.status] || { label: row.status, cls: 'neutral' };
  return <span className={`pill ${s.cls}`}>{s.label}</span>;
}

function CreateForm({ onCreated }) {
  const [name, setName] = useState('');
  const [phone, setPhone] = useState('');
  const [product, setProduct] = useState(PRODUCTS[0]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);

  async function submit(e) {
    e.preventDefault();
    if (!name.trim()) {
      setError('Enter the applicant’s full name.');
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const res = await api.createApplicant({ name: name.trim(), phone: phone.trim(), product });
      onCreated(res);
      setName('');
      setPhone('');
    } catch (err) {
      setError(err.message || 'Could not create the login.');
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="panel" aria-labelledby="create-title">
      <div className="panel-head">
        <h2 id="create-title">Create KYC login</h2>
        <span className="panel-note">The applicant signs in at /login and completes the video KYC.</span>
      </div>
      <form className="form admin-create" onSubmit={submit} noValidate>
        <label htmlFor="new-name">
          Applicant name
          <input
            id="new-name"
            className="field"
            value={name}
            onChange={(e) => setName(e.target.value)}
            autoComplete="off"
            aria-invalid={error && !name.trim() ? 'true' : undefined}
            aria-describedby={error ? 'create-error' : undefined}
            required
          />
        </label>
        <label htmlFor="new-phone">
          <span>
            Mobile number <span className="hint">(optional)</span>
          </span>
          <input
            id="new-phone"
            className="field num"
            value={phone}
            onChange={(e) => setPhone(e.target.value)}
            inputMode="tel"
            autoComplete="off"
            placeholder="+91 98765 43210"
          />
        </label>
        <label htmlFor="new-product">
          Product
          <select id="new-product" className="field" value={product} onChange={(e) => setProduct(e.target.value)}>
            {PRODUCTS.map((p) => (
              <option key={p}>{p}</option>
            ))}
          </select>
        </label>
        <button type="submit" className="btn primary" disabled={busy}>
          {busy ? <Spinner /> : <Icon name="user" />}
          {busy ? 'Creating…' : 'Create login'}
        </button>
      </form>
      {error ? (
        <p id="create-error" role="alert" style={{ margin: '12px 0 0', color: 'var(--reject)', fontSize: 14 }}>
          {error}
        </p>
      ) : null}
    </section>
  );
}

function Credentials({ creds, onDone }) {
  const headRef = useRef(null);
  const [copied, setCopied] = useState(null);
  useEffect(() => {
    headRef.current?.focus();
    setCopied(null);
  }, [creds]);

  const loginUrl = `${window.location.origin}/login`;
  async function copy() {
    const text = `Demo Bank video KYC\nSign in at: ${loginUrl}\nUsername: ${creds.username}\nPassword: ${creds.password}`;
    try {
      await navigator.clipboard.writeText(text);
      setCopied('ok');
    } catch {
      setCopied('fail');
    }
  }

  return (
    <section className="panel creds" aria-labelledby="creds-title">
      <div className="panel-head">
        <h2 id="creds-title" ref={headRef} tabIndex={-1}>
          {creds.kind === 'reset' ? 'New password for ' : 'Login created for '}
          {creds.name} <span className="num" style={{ fontWeight: 400, color: 'var(--muted)' }}>{creds.caseId}</span>
        </h2>
      </div>
      <dl className="creds-list">
        <div>
          <dt>Sign-in page</dt>
          <dd className="num">{loginUrl}</dd>
        </div>
        <div>
          <dt>Username</dt>
          <dd className="num">{creds.username}</dd>
        </div>
        <div>
          <dt>Password</dt>
          <dd className="num creds-pw">{creds.password}</dd>
        </div>
      </dl>
      <div className="notice warm" style={{ marginTop: 14 }}>
        <span className="notice-body">
          <Icon name="lock" />
          <span>
            <b style={{ fontWeight: 600 }}>Shown once.</b> Share it with the applicant securely. The password cannot be
            shown again; reset it if it is lost.
          </span>
        </span>
      </div>
      <div className="btn-row" style={{ marginTop: 14, alignItems: 'center' }}>
        <button type="button" className="btn blue small" onClick={copy}>
          <Icon name={copied === 'ok' ? 'check' : 'download'} />
          {copied === 'ok' ? 'Copied' : 'Copy login details'}
        </button>
        <button type="button" className="btn small" onClick={onDone}>
          Done, hide the password
        </button>
        <span role="status" aria-live="polite" style={{ fontSize: 14, color: copied === 'fail' ? 'var(--reject)' : 'var(--muted)' }}>
          {copied === 'fail' ? 'Copy is blocked in this browser. Select the text and copy it by hand.' : ''}
        </span>
      </div>
    </section>
  );
}

function RowActions({ row, confirm, setConfirm, busy, onReset, onDeactivate }) {
  if (!row.active) return <span className="muted">No actions</span>;
  const pending = confirm?.id === row.id ? confirm.action : null;
  if (pending) {
    const isReset = pending === 'reset';
    return (
      <span className="row-confirm" role="group" aria-label={`Confirm ${isReset ? 'password reset' : 'deactivation'} for ${row.id}`}>
        <span>{isReset ? 'Reset password?' : 'Deactivate login?'}</span>
        <button
          type="button"
          className={`btn small ${isReset ? 'primary' : 'reject'}`}
          disabled={busy}
          onClick={() => (isReset ? onReset(row) : onDeactivate(row))}
          autoFocus
        >
          {busy ? <Spinner /> : null}
          {isReset ? 'Reset' : 'Deactivate'}
        </button>
        <button type="button" className="btn small" disabled={busy} onClick={() => setConfirm(null)}>
          Cancel
        </button>
      </span>
    );
  }
  return (
    <span className="row-actions">
      <button type="button" className="link-btn" onClick={() => setConfirm({ id: row.id, action: 'reset' })}>
        Reset password
      </button>
      <button
        type="button"
        className="link-btn"
        style={{ color: 'var(--reject)' }}
        onClick={() => setConfirm({ id: row.id, action: 'deactivate' })}
      >
        Deactivate
      </button>
    </span>
  );
}

function SkeletonRows() {
  return Array.from({ length: 4 }).map((_, i) => (
    <div className="arow" key={i} aria-hidden="true">
      <Skeleton h={14} w={56} />
      <Skeleton h={14} w="70%" />
      <Skeleton h={22} w={84} />
      <Skeleton h={14} w="80%" />
      <Skeleton h={14} w={60} />
      <Skeleton h={22} w={90} />
      <Skeleton h={14} w="70%" />
      <Skeleton h={14} w="80%" />
    </div>
  ));
}

export default function Admin() {
  useDocumentTitle('KYC applicants');
  const [data, setData] = useState(null);
  const [error, setError] = useState(null);
  const [updatedAt, setUpdatedAt] = useState(null);
  const [filter, setFilter] = useState('all');
  const [creds, setCreds] = useState(null);
  const [confirm, setConfirm] = useState(null);
  const [busy, setBusy] = useState(false);
  const [toast, showToast] = useToast();

  const load = useCallback(async (signal) => {
    try {
      const res = await api.applicants({ signal });
      setData(res);
      setError(null);
      setUpdatedAt(new Date().toISOString());
    } catch (err) {
      if (err?.name !== 'AbortError') setError(err);
    }
  }, []);

  // Poll so the list reflects applicants as they log in and submit.
  useEffect(() => {
    const ctrl = new AbortController();
    load(ctrl.signal);
    const t = setInterval(() => {
      if (!document.hidden) load(ctrl.signal);
    }, REFRESH_MS);
    return () => {
      clearInterval(t);
      ctrl.abort();
    };
  }, [load]);

  function onCreated(res) {
    setCreds({ kind: 'created', name: res.case.applicant_name, caseId: res.case.id, username: res.username, password: res.password });
    showToast(`Login created for ${res.case.applicant_name}`);
    load();
  }

  async function onReset(row) {
    setBusy(true);
    try {
      const res = await api.resetApplicantPassword(row.id);
      setCreds({ kind: 'reset', name: row.applicant_name, caseId: row.id, username: res.username, password: res.password });
      setConfirm(null);
      showToast(`New password set for ${row.username}`);
      load();
    } catch (err) {
      showToast(err.message || 'Could not reset the password');
    } finally {
      setBusy(false);
    }
  }

  async function onDeactivate(row) {
    setBusy(true);
    try {
      await api.deactivateApplicant(row.id);
      setConfirm(null);
      if (creds?.caseId === row.id) setCreds(null);
      showToast(`${row.username} can no longer sign in`);
      load();
    } catch (err) {
      showToast(err.message || 'Could not deactivate the login');
    } finally {
      setBusy(false);
    }
  }

  const counts = data?.counts || {};
  const items = (data?.items || []).filter((r) => filter === 'all' || (r.active && r.status === filter));

  return (
    <main className="main">
      <div className="container" style={{ gap: 18 }}>
        <div className="page-head">
          <div>
            <h1 className="page-title">KYC applicants</h1>
            <p className="page-sub">
              {data ? (
                <>
                  <span className="num">{counts.invited ?? 0}</span> invited,{' '}
                  <span className="num">{counts.in_progress ?? 0}</span> in progress,{' '}
                  <span className="num">{counts.submitted ?? 0}</span> submitted.
                  {updatedAt ? <> Updated {fmtTime(updatedAt)}, refreshes every 10 s.</> : null}
                </>
              ) : (
                'Create a login for each applicant and follow their video KYC here.'
              )}
            </p>
          </div>
          <div className="tabs" role="tablist" aria-label="Filter by status">
            {TABS.map((t) => (
              <button
                key={t.key}
                type="button"
                role="tab"
                className="tab"
                aria-selected={filter === t.key}
                onClick={() => setFilter(t.key)}
              >
                {t.label} <span className="num">{data ? t.count(counts) ?? 0 : '–'}</span>
              </button>
            ))}
          </div>
        </div>

        <CreateForm onCreated={onCreated} />
        {creds ? <Credentials creds={creds} onDone={() => setCreds(null)} /> : null}

        {error && data ? (
          <div className="notice bad" role="alert">
            <span>Could not refresh the list: {error.message} Showing the last loaded data.</span>
            <button type="button" className="btn small" onClick={() => load()}>
              <Icon name="refresh" />
              Try again
            </button>
          </div>
        ) : null}

        <section className="panel" style={{ padding: 0, overflow: 'hidden' }} aria-busy={!data && !error}>
          {error && !data ? (
            <ErrorState error={error} title="Could not load the applicants" onRetry={() => load()} />
          ) : (
            <div className="qtable" role="table" aria-label="KYC applicants">
              <div className="arow head" role="row">
                <span role="columnheader">Case</span>
                <span role="columnheader">Applicant</span>
                <span role="columnheader">Status</span>
                <span role="columnheader">Last login</span>
                <span role="columnheader">Risk</span>
                <span role="columnheader">Recommended</span>
                <span role="columnheader">Reviewer decision</span>
                <span role="columnheader">Actions</span>
              </div>
              {!data ? <SkeletonRows /> : null}
              {data && !items.length ? (
                <EmptyState icon="user" title={filter === 'all' ? 'No applicant logins yet' : 'No applicants with this status'}>
                  {filter === 'all'
                    ? 'Create a KYC login above. The applicant appears here and their status updates as they complete the video KYC.'
                    : 'Applicants move through Invited, In progress and Submitted as they complete the video KYC.'}
                </EmptyState>
              ) : null}
              {items.map((r) => {
                const s = r.session;
                const submitted = Boolean(s?.submitted_at);
                const col = scoreColor(s?.score);
                return (
                  <div className={`arow${r.active ? '' : ' inactive'}`} role="row" key={r.id}>
                    <span role="cell" className="num">{r.id}</span>
                    <span role="cell" className="who">
                      <b>{r.applicant_name}</b>
                      <span className="num">{r.username || '–'}</span>
                      {r.product ? <span>{r.product}</span> : null}
                    </span>
                    <span role="cell"><StatusPill row={r} /></span>
                    <span role="cell" style={{ color: 'var(--ink-2)' }}>
                      {r.last_login_at ? fmtDateTime(r.last_login_at) : <span className="muted">Never</span>}
                    </span>
                    <span role="cell" className="num" style={{ color: col, fontWeight: 500 }}>
                      {submitted ? fmt(s.score) : '–'}
                    </span>
                    <span role="cell">{submitted ? <RecPill rec={s.recommendation} /> : <span className="muted">–</span>}</span>
                    <span role="cell" style={{ color: 'var(--ink-2)' }}>
                      {s?.decision ? DECISION_DONE[s.decision] || s.decision : submitted ? 'Awaiting review' : '–'}
                    </span>
                    <span role="cell" className="actions">
                      {submitted ? (
                        <Link to={`/review/${encodeURIComponent(s.id)}`} style={{ fontWeight: 500 }}>
                          Open session
                        </Link>
                      ) : null}
                      <RowActions
                        row={r}
                        confirm={confirm}
                        setConfirm={setConfirm}
                        busy={busy}
                        onReset={onReset}
                        onDeactivate={onDeactivate}
                      />
                    </span>
                  </div>
                );
              })}
            </div>
          )}
        </section>
        <p style={{ margin: 0, fontSize: 13, color: 'var(--muted)' }}>
          Passwords are stored hashed and are shown only when created or reset. Risk details are visible to bank staff
          only; applicants see a plain status.
        </p>
      </div>
      <Toast message={toast} />
    </main>
  );
}
