import { Link, NavLink, useLocation, useNavigate } from 'react-router-dom';
import { api } from '../api.js';
import { useAsync } from '../hooks.js';
import { LOGIN, useAuth } from '../lib/auth.js';
import FlashMark from './FlashMark.jsx';

function HealthChip() {
  const { data, error, loading } = useAsync((signal) => api.health({ signal }), []);
  let dot = '';
  let text = 'On-prem · checking…';
  if (!loading && error) {
    dot = 'off';
    text = 'Server offline';
  } else if (data) {
    const llm = data.llm || {};
    dot = 'on';
    text = llm.available && llm.model ? `On-prem · ${llm.model}` : 'On-prem · template explanations';
  }
  return (
    <span className="status-chip" title={error ? error.message : undefined}>
      <i className={`status-dot ${dot}`} aria-hidden="true" />
      {text}
    </span>
  );
}

const LINKS = [
  { to: '/admin', label: 'KYC applicants', end: true },
  { to: '/review', label: 'Review queue' },
  { to: '/rings', label: 'Ring Radar' },
  { to: '/redteam', label: 'Red team' },
  { to: '/lab', label: 'Dataset lab' },
];

function SignOut({ role }) {
  const { logout } = useAuth();
  const navigate = useNavigate();
  return (
    <button
      type="button"
      className="topbar-btn"
      onClick={async () => {
        await logout();
        navigate(LOGIN[role], { replace: true });
      }}
    >
      Sign out
    </button>
  );
}

// Applicant portal: only the bank brand and Sign out. No reviewer navigation.
function ApplicantBar() {
  const { me } = useAuth();
  return (
    <header className="topbar">
      <div className="topbar-inner">
        <Link to="/verify" className="brand" aria-label="Demo Bank video KYC, start page">
          <FlashMark />
          Demo Bank
          <span className="brand-sub">Video KYC</span>
        </Link>
        <div className="topmeta" style={{ marginLeft: 'auto' }}>
          {me?.role === 'applicant' ? <SignOut role="applicant" /> : null}
        </div>
      </div>
    </header>
  );
}

function AdminBar() {
  const { me } = useAuth();
  const { pathname } = useLocation();
  const isAdmin = me?.role === 'admin';
  return (
    <header className="topbar">
      <div className="topbar-inner">
        <Link to={isAdmin ? '/admin' : '/admin/login'} className="brand" aria-label="Veridion, KYC applicants">
          <FlashMark />
          Veridion
          <span className="brand-sub">Console</span>
        </Link>
        {isAdmin ? (
          <>
            <nav aria-label="Main" className="topnav">
              {LINKS.map((l) => (
                <NavLink
                  key={l.to}
                  to={l.to}
                  end={l.end}
                  className={({ isActive }) => `nav${isActive ? ' active' : ''}`}
                  aria-current={(l.end ? pathname === l.to : pathname.startsWith(l.to)) ? 'page' : undefined}
                >
                  {l.label}
                </NavLink>
              ))}
            </nav>
            <div className="topmeta">
              <HealthChip />
              <span className="who-chip">
                <span className="avatar" aria-hidden="true">
                  {me.username?.[0]?.toUpperCase()}
                </span>
                <span>
                  <span className="visually-hidden">Signed in as </span>
                  <b>{me.username}</b>
                </span>
              </span>
              <SignOut role="admin" />
            </div>
          </>
        ) : null}
      </div>
    </header>
  );
}

export default function TopBar() {
  const { pathname } = useLocation();
  return ['/', '/login', '/verify'].includes(pathname) ? <ApplicantBar /> : <AdminBar />;
}
