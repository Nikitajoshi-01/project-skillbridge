import { Router } from 'express';
import bcrypt from 'bcryptjs';
import rateLimit from 'express-rate-limit';
import { z } from 'zod';
import { User } from '../models/User.js';
import { requireAuth } from '../middleware/auth.js';
import { HttpError, asyncHandler } from '../utils/errors.js';
import { refreshCookieOptions, sha256, signAccess, signRefresh, verifyRefresh } from '../utils/tokens.js';

const router = Router();
const limiter = rateLimit({ windowMs: 15 * 60 * 1000, limit: 30, standardHeaders: true, legacyHeaders: false, message: { error: 'Too many attempts. Try again in a few minutes.' } });

const registerSchema = z.object({
  name: z.string().trim().min(2, 'Name must be at least 2 characters').max(60),
  email: z.string().trim().toLowerCase().email('Enter a valid email'),
  password: z.string().min(8, 'Password must be at least 8 characters').max(128).regex(/[A-Za-z]/, 'Password needs a letter').regex(/\d/, 'Password needs a number'),
});
const loginSchema = z.object({ email: z.string().trim().toLowerCase().email(), password: z.string().min(1).max(128) });

const DUMMY_HASH = bcrypt.hashSync('not-a-real-password', 12); // equalises timing when the email is unknown
const MAX_SESSIONS = 5;

async function issueSession(user, req, res) {
  const access = signAccess(user._id.toString());
  const refresh = signRefresh(user._id.toString());
  const entry = { tokenHash: refresh.hash, expiresAt: refresh.expiresAt, userAgent: (req.headers['user-agent'] || '').slice(0, 120) };
  const now = new Date();
  const existing = (user.refreshTokens || []).filter((t) => t.expiresAt > now);
  await User.updateOne({ _id: user._id }, { $set: { refreshTokens: [...existing, entry].slice(-MAX_SESSIONS) } });
  res.cookie('sb_refresh', refresh.token, refreshCookieOptions());
  return access;
}

router.post('/register', limiter, asyncHandler(async (req, res) => {
  const body = registerSchema.parse(req.body);
  if (await User.exists({ email: body.email })) throw new HttpError(409, 'An account with this email already exists.');
  const passwordHash = await bcrypt.hash(body.password, 12);
  const user = await User.create({ name: body.name, email: body.email, passwordHash });
  const accessToken = await issueSession(user, req, res);
  res.status(201).json({ user: user.toPublic(), accessToken });
}));

router.post('/login', limiter, asyncHandler(async (req, res) => {
  const body = loginSchema.parse(req.body);
  const user = await User.findOne({ email: body.email }).select('+passwordHash +refreshTokens');
  const ok = await bcrypt.compare(body.password, user?.passwordHash || DUMMY_HASH);
  if (!user || !ok) throw new HttpError(401, 'Invalid email or password.');
  const accessToken = await issueSession(user, req, res);
  res.json({ user: user.toPublic(), accessToken });
}));

router.post('/refresh', asyncHandler(async (req, res) => {
  const token = req.cookies?.sb_refresh;
  if (!token) throw new HttpError(401, 'No session');
  let payload;
  try { payload = verifyRefresh(token); } catch { res.clearCookie('sb_refresh', { path: '/api/auth' }); throw new HttpError(401, 'Session expired'); }
  const user = await User.findById(payload.sub).select('+refreshTokens');
  if (!user) throw new HttpError(401, 'Session expired');
  const hash = sha256(token);
  const known = (user.refreshTokens || []).some((t) => t.tokenHash === hash);
  if (!known) {
    // a validly signed token that is no longer stored means it was already rotated: assume theft and revoke every session
    await User.updateOne({ _id: user._id }, { $set: { refreshTokens: [] } });
    res.clearCookie('sb_refresh', { path: '/api/auth' });
    throw new HttpError(401, 'Session revoked. Please sign in again.');
  }
  const remaining = user.refreshTokens.filter((t) => t.tokenHash !== hash);
  user.refreshTokens = remaining;
  const accessToken = await issueSession(user, req, res);
  res.json({ user: user.toPublic(), accessToken });
}));

router.post('/logout', asyncHandler(async (req, res) => {
  const token = req.cookies?.sb_refresh;
  if (token) {
    try {
      const { sub } = verifyRefresh(token);
      await User.updateOne({ _id: sub }, { $pull: { refreshTokens: { tokenHash: sha256(token) } } });
    } catch { /* already invalid */ }
  }
  res.clearCookie('sb_refresh', { path: '/api/auth' });
  res.json({ ok: true });
}));

router.get('/me', requireAuth, asyncHandler(async (req, res) => {
  const user = await User.findById(req.userId);
  if (!user) throw new HttpError(401, 'Account not found');
  res.json({ user: user.toPublic() });
}));

export default router;
