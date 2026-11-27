import Icon from './Icon.jsx';

export function Skeleton({ h = 16, w = '100%', style }) {
  return <span className="skeleton" style={{ display: 'block', height: h, width: w, ...style }} aria-hidden="true" />;
}

export function LoadingBlock({ lines = 4, label = 'Loading' }) {
  return (
    <div role="status" aria-live="polite" style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
      <span className="visually-hidden">{label}…</span>
      {Array.from({ length: lines }).map((_, i) => (
        <Skeleton key={i} h={14} w={`${92 - ((i * 17) % 40)}%`} />
      ))}
    </div>
  );
}

export function ErrorState({ error, title = 'Could not load this', onRetry, children }) {
  return (
    <div className="state" role="alert">
      <Icon name="alert" size={28} />
      <h2>{title}</h2>
      <p>{error?.message || String(error || 'Something went wrong.')}</p>
      {children}
      {onRetry ? (
        <button type="button" className="btn small" onClick={onRetry}>
          <Icon name="refresh" />
          Try again
        </button>
      ) : null}
    </div>
  );
}

export function EmptyState({ icon = 'inbox', title, children }) {
  return (
    <div className="state">
      <Icon name={icon} size={28} />
      <h2>{title}</h2>
      {children ? <p>{children}</p> : null}
    </div>
  );
}

export function Spinner() {
  return <span className="spinner" aria-hidden="true" />;
}
