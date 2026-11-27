import { Level } from './Pills.jsx';

// A label + description row with a level verdict on the right (forensics, device, behaviour).
export default function CheckRow({ k, v, level, verdict }) {
  return (
    <div className="check-row">
      <span>
        <b>{k}</b>
        {v != null && v !== '' ? (
          <>
            <br />
            <span className="v">{String(v)}</span>
          </>
        ) : null}
      </span>
      <Level level={level} text={verdict} />
    </div>
  );
}
