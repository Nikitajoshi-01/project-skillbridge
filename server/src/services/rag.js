import { config } from '../config.js';
import { HttpError } from '../utils/errors.js';

async function call(path, { method = 'GET', json, form, timeoutMs = 30000 } = {}) {
  const ctrl = new AbortController();
  const timer = setTimeout(() => ctrl.abort(), timeoutMs);
  try {
    const res = await fetch(config.ragUrl + path, {
      method,
      body: form ?? (json ? JSON.stringify(json) : undefined),
      headers: json ? { 'Content-Type': 'application/json' } : undefined,
      signal: ctrl.signal,
    });
    const text = await res.text();
    let data;
    try { data = text ? JSON.parse(text) : {}; } catch { data = { detail: text }; }
    if (!res.ok) {
      const msg = typeof data.detail === 'string' ? data.detail : data.detail?.[0]?.msg || data.error || `RAG service error (${res.status})`;
      throw new HttpError(res.status === 404 ? 404 : res.status >= 500 ? 502 : res.status, msg);
    }
    return data;
  } catch (e) {
    if (e instanceof HttpError) throw e;
    if (e.name === 'AbortError') throw new HttpError(504, 'The AI service took too long to respond.');
    throw new HttpError(503, 'The AI (RAG) service is not reachable. Start it with `uvicorn app.main:app --port 8000` and make sure Ollama is running.');
  } finally {
    clearTimeout(timer);
  }
}

export const rag = {
  health: () => call('/health', { timeoutMs: 8000 }),
  catalog: () => call('/catalog', { timeoutMs: 8000 }),
  parseResume: (buffer, filename, resumeId, userId) => {
    const form = new FormData();
    form.append('file', new Blob([buffer]), filename);
    form.append('resume_id', resumeId);
    form.append('user_id', userId);
    return call('/resume/parse', { method: 'POST', form, timeoutMs: 60000 });
  },
  analyze: (payload) => call('/analyze', { method: 'POST', json: payload }),
  job: (id) => call(`/jobs/${id}`, { timeoutMs: 15000 }),
  ask: (payload) => call('/mentor/ask', { method: 'POST', json: payload, timeoutMs: 240000 }),
  ingestWeb: (payload) => call('/knowledge/ingest-web', { method: 'POST', json: payload }),
  deleteResume: (id) => call(`/resume/${id}`, { method: 'DELETE', timeoutMs: 10000 }),
};
