import crypto from 'node:crypto';
import jwt from 'jsonwebtoken';
import { config } from '../config.js';

export const sha256 = (s) => crypto.createHash('sha256').update(s).digest('hex');

export function signAccess(userId) {
  return jwt.sign({ sub: userId }, config.accessSecret, { expiresIn: config.accessTtl, algorithm: 'HS256' });
}

export function signRefresh(userId) {
  const token = jwt.sign({ sub: userId, jti: crypto.randomUUID() }, config.refreshSecret, {
    expiresIn: `${config.refreshTtlDays}d`,
    algorithm: 'HS256',
  });
  return { token, hash: sha256(token), expiresAt: new Date(Date.now() + config.refreshTtlDays * 864e5) };
}

export const verifyAccess = (t) => jwt.verify(t, config.accessSecret, { algorithms: ['HS256'] });
export const verifyRefresh = (t) => jwt.verify(t, config.refreshSecret, { algorithms: ['HS256'] });

export const refreshCookieOptions = () => ({
  httpOnly: true,
  sameSite: 'lax',
  secure: config.isProd,
  path: '/api/auth',
  maxAge: config.refreshTtlDays * 864e5,
});
