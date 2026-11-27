import { fmt, scoreColor } from '../util.js';
import { SimTag } from './Pills.jsx';

// Every signal with its method, so a reviewer can see how each finding was produced.
export default function SignalList({ signals }) {
  const list = signals || [];
  return (
    <section className="panel" aria-labelledby="sig-h">
      <div className="panel-head">
        <h2 id="sig-h">All signals and how they were measured</h2>
        <span className="panel-note">Risk 0 to 1, higher is more fraud-like</span>
      </div>
      <div className="scroll-x" style={{ marginTop: 12 }} tabIndex={0} aria-label="Signals table">
        <table className="data" style={{ minWidth: 720 }}>
          <thead>
            <tr>
              <th>Ref</th>
              <th>Signal</th>
              <th>Finding and method</th>
              <th style={{ textAlign: 'right' }}>Risk</th>
              <th style={{ textAlign: 'right' }}>Conf.</th>
            </tr>
          </thead>
          <tbody>
            {list.map((s) => (
              <tr key={s.id || s.agent}>
                <td className="num">{s.id}</td>
                <td style={{ fontWeight: 500, whiteSpace: 'nowrap' }}>
                  {s.name}
                  {s.simulated ? <SimTag /> : null}
                </td>
                <td>
                  {s.summary}
                  {s.method ? (
                    <>
                      <br />
                      <span className="muted" style={{ fontSize: 13 }}>{s.method}</span>
                    </>
                  ) : null}
                </td>
                <td className="num" style={{ textAlign: 'right', color: scoreColor(s.score), fontWeight: 500 }}>
                  {fmt(s.score)}
                </td>
                <td className="num" style={{ textAlign: 'right' }}>{fmt(s.confidence)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}
