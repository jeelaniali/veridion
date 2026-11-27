// Motion tokens for the public landing page. Defined once here and mirrored as CSS custom
// properties in landing.css (--ease-*, --dur-*). GSAP takes the string eases, framer-motion
// takes the cubic-bezier arrays, CSS takes the var() names. Keep the three in step.

export const EASE = {
  // Things arriving: long exponential tail, settles without bounce.
  out: { gsap: 'expo.out', bezier: [0.16, 1, 0.3, 1], css: 'var(--ease-out)' },
  // Things moving across (beam sweep, morphs): symmetric, no snap at either end.
  move: { gsap: 'power2.inOut', bezier: [0.65, 0, 0.35, 1], css: 'var(--ease-move)' },
  // Ink landing: a short overshoot, used for the stamp and line lift only.
  land: { gsap: 'back.out(1.2)', bezier: [0.34, 1.2, 0.64, 1], css: 'var(--ease-land)' },
};

// Seconds. 120 ms feedback, 320 ms UI change, 700 ms reveal, 2200 ms the beam's sweep.
export const DUR = {
  tap: 0.12,
  ui: 0.32,
  reveal: 0.7,
  sweep: 2.2,
};

export const SPRING = { type: 'spring', stiffness: 380, damping: 34, mass: 0.9 };

// Hero master timeline, in seconds from start. The brief's beats; the canvas, the DOM
// overlay and the headline reveal all read these so nothing drifts.
export const INTRO = {
  drift: 0,
  beamStart: 1.0,
  beamEnd: 3.2,
  measureStart: 3.2,
  measureEnd: 4.6,
  sealStart: 4.6,
  sealEnd: 5.6,
  total: 6.0,
};

export const SESSION_KEY = 'veridion.intro.played';
export const MOTION_PREF_KEY = 'veridion.reduceMotion';

// The user's explicit footer choice wins; otherwise follow the OS setting.
export function prefersReducedMotion() {
  try {
    const v = localStorage.getItem(MOTION_PREF_KEY);
    if (v === '1') return true;
    if (v === '0') return false;
  } catch {
    // storage blocked: fall through to the media query
  }
  return typeof window !== 'undefined' && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
}
