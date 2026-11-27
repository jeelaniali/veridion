// Renders explanation text, styling [S1]-style signal references as small mono chips.
export default function RefText({ text }) {
  if (!text) return null;
  const parts = String(text).split(/(\[S\d+\])/g);
  return parts.map((p, i) =>
    /^\[S\d+\]$/.test(p) ? (
      <span key={i} className="ref">
        {p.slice(1, -1)}
      </span>
    ) : (
      <span key={i}>{p}</span>
    ),
  );
}
