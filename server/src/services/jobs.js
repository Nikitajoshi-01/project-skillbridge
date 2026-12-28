import { Analysis } from '../models/Analysis.js';
import { Resume } from '../models/Resume.js';
import { rag } from './rag.js';

const POLL_MS = 1500;
const MAX_MS = 25 * 60 * 1000;
const active = new Set();

/** Poll a RAG job and mirror its progress into the Mongo document. Safe to call twice for the same doc. */
export function track(Model, docId, ragJobId) {
  const key = `${Model.modelName}:${docId}`;
  if (active.has(key)) return;
  active.add(key);
  const started = Date.now();
  let netFailures = 0;

  const fail = async (message) => {
    active.delete(key);
    await Model.updateOne({ _id: docId }, { status: 'failed', error: message }).catch(() => {});
  };

  const tick = async () => {
    try {
      const job = await rag.job(ragJobId);
      netFailures = 0;
      if (job.status === 'done') {
        active.delete(key);
        const patch = Model === Resume ? { status: 'ready', profile: job.result, steps: job.steps, error: null } : { status: 'ready', result: job.result, steps: job.steps, error: null };
        await Model.updateOne({ _id: docId }, patch);
        return;
      }
      if (job.status === 'error') return fail(job.error || 'The AI service failed to process this request.');
      await Model.updateOne({ _id: docId }, { steps: job.steps });
    } catch (e) {
      if (e.status === 404) return fail('The AI service lost this job (it may have restarted). Please try again.');
      netFailures += 1;
      if (netFailures > 8) return fail(e.message);
    }
    if (Date.now() - started > MAX_MS) return fail('Timed out waiting for the AI service.');
    setTimeout(tick, POLL_MS);
  };
  setTimeout(tick, 500);
}

/** After a Node restart, keep following jobs that were still running. */
export async function resumePending() {
  const [resumes, analyses] = await Promise.all([
    Resume.find({ status: 'processing', ragJobId: { $exists: true } }).select('ragJobId'),
    Analysis.find({ status: 'processing', ragJobId: { $exists: true } }).select('ragJobId'),
  ]);
  resumes.forEach((r) => track(Resume, r._id, r.ragJobId));
  analyses.forEach((a) => track(Analysis, a._id, a.ragJobId));
}
