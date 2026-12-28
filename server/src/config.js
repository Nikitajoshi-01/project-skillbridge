import 'dotenv/config';
import crypto from 'node:crypto';
import { z } from 'zod';

const schema = z.object({
  PORT: z.coerce.number().default(5000),
  MONGO_URI: z.string().default('mongodb://127.0.0.1:27017/skillbridge'),
  JWT_ACCESS_SECRET: z.string().optional(),
  JWT_REFRESH_SECRET: z.string().optional(),
  ACCESS_TOKEN_TTL: z.string().default('15m'),
  REFRESH_TOKEN_TTL_DAYS: z.coerce.number().default(7),
  CLIENT_ORIGIN: z.string().default('http://localhost:5173'),
  RAG_URL: z.string().default('http://127.0.0.1:8000'),
  NODE_ENV: z.string().default('development'),
});

const env = schema.parse(process.env);
const isProd = env.NODE_ENV === 'production';

function secret(name) {
  const v = env[name];
  if (v && v.length >= 32 && !v.startsWith('change-me')) return v;
  if (isProd) throw new Error(`${name} must be set to a random string of at least 32 characters in production.`);
  console.warn(`[config] ${name} missing or weak - using an ephemeral secret (sessions reset on restart). Set it in server/.env.`);
  return crypto.randomBytes(48).toString('hex');
}

export const config = {
  port: env.PORT,
  mongoUri: env.MONGO_URI,
  accessSecret: secret('JWT_ACCESS_SECRET'),
  refreshSecret: secret('JWT_REFRESH_SECRET'),
  accessTtl: env.ACCESS_TOKEN_TTL,
  refreshTtlDays: env.REFRESH_TOKEN_TTL_DAYS,
  clientOrigins: env.CLIENT_ORIGIN.split(',').map((s) => s.trim()),
  ragUrl: env.RAG_URL.replace(/\/$/, ''),
  isProd,
};
