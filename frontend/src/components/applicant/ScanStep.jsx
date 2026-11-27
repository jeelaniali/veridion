import { useCallback, useEffect, useRef, useState } from 'react';
import { api, sampleImageUrl } from '../../api.js';
import { useAsync } from '../../hooks.js';
import { downscaleImageFile } from '../../lib/capture.js';
import Icon from '../Icon.jsx';
import { ErrorState, Skeleton, Spinner } from '../States.jsx';
import PhoneTop from './PhoneTop.jsx';

const DOB_RE = /^\d{2}\/\d{2}\/\d{4}$/;

// Opens the back camera when the device has one, otherwise any camera.
async function openCardCamera() {
  const tries = [
    { video: { facingMode: { ideal: 'environment' }, width: { ideal: 1920 }, height: { ideal: 1080 } }, audio: false },
    { video: true, audio: false },
  ];
  let last;
  for (const c of tries) {
    try {
      return await navigator.mediaDevices.getUserMedia(c);
    } catch (e) {
      last = e;
    }
  }
  throw last || new Error('No camera');
}

function stop(stream) {
  stream?.getTracks().forEach((t) => t.stop());
}

// Demo tool: prints the typed name and date of birth plus a camera photo on a SPECIMEN card,
// so a real person's face match can pass in a live demo.
function MyPhotoId({ values, setValues, setDoc, onFill }) {
  const videoRef = useRef(null);
  const streamRef = useRef(null);
  const [state, setState] = useState('idle'); // idle | camera | making | done
  const [err, setErr] = useState(null);

  useEffect(() => () => stop(streamRef.current), []);

  async function openCamera() {
    setErr(null);
    if (!values?.name?.trim() || !DOB_RE.test(values?.dob?.trim() || '')) {
      setErr('Enter your name and date of birth (DD/MM/YYYY) first.');
      return;
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ video: { width: 1280, height: 720 }, audio: false });
      streamRef.current = stream;
      setState('camera');
      requestAnimationFrame(() => {
        if (videoRef.current) videoRef.current.srcObject = stream;
      });
    } catch {
      setErr('Camera unavailable. Allow camera access in the browser and try again.');
    }
  }

  async function takePhoto() {
    const v = videoRef.current;
    if (!v || !v.videoWidth) return;
    const c = document.createElement('canvas');
    c.width = v.videoWidth;
    c.height = v.videoHeight;
    c.getContext('2d').drawImage(v, 0, 0);
    const photo = c.toDataURL('image/jpeg', 0.9);
    stop(streamRef.current);
    streamRef.current = null;
    setState('making');
    try {
      const res = await api.customSample({ ...values, photo });
      onFill(res.person);
      setDoc({ image: res.image, sample: null, name: 'Specimen ID with your photo' });
      setState('done');
    } catch (e) {
      setErr(e.message || 'Could not make the specimen ID');
      setState('idle');
    }
  }

  const set = (k) => (e) => setValues((v) => ({ ...v, [k]: e.target.value }));

  return (
    <section className="demo-id" aria-labelledby="demo-id-title">
      <div className="demo-id-head">
        <span className="demo-id-icon" aria-hidden="true">
          <Icon name="camera" size={20} />
        </span>
        <div>
          <h3 id="demo-id-title">Make a demo ID with your photo</h3>
          <p>We print your name, date of birth and a camera photo on a SPECIMEN card, so the face match can pass.</p>
        </div>
      </div>
      {state === 'idle' ? (
        <div className="demo-id-fields">
          <label htmlFor="demo-name">
            Name on the card
            <input id="demo-name" className="field" value={values.name} onChange={set('name')} autoComplete="name" />
          </label>
          <label htmlFor="demo-dob">
            Date of birth
            <input
              id="demo-dob"
              className="field num"
              value={values.dob}
              onChange={set('dob')}
              inputMode="numeric"
              placeholder="DD/MM/YYYY"
            />
          </label>
        </div>
      ) : null}
      {state === 'camera' ? (
        <div className="demo-id-cam">
          <video ref={videoRef} autoPlay muted playsInline aria-label="Camera preview for your ID photo" />
          <span className="demo-id-guide" aria-hidden="true" />
        </div>
      ) : null}
      <div className="btn-row">
        {state === 'camera' ? (
          <button type="button" className="btn accent" onClick={takePhoto}>
            <Icon name="camera" /> Take photo and make my ID
          </button>
        ) : (
          <button type="button" className="btn quiet" onClick={openCamera} disabled={state === 'making'}>
            {state === 'making' ? <Spinner /> : <Icon name="camera" />}
            {state === 'making' ? 'Making your ID…' : 'Use my camera'}
          </button>
        )}
      </div>
      {err ? (
        <span role="alert" className="form-error">
          <Icon name="alert" size={16} />
          <span>{err}</span>
        </span>
      ) : null}
    </section>
  );
}

