import Icon from '../Icon.jsx';
import PhoneTop from './PhoneTop.jsx';
import Guilloche from '../Guilloche.jsx';
import Serial from './Serial.jsx';

const COPY = {
  approve: {
    mark: 'ok',
    icon: 'check',
    title: 'You’re verified',
    body: (product) =>
      `Your ${product ? product.toLowerCase() : 'application'} is moving ahead. We will send the next steps to your mobile number.`,
    next: [
      ['phone', 'Next steps arrive on your mobile number.'],
      ['lock', 'Your video stays on the bank’s own servers.'],
    ],
  },
  recapture: {
    mark: 'retry',
    icon: 'refresh',
    title: 'Let’s try that again in better light',
    body: () =>
      'We could not see your face clearly enough. This happens in dim rooms and is easy to fix.',
    next: [
      ['sun', 'Face a window or a lamp.'],
      ['phone', 'Hold the phone at eye level.'],
      ['face', 'Keep your face inside the oval until it finishes.'],
    ],
  },
  call: {
    mark: 'call',
    icon: 'video',
    title: 'We need a quick video call with an officer',
    body: () =>
      'A bank officer will finish your verification on a short video call. Nothing else is needed from you right now.',
    next: [
      ['clock', 'Expect the call usually within one working day.'],
      ['idcard', 'Keep your Aadhaar and PAN handy.'],
    ],
  },
};

// `session` is the applicant-safe submit response: { id, outcome: approve | recapture | call, case }.
export default function ResultStep({ session, product, onRetry, onSignOut }) {
  const decision = session?.outcome;
  const c = decision === 'approve' ? COPY.approve : decision === 'recapture' ? COPY.recapture : COPY.call;
  return (
    <div className={`phone-card result ${c.mark}`} role="status" aria-live="polite">
      <PhoneTop step={4} />
      <ResultSeal mark={c.mark} icon={c.icon} />
      <div className="result-copy">
        <h1>{c.title}</h1>
        <p className="lead">{c.body(product)}</p>
      </div>
      <ul className="next-list">
        {c.next.map(([icon, text]) => (
          <li key={text}>
            <Icon name={icon} size={18} />
            {text}
          </li>
        ))}
      </ul>
      <StatusTimeline outcome={decision} />
      {decision === 'recapture' ? (
        <button type="button" className="btn accent big block" onClick={onRetry}>
          <Icon name="refresh" />
          Try the live check again
        </button>
      ) : null}
      <ResultFoot id={session?.id} onSignOut={onSignOut} />
    </div>
  );
}

const TIMELINE = {
  approve: [['done', 'Submitted'], ['done', 'Reviewed'], ['done', 'Verified']],
  recapture: [['done', 'Submitted'], ['attn', 'Retake needed'], ['todo', 'Done']],
  call: [['done', 'Submitted'], ['now', 'Officer call'], ['todo', 'Done']],
};

// Submitted -> Reviewing -> Done, in plain words. Never shows risk details.
export function StatusTimeline({ outcome }) {
  const rows = TIMELINE[outcome] || TIMELINE.call;
  return (
    <ol className="status-line" aria-label="Application status">
      {rows.map(([state, label]) => (
        <li key={label} className={state}>
          <span className="status-dot-lg" aria-hidden="true">
            {state === 'done' ? <Icon name="check" size={14} /> : state === 'attn' ? <Icon name="refresh" size={14} /> : null}
          </span>
          <span>
            {label}
            <span className="visually-hidden">
              {state === 'done' ? ', complete' : state === 'todo' ? ', not yet' : ', in progress'}
            </span>
          </span>
        </li>
      ))}
    </ol>
  );
}

export function ResultSeal({ mark, icon }) {
  return (
    <div className={`result-seal ${mark}`} aria-hidden="true">
      <Guilloche petals={28} outer={[290, 150]} inner={[230, 200]} />
      <span className={`result-mark ${mark}`}>
        <Icon name={icon} size={30} />
      </span>
    </div>
  );
}

export function ResultFoot({ id, onSignOut }) {
  return (
    <div className="result-foot">
      <p>
        <span className="ref-label">Reference</span>
        <Serial value={id} />
      </p>
      <button type="button" className="btn quiet" onClick={onSignOut}>
        Sign out
      </button>
    </div>
  );
}
