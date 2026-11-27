// Security-print rosette: two families of rotated ellipses that interfere like banknote guilloche.
// Purely decorative; colour comes from CSS `color`.
export default function Guilloche({ className = '', petals = 36, outer = [290, 118], inner = [190, 150] }) {
  const step = 180 / petals;
  const ring = (rx, ry, off, key) =>
    Array.from({ length: petals }).map((_, i) => (
      <ellipse key={`${key}${i}`} cx="0" cy="0" rx={rx} ry={ry} transform={`rotate(${i * step + off})`} />
    ));
  return (
    <svg className={`guilloche ${className}`} viewBox="-300 -300 600 600" aria-hidden="true" focusable="false">
      <g fill="none" stroke="currentColor" strokeWidth="0.7" vectorEffect="non-scaling-stroke">
        {ring(outer[0], outer[1], 0, 'o')}
        {ring(inner[0], inner[1], step / 2, 'i')}
      </g>
    </svg>
  );
}