function DemoCards({ doc, setDoc, values, setValues, onFill }) {
  const { data, error, loading, reload } = useAsync((signal) => api.samples({ signal }), []);
  const samples = Array.isArray(data) ? data : [];
  return (
    <div className="demo-drawer" id="demo-cards">
      <p className="demo-note">
        <Icon name="info" size={16} />
        Demo cards are watermarked SPECIMEN. Use them instead of a real Aadhaar.
      </p>
      <section aria-labelledby="specimen-title">
        <h3 className="section-title" id="specimen-title">
          Specimen cards
        </h3>
        {loading && !data ? (
          <div className="samples" aria-hidden="true">
            {[0, 1, 2, 3].map((i) => <Skeleton key={i} h={128} />)}
          </div>
        ) : null}
        {error ? <ErrorState error={error} title="Specimens unavailable" onRetry={reload} /> : null}
        {samples.length ? (
          <div className="samples">
            {samples.map((s) => (
              <button
                key={s.id}
                type="button"
                className="sample"
                aria-pressed={doc.sample === s.id}
                onClick={() => setDoc({ image: null, sample: s.id, name: s.label, person: s.person || null })}
              >
                <span className="sample-img">
                  <img src={sampleImageUrl(s.id)} alt="" loading="lazy" />
                  <span className="sample-check" aria-hidden="true">
                    <Icon name="check" size={14} />
                  </span>
                </span>
                <span className="sample-label">{s.label || s.id}</span>
              </button>
            ))}
          </div>
        ) : null}
      </section>
      <MyPhotoId values={values} setValues={setValues} setDoc={setDoc} onFill={onFill} />
    </div>
  );
}

