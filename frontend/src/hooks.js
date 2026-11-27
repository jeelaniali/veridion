import { useCallback, useEffect, useRef, useState } from 'react';

// Runs an async loader on mount and whenever deps change.
// Returns { data, error, loading, reload, setData }.
export function useAsync(loader, deps = []) {
  const [state, setState] = useState({ data: null, error: null, loading: true });
  const seq = useRef(0);

  const run = useCallback(() => {
    const id = ++seq.current;
    const ctrl = new AbortController();
    setState((s) => ({ data: s.data, error: null, loading: true }));
    loader(ctrl.signal)
      .then((data) => {
        if (id === seq.current) setState({ data, error: null, loading: false });
      })
      .catch((error) => {
        if (error?.name === 'AbortError') return;
        if (id === seq.current) setState({ data: null, error, loading: false });
      });
    return ctrl;
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, deps);

  useEffect(() => {
    const ctrl = run();
    return () => ctrl.abort();
  }, [run]);

  const setData = useCallback((data) => setState({ data, error: null, loading: false }), []);
  return { ...state, reload: run, setData };
}

export function useToast(ms = 3200) {
  const [toast, setToast] = useState(null);
  const timer = useRef(null);
  const show = useCallback(
    (msg) => {
      clearTimeout(timer.current);
      setToast(msg);
      timer.current = setTimeout(() => setToast(null), ms);
    },
    [ms],
  );
  useEffect(() => () => clearTimeout(timer.current), []);
  return [toast, show];
}

export function useDocumentTitle(title) {
  useEffect(() => {
    document.title = title ? `${title} · Veridion` : 'Veridion';
  }, [title]);
}
