// The four scroll scenes, lazy-loaded with GSAP ScrollTrigger and Lenis. Each has its own
// rhythm: a slow peel (1), a three-beat morph (2), a hand-held slider (3), and a quick
// four-step strip (4). On narrow screens and with reduced motion nothing pins: scenes
// stack and draw a settled frame.
import { useEffect, useLayoutEffect, useRef, useState } from 'react';
import gsap from 'gsap';
import { ScrollTrigger } from 'gsap/ScrollTrigger';
import Lenis from 'lenis';
import 'lenis/dist/lenis.css';
import { documentAt, drawEngraving, faceAt, makeBuffers, phoneAt, sampleField } from './engraving.js';
import { OutcomeArt } from './OutcomeArt.jsx';

gsap.registerPlugin(ScrollTrigger);

const INK = '#12202B';
const smooth = (a, b, x) => {
  const t = Math.min(1, Math.max(0, (x - a) / (b - a)));
  return t * t * (3 - 2 * t);
};

// A canvas that keeps its backing store sized to its box and redraws the last progress.
function sceneCanvas(canvas, setup, draw) {
  const ctx = canvas.getContext('2d');
  const st = { w: 0, h: 0, dpr: 1, p: 0, data: null };
  const resize = () => {
    const r = canvas.getBoundingClientRect();
    if (!r.width || !r.height) return;
    st.dpr = Math.min(2, window.devicePixelRatio || 1);
    st.w = r.width;
    st.h = r.height;
    canvas.width = Math.round(st.w * st.dpr);
    canvas.height = Math.round(st.h * st.dpr);
    st.data = setup(st.w, st.h, st.w < 640);
    render(st.p);
  };
  const render = (p) => {
    st.p = p;
    if (!st.data) return;
    ctx.setTransform(st.dpr, 0, 0, st.dpr, 0, 0);
    ctx.clearRect(0, 0, st.w, st.h);
    draw(ctx, st, p);
  };
  const ro = new ResizeObserver(resize);
  ro.observe(canvas);
  return { render, destroy: () => ro.disconnect() };
}

function gridFor(w) {
  return w < 640 ? { rows: 56, cols: 90 } : { rows: 92, cols: 150 };
}

// ---------------------------------------------------------------- scene 1: lines become the page
function setupPeel(w, h) {
  const g = gridFor(w);
  const b = makeBuffers(g.rows, g.cols);
  const frame = { cx: w < 640 ? w * 0.5 : w * 0.7, cy: h * 0.52, scale: h * 0.3 };
  sampleField(faceAt, g.rows, g.cols, w, h, frame, b.H, b.T);
  return b;
}

function drawPeel(ctx, st, p) {
  const b = st.data;
  const { w, h } = st;
  const e = smooth(0, 1, p);
  const mid = h / 2;
  drawEngraving(ctx, {
    ...b,
    w,
    h,
    ink: INK,
    amp: h * 0.12 * (1 - e),
    weight: 1 - e * 0.45,
    leftFade: 0.3 * (1 - e),
    rowY: (r, y) => mid + (y - mid) * (1 + e * 1.6),
    alpha: (r) => (r % 8 === 4 ? 1 : 1 - smooth(0.2, 0.75, p)),
  });
}

// ---------------------------------------------------------------- scene 2: face, ID, device
function setupMorph(w, h) {
  const g = gridFor(w);
  const narrow = w < 640;
  const fr = { cx: w * 0.5, cy: h * 0.52, scale: h * 0.36 };
  const face = makeBuffers(g.rows, g.cols);
  const doc = makeBuffers(g.rows, g.cols);
  const phone = makeBuffers(g.rows, g.cols);
  const out = makeBuffers(g.rows, g.cols);
  sampleField(faceAt, g.rows, g.cols, w, h, fr, face.H, face.T);
  sampleField(documentAt, g.rows, g.cols, w, h, { ...fr, scale: Math.min(h * 0.42, w * (narrow ? 0.46 : 0.4)) }, doc.H, doc.T);
  sampleField(phoneAt, g.rows, g.cols, w, h, { ...fr, scale: h * 0.44 }, phone.H, phone.T);
  return { face, doc, phone, out };
}

