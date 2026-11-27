import CheckRow from './CheckRow.jsx';
import { Level, SimTag } from './Pills.jsx';

export default function DocumentPanel({ signal }) {
  if (!signal) {
    return (
      <section className="panel" aria-labelledby="doc-h">
        <h2 id="doc-h">Document cross-check</h2>
        <p className="panel-note" style={{ margin: '8px 0 0' }}>No document signal for this session.</p>
      </section>
    );
  }
  const ev = signal.evidence || {};
  const cross = ev.crosscheck || [];
  const forensics = ev.forensics || [];
  return (
    <section className="panel" aria-labelledby="doc-h">
      <h2 id="doc-h">
        Document cross-check: {signal.summary}
        {signal.simulated ? <SimTag /> : null}
      </h2>
      {cross.length ? (
        <div className="scroll-x" style={{ marginTop: 12 }} tabIndex={0} aria-label="Field cross-check table">
          <table className="data">
            <thead>
              <tr>
                <th>Field</th>
                <th>Read from ID</th>
                <th>Typed by applicant</th>
                <th style={{ textAlign: 'right' }}>Result</th>
              </tr>
            </thead>
            <tbody>
              {cross.map((r, i) => (
                <tr key={i}>
                  <td>{r.field}</td>
                  <td className="num">{r.id || '–'}</td>
                  <td className="num">{r.typed || '–'}</td>
                  <td style={{ textAlign: 'right' }}>
                    <Level level={r.level} text={r.result} />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <p className="panel-note" style={{ margin: '8px 0 0' }}>No fields could be read from the ID.</p>
      )}

      {forensics.length ? (
        <>
          <h3>Image forensics</h3>
          <div className="two-col">
            {forensics.map((f, i) => (
              <CheckRow key={i} k={f.k} v={f.v} level={f.level} verdict={f.r} />
            ))}
          </div>
        </>
      ) : null}

      {ev.ela_heatmap ? (
        <div className="ela">
          <img src={ev.ela_heatmap} alt="Error-level analysis heatmap of the ID document" />
          <p className="panel-note" style={{ margin: 0, maxWidth: '48ch' }}>
            Error-level analysis heatmap. Bright patches mark regions that recompress differently from the rest of the
            image, which is where edits usually show.
          </p>
        </div>
      ) : null}
      {signal.method ? <p className="panel-note" style={{ margin: '12px 0 0' }}>Method: {signal.method}</p> : null}
    </section>
  );
}
