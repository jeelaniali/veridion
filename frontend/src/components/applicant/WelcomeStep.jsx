import Icon from '../Icon.jsx';
import LangChips from './LangChips.jsx';

const NEEDS = [
  ['idcard', 'Your Aadhaar card', 'The original card, front side.'],
  ['clock', 'About 2 minutes', 'Three short steps, then you are done.'],
  ['sun', 'Good light', 'Face a window or a lamp.'],
  ['mic', 'A quiet place', 'You will read three numbers aloud.'],
];

export default function WelcomeStep({ firstName, lang, setLang, consent, setConsent, onStart }) {
  return (
    <div className="phone-card welcome">
      <div>
        <h1>{firstName ? `Hi ${firstName}, let’s verify your identity` : 'Let’s verify your identity'}</h1>
        <p className="lead">This is the video KYC for your Demo Bank application. Here is what you need.</p>
      </div>

      <ul className="needs">
        {NEEDS.map(([icon, title, body]) => (
          <li key={title}>
            <span className="needs-icon" aria-hidden="true">
              <Icon name={icon} size={20} />
            </span>
            <span>
              <b>{title}</b>
              <span>{body}</span>
            </span>
          </li>
        ))}
      </ul>

      <div className="field-stack">
        <span className="label-like">Language for the video check</span>
        <LangChips value={lang} onChange={setLang} />
      </div>

      <label className="consent" htmlFor="consent">
        <input id="consent" type="checkbox" checked={consent} onChange={(e) => setConsent(e.target.checked)} />
        <span className="consent-box" aria-hidden="true">
          <Icon name="check" size={16} />
        </span>
        <span>
          I agree that Demo Bank may process my Aadhaar details and a short video to verify my identity. Video stays on the
          bank’s servers.
        </span>
      </label>

      <button type="button" className="btn accent block big" disabled={!consent} onClick={onStart}>
        Start
        <Icon name="arrow" size={18} />
      </button>
      {!consent ? <p className="fine-print">Tick the box above to start.</p> : null}
    </div>
  );
}