function drawMorph(ctx, st, p) {
  const { face, doc, phone, out } = st.data;
  const k1 = smooth(0.18, 0.42, p);
  const k2 = smooth(0.6, 0.84, p);
  const n = out.H.length;
  for (let i = 0; i < n; i++) {
    const h1 = face.H[i] + (doc.H[i] - face.H[i]) * k1;
    const t1 = face.T[i] + (doc.T[i] - face.T[i]) * k1;
    out.H[i] = h1 + (phone.H[i] - h1) * k2;
    out.T[i] = t1 + (phone.T[i] - t1) * k2;
  }
  // lines relax toward flat mid-morph, then re-form
  const relax = 1 - 0.55 * (Math.sin(Math.PI * k1) + Math.sin(Math.PI * k2));
  drawEngraving(ctx, { ...out, w: st.w, h: st.h, ink: INK, amp: st.h * 0.12 * relax, leftFade: 0 });
}

// ---------------------------------------------------------------- scene 3: bad light
function setupLight(w, h) {
  const g = gridFor(w);
  const fr = { cx: w * 0.5, cy: h * 0.5, scale: h * 0.38 };
  const good = makeBuffers(g.rows, g.cols);
  const dark = makeBuffers(g.rows, g.cols);
  sampleField(faceAt, g.rows, g.cols, w, h, fr, good.H, good.T);
  let seed = 7;
  const rnd = () => {
    seed = (seed * 16807) % 2147483647;
    return seed / 2147483647;
  };
  for (let i = 0; i < good.H.length; i++) {
    dark.H[i] = good.H[i] * 0.42 + (rnd() - 0.5) * 0.05;
    dark.T[i] = 0.25 + good.T[i] * 0.25 + rnd() * 0.12;
  }
  const off = document.createElement('canvas');
  return { good, dark, off };
}

function drawLight(ctx, st, split) {
  const { good, dark, off } = st.data;
  const { w, h, dpr } = st;
  drawEngraving(ctx, { ...good, w, h, ink: INK, amp: h * 0.12, leftFade: 0 });
  if (off.width !== Math.round(w * dpr)) {
    off.width = Math.round(w * dpr);
    off.height = Math.round(h * dpr);
  }
  const o = off.getContext('2d');
  o.setTransform(dpr, 0, 0, dpr, 0, 0);
  o.clearRect(0, 0, w, h);
  drawEngraving(o, { ...dark, w, h, ink: '#5B6B75', amp: h * 0.12, leftFade: 0 });
  const x = split * w;
  ctx.save();
  ctx.beginPath();
  ctx.rect(0, 0, x, h);
  ctx.clip();
  ctx.clearRect(0, 0, x, h);
  ctx.fillStyle = '#1E282F';
  ctx.fillRect(0, 0, x, h);
  ctx.setTransform(1, 0, 0, 1, 0, 0);
  ctx.drawImage(off, 0, 0);
  ctx.restore();
}

// ---------------------------------------------------------------- component
const LOOKS = [
  {
    id: 'face',
    title: 'Face',
    body: 'Is a live person in front of the camera? We look at depth, blinking, and how skin answers a short flash of colour on the screen. A replay never answers; a face swap answers late.',
  },
  {
    id: 'id',
    title: 'ID',
    body: 'Does the document look untouched, do its details match what you typed, and does its photo match your face?',
  },
  {
    id: 'device',
    title: 'Device',
    body: 'Is the camera real hardware, or a virtual camera, an emulator or a screen being filmed?',
  },
];

const OUTCOMES = [
  { id: 'approved', title: 'Approved', body: 'Your account moves ahead. Nothing more to do.' },
  { id: 'retake', title: 'Retake', body: 'The picture was not clear enough. You take it again, with tips on light and framing.' },
  { id: 'review', title: 'Extra review', body: 'A short live video call with a bank officer, at a time that suits you.' },
  { id: 'human', title: 'Human check', body: 'A person at the bank looks over your session before anything is decided.' },
];