export default function ScanStep({ doc, setDoc, values, setValues, onFill, onBack, onNext }) {
  const videoRef = useRef(null);
  const streamRef = useRef(null);
  const fileRef = useRef(null);
  const gen = useRef(0);
  const [cam, setCam] = useState('off'); // off | opening | live | error
  const [camErr, setCamErr] = useState(null);
  const [reading, setReading] = useState(false);
  const [fileError, setFileError] = useState(null);
  const [demoOpen, setDemoOpen] = useState(false);

  const preview = doc.image || (doc.sample ? sampleImageUrl(doc.sample) : null);

  const closeCamera = useCallback(() => {
    gen.current += 1;
    stop(streamRef.current);
    streamRef.current = null;
    setCam('off');
  }, []);

  const startCamera = useCallback(async () => {
    const g = ++gen.current;
    setCam('opening');
    setCamErr(null);
    try {
      const stream = await openCardCamera();
      if (g !== gen.current) return stop(stream);
      streamRef.current = stream;
      if (videoRef.current) {
        videoRef.current.srcObject = stream;
        await videoRef.current.play().catch(() => {});
      }
      setCam('live');
    } catch (e) {
      if (g !== gen.current) return;
      setCamErr(
        e?.name === 'NotAllowedError'
          ? 'Camera access is blocked. Allow it in your browser settings, or upload a photo instead.'
          : 'We could not start the camera. Upload a photo of your card instead.',
      );
      setCam('error');
    }
  }, []);

  // Camera runs only while there is no card yet.
  useEffect(() => {
    if (!preview) startCamera();
    else closeCamera();
  }, [preview, startCamera, closeCamera]);
  useEffect(() => () => closeCamera(), [closeCamera]);

  function capture() {
    const v = videoRef.current;
    if (!v || !v.videoWidth) return;
    const scale = Math.min(1, 1400 / Math.max(v.videoWidth, v.videoHeight));
    const c = document.createElement('canvas');
    c.width = Math.round(v.videoWidth * scale);
    c.height = Math.round(v.videoHeight * scale);
    c.getContext('2d').drawImage(v, 0, 0, c.width, c.height);
    setDoc({ image: c.toDataURL('image/jpeg', 0.9), sample: null, name: 'Card photo' });
  }

  async function onFile(e) {
    const file = e.target.files?.[0];
    e.target.value = '';
    if (!file) return;
    setReading(true);
    setFileError(null);
    try {
      const image = await downscaleImageFile(file, 1400);
      setDoc({ image, sample: null, name: file.name });
    } catch (err) {
      setFileError(err.message);
    } finally {
      setReading(false);
    }
  }

  const retake = () => setDoc({ image: null, sample: null, name: null });
  const pickDemo = (d) => {
    setDoc(d);
    setDemoOpen(false);
    window.scrollTo({ top: 0 });
  };

  return (
    <div className="phone-card">
      <PhoneTop step={1} onBack={onBack} />
      <div>
        <h1>{preview ? 'Check the photo of your card' : 'Scan your Aadhaar'}</h1>
        <p className="lead">
          {preview
            ? 'All four corners should be in the photo and the text sharp, with no glare.'
            : 'Place the front of your Aadhaar card inside the frame, on a flat surface, in good light.'}
        </p>
      </div>

      {preview ? (
        <figure className="card-review">
          <img src={preview} alt={`Your ID: ${doc.name || 'card photo'}`} />
        </figure>
      ) : (
        <div className="card-cam">
          <video ref={videoRef} muted playsInline autoPlay aria-label="Camera view for your Aadhaar card" />
          <div className="card-frame" aria-hidden="true">
            <i />
            <i />
            <i />
            <i />
          </div>
          {cam !== 'live' ? (
            <div className="card-cam-state">
              {cam === 'error' ? <Icon name="cameraOff" size={28} /> : <Spinner />}
              <span>{cam === 'error' ? camErr : 'Opening camera'}</span>
            </div>
          ) : null}
        </div>
      )}

      <input ref={fileRef} type="file" accept="image/*" onChange={onFile} className="visually-hidden" id="doc-file" tabIndex={-1} />
      {fileError ? (
        <p role="alert" className="form-error">
          <Icon name="alert" size={16} />
          <span>{fileError}</span>
        </p>
      ) : null}

      {preview ? (
        <div className="step-actions">
          <button type="button" className="btn quiet back" onClick={retake}>
            <Icon name="refresh" size={18} />
            Retake
          </button>
          <button type="button" className="btn accent big grow" onClick={onNext}>
            Use this photo
            <Icon name="arrow" size={18} />
          </button>
        </div>
      ) : (
        <div className="scan-actions">
          {cam === 'error' ? (
            <button type="button" className="btn accent big block" onClick={() => fileRef.current?.click()} disabled={reading}>
              {reading ? <Spinner /> : <Icon name="upload" />}
              Upload a photo of your card
            </button>
          ) : (
            <>
              <button type="button" className="btn accent big block shutter" onClick={capture} disabled={cam !== 'live'}>
                <Icon name="camera" size={20} />
                Capture
              </button>
              <button type="button" className="btn quiet block" onClick={() => fileRef.current?.click()} disabled={reading}>
                {reading ? <Spinner /> : <Icon name="upload" />}
                Upload a photo instead
              </button>
            </>
          )}
          {cam === 'error' ? (
            <button type="button" className="link-btn center" onClick={startCamera}>
              Try the camera again
            </button>
          ) : null}
        </div>
      )}

      <div className="demo-toggle">
        <button
          type="button"
          className="link-btn quiet-link"
          aria-expanded={demoOpen}
          aria-controls="demo-cards"
          onClick={() => setDemoOpen((o) => !o)}
        >
          {demoOpen ? 'Hide demo cards' : 'Use a demo card'}
        </button>
      </div>
      {demoOpen ? <DemoCards doc={doc} setDoc={pickDemo} values={values} setValues={setValues} onFill={onFill} /> : null}
    </div>
  );
}
