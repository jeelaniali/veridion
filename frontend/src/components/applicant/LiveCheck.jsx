import { useCallback, useEffect, useRef, useState } from 'react';
import { api } from '../../api.js';
import {
  collectDevice, getGeo, grabSeries, openCamera, playFlashes, sleep, startSampler, stopStream,
} from '../../lib/capture.js';
import { digitWords, t } from '../../lib/i18n.js';
import Icon from '../Icon.jsx';
import { Spinner } from '../States.jsx';
import LangChips from './LangChips.jsx';
import Guilloche from '../Guilloche.jsx';
import PhoneTop from './PhoneTop.jsx';

const STAGES = ['neutral', 'flash', 'turn', 'speak'];

const RAIL = [
  { key: 'neutral', label: 'Look', icon: 'face' },
  { key: 'flash', label: 'Light', icon: 'sun' },
  { key: 'turn', label: 'Turn', icon: 'turn' },
  { key: 'speak', label: 'Speak', icon: 'mic' },
];

// The four parts of the check. Drawn in the surrounding text colour so it reads on any flash colour.
function StageRail({ current }) {
  return (
    <ol className="stage-rail" aria-hidden="true">
      {RAIL.map((r, i) => (
        <li key={r.key} className={i < current ? 'done' : i === current ? 'now' : undefined}>
          <Icon name={i < current ? 'check' : r.icon} size={16} />
          <span>{r.label}</span>
        </li>
      ))}
    </ol>
  );
}

// During the flash: one key per colour, the lit one is "now".
function FlashKeys({ count, current }) {
  return (
    <div className="flash-keys" aria-hidden="true">
      {Array.from({ length: count }).map((_, i) => (
        <i key={i} className={i < current ? 'done' : i === current ? 'now' : undefined} />
      ))}
    </div>
  );
}

function CameraProblem({ error, onRetry }) {
  const title =
    error.kind === 'denied' ? 'Camera access is blocked' : error.kind === 'missing' ? 'No camera found' : 'The camera did not start';
  return (
    <div className="cam-problem" role="alert">
      <h1>{title}</h1>
      <p className="lead">{error.message}</p>
      <button type="button" className="btn accent big block" onClick={onRetry}>
        <Icon name="refresh" />
        Try the camera again
      </button>
    </div>
  );
}