export default function Scenes({ reducedMotion }) {
  const root = useRef(null);
  const peelRef = useRef(null);
  const morphRef = useRef(null);
  const lightRef = useRef(null);
  const capRefs = useRef([]);
  const handleRef = useRef(null);
  const [split, setSplit] = useState(0.5);
  const splitRef = useRef(0.5);
  const lightApi = useRef(null);
  const [desktop, setDesktop] = useState(() => window.matchMedia('(min-width: 900px)').matches);

  useEffect(() => {
    const mq = window.matchMedia('(min-width: 900px)');
    const on = () => setDesktop(mq.matches);
    mq.addEventListener('change', on);
    return () => mq.removeEventListener('change', on);
  }, []);

  // Smooth scroll on fine pointers only, never with reduced motion.
  useEffect(() => {
    if (reducedMotion || !window.matchMedia('(pointer: fine)').matches) return undefined;
    const lenis = new Lenis({ duration: 1.05, smoothWheel: true });
    lenis.on('scroll', ScrollTrigger.update);
    const tick = (t) => lenis.raf(t * 1000);
    gsap.ticker.add(tick);
    gsap.ticker.lagSmoothing(0);
    return () => {
      gsap.ticker.remove(tick);
      lenis.destroy();
    };
  }, [reducedMotion]);

  const setSplitValue = (v) => {
    const s = Math.min(0.95, Math.max(0.05, v));
    splitRef.current = s;
    setSplit(s);
    lightApi.current?.render(s);
  };

  useLayoutEffect(() => {
    const pin = desktop && !reducedMotion;
    const peel = sceneCanvas(peelRef.current, setupPeel, drawPeel);
    const morph = sceneCanvas(morphRef.current, setupMorph, drawMorph);
    const light = sceneCanvas(lightRef.current, setupLight, drawLight);
    lightApi.current = light;
    light.render(splitRef.current);

    const caption = (p) => {
      const idx = p < 0.3 ? 0 : p < 0.72 ? 1 : 2;
      capRefs.current.forEach((el, i) => el?.classList.toggle('is-active', i === idx));
    };

    const ctx = gsap.context(() => {
      if (reducedMotion) {
        peel.render(0.35);
        morph.render(0);
        caption(-1);
        capRefs.current.forEach((el) => el?.classList.add('is-active'));
        root.current.querySelectorAll('.outcome-art').forEach((el) => el.classList.add('is-drawn'));
        return;
      }
      const P1 = { p: 0 };
      gsap.to(P1, {
        p: 1,
        ease: 'none',
        onUpdate: () => peel.render(P1.p),
        scrollTrigger: pin
          ? { trigger: '.scene-peel', start: 'top top', end: '+=110%', pin: true, scrub: 0.6 }
          : { trigger: '.scene-peel', start: 'top 70%', end: 'bottom 30%', scrub: 0.6 },
      });
      const P2 = { p: 0 };
      gsap.to(P2, {
        p: 1,
        ease: 'none',
        onUpdate: () => {
          morph.render(P2.p);
          caption(P2.p);
        },
        scrollTrigger: pin
          ? { trigger: '.scene-morph', start: 'top top', end: '+=200%', pin: true, scrub: 0.8, snap: { snapTo: [0, 0.5, 1], duration: 0.5, delay: 0.1 } }
          : { trigger: '.scene-morph', start: 'top 60%', end: 'bottom 40%', scrub: 0.6 },
      });
      const P3 = { s: splitRef.current };
      if (pin) {
        gsap.fromTo(
          P3,
          { s: 0.88 },
          {
            s: 0.22,
            ease: 'none',
            onUpdate: () => setSplitValue(P3.s),
            scrollTrigger: { trigger: '.scene-light', start: 'top top', end: '+=90%', pin: true, scrub: 0.5 },
          },
        );
      }
      const arts = gsap.utils.toArray('.outcome');
      if (pin) {
        const tl = gsap.timeline({
          scrollTrigger: { trigger: '.scene-outcomes', start: 'top top', end: '+=80%', pin: true, scrub: 0.4 },
        });
        arts.forEach((el, i) => {
          const art = el.querySelector('.outcome-art');
          tl.fromTo(
            art,
            { opacity: 0.3 },
            {
              opacity: 1,
              duration: 1,
              onStart: () => art?.classList.add('is-drawn'),
              onReverseComplete: () => art?.classList.remove('is-drawn'),
            },
            i * 0.8,
          );
        });
      } else {
        arts.forEach((el) => {
          ScrollTrigger.create({
            trigger: el,
            start: 'top 85%',
            once: true,
            onEnter: () => el.querySelector('.outcome-art')?.classList.add('is-drawn'),
          });
        });
      }
    }, root);

    const onLoad = () => ScrollTrigger.refresh();
    document.fonts?.ready.then(onLoad);
    return () => {
      ctx.revert();
      peel.destroy();
      morph.destroy();
      light.destroy();
    };
  }, [desktop, reducedMotion]);

  // Drag or arrow keys on the slider handle.
  const dragging = useRef(false);
  const onPointer = (e) => {
    const box = lightRef.current.getBoundingClientRect();
    setSplitValue((e.clientX - box.left) / box.width);
  };

  return (
    <div ref={root} className="scenes">
      <section className="scene scene-peel" id="how" aria-labelledby="peel-title">
        <div className="scene-inner">
          <div className="scene-copy">
            <h2 id="peel-title">A face, a few hundred lines.</h2>
            <p>
              Each line is a slice of depth. A printed photo is flat, a screen replay is flat behind its glass, and a face swap
              bends the lines in the wrong places. Veridion reads all of that during a short video, on your bank’s own servers.
            </p>
          </div>
          <canvas ref={peelRef} className="scene-canvas" role="img" aria-label="The engraved portrait’s lines straighten and spread out across the page." />
        </div>
      </section>

      <section className="scene scene-morph" aria-labelledby="morph-title">
        <div className="scene-inner">
          <div className="scene-copy">
            <h2 id="morph-title">What we look at</h2>
            <ol className="looks">
              {LOOKS.map((l, i) => (
                <li key={l.id} ref={(el) => (capRefs.current[i] = el)} className={i === 0 ? 'is-active' : ''}>
                  <h3>{l.title}</h3>
                  <p>{l.body}</p>
                </li>
              ))}
            </ol>
          </div>
          <canvas ref={morphRef} className="scene-canvas" role="img" aria-label="The same engraved lines form a face, then an ID card with a photo window, then a phone." />
        </div>
      </section>

      <section className="scene scene-light" aria-labelledby="light-title">
        <div className="scene-inner">
          <div className="scene-copy">
            <h2 id="light-title">Bad light is not a bad person.</h2>
            <p>
              A dim room, a cracked lens or a shaky hand gets you a retake, never a rejection. We tell you what to fix and you
              try again.
            </p>
            <p className="scene-aside">Drag the line, or use the arrow keys, to compare.</p>
          </div>
          <div className="compare">
            <canvas ref={lightRef} className="scene-canvas" role="img" aria-label="The same face drawn twice: dim and muddy as captured in poor light, and clear after a retake in better light." />
            <span className="compare-tag is-left">As captured</span>
            <span className="compare-tag is-right">After a retake</span>
            <div
              className="compare-handle"
              ref={handleRef}
              style={{ left: `${split * 100}%` }}
              role="slider"
              tabIndex={0}
              aria-label="Compare poor light with the enhanced picture"
              aria-valuemin={5}
              aria-valuemax={95}
              aria-valuenow={Math.round(split * 100)}
              aria-valuetext={`${Math.round(split * 100)} percent shows the poor-light capture`}
              onKeyDown={(e) => {
                if (e.key === 'ArrowLeft' || e.key === 'ArrowDown') setSplitValue(splitRef.current - 0.05);
                else if (e.key === 'ArrowRight' || e.key === 'ArrowUp') setSplitValue(splitRef.current + 0.05);
                else if (e.key === 'Home') setSplitValue(0.05);
                else if (e.key === 'End') setSplitValue(0.95);
                else return;
                e.preventDefault();
              }}
              onPointerDown={(e) => {
                dragging.current = true;
                e.currentTarget.setPointerCapture(e.pointerId);
              }}
              onPointerMove={(e) => dragging.current && onPointer(e)}
              onPointerUp={() => {
                dragging.current = false;
              }}
            >
              <span className="compare-knob" aria-hidden="true" />
            </div>
          </div>
        </div>
      </section>

      <section className="scene scene-outcomes" id="outcomes" aria-labelledby="outcomes-title">
        <div className="scene-inner is-stacked">
          <div className="scene-copy">
            <h2 id="outcomes-title">Four possible outcomes</h2>
            <p>Every session ends in one of these. None of them is a dead end.</p>
          </div>
          <ul className="outcomes">
            {OUTCOMES.map((o) => (
              <li key={o.id} className="outcome">
                <OutcomeArt kind={o.id} />
                <h3>{o.title}</h3>
                <p>{o.body}</p>
              </li>
            ))}
          </ul>
        </div>
      </section>
    </div>
  );
}
