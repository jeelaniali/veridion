import { LANGS } from '../../lib/i18n.js';
import Icon from '../Icon.jsx';

export default function LangChips({ value, onChange, disabled = false }) {
  return (
    <div className="lang-group" role="group" aria-label="Language">
      {LANGS.map((l) => (
        <button
          key={l.code}
          type="button"
          className={`lang${l.code !== 'en' ? ' indic' : ''}`}
          aria-pressed={value === l.code}
          disabled={disabled}
          onClick={() => onChange(l.code)}
          lang={l.code}
        >
          {value === l.code ? <Icon name="check" size={14} /> : null}
          {l.label}
        </button>
      ))}
    </div>
  );
}