export default function LiveCheck({ lang, setLang, buildSubmission, onBack, onDone }) {
  const stageRef = useRef(null);
  const videoRef = useRef(null);
  const streamRef = useRef(null);
  const deviceRef = useRef(null);
  const cancelRef = useRef(false);

  const [camState, setCamState] = useState('opening'); // opening | ready | error
  const [camError, setCamError] = useState(null);
  const [running, setRunning] = useState(false);
  const [stage, setStage] = useState(null); // neutral | flash | turn | speak | upload
  const [flashIdx, setFlashIdx] = useState(0);
  const [challenge, setChallenge] = useState(null);
  const [runError, setRunError] = useState(null);

  const genRef = useRef(0);
  const digitsRef = useRef(null);

  // On small screens, keep the numbers to read in view when the speaking part starts.
  useEffect(() => {
    if (stage !== 'speak' || !digitsRef.current) return;
    const r = digitsRef.current.getBoundingClientRect();
    if (r.bottom > window.innerHeight) digitsRef.current.scrollIntoView({ block: 'end', behavior: 'smooth' });
  }, [stage]);

  const startCamera = useCallback(async () => {
    const gen = ++genRef.current;
    setCamState('opening');
    setCamError(null);
    stopStream(streamRef.current);
    streamRef.current = null;
    try {
      const stream = await openCamera();
      if (gen !== genRef.current) {
        stopStream(stream); // superseded by a newer request or unmounted
        return;
      }
      streamRef.current = stream;
      if (videoRef.current) {
        videoRef.current.srcObject = stream;
        await videoRef.current.play().catch(() => {});
      }
      deviceRef.current = await collectDevice(stream);
      if (gen === genRef.current) setCamState('ready');
    } catch (e) {
      if (gen !== genRef.current) return;
      setCamError(e);
      setCamState('error');
    }
  }, []);

  useEffect(() => {
    startCamera();
    return () => {
      cancelRef.current = true;
      genRef.current += 1;
      stopStream(streamRef.current);
      streamRef.current = null;
    };
  }, [startCamera]);

  useEffect(() => {
    if (!running) return undefined;
    const onKey = (e) => {
      if (e.key === 'Escape') cancelRef.current = true;
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [running]);

  async function run() {
    cancelRef.current = false;
    setRunError(null);
    const isCancelled = () => cancelRef.current;
    let sampler = null;
    try {
      const started = await api.startSession(lang);
      const ch = started.challenge || {};
      setChallenge({ ...ch, session_id: started.session_id });
      const video = videoRef.current;
      const geoP = getGeo(5000);

      setRunning(true);
      setStage('neutral');
      sampler = startSampler(video);
      await sleep(700);
      const neutral = await grabSeries(video, 4, 1000, isCancelled);

      setStage('flash');
      setFlashIdx(0);
      await sleep(400);
      const schedule = await playFlashes(stageRef.current, ch.flash || [], { onFlash: setFlashIdx, isCancelled });
      await sleep(600);
      const { samples, intervals } = sampler.stop();
      sampler = null;
      const w0 = schedule.length ? schedule[0].t0 - 500 : -Infinity;
      const w1 = schedule.length ? schedule[schedule.length - 1].t1 + 700 : Infinity;

      setStage('turn');
      await sleep(300);
      const turn = await grabSeries(video, 6, 2500, isCancelled);

      setStage('speak');
      await sleep(300);
      const speak = await grabSeries(video, 6, 3000, isCancelled);

      setStage('upload');
      const geo = await geoP;
      const device = { ...deviceRef.current, frame_intervals: intervals.slice(-400) };
      const submission = buildSubmission({
        device,
        geo,
        flash: { schedule, samples: samples.filter((s) => s.t >= w0 && s.t <= w1) },
        frames: { neutral, turn, speak },
      });
      const res = await api.submit(started.session_id, submission);
      stopStream(streamRef.current);
      onDone(res);
    } catch (e) {
      sampler?.stop();
      if (stageRef.current) {
        stageRef.current.style.background = '';
        stageRef.current.style.color = '';
      }
      setRunning(false);
      setStage(null);
      if (e?.message !== 'cancelled') setRunError(e);
    }
  }

  const words = challenge ? challenge.digit_words?.length ? challenge.digit_words : digitWords(challenge.digits, lang) : [];
  const head = challenge?.head === 'right' ? 'turn_right' : 'turn_left';
  const flashCount = challenge?.flash?.length || 6;
  const flashSecs = challenge?.flash ? Math.round(challenge.flash.reduce((a, f) => a + (f.ms || 0), 0) / 1000) : 2;

  let heading = 'Selfie and live check';
  let lead = 'Your screen will flash a few colours, then you turn your head and read three numbers aloud. About 10 seconds.';
  if (stage === 'neutral') {
    heading = t('neutral', lang);
    lead = 'Keep your face inside the oval.';
  } else if (stage === 'flash') {
    heading = t('flash', lang);
    lead = `The light from your screen helps us confirm this is a live camera. About ${Math.max(1, flashSecs)} seconds.`;
  } else if (stage === 'turn') {
    heading = t(head, lang);
    lead = 'Slowly, then back to the centre.';
  } else if (stage === 'speak') {
    heading = t('speak', lang);
    lead = 'Read them at a normal pace.';
  } else if (stage === 'upload') {
    heading = t('checking', lang);
    lead = 'Checked on the bank’s own servers. This takes a few seconds.';
  }
  const english = lang !== 'en' && stage && stage !== 'upload' ? t(stage === 'turn' ? head : stage, 'en') : null;

  const stageIndex = STAGES.indexOf(stage);
  const indic = lang !== 'en' && stage && stage !== 'upload';

  return (
    <div
      ref={stageRef}
      className={`capture on-dark${running ? ' running' : ''}${stage ? ` stage-${stage}` : ''}`}
      aria-live="polite"
    >
      <div className="capture-inner">
        <PhoneTop step={3} mono onBack={running ? undefined : onBack} />
        <LangChips value={lang} onChange={setLang} disabled={running || camState !== 'ready'} />

        <div className="stage-window">
          {stage !== 'flash' ? <Guilloche className="window-rosette" petals={30} outer={[292, 210]} inner={[250, 236]} /> : null}
          <div className="oval-frame">
            <div className={`oval${camState === 'ready' ? ' live' : ''}`}>
              <video ref={videoRef} muted playsInline autoPlay aria-label="Your camera preview" />
              {camState !== 'ready' ? (
                <div className="oval-empty">
                  {camState === 'opening' ? <Spinner /> : <Icon name="cameraOff" size={28} />}
                  <span>{camState === 'opening' ? 'Opening camera' : 'Camera off'}</span>
                </div>
              ) : null}
            </div>
            {running && stage !== 'flash' ? (
              <svg className="stage-ring" viewBox="0 0 100 125" preserveAspectRatio="none" aria-hidden="true" key={stage}>
                <ellipse className="track" cx="50" cy="62.5" rx="48" ry="60.5" />
                <path className="arc" d="M50 2 A48 60.5 0 1 1 50 123 A48 60.5 0 1 1 50 2" pathLength="100" />
              </svg>
            ) : null}
          </div>
        </div>

        <div className="stage-progress">
          {stage === 'flash' ? (
            <>
              <FlashKeys count={flashCount} current={flashIdx} />
              <span className="visually-hidden">
                Flash {flashIdx + 1} of {flashCount}
              </span>
            </>
          ) : (
            <StageRail current={stageIndex === -1 ? (stage === 'upload' ? STAGES.length : -1) : stageIndex} />
          )}
        </div>

        {camState === 'error' && camError ? (
          <CameraProblem error={camError} onRetry={startCamera} />
        ) : (
          <>
            <div className="prompt">
              <h1 className={indic ? 'indic' : undefined} lang={stage ? lang : 'en'}>
                {heading}
              </h1>
              {english ? <p className="prompt-en">{english}</p> : null}
              {stage === 'speak' ? null : <p className="lead">{lead}</p>}
            </div>

            {!running && !runError && camState !== 'error' ? (
              <ul className="ready-list">
                <li>
                  <Icon name="eye" size={18} />
                  Remove glasses if they reflect the screen.
                </li>
                <li>
                  <Icon name="sun" size={18} />
                  Face the light, not a bright window behind you.
                </li>
                <li>
                  <Icon name="phone" size={18} />
                  Hold the phone at eye level and keep still.
                </li>
              </ul>
            ) : null}

            {challenge && (stage === 'flash' || stage === 'turn' || stage === 'speak') ? (
              <div ref={digitsRef} className={`digits-box${stage === 'speak' ? ' speaking' : ''}`}>
                {stage === 'speak' ? null : <p className="digits-cap">{t('next_speak', 'en')}</p>}
                <p className={`digits-words${lang !== 'en' ? ' indic' : ''}`} lang={lang}>
                  {words.join(' · ')}
                </p>
                <p className="digits-num num" aria-hidden={lang === 'en' ? 'true' : undefined}>
                  {(challenge.digits || []).map((d, i) => (
                    <span key={i}>{d}</span>
                  ))}
                </p>
              </div>
            ) : null}

            {runError ? (
              <p role="alert" className="form-error on-stage">
                <Icon name="alert" size={16} />
                <span>The check did not finish: {runError.message}</span>
              </p>
            ) : null}
          </>
        )}

        <div className="stage-actions">
          {!running && camState !== 'error' ? (
            <>
              <button type="button" className="btn accent big block" onClick={run} disabled={camState !== 'ready'}>
                {camState === 'opening' ? <Spinner /> : <Icon name="video" />}
                {camState === 'opening' ? 'Opening camera…' : runError ? 'Try again' : 'Start live check'}
              </button>
            </>
          ) : null}
          {running && stage !== 'upload' ? (
            <button type="button" className="btn ghost-light" onClick={() => (cancelRef.current = true)}>
              Having trouble? Try again in better light
            </button>
          ) : null}
          {stage === 'upload' ? (
            <div className="uploading">
              <Spinner />
            </div>
          ) : null}
          <p className="stage-note">
            <Icon name="lock" size={14} />
            Checked on the bank’s own servers. Your video is not shared.
          </p>
        </div>
      </div>
    </div>
  );
}
