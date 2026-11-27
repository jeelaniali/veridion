// Public landing page at "/". The words render immediately; the engraving (canvas + GSAP)
// and the scroll scenes (ScrollTrigger + Lenis) load as separate chunks.
import { Suspense, lazy, useCallback, useEffect, useRef, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { LazyMotion, domAnimation, m, AnimatePresence } from 'framer-motion';
import '@fontsource-variable/archivo/wdth.css';
import '@fontsource/atkinson-hyperlegible/latin-400.css';
import '@fontsource/atkinson-hyperlegible/latin-700.css';
import '../landing.css';
import { useDocumentTitle } from '../hooks.js';
import HeroCopy, { MICRO } from '../components/landing/HeroCopy.jsx';
import { LandingIcon } from '../components/landing/icons.jsx';
import { EASE, MOTION_PREF_KEY, SESSION_KEY, prefersReducedMotion } from '../motion.js';

const Hero = lazy(() => import('../components/landing/Hero.jsx'));
const Scenes = lazy(() => import('../components/landing/Scenes.jsx'));
const Closing = lazy(() => import('../components/landing/Closing.jsx'));

function introPlayed() {
  try {
    return sessionStorage.getItem(SESSION_KEY) === '1';
  } catch {
    return false;
  }
}

// Static hero while the engraving chunk loads: same words, flat lines, same box sizes.
function HeroFallback({ pending }) {
  return (
    <section className="hero" aria-labelledby="hero-title">
      <div className="hero-frame" aria-hidden="true" />
      <div className="hero-microtext" aria-hidden="true">
        {MICRO}
      </div>
      <div className="hero-stage is-placeholder" aria-hidden="true" />
      <HeroCopy pending={pending}>
        <div className="hero-actions">
          <Link to="/verify" className="btn-ink">
            Start verification
            <LandingIcon name="arrow" />
          </Link>
          <button type="button" className="btn-line" disabled>
            <LandingIcon name="lens" />
            Scan me
          </button>
        </div>
        <div className="mirror-panel">
          <p className="privacy-note">Your camera stays on your device. Nothing is recorded or sent.</p>
        </div>
      </HeroCopy>
    </section>
  );
}

function Nav({ onStart }) {
  const [condensed, setCondensed] = useState(false);
  useEffect(() => {
    const on = () => setCondensed(window.scrollY > 24);
    on();
    window.addEventListener('scroll', on, { passive: true });
    return () => window.removeEventListener('scroll', on);
  }, []);
  return (
    <header className={`l-nav${condensed ? ' is-condensed' : ''}`}>
      <div className="l-nav-inner">
        <Link to="/" className="l-brand" aria-label="Veridion, home">
          <svg viewBox="0 0 28 20" width="28" height="20" aria-hidden="true" focusable="false">
            <path d="M1 4h26M1 8c6 0 7 5 13 5s7-5 13-5M1 12c6 0 7 4 13 4s7-4 13-4M1 16h26" />
          </svg>
          Veridion
        </Link>
        <nav aria-label="Page" className="l-links">
          <a href="#how">How it checks</a>
          <a href="#outcomes">Outcomes</a>
          <a href="#faq">Questions</a>
        </nav>
        <a href="/verify" className="btn-ink is-small" onClick={onStart}>
          Start verification
        </a>
      </div>
    </header>
  );
}

// Desktop-only cursor ring that widens over anything you can press.
function CursorRing({ enabled }) {
  const ref = useRef(null);
  useEffect(() => {
    if (!enabled || !window.matchMedia('(pointer: fine)').matches) return undefined;
    const el = ref.current;
    let x = -100;
    let y = -100;
    let tx = -100;
    let ty = -100;
    let raf = 0;
    const loop = () => {
      x += (tx - x) * 0.25;
      y += (ty - y) * 0.25;
      el.style.transform = `translate3d(${x}px, ${y}px, 0)`;
      raf = Math.abs(tx - x) + Math.abs(ty - y) > 0.3 ? requestAnimationFrame(loop) : 0;
    };
    const move = (e) => {
      tx = e.clientX;
      ty = e.clientY;
      const hot = e.target.closest?.('a, button, [role="slider"], label, summary');
      el.classList.toggle('is-hot', !!hot);
      el.classList.add('is-on');
      if (!raf) raf = requestAnimationFrame(loop);
    };
    const leave = () => el.classList.remove('is-on');
    window.addEventListener('pointermove', move, { passive: true });
    document.addEventListener('pointerleave', leave);
    return () => {
      cancelAnimationFrame(raf);
      window.removeEventListener('pointermove', move);
      document.removeEventListener('pointerleave', leave);
    };
  }, [enabled]);
  if (!enabled) return null;
  return <div ref={ref} className="cursor-ring" aria-hidden="true" />;
}

// Loads the scroll scenes once the hero has painted, or immediately if the visitor scrolls.
function useWhenIdle() {
  const [ready, setReady] = useState(false);
  useEffect(() => {
    let done = false;
    const go = () => {
      if (done) return;
      done = true;
      setReady(true);
    };
    const id = 'requestIdleCallback' in window ? window.requestIdleCallback(go, { timeout: 2500 }) : setTimeout(go, 1200);
    window.addEventListener('scroll', go, { once: true, passive: true });
    return () => {
      if ('cancelIdleCallback' in window) window.cancelIdleCallback(id);
      else clearTimeout(id);
      window.removeEventListener('scroll', go);
    };
  }, []);
  return ready;
}

export default function Landing() {
  useDocumentTitle('Prove it’s you');
  const navigate = useNavigate();
  const [reduced, setReduced] = useState(prefersReducedMotion);
  const [playIntro] = useState(() => !introPlayed());
  // The beam crosses the headline only in the side-by-side layout; on phones the words
  // sit above the engraving, so they render at once (and paint as the first content).
  const [beamOverTitle] = useState(() => window.matchMedia('(min-width: 760px)').matches);
  const [wiping, setWiping] = useState(false);
  const lowerReady = useWhenIdle();

  useEffect(() => {
    const mq = window.matchMedia('(prefers-reduced-motion: reduce)');
    const on = () => setReduced(prefersReducedMotion());
    mq.addEventListener('change', on);
    return () => mq.removeEventListener('change', on);
  }, []);

  useEffect(() => {
    document.documentElement.classList.add('is-landing');
    return () => document.documentElement.classList.remove('is-landing');
  }, []);

  const toggleMotion = useCallback((on) => {
    try {
      localStorage.setItem(MOTION_PREF_KEY, on ? '1' : '0');
    } catch {
      // the toggle still applies for this visit
    }
    setReduced(on);
  }, []);

  // Route change to /verify: a horizontal line-wipe, then navigate. /verify asks for sign-in.
  const start = useCallback(
    (e) => {
      if (e && (e.metaKey || e.ctrlKey || e.shiftKey || e.button === 1)) return;
      e?.preventDefault();
      if (reduced) {
        navigate('/verify');
        return;
      }
      setWiping(true);
    },
    [navigate, reduced],
  );

  return (
    <LazyMotion features={domAnimation} strict>
      <div className={`landing${reduced ? ' is-reduced' : ''}`}>
        <a href="#main" className="l-skip">
          Skip to content
        </a>
        <Nav onStart={start} />
        <main id="main" tabIndex={-1}>
          <Suspense fallback={<HeroFallback pending={playIntro && !reduced && beamOverTitle} />}>
            <Hero reducedMotion={reduced} playIntro={playIntro} revealTitle={beamOverTitle} onStart={start} />
          </Suspense>
          {lowerReady ? (
            <Suspense fallback={<div className="scenes-placeholder" />}>
              <Scenes reducedMotion={reduced} />
              <Closing reducedMotion={reduced} onToggleMotion={toggleMotion} onStart={start} />
            </Suspense>
          ) : (
            <div className="scenes-placeholder" />
          )}
        </main>
        <div className="paper-grain" aria-hidden="true" />
        <CursorRing enabled={!reduced} />
        <AnimatePresence>
          {wiping ? (
            <m.div
              className="route-wipe"
              aria-hidden="true"
              initial={{ clipPath: 'inset(0 100% 0 0)' }}
              animate={{ clipPath: 'inset(0 0% 0 0)' }}
              transition={{ duration: 0.5, ease: EASE.move.bezier }}
              onAnimationComplete={() => navigate('/verify')}
            />
          ) : null}
        </AnimatePresence>
      </div>
    </LazyMotion>
  );
}
