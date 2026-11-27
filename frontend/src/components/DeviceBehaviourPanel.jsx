import CheckRow from './CheckRow.jsx';
import { SimTag } from './Pills.jsx';

function Column({ title, signal, empty }) {
  return (
    <div>
      <h3 style={{ margin: '0 0 4px' }}>
        {title}
        {signal?.simulated ? <SimTag /> : null}
      </h3>
      {signal ? (
        (signal.details || []).length ? (
          signal.details.map((d, i) => <CheckRow key={i} k={d.k} v={d.v} level={d.level} />)
        ) : (
          <p className="panel-note">{signal.summary}</p>
        )
      ) : (
        <p className="panel-note">{empty}</p>
      )}
    </div>
  );
}

export default function DeviceBehaviourPanel({ device, behaviour }) {
  const parts = [device?.summary, behaviour?.summary].filter(Boolean);
  return (
    <section className="panel" aria-labelledby="dev-h">
      <h2 id="dev-h">Device, network and behaviour{parts.length ? `: ${parts.join('; ')}` : ''}</h2>
      <div className="two-col" style={{ marginTop: 12, rowGap: 18 }}>
        <Column title="Device, network, velocity" signal={device} empty="No device signal." />
        <Column title="How the form was filled" signal={behaviour} empty="No behaviour signal." />
      </div>
    </section>
  );
}
