// The five-colour flash-bar logo. `mono` renders it in white steps for coloured surfaces.
const COLS = ['#e3120b', '#1f6fd1', '#1a9e55', '#e3b20b', '#8a3ffc'];
const MONO = [0.95, 0.8, 0.65, 0.5, 0.35];

export default function FlashMark({ small = false, mono = false }) {
  return (
    <span className={`flashmark${small ? ' sm' : ''}`} aria-hidden="true">
      {COLS.map((c, i) => (
        <i key={c} style={{ background: mono ? `rgba(255,255,255,${MONO[i]})` : c }} />
      ))}
    </span>
  );
}
