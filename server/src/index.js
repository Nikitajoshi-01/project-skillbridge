import mongoose from 'mongoose';
import { config } from './config.js';
import { createApp } from './app.js';
import { resumePending } from './services/jobs.js';

mongoose.set('strictQuery', true);

try {
  await mongoose.connect(config.mongoUri, { serverSelectionTimeoutMS: 8000 });
} catch (e) {
  console.error(`\n[db] Could not connect to MongoDB at ${config.mongoUri}\n     ${e.message}\n     Start MongoDB (e.g. \`docker run -d -p 27017:27017 mongo:7\`) or set MONGO_URI in server/.env\n`);
  process.exit(1);
}
console.log('[db] connected');
await resumePending();

const server = createApp().listen(config.port, () => console.log(`[api] listening on http://localhost:${config.port}`));
const shutdown = () => { server.close(() => mongoose.disconnect().then(() => process.exit(0))); };
process.on('SIGINT', shutdown);
process.on('SIGTERM', shutdown);
