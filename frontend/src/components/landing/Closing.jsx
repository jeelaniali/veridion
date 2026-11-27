// Closing: the oversized call to action, the questions, and the footer.
import { useId, useMemo, useRef, useState } from 'react';
import { AnimatePresence, m, useMotionValue, useSpring } from 'framer-motion';
import { Link } from 'react-router-dom';
import { band } from './guilloche.js';
import { SPRING } from '../../motion.js';
import { LandingIcon } from './icons.jsx';

const FAQ = [
  {
    q: 'What do I need?',
    a: 'Your phone or a laptop with a camera, the ID you want to use, and a spot with some light. The whole check takes about two minutes.',
  },
  {
    q: 'Does my video leave the bank?',
    a: 'No. Veridion runs on your bank’s own servers, so your face, your ID and your session stay inside the bank.',
  },
  {
    q: 'What if my light is bad or my camera is old?',
    a: 'You get a retake with a tip on what to change. A poor picture is never a reason to turn you down.',
  },
  {
    q: 'What happens if the check is not sure?',
    a: 'It does not guess. You are asked for a short live video call with a bank officer, or a person at the bank looks over your session.',
  },
  {
    q: 'Is the Scan me demo a real check?',
    a: 'No. Scan me only draws your camera image as engraved lines on this page, to show how the check looks. It runs in your browser, sends nothing and saves nothing. Real verification starts with Start verification.',
  },
];

function Magnetic({ children, disabled }) {
  const x = useMotionValue(0);
  const y = useMotionValue(0);
  const sx = useSpring(x, SPRING);
  const sy = useSpring(y, SPRING);
  const ref = useRef(null);
  if (disabled) return children;
  return (
    <m.div
      ref={ref}
      className="magnetic"
      style={{ x: sx, y: sy }}
      onPointerMove={(e) => {
        if (e.pointerType !== 'mouse') return;
        const r = ref.current.getBoundingClientRect();
        x.set((e.clientX - (r.left + r.width / 2)) * 0.18);
        y.set((e.clientY - (r.top + r.height / 2)) * 0.28);
      }}
      onPointerLeave={() => {
        x.set(0);
        y.set(0);
      }}
    >
      {children}
    </m.div>
  );
}

function Question({ item, reducedMotion }) {
  const [open, setOpen] = useState(false);
  const id = useId();
  return (
    <li className={`faq-item${open ? ' is-open' : ''}`}>
      <h3>
        <button type="button" aria-expanded={open} aria-controls={id} onClick={() => setOpen((o) => !o)}>
          <span>{item.q}</span>
          <span className="faq-mark" aria-hidden="true">
            <LandingIcon name="plus" />
          </span>
        </button>
      </h3>
      <AnimatePresence initial={false}>
        {open ? (
          <m.div
            id={id}
            className="faq-answer"
            initial={{ height: 0, opacity: 0 }}
            animate={{ height: 'auto', opacity: 1 }}
            exit={{ height: 0, opacity: 0 }}
            transition={reducedMotion ? { duration: 0 } : SPRING}
          >
            <p>{item.a}</p>
          </m.div>
        ) : null}
      </AnimatePresence>
    </li>
  );
}

export default function Closing({ reducedMotion, onToggleMotion, onStart }) {
  const bandPaths = useMemo(() => band(1440, 56, 7, 72), []);
  return (
    <>
      <section className="closing" aria-labelledby="closing-title">
        <h2 id="closing-title" className="closing-title">
          Ready when you are.
        </h2>
        <p className="closing-sub">Have your ID nearby. You will be asked to sign in first.</p>
        <Magnetic disabled={reducedMotion}>
          <a href="/verify" className="btn-ink is-huge" onClick={onStart}>
            Start verification
            <LandingIcon name="arrow" size={24} />
          </a>
        </Magnetic>
      </section>

      <section className="faq" id="faq" aria-labelledby="faq-title">
        <h2 id="faq-title">Questions</h2>
        <ul className="faq-list">
          {FAQ.map((item) => (
            <Question key={item.q} item={item} reducedMotion={reducedMotion} />
          ))}
        </ul>
      </section>

      <footer className="l-footer">
        <svg className="footer-band" viewBox="0 0 1440 56" preserveAspectRatio="none" aria-hidden="true" focusable="false">
          {bandPaths.map((d, i) => (
            <path key={i} d={d} />
          ))}
        </svg>
        <div className="footer-row">
          <p className="footer-brand">
            <b>Veridion</b> runs on your bank’s own servers. No customer data leaves the bank.
          </p>
          <div className="footer-links">
            <label className="motion-toggle">
              <input type="checkbox" checked={reducedMotion} onChange={(e) => onToggleMotion(e.target.checked)} />
              <span className="motion-switch" aria-hidden="true" />
              Reduce motion
            </label>
            <Link to="/admin/login">Bank staff sign in</Link>
          </div>
        </div>
      </footer>
    </>
  );
}
