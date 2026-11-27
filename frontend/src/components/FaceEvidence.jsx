import { fmt, signalBy } from '../util.js';
import Icon from './Icon.jsx';

function Face({ src, title, note, tag, tagColor, emptyText }) {
  return (
    <figure className="face">
      <div className="face-box">
        {src ? (
          <img src={src} alt={title} />
        ) : (
          <div className="face-empty">
            <Icon name="cameraOff" size={22} />
            {emptyText}
          </div>
        )}
        <span className="face-badge" style={{ background: tagColor }}>
          {tag}
        </span>
      </div>
      <figcaption>
        <b>{title}</b>
        {note ? (
          <>
            <br />
            <span className="muted">{note}</span>
          </>
        ) : null}
      </figcaption>
    </figure>
  );
}

const tone = (score) => (score == null ? '#4a505c' : score >= 0.6 ? '#c4291c' : score >= 0.35 ? '#a35400' : '#1d7a46');

export default function FaceEvidence({ session }) {
  const frames = session.frames || {};
  const doc = signalBy(session, 'document');
  const deep = signalBy(session, 'deepfake');
  const chal = signalBy(session, 'challenge');
  const match = doc?.evidence?.face_match;
  const scenario = !!session.scenario;
  const noCam = scenario ? 'Scenario run: no camera frames' : 'No frame captured';

  return (
    <section className="panel" aria-labelledby="face-h">
      <div className="panel-head">
        <h2 id="face-h">Face evidence</h2>
        <span className="panel-note">
          {match != null ? (
            <>
              Selfie vs ID photo match{' '}
              <b className="num" style={{ color: match >= 0.8 ? '#1d7a46' : match >= 0.6 ? '#a35400' : '#c4291c' }}>
                {fmt(match)}
              </b>
            </>
          ) : (
            'Selfie vs ID photo match not available'
          )}
        </span>
      </div>
      <div className="faces">
        <Face
          src={frames.id_face}
          title="ID photo"
          note={doc ? 'Cropped from the submitted ID document' : 'No document analysed'}
          tag="ID"
          tagColor="#4a505c"
          emptyText="No face found on the ID"
        />
        <Face
          src={frames.selfie}
          title="Selfie frame"
          note={deep ? deep.summary : null}
          tag="Live"
          tagColor={tone(deep?.score)}
          emptyText={noCam}
        />
        <Face
          src={frames.challenge}
          title="Challenge frame"
          note={chal ? chal.summary : null}
          tag="Challenge"
          tagColor={tone(chal?.score)}
          emptyText={noCam}
        />
      </div>
    </section>
  );
}
