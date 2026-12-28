// End-to-end API test. Requires: MongoDB at MONGO_URI, the RAG service at RAG_URL (fake models are fine).
// Run:  MONGO_URI=mongodb://127.0.0.1:27017/skillbridge_test node test/e2e.mjs
import assert from 'node:assert/strict';
import mongoose from 'mongoose';
import { config } from '../src/config.js';
import { createApp } from '../src/app.js';
import { resumePending } from '../src/services/jobs.js';

const RESUME = `Aarav Sharma\nSKILLS\nJava, Python, React, Node.js, Express.js, MongoDB, SQL, Git, Docker\n\nPROJECTS\nChat App - Built a real-time chat application using React, Node.js, Express.js and MongoDB with JWT authentication.\nExpense Tracker - REST API with Express.js and MongoDB, deployed with Docker.\n\nEXPERIENCE\nWeb Development Intern, Acme Corp - built React dashboards and Node.js REST APIs, wrote SQL reports.\n\nEDUCATION\nB.Tech Computer Science, Test University, 2026\n`;

await mongoose.connect(config.mongoUri);
await mongoose.connection.dropDatabase();
await resumePending();
const server = createApp().listen(0);
const base = `http://127.0.0.1:${server.address().port}`;
let cookie = '';
let token = '';

async function api(method, path, body, { auth = true, form } = {}) {
  const headers = {};
  if (auth && token) headers.Authorization = `Bearer ${token}`;
  if (cookie) headers.Cookie = cookie;
  if (body) headers['Content-Type'] = 'application/json';
  const res = await fetch(base + path, { method, headers, body: form ?? (body ? JSON.stringify(body) : undefined) });
  const set = res.headers.getSetCookie?.() || [];
  const rc = set.find((c) => c.startsWith('sb_refresh='));
  if (rc) cookie = rc.split(';')[0];
  const text = await res.text();
  let data; try { data = JSON.parse(text); } catch { data = text; }
  return { status: res.status, data };
}
const until = async (fn, ms = 60000) => { const t0 = Date.now(); for (;;) { const v = await fn(); if (v) return v; if (Date.now() - t0 > ms) throw new Error('timeout'); await new Promise((r) => setTimeout(r, 400)); } };
let n = 0; const ok = (name) => console.log(`  ok ${++n} - ${name}`);

// ---- auth
assert.equal((await api('GET', '/api/resumes')).status, 401); ok('protected routes need a token');
assert.equal((await api('POST', '/api/auth/register', { name: 'A', email: 'bad', password: '123' }, { auth: false })).status, 400); ok('register validates input');
let r = await api('POST', '/api/auth/register', { name: 'Aarav Sharma', email: 'Aarav@Example.com', password: 'Secret123' }, { auth: false });
assert.equal(r.status, 201); assert.equal(r.data.user.email, 'aarav@example.com'); assert.ok(r.data.accessToken); assert.ok(cookie.startsWith('sb_refresh='));
assert.equal(r.data.user.passwordHash, undefined); token = r.data.accessToken; ok('register returns access token + httpOnly refresh cookie, no hash leaked');
assert.equal((await api('POST', '/api/auth/register', { name: 'Dup', email: 'aarav@example.com', password: 'Secret123' }, { auth: false })).status, 409); ok('duplicate email rejected');
assert.equal((await api('POST', '/api/auth/login', { email: 'aarav@example.com', password: 'wrongpass1' }, { auth: false })).status, 401); ok('wrong password rejected');
const oldCookie = cookie;
r = await api('POST', '/api/auth/refresh', null, { auth: false });
assert.equal(r.status, 200); assert.ok(r.data.accessToken); assert.notEqual(cookie, oldCookie); token = r.data.accessToken; ok('refresh rotates the refresh token');
const newCookie = cookie; cookie = oldCookie;
assert.equal((await api('POST', '/api/auth/refresh', null, { auth: false })).status, 401); ok('reusing a rotated refresh token is rejected');
cookie = newCookie;
assert.equal((await api('POST', '/api/auth/refresh', null, { auth: false })).status, 401); ok('reuse detection revoked all sessions');
r = await api('POST', '/api/auth/login', { email: 'aarav@example.com', password: 'Secret123' }, { auth: false });
assert.equal(r.status, 200); token = r.data.accessToken; ok('login works');
assert.equal((await api('GET', '/api/auth/me')).data.user.name, 'Aarav Sharma'); ok('/me');

// ---- catalog
r = await api('GET', '/api/catalog');
assert.equal(r.status, 200); assert.ok(r.data.roles.length >= 8); assert.ok(r.data.companies.some((c) => c.id === 'amazon')); ok('catalog comes from the RAG service');

