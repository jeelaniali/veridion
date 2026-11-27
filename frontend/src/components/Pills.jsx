import { LEVEL_TEXT, levelOf, REC_LABEL } from '../util.js';

export function RecPill({ rec }) {
  const cls = REC_LABEL[rec] ? rec : 'neutral';
  return <span className={`pill ${cls}`}>{REC_LABEL[rec] || rec || 'Pending'}</span>;
}

export function Level({ level, text }) {
  const l = levelOf(level);
  return <span className={`lvl ${l}`}>{text || LEVEL_TEXT[l]}</span>;
}

export function SimTag() {
  return <span className="tag-sim">Simulated</span>;
}
