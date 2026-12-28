import express from 'express';
import helmet from 'helmet';
import cors from 'cors';
import cookieParser from 'cookie-parser';
import path from 'node:path';
import fs from 'node:fs';
import { fileURLToPath } from 'node:url';
import { config } from './config.js';
import authRoutes from './routes/auth.js';
import resumeRoutes from './routes/resumes.js';
import analysisRoutes from './routes/analyses.js';
import { requireAuth } from './middleware/auth.js';
import { asyncHandler, errorMiddleware } from './utils/errors.js';
import { rag } from './services/rag.js';

export function createApp() {
  const app = express();
  app.disable('x-powered-by');
  app.set('trust proxy', 1);
  app.use(helmet({ contentSecurityPolicy: false }));
  app.use(cors({ origin: config.clientOrigins, credentials: true }));
  app.use(express.json({ limit: '200kb' }));
  app.use(cookieParser());

  app.get('/api/health', asyncHandler(async (_req, res) => {
    let ai = { reachable: false };
    try { ai = { reachable: true, ...(await rag.health()) }; } catch (e) { ai = { reachable: false, error: e.message }; }
    res.json({ status: 'ok', ai });
  }));

  let catalogCache = { at: 0, data: null };
  app.get('/api/catalog', requireAuth, asyncHandler(async (_req, res) => {
    if (!catalogCache.data || Date.now() - catalogCache.at > 60_000) catalogCache = { at: Date.now(), data: await rag.catalog() };
    res.json(catalogCache.data);
  }));

  app.use('/api/auth', authRoutes);
  app.use('/api/resumes', resumeRoutes);
  app.use('/api/analyses', analysisRoutes);
  app.use('/api', (_req, res) => res.status(404).json({ error: 'Not found' }));

  // serve the built React app when present (single-port deployment)
  const dist = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../../client/dist');
  if (fs.existsSync(dist)) {
    app.use(express.static(dist));
    app.get('*', (_req, res) => res.sendFile(path.join(dist, 'index.html')));
  }
  app.use(errorMiddleware);
  return app;
}