// ---- resume
let form = new FormData(); form.append('file', new Blob(['MZ' + 'x'.repeat(200)]), 'evil.exe');
assert.equal((await api('POST', '/api/resumes', null, { form })).status, 415); ok('rejects unsupported file types');
form = new FormData(); form.append('file', new Blob([RESUME]), 'resume.txt');
r = await api('POST', '/api/resumes', null, { form });
assert.equal(r.status, 202, JSON.stringify(r.data)); const resumeId = r.data.resume.id;
const resume = await until(async () => { const x = (await api('GET', `/api/resumes/${resumeId}`)).data.resume; if (x.status === 'failed') throw new Error(x.error); return x.status === 'ready' ? x : null; });
const ids = resume.profile.skills.map((s) => s.id);
for (const want of ['java', 'react', 'nodejs-express', 'nosql', 'docker']) assert.ok(ids.includes(want), `missing ${want}`);
ok(`resume processed through RAG graph (${resume.steps.join(' > ')})`);

// ---- analysis
assert.equal((await api('POST', '/api/analyses', { resumeId: '0'.repeat(24), role: 'SDE Intern' })).status, 404); ok('analysis for foreign/unknown resume 404');
r = await api('POST', '/api/analyses', { resumeId, company: 'Amazon', role: 'SDE Intern', hoursPerWeek: 12, weeks: 8, startDate: '2026-11-02' });
assert.equal(r.status, 202, JSON.stringify(r.data)); const aid = r.data.analysis.id;
assert.equal((await api('POST', '/api/analyses', { resumeId, company: 'Amazon', role: 'SDE Intern' })).status, 409); ok('only one running analysis at a time');
const a = await until(async () => { const x = (await api('GET', `/api/analyses/${aid}`)).data.analysis; if (x.status === 'failed') throw new Error(x.error); return x.status === 'ready' ? x : null; });
assert.ok(a.result.gap.score >= 0 && a.result.roadmap.phases.length && a.result.schedule.sessions.length && a.result.mentor.priorities.length);
assert.equal(a.result.target.company_id, 'amazon'); ok(`analysis ready: score ${a.result.gap.score}%, ${a.result.schedule.sessions.length} sessions`);

// ---- progress
const s0 = a.result.schedule.sessions.slice(0, 3).map((s) => s.id);
r = await api('POST', `/api/analyses/${aid}/sessions`, { sessionIds: s0, done: true });
assert.equal(r.status, 200); assert.equal(r.data.progress.sessionsDone, 3); assert.ok(r.data.progress.percent > 0);
assert.ok(r.data.progress.readiness.projected >= r.data.progress.readiness.baseline); ok('marking sessions complete updates progress + projected readiness');
r = await api('POST', `/api/analyses/${aid}/sessions`, { sessionIds: s0, done: true }); assert.equal(r.data.progress.sessionsDone, 3); ok('completion is idempotent');
r = await api('POST', `/api/analyses/${aid}/sessions`, { sessionIds: [s0[0]], done: false }); assert.equal(r.data.progress.sessionsDone, 2); ok('undo works');
assert.equal((await api('POST', `/api/analyses/${aid}/sessions`, { sessionIds: ['nope'], done: true })).status, 400); ok('unknown session ids rejected');

// ---- mentor chat
r = await api('POST', `/api/analyses/${aid}/chat`, { question: 'How do I prepare for the Amazon leadership principles round?' });
assert.equal(r.status, 200, JSON.stringify(r.data)); assert.ok(r.data.answer && r.data.sources.length); ok('AI mentor answers with sources');
assert.equal((await api('GET', `/api/analyses/${aid}`)).data.analysis.chat.length, 2); ok('chat history persisted');

// ---- isolation between users
const tokenA = token; const cookieA = cookie;
cookie = ''; r = await api('POST', '/api/auth/register', { name: 'Other User', email: 'other@example.com', password: 'Secret123' }, { auth: false }); token = r.data.accessToken;
assert.equal((await api('GET', `/api/analyses/${aid}`)).status, 404); assert.equal((await api('GET', `/api/resumes/${resumeId}`)).status, 404);
assert.equal((await api('GET', '/api/analyses')).data.analyses.length, 0); ok("users cannot see each other's data");
token = tokenA; cookie = cookieA;
assert.equal((await api('DELETE', `/api/analyses/${aid}`)).status, 200); assert.equal((await api('GET', `/api/analyses/${aid}`)).status, 404); ok('delete analysis');
assert.equal((await api('POST', '/api/auth/logout', null, { auth: false })).status, 200); ok('logout');

console.log(`\nAll ${n} checks passed`);
server.close(); await mongoose.connection.dropDatabase(); await mongoose.disconnect(); process.exit(0);
