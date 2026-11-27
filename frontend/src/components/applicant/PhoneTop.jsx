import Icon from '../Icon.jsx';

const STEPS = ['Scan your Aadhaar', 'Confirm details', 'Live check', 'Result'];

// The progress rail is drawn as a windowed security thread: four segments, the current one lit.
// `mono` draws it in the surrounding text colour, for the full-screen live check.
export default function PhoneTop({ step, mono = false, onBack }) {
  if (!step) return null;
  return (
    <div className={`phone-top${mono ? ' mono' : ''}`}>
      <div className="thread" aria-hidden="true">
        {STEPS.map((s, i) => (
          <i key={s} className={i + 1 < step ? 'done' : i + 1 === step ? 'now' : undefined} />
        ))}
      </div>
      <div className="thread-row">
        {onBack ? (
          <button type="button" className="top-back" onClick={onBack}>
            <Icon name="back" size={18} />
            Back
          </button>
        ) : null}
        <p className="thread-label">
          <span className="num">Step {step} of 4</span>
          <span aria-hidden="true" className="thread-sep" />
          <span>{STEPS[step - 1]}</span>
        </p>
      </div>
    </div>
  );
}
