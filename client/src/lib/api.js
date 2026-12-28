let accessToken = null;
let refreshing = null;
const listeners = new Set();

export const onAuthLost = (fn) => { listeners.add(fn); return () => listeners.delete(fn); };
export const setToken = (t) => { accessToken = t; };

export class ApiError extends Error {
  constructor(status, message, details) { super(message); this.status = status; this.details = details; }
}

async function raw(path, { method = 'GET', body, form } = {}) {
  const headers = {};
  if (accessToken) headers.Authorization = `Bearer ${accessToken}`;
  if (body) headers['Content-Type'] = 'application/json';
  let res;
  try {
    res = await fetch(`/api${path}`, { method, headers, body: form ?? (body ? JSON.stringify(body) : undefined), credentials: 'include' });
  } catch {
    throw new ApiError(0, 'Cannot reach the server. Check that the API is running on port 5000.');
  }
  const text = await res.text();
  let data = {};
  try { data = text ? JSON.parse(text) : {}; } catch { data = { error: text.slice(0, 200) }; }
  if (!res.ok) {
    const detail = data.details?.length ? ` ${data.details.map((d) => d.message).join(' ')}` : '';
    throw new ApiError(res.status, (data.error || `Request failed (${res.status})`) + (data.details?.length && data.error === 'Invalid input' ? ':' + detail : ''), data.details);
  }
  return data;
}

export async function refresh() {
  refreshing ??= raw('/auth/refresh', { method: 'POST' })
    .then((d) => { accessToken = d.accessToken; return d; })
    .finally(() => { refreshing = null; });
  return refreshing;
}

export async function api(path, opts) {
  try {
    return await raw(path, opts);
  } catch (e) {
    if (e.status === 401 && !path.startsWith('/auth/')) {
      try {
        await refresh();
        return await raw(path, opts);
      } catch (e2) {
        if (e2.status === 401) listeners.forEach((fn) => fn());
        throw e2;
      }
    }
    throw e;
  }
}
