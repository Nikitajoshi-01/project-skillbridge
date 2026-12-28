import { Router } from 'express';
import multer from 'multer';
import path from 'node:path';
import { Resume } from '../models/Resume.js';
import { requireAuth, validObjectId } from '../middleware/auth.js';
import { HttpError, asyncHandler } from '../utils/errors.js';
import { rag } from '../services/rag.js';
import { track } from '../services/jobs.js';

const router = Router();
router.use(requireAuth);

const ALLOWED = new Set(['.pdf', '.docx', '.txt', '.md']);
const upload = multer({
  storage: multer.memoryStorage(),
  limits: { fileSize: 8 * 1024 * 1024, files: 1 },
  fileFilter: (_req, file, cb) => (ALLOWED.has(path.extname(file.originalname).toLowerCase()) ? cb(null, true) : cb(new HttpError(415, 'Upload a PDF, DOCX or TXT resume.'))),
});

const view = (r) => ({
  id: r._id.toString(), originalName: r.originalName, size: r.size, status: r.status, steps: r.steps, error: r.error, createdAt: r.createdAt,
  profile: r.profile ? { ...r.profile, skills: r.profile.skills } : null,
});

router.post('/', upload.single('file'), asyncHandler(async (req, res) => {
  if (!req.file) throw new HttpError(400, 'Attach your resume in the "file" field.');
  const resume = await Resume.create({ user: req.userId, originalName: req.file.originalname.slice(0, 200), size: req.file.size });
  try {
    const { job_id: jobId } = await rag.parseResume(req.file.buffer, req.file.originalname, resume._id.toString(), req.userId);
    resume.ragJobId = jobId;
    await resume.save();
    track(Resume, resume._id, jobId);
    res.status(202).json({ resume: view(resume) });
  } catch (e) {
    await Resume.deleteOne({ _id: resume._id });
    throw e;
  }
}));

router.get('/', asyncHandler(async (req, res) => {
  const list = await Resume.find({ user: req.userId }).sort({ createdAt: -1 }).limit(20).select('-profile.text_preview');
  res.json({ resumes: list.map((r) => ({ ...view(r), profile: r.profile ? { skills: r.profile.skills, name: r.profile.name } : null })) });
}));

router.get('/:id', validObjectId(), asyncHandler(async (req, res) => {
  const r = await Resume.findOne({ _id: req.params.id, user: req.userId });
  if (!r) throw new HttpError(404, 'Resume not found');
  res.json({ resume: view(r) });
}));

router.delete('/:id', validObjectId(), asyncHandler(async (req, res) => {
  const r = await Resume.findOneAndDelete({ _id: req.params.id, user: req.userId });
  if (!r) throw new HttpError(404, 'Resume not found');
  rag.deleteResume(r._id.toString()).catch(() => {});
  res.json({ ok: true });
}));

export default router;
