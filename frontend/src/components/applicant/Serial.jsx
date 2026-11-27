// A reference number set like a banknote serial: each character a step larger.
// Screen readers get the plain value.
export default function Serial({ value }) {
  const chars = String(value || '–').split('');
  return (
    <span className="serial num">
      <span className="visually-hidden">{value}</span>
      <span aria-hidden="true">
        {chars.map((c, i) => (
          <span key={i} style={{ fontSize: `${1 + (i / Math.max(1, chars.length - 1)) * 0.42}em` }}>
            {c}
          </span>
        ))}
      </span>
    </span>
  );
}
