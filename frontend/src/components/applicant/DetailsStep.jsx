import { useEffect, useState } from 'react';
import { api, sampleImageUrl } from '../../api.js';
import { downscaleImageFile } from '../../lib/capture.js';
import Icon from '../Icon.jsx';
import { Skeleton } from '../States.jsx';
import PhoneTop from './PhoneTop.jsx';

export const PRODUCTS = ['Savings account', 'Personal loan', 'Credit card', 'Wallet', 'SIM activation'];

function validate(v) {
  const e = {};
  if (!v.name.trim()) e.name = 'Enter your name as it appears on your ID.';
  if (!/^\d{2}\/\d{2}\/\d{4}$/.test(v.dob.trim())) e.dob = 'Use the format DD/MM/YYYY.';
  if (v.aadhaar.replace(/\s/g, '').length !== 12 || /\D/.test(v.aadhaar.replace(/\s/g, '')))
    e.aadhaar = 'Aadhaar has 12 digits.';
  if (!/^[A-Z]{5}\d{4}[A-Z]$/.test(v.pan.trim().toUpperCase())) e.pan = 'PAN looks like ABCDE1234F.';
  if (v.phone.replace(/\D/g, '').length < 10) e.phone = 'Enter a 10-digit mobile number.';
  if (!v.address.trim()) e.address = 'Enter your address.';
  return e;
}

function Field({ id, label, hint, error, valid, children }) {
  return (
    <div className={`field-stack${error ? ' is-error' : valid ? ' is-valid' : ''}`}>
      <label htmlFor={id}>{label}</label>
      <div className="field-wrap">
        {children}
        {valid && !error ? (
          <span className="field-ok" aria-hidden="true">
            <Icon name="check" size={16} />
          </span>
        ) : null}
      </div>
      {error ? (
        <span className="err" id={`${id}-err`}>
          <Icon name="alert" size={14} />
          {error}
        </span>
      ) : hint ? (
        <span className="hint" id={`${id}-hint`}>
          {hint}
        </span>
      ) : null}
    </div>
  );
}

async function toDataUrl(doc) {
  if (doc.image) return doc.image;
  if (!doc.sample) return null;
  const blob = await (await fetch(sampleImageUrl(doc.sample))).blob();
  return downscaleImageFile(blob, 1400);
}

// Reads the card once per document and pre-fills what it found. The result lives in the flow,
// so going Back and forward again never overwrites what the applicant corrected.
export function cardKey(doc) {
  return doc.image ? `${doc.image.length}:${doc.image.slice(-48)}` : doc.sample || null;
}

function useCardReading(doc, setValues, reading, setReading) {
  const key = cardKey(doc);
  useEffect(() => {
    if (!key || reading.key === key) return undefined;
    let live = true;
    setReading({ key, status: 'reading', data: null });
    (async () => {
      try {
        const image = await toDataUrl(doc);
        const data = await api.readId(image);
        if (!live) return;
        setValues((v) => ({
          ...v,
          name: data.name || v.name,
          dob: data.dob || v.dob,
          address: data.address || v.address,
        }));
        setReading({ key, status: data.quality === 'unreadable' ? 'unreadable' : 'read', data });
      } catch {
        if (!live) return;
        // No reader available: a demo card still knows its own details.
        const p = doc.person;
        if (p) setValues((v) => ({ ...v, name: p.name || v.name, dob: p.dob || v.dob, address: p.address || v.address }));
        setReading({ key, status: p ? 'read' : 'manual', data: p ? { found: ['name', 'dob', 'address'] } : null });
      }
    })();
    return () => {
      live = false;
      // Left before the read finished: forget it so the next visit reads again.
      setReading((r) => (r.key === key && r.status === 'reading' ? { key: null, status: 'idle', data: null } : r));
    };
  }, [key]); // eslint-disable-line react-hooks/exhaustive-deps
  return reading.key === key ? reading : { key, status: 'reading', data: null };
}

