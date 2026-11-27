import { useCallback, useRef } from 'react';

// Per-field behaviour telemetry for the Submission.behaviour block.
// Timestamps (started_at, submitted_at, first/last input) are epoch ms on one clock.
const MAX_INTERVALS = 200;

function blank() {
  return { keys: 0, pastes: 0, backspaces: 0, focus_ms: 0, first_input_ms: null, last_input_ms: null, intervals: [] };
}

export function useTelemetry() {
  const startedAt = useRef(Date.now());
  const fields = useRef({});
  const focusAt = useRef({});
  const lastKeyAt = useRef({});

  const get = (name) => {
    if (!fields.current[name]) fields.current[name] = blank();
    return fields.current[name];
  };

  const bind = useCallback((name) => ({
    onFocus: () => {
      focusAt.current[name] = performance.now();
    },
    onBlur: () => {
      const s = focusAt.current[name];
      if (s != null) {
        get(name).focus_ms += Math.round(performance.now() - s);
        focusAt.current[name] = null;
      }
    },
    onKeyDown: (e) => {
      const f = get(name);
      f.keys += 1;
      if (e.key === 'Backspace' || e.key === 'Delete') f.backspaces += 1;
      const now = performance.now();
      const prev = lastKeyAt.current[name];
      if (prev != null) {
        f.intervals.push(Math.round(now - prev));
        if (f.intervals.length > MAX_INTERVALS) f.intervals.shift();
      }
      lastKeyAt.current[name] = now;
    },
    onPaste: () => {
      get(name).pastes += 1;
    },
    onInput: () => {
      const f = get(name);
      const t = Date.now();
      if (f.first_input_ms == null) f.first_input_ms = t;
      f.last_input_ms = t;
    },
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }), []);

  const snapshot = useCallback(() => {
    // close any open focus span so focus_ms is complete
    Object.keys(focusAt.current).forEach((name) => {
      const s = focusAt.current[name];
      if (s != null) {
        get(name).focus_ms += Math.round(performance.now() - s);
        focusAt.current[name] = performance.now();
      }
    });
    return {
      started_at: startedAt.current,
      submitted_at: Date.now(),
      fields: JSON.parse(JSON.stringify(fields.current)),
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  return { bind, snapshot };
}
