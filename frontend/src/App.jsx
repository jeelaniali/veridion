import { Suspense, lazy } from 'react';
import { Link, Navigate, Route, Routes, useLocation } from 'react-router-dom';
import TopBar from './components/TopBar.jsx';
import { AdminLogin, ApplicantLogin } from './pages/Login.jsx';
import { EmptyState, ErrorState, LoadingBlock } from './components/States.jsx';
import { AuthProvider, HOME, LOGIN, useAuth } from './lib/auth.js';

// The public landing page is its own chunk (canvas, GSAP and its fonts load only there).
const Landing = lazy(() => import('./pages/Landing.jsx'));
// Staff and applicant pages load on demand, so the public landing page stays light on mobile.
const Applicant = lazy(() => import('./pages/Applicant.jsx'));
const Admin = lazy(() => import('./pages/Admin.jsx'));
const Queue = lazy(() => import('./pages/Queue.jsx'));
const Session = lazy(() => import('./pages/Session.jsx'));
const Report = lazy(() => import('./pages/Report.jsx'));
const Rings = lazy(() => import('./pages/Rings.jsx'));
const RedTeam = lazy(() => import('./pages/RedTeam.jsx'));
const Lab = lazy(() => import('./pages/Lab.jsx'));

function NotFound() {
  const { me } = useAuth();
  const home = me ? HOME[me.role] : '/login';
  return (
    <main className="main">
      <div className="container">
        <section className="panel">
          <EmptyState icon="alert" title="Page not found">
            That address does not match any Veridion screen.
          </EmptyState>
          <p style={{ textAlign: 'center', margin: 0 }}>
            <Link to={home}>{me?.role === 'admin' ? 'Go to KYC applicants' : 'Go to the start page'}</Link>
          </p>
        </section>
      </div>
    </main>
  );
}

// Shows the page only to the given role. Signed out: go to that role's login.
// Signed in with the other role: go to that role's own home.
function RequireRole({ role, children }) {
  const { status, me, error, refresh } = useAuth();
  const location = useLocation();
  if (status === 'loading') {
    return (
      <main className="main">
        <div className="container" style={{ maxWidth: 520 }}>
          <LoadingBlock lines={4} label="Checking your sign-in" />
        </div>
      </main>
    );
  }
  if (status === 'error' && !me) {
    return (
      <main className="main">
        <div className="container" style={{ maxWidth: 640 }}>
          <section className="panel">
            <ErrorState error={error} title="Could not check your sign-in" onRetry={refresh} />
          </section>
        </div>
      </main>
    );
  }
  if (!me) return <Navigate to={LOGIN[role]} replace state={{ from: location.pathname + location.search }} />;
  if (me.role !== role) {
    return role === 'applicant'
      ? <Navigate to={LOGIN.applicant} replace state={{ from: location.pathname + location.search }} />
      : <Navigate to={HOME[me.role]} replace />;
  }
  return children;
}

const admin = (el) => <RequireRole role="admin">{el}</RequireRole>;

export default function App() {
  const { pathname } = useLocation();
  // The applicant portal lives in its own night-ink world; staff screens use the light console.
  // '/verify' is where the applicant flow lives once the landing page takes '/'.
  const landing = pathname === '/';
  const applicant = ['/login', '/verify'].includes(pathname);
  // The public landing page needs no sign-in check, so it renders outside AuthProvider
  // (no /api/auth/me call, no 401 in the console for signed-out visitors).
  if (landing) {
    return (
      <div className="app">
        <Suspense fallback={null}>
          <Landing />
        </Suspense>
      </div>
    );
  }
  return (
    <AuthProvider>
      <div className={applicant ? 'app night' : 'app console'}>
        <TopBar />
        <Suspense fallback={<main className="main"><div className="container"><LoadingBlock /></div></main>}>
          <Routes>
            <Route path="/login" element={<ApplicantLogin />} />
            <Route path="/admin/login" element={<AdminLogin />} />
            <Route path="/verify" element={<RequireRole role="applicant"><Applicant /></RequireRole>} />
            <Route path="/admin" element={admin(<Admin />)} />
            <Route path="/review" element={admin(<Queue />)} />
            <Route path="/review/:id" element={admin(<Session />)} />
            <Route path="/review/:id/report" element={admin(<Report />)} />
            <Route path="/rings" element={admin(<Rings />)} />
            <Route path="/redteam" element={admin(<RedTeam />)} />
            <Route path="/lab" element={admin(<Lab />)} />
            <Route path="*" element={<NotFound />} />
          </Routes>
        </Suspense>
      </div>
    </AuthProvider>
  );
}
