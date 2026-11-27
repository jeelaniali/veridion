import { useState } from 'react';
import { Link, Navigate, useLocation, useNavigate } from 'react-router-dom';
import { useDocumentTitle } from '../hooks.js';
import { HOME, useAuth } from '../lib/auth.js';
import { Spinner } from '../components/States.jsx';
import Icon from '../components/Icon.jsx';
import Guilloche from '../components/Guilloche.jsx';

const ADMIN_PATHS = ['/admin', '/review', '/rings', '/redteam', '/lab'];

function safeFrom(role, from) {
  if (typeof from !== 'string') return HOME[role];
  if (role === 'admin') return ADMIN_PATHS.some((p) => from === p || from.startsWith(`${p}/`) || from.startsWith(`${p}?`)) ? from : HOME.admin;
  return HOME.applicant;
}

function LoginForm({ role, buttonClass, big = false }) {
  const { login } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [show, setShow] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const id = (k) => `${role}-${k}`;

  async function submit(e) {
    e.preventDefault();
    if (!username.trim() || !password) {
      setError('Enter your username and password.');
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const me = await login(username.trim(), password);
      // A login for the other portal goes to its own home.
      navigate(me.role === role ? safeFrom(role, location.state?.from) : HOME[me.role], { replace: true });
    } catch (err) {
      setError(
        err?.status === 401
          ? 'That username and password do not match. Check them and try again.'
          : err?.message || 'Could not sign in.',
      );
      setBusy(false);
    }
  }

  return (
    <form className="form" onSubmit={submit} noValidate aria-describedby={error ? id('error') : undefined}>
      <label htmlFor={id('username')}>
        Username
        <input
          id={id('username')}
          className="field num"
          value={username}
          onChange={(e) => setUsername(e.target.value)}
          autoComplete="username"
          autoCapitalize="none"
          autoCorrect="off"
          spellCheck={false}
          placeholder={role === 'applicant' ? 'kyc-name-1234' : undefined}
          aria-invalid={error ? 'true' : undefined}
          required
        />
      </label>
      <div className="field-stack">
        <label htmlFor={id('password')}>Password</label>
        <div className="field-wrap">
          <input
            id={id('password')}
            className="field num has-action"
            type={show ? 'text' : 'password'}
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            autoComplete="current-password"
            aria-invalid={error ? 'true' : undefined}
            required
          />
          <button
            type="button"
            className="field-action"
            aria-pressed={show}
            aria-controls={id('password')}
            onClick={() => setShow((s) => !s)}
          >
            <Icon name={show ? 'eyeOff' : 'eye'} size={18} />
            <span>{show ? 'Hide' : 'Show'}</span>
            <span className="visually-hidden"> password</span>
          </button>
        </div>
      </div>
      {error ? (
        <p id={id('error')} role="alert" className="form-error">
          <Icon name="alert" size={16} />
          <span>{error}</span>
        </p>
      ) : null}
      <button type="submit" className={`btn ${buttonClass} block${big ? ' big' : ''}`} disabled={busy}>
        {busy ? <Spinner /> : null}
        {busy ? 'Signing in…' : 'Sign in'}
        {!busy && big ? <Icon name="arrow" size={18} /> : null}
      </button>
    </form>
  );
}

export function ApplicantLogin() {
  useDocumentTitle('Sign in');
  const { me } = useAuth();
  if (me?.role === 'applicant') return <Navigate to={HOME.applicant} replace />;
  return (
    <main className="main">
      <div className="phone">
        <Guilloche className="backdrop-rosette" />
        <div className="phone-card login-card">
          <div className="login-seal" aria-hidden="true">
            <Guilloche petals={24} outer={[280, 140]} inner={[200, 170]} />
            <Icon name="shieldCheck" size={30} />
          </div>
          <div>
            <h1>Sign in to your video KYC</h1>
            <p className="lead">Use the username and password your bank sent you. It takes a few minutes.</p>
          </div>
          <LoginForm role="applicant" buttonClass="accent" big />
          <ul className="assurances">
            <li>
              <Icon name="lock" size={16} />
              Checked on the bank’s own servers. Your video is not shared.
            </li>
            <li>
              <Icon name="info" size={16} />
              Lost your password? Ask your bank to send you a new one.
            </li>
          </ul>
        </div>
      </div>
    </main>
  );
}

export function AdminLogin() {
  useDocumentTitle('Staff sign-in');
  const { me } = useAuth();
  if (me?.role === 'admin') return <Navigate to="/admin" replace />;
  return (
    <main className="main staff-login">
      <div className="container" style={{ maxWidth: 420 }}>
        <section className="panel staff-card">
          <div>
            <h1 className="page-title">Staff sign-in</h1>
            <p className="page-sub">
              For KYC officers and reviewers. Applicants sign in on the <Link to="/login">applicant page</Link>.
            </p>
          </div>
          <LoginForm role="admin" buttonClass="primary" />
        </section>
        <p className="staff-foot">
          <Icon name="lock" size={14} />
          Runs on-prem. Session data stays inside the bank.
        </p>
      </div>
    </main>
  );
}
