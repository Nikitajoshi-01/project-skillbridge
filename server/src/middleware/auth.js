import mongoose from 'mongoose';
import { HttpError } from '../utils/errors.js';
import { verifyAccess } from '../utils/tokens.js';

export function requireAuth(req, _res, next) {
  const header = req.headers.authorization || '';
  const [scheme, token] = header.split(' ');
  if (scheme !== 'Bearer' || !token) return next(new HttpError(401, 'Authentication required'));
  try {
    req.userId = verifyAccess(token).sub;
    next();
  } catch (e) {
    next(new HttpError(401, e.name === 'TokenExpiredError' ? 'Token expired' : 'Invalid token'));
  }
}

export function validObjectId(param = 'id') {
  return (req, _res, next) => (mongoose.isValidObjectId(req.params[param]) ? next() : next(new HttpError(404, 'Not found')));
}
