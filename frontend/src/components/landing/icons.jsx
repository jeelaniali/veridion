// Landing icons: one stroke style (1.5px, round caps and joins, 24px grid), drawn for this page.
const PATHS = {
  arrow: 'M4 12h15M13 6l6 6-6 6',
  lens: 'M4 8V5.5A1.5 1.5 0 0 1 5.5 4H8M16 4h2.5A1.5 1.5 0 0 1 20 5.5V8M20 16v2.5a1.5 1.5 0 0 1-1.5 1.5H16M8 20H5.5A1.5 1.5 0 0 1 4 18.5V16M8.5 10.5h7M8 13.5h8M9 16.5h6',
  replay: 'M5 12a7 7 0 1 0 2.05-4.95M5 4.5v3.5h3.5',
  plus: 'M12 5v14M5 12h14',
};

export function LandingIcon({ name, size = 18 }) {
  return (
    <svg className="l-icon" width={size} height={size} viewBox="0 0 24 24" aria-hidden="true" focusable="false">
      <path d={PATHS[name]} />
    </svg>
  );
}
