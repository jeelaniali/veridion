// The animated hero, lazy-loaded with GSAP. One master timeline writes numbers into the
// renderer's state and drives the DOM overlay (ticks, callouts, seal). The Live Mirror
// reuses the same beam, ticks and seal over the visitor's own engraving.
import { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react';
import gsap from 'gsap';
import EngravedFace from './EngravedFace.jsx';
import HeroCopy, { MICRO } from './HeroCopy.jsx';
import { CAMERA_ERRORS, useLiveMirror } from './useLiveMirror.js';
import { rosette } from './guilloche.js';
import { DUR, EASE, INTRO, SESSION_KEY } from '../../motion.js';
import { LandingIcon } from './icons.jsx';

// What the hero illustrates on the synthetic portrait. Values are illustrative.
const CHECKS = [
  { id: 'depth', at: [0, -0.34], label: 'Depth consistent', value: 0.94, fmt: (v) => v.toFixed(2) },
  { id: 'blink', at: [-0.23, -0.15], label: 'Blink detected', value: 2, fmt: (v) => `${Math.round(v)} of 2` },
  { id: 'flash', at: [0.23, -0.15], label: 'Skin answered the flash', value: 41, fmt: (v) => `${Math.round(v)} ms` },
  { id: 'photo', at: [0, 0.16], label: 'Matches ID photo', value: 0.91, fmt: (v) => v.toFixed(2) },
  { id: 'edges', at: [-0.16, 0.38], label: 'Edges natural', value: 0.97, fmt: (v) => v.toFixed(2) },
  { id: 'camera', at: [0.52, 0.3], label: 'Real camera, not a replay', value: 1, fmt: (v) => (v >= 1 ? 'Live' : '…') },
];

// What the demo can honestly say about the visitor's scan.
const DEMO_CHECKS = [
  { id: 'lines', at: [0, -0.34], label: 'Lines drawn', value: 110, fmt: (v) => String(Math.round(v)) },
  { id: 'device', at: [0.23, -0.15], label: 'Processed on', value: 1, fmt: (v) => (v >= 1 ? 'This device' : '…') },
  { id: 'sent', at: [0, 0.16], label: 'Frames sent', value: 0, fmt: () => '0' },
  { id: 'stored', at: [-0.16, 0.38], label: 'Frames stored', value: 0, fmt: () => '0' },
];

const PHASE_LABEL = {
  flat: 'Illustration: a portrait drawn as flat horizontal lines, waiting for the scan.',
  scanning: 'Illustration: a scan beam passes over the portrait and its lines lift into a face.',
  measured: 'Illustration: the portrait is marked with checks for depth, blinking, light response, ID photo match, edges and a real camera.',
  sealed: 'Illustration of a completed check: the engraved portrait carries a guilloche seal marked Verified, 96 percent confidence.',
  live: 'Your camera image, drawn live as an engraving on this device. Nothing is recorded or sent.',
  demo: 'Demo scan: your face drawn as an engraving with a seal marked Demo scan. Illustrative only, not an identity check.',
};

const SCRAMBLE = '0123456789';
const scramble = (s) => s.replace(/[0-9]/g, () => SCRAMBLE[(Math.random() * 10) | 0]);

function Seal({ size, demo }) {
  const paths = useMemo(() => rosette(size * 0.78), [size]);
  const r = size * 0.96;
  return (
    <g className="seal">
      {paths.map((d, i) => (
        <path key={i} d={d} className={`seal-curve seal-curve-${i}`} pathLength="1" />
      ))}
      <circle r={r} className="seal-track" />
      <circle r={r} className={`seal-ring${demo ? ' is-demo' : ''}`} pathLength="100" transform="rotate(-90)" />
      <g className={`seal-stamp${demo ? ' is-demo' : ''}`}>
        <rect x={-size * 0.9} y={-size * 0.26} width={size * 1.8} height={size * 0.52} rx="3" />
        <text y={size * 0.09} textAnchor="middle" style={{ fontSize: size * (demo ? 0.2 : 0.27) }} textLength={demo ? size * 1.55 : undefined} lengthAdjust="spacingAndGlyphs">
          {demo ? 'Demo scan' : 'Verified'}
        </text>
      </g>
      {!demo ? (
        <text className="seal-pct" y={r + Math.max(16, size * 0.3)} textAnchor="middle" style={{ fontSize: Math.max(12, size * 0.17) }}>
          96% confidence
        </text>
      ) : null}
    </g>
  );
}

export default function Hero({ reducedMotion, playIntro, revealTitle = true, onStart }) {
  const heroRef = useRef(null);
  const titleRef = useRef(null);
  const faceRef = useRef(null);
  const beamRef = useRef(null);
  const overlayRef = useRef(null);
  const tlRef = useRef(null);
  const [geo, setGeo] = useState(null);
  const [phase, setPhase] = useState(playIntro && !reducedMotion ? 'flat' : 'sealed');
  const [introDone, setIntroDone] = useState(!playIntro || reducedMotion);
  const [mode, setMode] = useState('intro'); // intro | live | demo
  const [announce, setAnnounce] = useState('');
  const mirror = useLiveMirror({ rootRef: heroRef, reducedMotion });
  const { status, hint, reason, cameraOn } = mirror.state;

  const checks = mode === 'demo' ? DEMO_CHECKS : CHECKS;
  const wide = geo && !geo.narrow && geo.w >= 1100;

  const pos = useMemo(() => {
    if (!geo) return null;
    const { cx, cy, scale, w, narrow } = geo;
    const marks = checks.map((c) => ({ ...c, x: cx + c.at[0] * scale, y: cy + c.at[1] * scale }));
    const sorted = [...marks].sort((a, b) => a.y - b.y);
    const colX = w * 0.8;
    // Labels sit level with their landmark where they can, so leaders run flat.
    let prev = -Infinity;
    sorted.forEach((m) => {
      m.lx = colX;
      m.ly = Math.max(m.y, prev + 54);
      prev = m.ly;
    });
    const sealSize = scale * (narrow ? 0.26 : 0.17);
    const isWide = !narrow && w >= 1100;
    return {
      marks: sorted,
      seal: isWide
        ? { x: colX + sealSize * 1.1, y: Math.min(geo.h - sealSize * 2, prev + sealSize * 2.6), size: sealSize }
        : { x: cx + scale * 0.82, y: cy - scale * 0.62, size: sealSize },
      plate: isWide ? { x: colX, y: sorted[0].ly - 40 } : { x: 16, y: 28 },
      oval: { cx, cy: cy - scale * 0.05, rx: scale * 0.62, ry: scale * 0.9 },
    };
  }, [geo, checks]);

  // ---------------------------------------------------------------- timelines
  const q = (sel) => overlayRef.current?.querySelectorAll(sel) || [];

  const setOverlayHidden = useCallback(() => {
    gsap.set(q('.tick'), { scale: 0, opacity: 0, transformOrigin: '50% 50%' });
    gsap.set(q('.leader'), { strokeDashoffset: 1 });
    gsap.set(q('.callout'), { opacity: 0, x: -8 });
    gsap.set(q('.seal-curve'), { strokeDashoffset: 1 });
    gsap.set(q('.seal-track'), { opacity: 0 });
    gsap.set(q('.seal-ring'), { strokeDashoffset: 100 });
    gsap.set(q('.seal-stamp, .seal-pct'), { opacity: 0, scale: 1.3, transformOrigin: '50% 50%' });
  }, []);

  const setOverlayFinal = useCallback((list) => {
    gsap.set(q('.tick'), { scale: 1, opacity: 1, transformOrigin: '50% 50%' });
    gsap.set(q('.leader'), { strokeDashoffset: 0 });
    gsap.set(q('.callout'), { opacity: 1, x: 0 });
    q('.callout-value').forEach((el) => {
      const c = list.find((x) => x.id === el.dataset.id);
      if (c) el.textContent = c.fmt(c.value);
    });
    gsap.set(q('.seal-curve'), { strokeDashoffset: 0 });
    gsap.set(q('.seal-track'), { opacity: 1 });
    gsap.set(q('.seal-ring'), { strokeDashoffset: 0 });
    gsap.set(q('.seal-stamp'), { opacity: 1, scale: 1, rotation: -6 });
    gsap.set(q('.seal-pct'), { opacity: 1, scale: 1 });
  }, []);

  // Ticks, callouts with counting values, then the seal. Shared by intro and scan.
  const addMeasureAndSeal = useCallback((tl, at, list, demo) => {
    const values = list.map((c) => overlayRef.current?.querySelector(`.callout-value[data-id="${c.id}"]`));
    tl.to(q('.tick'), { scale: 1, opacity: 1, duration: 0.35, stagger: 0.12, ease: EASE.land.gsap }, at);
    tl.to(q('.leader'), { strokeDashoffset: 0, duration: 0.45, stagger: 0.12, ease: EASE.out.gsap }, at + 0.1);
    tl.to(q('.callout'), { opacity: 1, x: 0, duration: 0.45, stagger: 0.12, ease: EASE.out.gsap }, at + 0.2);
    list.forEach((c, i) => {
      const o = { v: 0 };
      tl.to(
        o,
        {
          v: c.value,
          duration: 0.8,
          ease: 'power1.out',
          onUpdate() {
            const el = values[i];
            if (!el) return;
            const p = this.progress();
            const text = c.fmt(o.v);
            el.textContent = p < 0.7 ? scramble(text) : text;
          },
          onComplete() {
            if (values[i]) values[i].textContent = c.fmt(c.value);
          },
        },
        at + 0.25 + i * 0.12,
      );
    });
    const sealAt = at + 1.4;
    tl.to(q('.seal-curve'), { strokeDashoffset: 0, duration: 0.7, stagger: 0.18, ease: EASE.move.gsap }, sealAt);
    tl.to(q('.seal-track'), { opacity: 1, duration: 0.3 }, sealAt);
    tl.to(q('.seal-ring'), { strokeDashoffset: 0, duration: 0.8, ease: EASE.out.gsap }, sealAt + 0.1);
    tl.to(q('.seal-stamp'), { opacity: 1, scale: 1, rotation: -6, duration: 0.38, ease: EASE.land.gsap }, sealAt + 0.7);
    tl.to(q('.seal-pct'), { opacity: 1, scale: 1, duration: 0.3, ease: EASE.out.gsap }, sealAt + 0.8);
    return sealAt + 1.0;
  }, []);

  const revealWords = useCallback((immediate) => {
    const words = titleRef.current?.querySelectorAll('.hw-in') || [];
    if (immediate) gsap.set(words, { yPercent: 0, y: 0 });
    return words;
  }, []);

  const runIntro = useCallback(() => {
    const face = faceRef.current;
    if (!face || !geo) return;
    const S = face.state;
    tlRef.current?.kill();
    setIntroDone(false);
    setPhase('flat');
    setOverlayHidden();
    const words = revealTitle ? Array.from(revealWords(false)) : [];
    gsap.set(words, { yPercent: 108, y: 0 });
    const canvasTop = face.canvas().getBoundingClientRect().top;
    const wordY = words.map((el) => {
      const r = el.parentElement.getBoundingClientRect();
      return r.top + r.height / 2 - canvasTop;
    });
    const shown = new Set();
    const reveal = (i, delay = 0) => {
      if (shown.has(i)) return;
      shown.add(i);
      gsap.to(words[i], { yPercent: 0, duration: DUR.reveal, ease: EASE.out.gsap, delay });
    };
    Object.assign(S, { beam: -0.15, beamOn: 0, liftAll: 0, drift: 1, idle: 0, live: 0 });
    const tl = gsap.timeline({
      onComplete: () => {
        setIntroDone(true);
        try {
          sessionStorage.setItem(SESSION_KEY, '1');
        } catch {
          // private mode: the intro may play again, which is harmless
        }
      },
    });
    tl.fromTo(q('.plate-label'), { opacity: 0 }, { opacity: 1, duration: 0.6, ease: EASE.out.gsap }, 0.2);
    tl.call(() => setPhase('scanning'), null, INTRO.beamStart);
    tl.to(S, { beamOn: 1, duration: 0.25 }, INTRO.beamStart);
    tl.fromTo(
      S,
      { beam: -0.15 },
      {
        beam: 1.12,
        duration: INTRO.beamEnd - INTRO.beamStart,
        ease: EASE.move.gsap,
        onUpdate: () => {
          const y = S.beam * geo.h;
          wordY.forEach((wy, i) => {
            if (wy < 0) reveal(i, i * 0.06);
            else if (y >= wy - 12) reveal(i);
          });
        },
      },
      INTRO.beamStart,
    );
    tl.to(S, { drift: 0, duration: 1.2, ease: EASE.out.gsap }, INTRO.beamStart + 0.6);
    tl.to(S, { beamOn: 0, duration: 0.3 }, INTRO.beamEnd - 0.2);
    tl.call(() => words.forEach((_, i) => reveal(i)), null, INTRO.beamEnd);
    tl.set(S, { liftAll: 1 }, INTRO.beamEnd);
    tl.call(() => setPhase('measured'), null, INTRO.measureStart);
    addMeasureAndSeal(tl, INTRO.measureStart, CHECKS, false);
    tl.call(() => setPhase('sealed'), null, INTRO.sealEnd);
    tl.to(S, { idle: 1, duration: 0.8, ease: EASE.move.gsap }, INTRO.sealEnd);
    tlRef.current = tl;
  }, [geo, revealTitle, setOverlayHidden, revealWords, addMeasureAndSeal]);

  const showFinal = useCallback(() => {
    const face = faceRef.current;
    if (!face) return;
    tlRef.current?.kill();
    tlRef.current = null;
    gsap.killTweensOf(titleRef.current?.querySelectorAll('.hw-in') || []);
    revealWords(true);
    Object.assign(face.state, { beam: 2, beamOn: 0, liftAll: 1, drift: 0, idle: reducedMotion ? 0 : 1, live: face.state.live });
    face.invalidate();
    gsap.set(q('.plate-label'), { opacity: 1 });
    setOverlayFinal(CHECKS);
    setPhase('sealed');
    setIntroDone(true);
    try {
      sessionStorage.setItem(SESSION_KEY, '1');
    } catch {
      // ignore
    }
  }, [reducedMotion, revealWords, setOverlayFinal]);

  // First layout: play the intro or show the finished, sealed state.
  const started = useRef(false);
  useLayoutEffect(() => {
    if (!geo || started.current) return;
    started.current = true;
    if (playIntro && !reducedMotion) runIntro();
    else showFinal();
  }, [geo, playIntro, reducedMotion, runIntro, showFinal]);

  // Esc skips the intro (the mirror's own Esc handler stops the camera).
  useEffect(() => {
    if (introDone) return undefined;
    const onKey = (e) => {
      if (e.key === 'Escape') showFinal();
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [introDone, showFinal]);

  useEffect(() => () => tlRef.current?.kill(), []);

  // The footer's Reduce motion toggle: settle at once on the finished, static portrait.
  useEffect(() => {
    if (!started.current || mode !== 'intro') return;
    if (reducedMotion) showFinal();
    else if (faceRef.current) faceRef.current.state.idle = 1;
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [reducedMotion]);

  // ---------------------------------------------------------------- mirror wiring
  useEffect(() => {
    const face = faceRef.current;
    if (!face) return;
    const S = face.state;
    const rm = reducedMotion;
    if (status === 'live') {
      if (mode !== 'live') {
        tlRef.current?.kill();
        setMode('live');
        setPhase('live');
        gsap.to(S, { live: 1, liftAll: 1, drift: 0, idle: 0, beamOn: 0, duration: rm ? 0 : 0.6, ease: EASE.move.gsap });
        face.invalidate();
      }
    } else if (status === 'idle' || status === 'error') {
      if (mode !== 'intro') {
        setMode('intro');
        setPhase('sealed');
        gsap.to(S, { live: 0, liftAll: 1, idle: rm ? 0 : 1, beamOn: 0, duration: rm ? 0 : 0.6, ease: EASE.move.gsap });
        face.invalidate();
      }
    }
  }, [status, mode, reducedMotion]);

  // After a mode switch re-renders the overlay, put it in the right starting state.
  useLayoutEffect(() => {
    if (!geo) return;
    if (mode === 'intro' && introDone) setOverlayFinal(CHECKS);
    if (mode === 'demo') setOverlayHidden();
  }, [mode, geo, introDone, setOverlayFinal, setOverlayHidden]);

  // Scanning: freeze, sweep the beam, then ticks and the "Demo scan" seal.
  useEffect(() => {
    if (status !== 'scanning') return undefined;
    const face = faceRef.current;
    setMode('demo');
    setPhase('demo');
    return undefined;
  }, [status]);

  useLayoutEffect(() => {
    if (mode !== 'demo' || status !== 'scanning') return undefined;
    const face = faceRef.current;
    const S = face.state;
    setOverlayHidden();
    if (reducedMotion) {
      setOverlayFinal(DEMO_CHECKS);
      Object.assign(S, { beamOn: 0, liftAll: 1 });
      face.invalidate();
      const id = setTimeout(() => mirror.finishScan(), 300);
      return () => clearTimeout(id);
    }
    const tl = gsap.timeline({ onComplete: () => mirror.finishScan() });
    tl.to(S, { beamOn: 1, duration: 0.2 }, 0);
    tl.fromTo(S, { beam: -0.15 }, { beam: 1.12, duration: 1.5, ease: EASE.move.gsap }, 0);
    tl.to(S, { beamOn: 0, duration: 0.25 }, 1.3);
    const end = addMeasureAndSeal(tl, 1.5, DEMO_CHECKS, true);
    tl.to({}, { duration: 0.2 }, end);
    tlRef.current = tl;
    return () => tl.kill();
    // mirror.finishScan is stable
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [mode, status, reducedMotion]);

  // A stop during the scan, or closing the result, returns to the sealed portrait.
  useEffect(() => {
    if ((status === 'idle' || status === 'error') && mode === 'demo') setMode('intro');
  }, [status, mode]);

  // Screen-reader announcements for camera state and hints.
  useEffect(() => {
    const msg = {
      requesting: 'Asking for your camera.',
      live: `Camera on. ${hint || ''}`,
      scanning: 'Scanning. Hold still.',
      result: 'Demo scan finished. Camera off. This is an illustration, not an identity check.',
      idle: cameraOn ? '' : '',
      error: reason ? `${CAMERA_ERRORS[reason].title}. ${CAMERA_ERRORS[reason].fix}` : '',
    }[status];
    if (msg) setAnnounce(msg);
  }, [status, hint, reason, cameraOn]);

  const startMirror = () => {
    if (!introDone) showFinal();
    mirror.start();
  };

  const saveImage = async () => {
    const blob = await faceRef.current?.snapshot('Veridion demo scan. Illustrative only, not an identity check.');
    if (!blob) return;
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = 'veridion-demo-scan.png';
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  };

  const err = status === 'error' ? CAMERA_ERRORS[reason] || CAMERA_ERRORS.Unknown : null;
  const liveish = status === 'live' || status === 'scanning';

  return (
    <section className={`hero${wide ? ' is-wide' : ''}`} ref={heroRef} aria-labelledby="hero-title">
      <div className="hero-frame" aria-hidden="true" />
      <div className="hero-microtext" aria-hidden="true">
        {MICRO}
      </div>
      <div className="hero-stage">
        <EngravedFace
          ref={faceRef}
          reducedMotion={reducedMotion}
          heightSource={mode === 'intro' ? 'procedural' : 'live'}
          label={PHASE_LABEL[phase]}
          beamRef={beamRef}
          liveRef={mirror.source}
          onLayout={setGeo}
        />
        {pos ? (
          <div className="hero-overlay" ref={overlayRef}>
            <svg className="overlay-svg" width={geo.w} height={geo.h} viewBox={`0 0 ${geo.w} ${geo.h}`} aria-hidden="true">
              {mode === 'live' ? (
                <ellipse className="oval-guide" cx={pos.oval.cx} cy={pos.oval.cy} rx={pos.oval.rx} ry={pos.oval.ry} />
              ) : (
                <>
                  {pos.marks.map((m) => (
                    <g key={m.id}>
                      {wide ? (
                        <path className="leader" pathLength="1" d={`M${m.x} ${m.y} L${m.lx - 18} ${m.ly} L${m.lx - 6} ${m.ly}`} />
                      ) : null}
                      <g className="tick" transform={`translate(${m.x} ${m.y})`}>
                        <path d="M-6 0H-2M2 0H6M0 -6V-2M0 2V6" />
                        <circle r="2.2" />
                      </g>
                    </g>
                  ))}
                  <g transform={`translate(${pos.seal.x} ${pos.seal.y})`}>
                    <Seal key={mode} size={pos.seal.size} demo={mode === 'demo'} />
                  </g>
                </>
              )}
            </svg>
            <p className="plate-label" style={{ left: pos.plate.x, top: pos.plate.y }}>
              {mode === 'intro' ? 'Identity check · illustration' : 'Live mirror · on this device'}
            </p>
            {mode !== 'live' ? (
              <ul className={`callouts${wide ? ' is-column' : ''}`} aria-label={mode === 'demo' ? 'Demo scan notes' : 'Checks shown in the illustration'}>
                {pos.marks.map((m) => (
                  <li key={m.id} className="callout" style={wide ? { left: m.lx, top: m.ly } : undefined}>
                    <span className="callout-label">{m.label}</span>
                    <span className="callout-value" data-id={m.id}>
                      {m.fmt(m.value)}
                    </span>
                  </li>
                ))}
              </ul>
            ) : null}
            {cameraOn ? (
              <p className="camera-on">
                <span className="camera-dot" aria-hidden="true" />
                Camera on
              </p>
            ) : null}
            {status === 'live' && hint ? (
              <p className={`hint-pill${hint === 'Looks good' ? ' is-good' : ''}`} style={{ left: pos.oval.cx }}>
                {hint}
              </p>
            ) : null}
            {status === 'result' ? (
              <p className="demo-tag" style={{ left: pos.oval.cx }}>
                <b>Demo scan</b>
                <span>Illustrative demo. Real verification happens in the onboarding flow.</span>
              </p>
            ) : null}
          </div>
        ) : null}
      </div>
      <div className="beam" ref={beamRef} aria-hidden="true">
        <span className="beam-grid" />
        <span className="beam-edge" />
      </div>

      <HeroCopy ref={titleRef} pending={playIntro && !reducedMotion && revealTitle}>
        <div className="hero-actions">
          <a href="/verify" className="btn-ink" onClick={onStart}>
            Start verification
            <LandingIcon name="arrow" />
          </a>
          {status === 'idle' ? (
            <button type="button" className="btn-line" onClick={startMirror}>
              <LandingIcon name="lens" />
              Scan me
            </button>
          ) : null}
        </div>
        <div className="mirror-panel" data-status={status}>
          {status === 'idle' ? (
            <p className="privacy-note">Your camera stays on your device. Nothing is recorded or sent.</p>
          ) : null}
          {status === 'requesting' ? (
            <div className="mirror-box">
              <p>
                <b>Turning on your camera.</b> Scan me draws your face as engraved lines, right here on this screen. Frames never leave
                this page and are not saved.
              </p>
              <button type="button" className="btn-text" onClick={mirror.stop}>
                Cancel
              </button>
            </div>
          ) : null}
          {liveish ? (
            <div className="mirror-box">
              <p>
                {status === 'scanning'
                  ? 'Scanning your engraving. This is a demo, not an identity check.'
                  : 'Line up your face with the oval. The scan starts on its own when the picture is steady.'}
              </p>
              <div className="mirror-actions">
                {status === 'live' ? (
                  <button type="button" className="btn-line" onClick={mirror.beginScan}>
                    Run scan
                  </button>
                ) : null}
                <button type="button" className="btn-text" onClick={mirror.stop}>
                  Stop camera <kbd>Esc</kbd>
                </button>
              </div>
            </div>
          ) : null}
          {status === 'result' ? (
            <div className="mirror-box">
              <p>
                <b>Demo scan.</b> Illustrative demo. Real verification happens in the onboarding flow. Your camera is off.
              </p>
              <div className="mirror-actions">
                <button type="button" className="btn-line" onClick={mirror.start}>
                  Scan again
                </button>
                <button type="button" className="btn-line" onClick={saveImage}>
                  Save as image
                </button>
                <button type="button" className="btn-text" onClick={mirror.close}>
                  Close demo
                </button>
              </div>
            </div>
          ) : null}
          {err ? (
            <div className="mirror-box is-error" role="alert">
              <p>
                <b>{err.title}.</b> {err.fix}
              </p>
              <div className="mirror-actions">
                <button type="button" className="btn-line" onClick={mirror.start}>
                  Try again
                </button>
                <button type="button" className="btn-text" onClick={mirror.close}>
                  Close
                </button>
              </div>
            </div>
          ) : null}
        </div>
      </HeroCopy>

      <div className="intro-controls">
        {!introDone ? (
          <button type="button" className="btn-text" onClick={showFinal}>
            Skip intro <kbd>Esc</kbd>
          </button>
        ) : !reducedMotion && mode === 'intro' && status === 'idle' ? (
          <button type="button" className="btn-text" onClick={runIntro}>
            <LandingIcon name="replay" />
            Replay
          </button>
        ) : null}
      </div>
      <p className="visually-hidden" aria-live="polite">
        {announce}
      </p>
    </section>
  );
}
