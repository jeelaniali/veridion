import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useDocumentTitle } from '../hooks.js';
import { useAuth } from '../lib/auth.js';
import Guilloche from '../components/Guilloche.jsx';
import { useTelemetry } from '../lib/telemetry.js';
import DetailsStep, { PRODUCTS } from '../components/applicant/DetailsStep.jsx';
import ScanStep from '../components/applicant/ScanStep.jsx';
import WelcomeStep from '../components/applicant/WelcomeStep.jsx';
import LiveCheck from '../components/applicant/LiveCheck.jsx';
import ResultStep, { ResultFoot, ResultSeal, StatusTimeline } from '../components/applicant/ResultStep.jsx';

const EMPTY = { name: '', dob: '', aadhaar: '', pan: '', phone: '', address: '', product: PRODUCTS[0] };

// Prefill from the KYC case the bank created: name, mobile number and product.
function initialValues(c) {
  if (!c) return EMPTY;
  let phone = (c.phone || '').replace(/\D/g, '');
  if (phone.length === 12 && phone.startsWith('91')) phone = phone.slice(2);
  return {
    ...EMPTY,
    name: c.applicant_name || '',
    phone,
    product: PRODUCTS.includes(c.product) ? c.product : EMPTY.product,
  };
}

function Flow({ kycCase, onDone, onSignOut }) {
  useDocumentTitle('Video KYC');
  const [step, setStep] = useState(0);
  const [values, setValues] = useState(() => initialValues(kycCase));
  const [lang, setLang] = useState('en');
  const [consent, setConsent] = useState(false);
  const [doc, setDoc] = useState({ image: null, sample: null, name: null });
  const [reading, setReading] = useState({ key: null, status: 'idle', data: null });
  const [result, setResult] = useState(null);
  const [attempt, setAttempt] = useState(0);
  const { bind, snapshot } = useTelemetry();
  const firstName = (kycCase?.applicant_name || '').trim().split(/\s+/)[0];

  const go = (n) => {
    setStep(n);
    window.scrollTo({ top: 0 });
  };

  function fillFrom(person) {
    setValues((v) => ({
      ...v,
      name: person.name ?? v.name,
      dob: person.dob ?? v.dob,
      address: person.address ?? v.address,
    }));
  }

  function buildSubmission({ device, geo, flash, frames }) {
    return {
      applicant: {
        name: values.name.trim(),
        dob: values.dob.trim(),
        aadhaar: values.aadhaar.replace(/\s/g, ''),
        pan: values.pan.trim().toUpperCase(),
        phone: values.phone.replace(/\D/g, ''),
        address: values.address.trim(),
        product: values.product,
        language: lang,
      },
      behaviour: snapshot(),
      device,
      geo,
      flash,
      frames,
      document: { type: 'aadhaar', image: doc.image || null, sample: doc.image ? null : doc.sample || null },
    };
  }

  return (
    <main className="main">
      <div className="phone">
        <Guilloche className="backdrop-rosette" />
        {step === 0 ? (
          <WelcomeStep
            firstName={firstName}
            lang={lang}
            setLang={setLang}
            consent={consent}
            setConsent={setConsent}
            onStart={() => go(1)}
          />
        ) : null}
        {step === 1 ? (
          <ScanStep
            doc={doc}
            setDoc={setDoc}
            values={values}
            setValues={setValues}
            onFill={fillFrom}
            onBack={() => go(0)}
            onNext={() => go(2)}
          />
        ) : null}
        {step === 2 ? (
          <DetailsStep
            values={values}
            setValues={setValues}
            doc={doc}
            bind={bind}
            reading={reading}
            setReading={setReading}
            onBack={() => go(1)}
            onRetake={() => {
              setDoc({ image: null, sample: null, name: null });
              go(1);
            }}
            onNext={() => go(3)}
          />
        ) : null}
        {step === 3 ? (
          <LiveCheck
            key={attempt}
            lang={lang}
            setLang={setLang}
            buildSubmission={buildSubmission}
            onBack={() => go(2)}
            onDone={(s) => {
              setResult(s);
              onDone(s);
              go(4);
            }}
          />
        ) : null}
        {step === 4 ? (
          <ResultStep
            session={result}
            product={values.product}
            onRetry={() => {
              setAttempt((a) => a + 1);
              go(3);
            }}
            onSignOut={onSignOut}
          />
        ) : null}
      </div>
    </main>
  );
}

const MARK = { approve: ['ok', 'check'], recapture: ['retry', 'refresh'], call: ['call', 'video'] };

// Shown instead of the flow when the case is already submitted: friendly wording only, no risk details.
function CaseStatus({ kycCase, onSignOut }) {
  useDocumentTitle('Video KYC status');
  const [mark, icon] = MARK[kycCase.outcome] || MARK.call;
  return (
    <main className="main">
      <div className="phone">
        <div className={`phone-card result ${mark}`} role="status" aria-live="polite">
          <ResultSeal mark={mark} icon={icon} />
          <div className="result-copy">
            <h1>{kycCase.title}</h1>
            <p className="lead">{kycCase.message}</p>
          </div>
          <StatusTimeline outcome={kycCase.outcome} />
          <ResultFoot id={kycCase.id} onSignOut={onSignOut} />
        </div>
      </div>
    </main>
  );
}

export default function Applicant() {
  const { me, setCase, logout } = useAuth();
  const navigate = useNavigate();
  const kycCase = me?.case;
  // Decide once on entry; after a submit the flow keeps showing its own result screen.
  const [mode] = useState(() => (kycCase && !kycCase.can_start ? 'status' : 'flow'));
  const signOut = async () => {
    await logout();
    navigate('/login', { replace: true });
  };
  if (mode === 'status' && kycCase) return <CaseStatus kycCase={kycCase} onSignOut={signOut} />;
  return <Flow kycCase={kycCase} onDone={(res) => res?.case && setCase(res.case)} onSignOut={signOut} />;
}
