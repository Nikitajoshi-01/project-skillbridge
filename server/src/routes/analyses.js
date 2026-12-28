import { Router } from 'express';
import rateLimit from 'express-rate-limit';
import { z } from 'zod';
import { Analysis } from '../models/Analysis.js';
import { Resume } from '../models/Resume.js';
import { User } from '../models/User.js';
import { requireAuth, validObjectId } from '../middleware/auth.js';
import { HttpError, asyncHandler } from '../utils/errors.js';
import { rag } from '../services/rag.js';
import { track } from '../services/jobs.js';
import { computeProgress } from '../services/progress.js';

const router = Router();
router.use(requireAuth);

const heavy = rateLimit({ windowMs: 60 * 60 * 1000, limit: 30, keyGenerator: (req) => req.userId, standardHeaders: true, legacyHeaders: false, message: { error: 'Hourly limit reached for AI requests.' } });

const createSchema = z.object({
  resumeId: z.string().regex(/^[a-f\d]{24}$/i, 'Invalid resume'),
  company: z.string().trim().max(80).default('Generic'),
  role: z.string().trim().min(2).max(80),
  hoursPerWeek: z.coerce.number().min(1).max(60).default(10),
  weeks: z.coerce.number().int().min(1).max(52).default(8),
  startDate: z.string().regex(/^\d{4}-\d{2}-\d{2}$/).optional(),
  studyDays: z.array(z.number().int().min(0).max(6)).min(1).max(7).default([0, 1, 2, 3, 4, 5]),
});

const summary = (a) => ({
  id: a._id.toString(), company: a.company, role: a.role, status: a.status, error: a.error, steps: a.steps, createdAt: a.createdAt, resumeName: a.resumeName,
  score: a.result?.gap?.score ?? null, verdict: a.result?.gap?.verdict ?? null, title: a.result?.target?.title ?? null,
  progress: a.result ? computeProgress(a)?.percent ?? 0 : 0,
});

const full = (a) => ({ ...summary(a), params: a.params, result: a.result ?? null, progress: a.result ? computeProgress(a) : null, chat: a.chat });

async function owned(req) {
  const a = await Analysis.findOne({ _id: req.params.id, user: req.userId });
  if (!a) throw new HttpError(404, 'Analysis not found');
  return a;
}

router.post('/', heavy, asyncHandler(async (req, res) => {
  const body = createSchema.parse(req.body);
  const resume = await Resume.findOne({ _id: body.resumeId, user: req.userId });
  if (!resume) throw new HttpError(404, 'Resume not found');
  if (resume.status !== 'ready') throw new HttpError(409, 'Your resume is still being processed. Wait until it is ready.');
  if (await Analysis.exists({ user: req.userId, status: 'processing' })) throw new HttpError(409, 'Another analysis is still running. Wait for it to finish.');

  const params = { resume_id: resume._id.toString(), company: body.company || 'Generic', role: body.role, hours_per_week: body.hoursPerWeek, weeks: body.weeks,
                   start_date: body.startDate, study_days: body.studyDays, profile: resume.profile };
  const analysis = await Analysis.create({ user: req.userId, resume: resume._id, resumeName: resume.originalName, company: params.company, role: body.role,
                                           params: { ...params, profile: undefined } });
  try {
    const { job_id: jobId } = await rag.analyze(params);
    analysis.ragJobId = jobId;
    await analysis.save();
    track(Analysis, analysis._id, jobId);
  } catch (e) {
    await Analysis.deleteOne({ _id: analysis._id });
    throw e;
  }
  User.updateOne({ _id: req.userId }, { 'preferences.hoursPerWeek': body.hoursPerWeek, 'preferences.weeks': body.weeks }).catch(() => {});
  res.status(202).json({ analysis: summary(analysis) });
}));

router.get('/', asyncHandler(async (req, res) => {
  const list = await Analysis.find({ user: req.userId }).sort({ createdAt: -1 }).limit(30);
  res.json({ analyses: list.map(summary) });
}));

router.get('/:id', validObjectId(), asyncHandler(async (req, res) => res.json({ analysis: full(await owned(req)) })));

router.delete('/:id', validObjectId(), asyncHandler(async (req, res) => {
  const r = await Analysis.deleteOne({ _id: req.params.id, user: req.userId });
  if (!r.deletedCount) throw new HttpError(404, 'Analysis not found');
  res.json({ ok: true });
}));

router.post('/:id/sessions', validObjectId(), asyncHandler(async (req, res) => {
  const { sessionIds, done } = z.object({ sessionIds: z.array(z.string().max(12)).min(1).max(60), done: z.boolean() }).parse(req.body);
  const a = await owned(req);
  if (!a.result?.schedule) throw new HttpError(409, 'This plan is not ready yet.');
  const valid = new Set(a.result.schedule.sessions.map((s) => s.id));
  const ids = [...new Set(sessionIds)].filter((id) => valid.has(id));
  if (!ids.length) throw new HttpError(400, 'Unknown session');
  const have = new Set(a.completedAt.keys());
  if (done) {
    const now = new Date();
    const $set = Object.fromEntries(ids.filter((id) => !have.has(id)).map((id) => [`completedAt.${id}`, now]));  // keep the first completion time
    if (Object.keys($set).length) await Analysis.updateOne({ _id: a._id }, { $set });
  } else {
    const $unset = Object.fromEntries(ids.filter((id) => have.has(id)).map((id) => [`completedAt.${id}`, 1]));
    if (Object.keys($unset).length) await Analysis.updateOne({ _id: a._id }, { $unset });
  }
  const updated = await owned(req);
  res.json({ progress: computeProgress(updated) });
}));

router.get('/:id/progress', validObjectId(), asyncHandler(async (req, res) => res.json({ progress: computeProgress(await owned(req)) })));

router.post('/:id/chat', validObjectId(), heavy, asyncHandler(async (req, res) => {
  const { question } = z.object({ question: z.string().trim().min(2).max(800) }).parse(req.body);
  const a = await owned(req);
  if (a.status !== 'ready') throw new HttpError(409, 'The analysis is not ready yet.');
  const gap = a.result.gap;
  const missing = gap.items.filter((i) => i.status !== 'strong').slice(0, 6).map((i) => `${i.name} (${i.have_label} -> ${i.need_label})`).join(', ');
  const strong = gap.strengths.slice(0, 6).map((i) => i.name).join(', ');
  const history = a.chat.slice(-6).map((m) => ({ role: m.role, content: m.content }));
  const out = await rag.ask({
    question, company: a.company, role: a.role, resume_id: a.resume?.toString(), history,
    gap_summary: `Match ${gap.score}%. Strong: ${strong || 'none'}. To improve: ${missing || 'none'}.`,
  });
  await Analysis.updateOne({ _id: a._id }, { $push: { chat: { $each: [{ role: 'user', content: question, at: new Date() }, { role: 'assistant', content: out.answer, sources: out.sources, at: new Date() }], $slice: -60 } } });
  res.json({ answer: out.answer, sources: out.sources, trace: out.trace });
}));

router.delete('/:id/chat', validObjectId(), asyncHandler(async (req, res) => {
  await Analysis.updateOne({ _id: req.params.id, user: req.userId }, { $set: { chat: [] } });
  res.json({ ok: true });
}));

export default router;