export default function DetailsStep({ values, setValues, doc, bind, reading: store, setReading, onBack, onRetake, onNext }) {
  const [tried, setTried] = useState(false);
  const [touched, setTouched] = useState({});
  const reading = useCardReading(doc, setValues, store, setReading);
  const all = validate(values);
  const errors = tried ? all : Object.fromEntries(Object.entries(all).filter(([k]) => touched[k]));
  const set = (k) => (e) => setValues((v) => ({ ...v, [k]: e.target.value }));
  const last4 = reading.data?.aadhaar_last4;
  const found = new Set(reading.data?.found || []);
  const typedLast4 = values.aadhaar.replace(/\D/g, '').slice(-4);
  const aadhaarMismatch = last4 && values.aadhaar.replace(/\D/g, '').length === 12 && typedLast4 !== last4;

  const input = (k, props = {}) => {
    const b = bind(k);
    const describedBy = errors[k] ? `f-${k}-err` : `f-${k}-hint`;
    return (
      <input
        id={`f-${k}`}
        className="field"
        value={values[k]}
        onChange={set(k)}
        aria-invalid={errors[k] ? 'true' : undefined}
        aria-describedby={describedBy}
        {...b}
        onBlur={(e) => {
          b.onBlur?.(e);
          if (values[k].trim()) setTouched((t) => ({ ...t, [k]: true }));
        }}
        {...props}
      />
    );
  };
  const ok = (k) => (touched[k] || tried || found.has(k)) && !all[k] && !!values[k].trim();
  const fromCard = (k) => (found.has(k) ? 'Read from your card. Check it matches.' : 'Type it as printed on your card.');

  function submit(e) {
    e.preventDefault();
    setTried(true);
    if (Object.keys(validate(values)).length === 0) onNext();
  }

  const errorCount = Object.keys(errors).length;
  const busy = reading.status === 'reading';

  return (
    <div className="phone-card">
      <PhoneTop step={2} onBack={onBack} />
      <div>
        <h1>Confirm your details</h1>
        <p className="lead">
          {busy ? 'Reading your card…' : 'Check these match your card, then type your Aadhaar and PAN numbers yourself.'}
        </p>
      </div>

      {reading.status === 'unreadable' ? (
        <div className="notice-night" role="alert">
          <Icon name="alert" size={18} />
          <div>
            <b>We couldn’t read your card clearly</b>
            <p>Retake the photo in better light, or type your details below.</p>
            <button type="button" className="btn quiet" onClick={onRetake}>
              <Icon name="refresh" size={18} />
              Retake photo
            </button>
          </div>
        </div>
      ) : null}

      {busy ? (
        <div className="reading" role="status" aria-live="polite">
          <span className="visually-hidden">Reading your card</span>
          {[0, 1, 2].map((i) => (
            <div key={i} className="reading-row">
              <Skeleton h={14} w="34%" />
              <Skeleton h={52} />
            </div>
          ))}
        </div>
      ) : (
        <form className="form" onSubmit={submit} noValidate>
          <fieldset className="field-group">
            <legend>From your card</legend>
            <Field id="f-name" label="Full name" hint={fromCard('name')} error={errors.name} valid={ok('name')}>
              {input('name', { autoComplete: 'name' })}
            </Field>
            <Field id="f-dob" label="Date of birth" hint={found.has('dob') ? fromCard('dob') : 'DD/MM/YYYY, like 14/03/1992.'} error={errors.dob} valid={ok('dob')}>
              {input('dob', { inputMode: 'numeric', placeholder: 'DD/MM/YYYY', autoComplete: 'bday', className: 'field num' })}
            </Field>
            <Field id="f-address" label="Address" hint={fromCard('address')} error={errors.address} valid={ok('address')}>
              {input('address', { autoComplete: 'street-address' })}
            </Field>
          </fieldset>

          <fieldset className="field-group">
            <legend>Type these yourself</legend>
            {last4 ? (
              <p className="read-chip">
                <Icon name="idcard" size={16} />
                Aadhaar ending <span className="num">{last4}</span>, read from your card
              </p>
            ) : null}
            <Field
              id="f-aadhaar"
              label="Aadhaar number"
              hint={aadhaarMismatch ? `This does not end in ${last4} like your card. Check it again.` : '12 digits. Spaces are fine.'}
              error={errors.aadhaar}
              valid={ok('aadhaar') && !aadhaarMismatch}
            >
              {input('aadhaar', { inputMode: 'numeric', placeholder: '1234 5678 9012', className: 'field num', autoComplete: 'off' })}
            </Field>
            <Field id="f-pan" label="PAN" hint="10 characters, like ABCDE1234F." error={errors.pan} valid={ok('pan')}>
              {input('pan', { placeholder: 'ABCDE1234F', className: 'field num', autoComplete: 'off', style: { textTransform: 'uppercase' } })}
            </Field>
          </fieldset>

          <fieldset className="field-group">
            <legend>Your application</legend>
            <Field id="f-phone" label="Mobile number" hint="We send your next steps here." error={errors.phone} valid={ok('phone')}>
              {input('phone', { inputMode: 'tel', placeholder: '98765 43210', autoComplete: 'tel', className: 'field num' })}
            </Field>
            <Field id="f-product" label="What are you applying for?">
              <select id="f-product" className="field" value={values.product} onChange={set('product')} {...bind('product')}>
                {PRODUCTS.map((p) => (
                  <option key={p}>{p}</option>
                ))}
              </select>
            </Field>
          </fieldset>

          {tried && errorCount ? (
            <p role="alert" className="form-error">
              <Icon name="alert" size={16} />
              <span>
                {errorCount === 1 ? '1 field needs fixing. It is marked above.' : `${errorCount} fields need fixing. They are marked above.`}
              </span>
            </p>
          ) : null}
          <button type="submit" className="btn accent block big">
            Continue to live check
            <Icon name="arrow" size={18} />
          </button>
        </form>
      )}
    </div>
  );
}
