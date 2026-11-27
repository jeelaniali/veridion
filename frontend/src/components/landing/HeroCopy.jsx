// The hero's words: real DOM text shared by the static fallback and the animated hero,
// so swapping one for the other never shifts the layout.
import { forwardRef } from 'react';

export const HEADLINE = [
  ["Prove", "it's", 'you.'],
  // Set as three fixed lines so the fallback font and the web font break identically.
  ['In', 'about', 'two'],
  ['minutes.'],
];

export const SUBCOPY =
  'Veridion checks your face, your ID and the camera you are using, on your bank’s own servers. If the picture is poor, you simply take it again.';

// Banknote microtext for the hero's right edge.
export const MICRO = 'VERIDION · '.repeat(90);

const HeroCopy = forwardRef(function HeroCopy({ pending = false, children }, ref) {
  return (
    <div className="hero-copy">
      <h1 ref={ref} id="hero-title" className={`hero-title${pending ? ' is-pending' : ''}`}>
        {HEADLINE.map((line, li) => (
          <span className="hero-title-line" key={li}>
            {line.map((word, wi) => (
              <span key={wi}>
                {wi > 0 ? ' ' : null}
                <span className="hw">
                  <span className="hw-in">{word}</span>
                </span>
              </span>
            ))}
          </span>
        ))}
      </h1>
      <p className="hero-sub">{SUBCOPY}</p>
      {children}
    </div>
  );
});

export default HeroCopy;
