// Fetch helpers for the Veridion backend. All paths are relative to /api,
// which Vite proxies to http://127.0.0.1:8000 in development.

export class ApiError extends Error {
  constructor(message, status = 0, detail = null) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.detail = detail;
  }
}

// Fired when the server says the login is missing or expired; the auth context signs the user out.
export const UNAUTHORIZED_EVENT = 'veridion:unauthorized';

const OFFLINE_MSG =
  "Can't reach the Veridion server. Check that the backend is running on port 8000, then try again.";

async function request(path, { method = 'GET', body, signal } = {}) {
  let res;
  try {
    res = await fetch(`/api${path}`, {
      method,
      signal,
      credentials: 'same-origin',
      headers: body !== undefined ? { 'Content-Type': 'application/json' } : undefined,
      body: body !== undefined ? JSON.stringify(body) : undefined,
    });
  } catch (err) {
    if (err?.name === 'AbortError') throw err;
    throw new ApiError(OFFLINE_MSG, 0);
  }

  const text = await res.text();
  let data = null;
  if (text) {
    try {
      data = JSON.parse(text);
    } catch {
      data = null;
    }
  }

  if (!res.ok) {
    // Vite's proxy answers 500/502/504 with an empty or HTML body when the backend is down.
    if ((res.status === 502 || res.status === 504 || res.status === 500) && data === null) {
      throw new ApiError(OFFLINE_MSG, res.status);
    }
    if (res.status === 401 && !path.startsWith('/auth/')) {
      window.dispatchEvent(new CustomEvent(UNAUTHORIZED_EVENT));
    }
    const detail = data?.detail;
    const msg =
      typeof detail === 'string'
        ? detail
        : res.status === 404
          ? 'Not found.'
          : `The server returned an error (${res.status}).`;
    throw new ApiError(msg, res.status, detail ?? data);
  }
  if (data === null && text) {
    throw new ApiError('The server sent a response the app could not read.', res.status);
  }
  return data;
}

const enc = encodeURIComponent;

export const api = {
  health: (opts) => request('/health', opts),
  me: (opts) => request('/auth/me', opts),
  login: (username, password) => request('/auth/login', { method: 'POST', body: { username, password } }),
  logout: () => request('/auth/logout', { method: 'POST' }),
  myCase: (opts) => request('/me/case', opts),
  applicants: (opts) => request('/admin/applicants', opts),
  createApplicant: (body) => request('/admin/applicants', { method: 'POST', body }),
  resetApplicantPassword: (caseId) => request(`/admin/applicants/${enc(caseId)}/reset-password`, { method: 'POST' }),
  deactivateApplicant: (caseId) => request(`/admin/applicants/${enc(caseId)}`, { method: 'DELETE' }),
  queue: (filter = 'all', opts) => request(`/queue?filter=${enc(filter)}`, opts),
  session: (id, opts) => request(`/sessions/${enc(id)}`, opts),
  decide: (id, decision, note = '') =>
    request(`/sessions/${enc(id)}/decision`, {
      method: 'POST',
      body: { decision, reviewer: REVIEWER, note },
    }),
  startSession: (language) => request(`/sessions/start?language=${enc(language)}`, { method: 'POST' }),
  submit: (id, submission) => request(`/sessions/${enc(id)}/submit`, { method: 'POST', body: submission }),
  graph: (opts) => request('/graph', opts),
  samples: (opts) => request('/samples', opts),
  readId: (image) => request('/me/read-id', { method: 'POST', body: { image } }),
  customSample: (body) => request('/samples/custom', { method: 'POST', body }),
  scenarios: (opts) => request('/scenarios', opts),
  runScenario: (name) => request(`/scenarios/${enc(name)}/run`, { method: 'POST' }),
  datasets: (opts) => request('/datasets', opts),
  runDataset: (id, n = 24, seed, opts) =>
    request(`/datasets/${enc(id)}/run`, {
      method: 'POST',
      body: seed == null ? { n } : { n, seed },
      ...opts,
    }),
  runAllDatasets: (n = 16, opts) => request('/datasets/run-all', { method: 'POST', body: { n }, ...opts }),
};

export const REVIEWER = 'R. Iyer';
export const sampleImageUrl = (id) => `/api/samples/${enc(id)}.jpg`;
export const reportPdfUrl = (id) => `/api/sessions/${enc(id)}/report.pdf`;
