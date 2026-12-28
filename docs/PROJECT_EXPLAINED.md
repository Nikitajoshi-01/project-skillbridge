# SkillBridge: every task, action and element explained

This document explains what each part of the project does, what happens when you click something, and why it was built that way. It matches the code in this folder.

Contents
1. What the product does
2. Architecture in one picture
3. What happens at each user action (step by step)
4. The RAG pipeline concepts used, in plain language
5. The three LangGraph workflows
6. The scoring rules (exact formulas)
7. Folder-by-folder, file-by-file guide
8. The UI elements explained
9. Database models
10. API reference
11. Configuration reference
12. Security measures
13. Tests: what they prove and what they do not
14. Limits and how to extend

---

## 1. What the product does

A student logs in, uploads a resume, and chooses a target (for example **SDE Intern at Amazon**). SkillBridge then:

1. Reads the resume and works out which skills the student has and at what level.
2. Looks up what the target role (and company) expects.
3. Compares the two and shows the **skill gap**.
4. Builds an ordered **roadmap** to close the gap.
5. Fits that roadmap into a **timetable** that matches the student's hours, weeks and study days.
6. Lists **learning resources** for every skill.
7. Tracks **progress** as sessions are ticked off.
8. Offers an **AI mentor**: written advice plus a chat, answered from a knowledge base and the student's own resume.

All AI work runs on the student's own computer through Ollama, so resume text is not sent to any cloud service.

---

## 2. Architecture in one picture

```
 Browser (React + Tailwind)                    port 5173 in dev, or served by the API on 5000
        |  HTTPS/JSON, access token in memory, refresh token in an httpOnly cookie
        v
 Express API (Node.js)  ----  MongoDB          port 5000
   - login, JWT, validation, rate limits         users, resumes, analyses, progress, chat
   - starts AI jobs and watches them
        |  HTTP/JSON (jobs: submit, then poll)
        v
 RAG service (Python, FastAPI)                 port 8000
   - LangGraph workflows
   - LangChain retrievers (hybrid, MMR, multi-query, multi-level)
   - Chroma vector database on disk, BM25 keyword index in memory
        |  HTTP
        v
 Ollama                                        port 11434
   - chat model (default llama3.2:3b)
   - embedding model (default nomic-embed-text)
```

Why three services? The browser must never talk to the AI directly (no secrets, no access control there). The Node API owns users and data. The Python service owns everything AI, because the LangChain, LangGraph and Chroma libraries are Python-first.

Why jobs? A small local model can take minutes. The API therefore returns immediately with a job id, and the page shows live progress while the API polls the RAG service every 1.5 seconds.

---

## 3. What happens at each user action

### 3.1 Create an account
1. The page sends name, email and password to `POST /api/auth/register`.
2. The server validates the input with zod (name 2 to 60 characters, valid email, password of 8 or more characters containing a letter and a number).
3. It rejects a duplicate email (409), hashes the password with bcrypt (cost 12) and saves the user.
4. It creates two tokens: a short-lived **access token** (15 minutes) returned in the response body, and a **refresh token** (7 days) set as an httpOnly cookie. Only a SHA-256 hash of the refresh token is stored in MongoDB.
5. The page keeps the access token in memory only (not in localStorage, so scripts injected into the page cannot steal it).

### 3.2 Sign in, stay signed in, sign out
- **Sign in** checks the password. If the email is unknown it still runs a dummy bcrypt comparison so response time does not reveal whether an account exists. The error is always "Invalid email or password."
- **Staying signed in:** when the access token expires, the page's API helper receives 401, calls `POST /api/auth/refresh` once (even if several requests fail together) and retries the original request.
- **Refresh token rotation:** every refresh issues a new refresh token and deletes the old one. If an old token is ever presented again, the server assumes it was stolen and revokes all sessions for that user.
- **Sign out** deletes that session's refresh token and clears the cookie.

### 3.3 Upload a resume
1. The page posts the file to `POST /api/resumes` (PDF, DOCX, TXT or MD, at most 8 MB; checked by extension and size).
2. The API creates a Resume record with status `processing` and forwards the file to the RAG service (`POST /resume/parse`).
3. The RAG service first checks the file can be read (fails fast with a clear message for an image-only PDF or a wrong type), then starts the **resume graph** (section 5.1) as a background job and returns a job id.
4. The API stores the job id and starts polling it. The home page polls the resume list and shows the status.
5. When the job finishes, the extracted profile (skills with levels, projects, experience, education) is saved on the Resume record and the status becomes `ready`. The original file is not stored.

### 3.4 Choose a target and plan, then "Analyze my gap"
1. The company box offers the curated companies as suggestions but accepts any text. The role box lists every role in the catalog. The plan fields are hours per week, weeks, start date and study days.
2. `POST /api/analyses` checks that the resume belongs to the user and is ready, and that the user has no other analysis running (one at a time protects the single local model).
3. The API sends the resume profile and plan to the RAG service (`POST /analyze`), which runs the **analysis graph** (section 5.2) as a job.
4. The page switches to a progress view that ticks off each stage as it completes.
5. When finished, the full result is saved on the Analysis record and the tabs appear.

### 3.5 Tick off a study session
1. Ticking a checkbox sends `POST /api/analyses/:id/sessions` with the session ids and `done: true/false`.
2. The server only accepts ids that exist in this plan, records the completion time in a map (`completedAt.<sessionId>`), and never overwrites the first completion time.
3. It recalculates progress (section 6.6) and returns it, so the percentage, streak and projected score update immediately.

### 3.6 Ask the AI mentor a question
1. The page sends the question to `POST /api/analyses/:id/chat`.
2. The API adds context (a short summary of the student's strengths and gaps, the last 6 chat messages, the company, the role and the resume id) and calls the RAG service.
3. The RAG service runs the **mentor chat graph** (section 5.3) and returns the answer with the passages it used.
4. The API saves both messages (at most 60 are kept) and returns the answer. The page shows the answer with an expandable "Sources" list.

### 3.7 Unknown company (web learning)
If the company text is not in the curated list, the analysis graph takes an extra branch (`web_ingest`): it searches the web, downloads a few pages (public sites only), has the local model extract required skills, interview facts and tips from each page, saves the result and indexes it for retrieval. If there is no internet or nothing usable is found, it falls back to the generic role profile and shows a warning. This is the only step that needs internet.

---

## 4. The RAG pipeline concepts, in plain language

**RAG (retrieval-augmented generation).** Instead of letting the model answer from memory, the system first *retrieves* relevant passages from a knowledge base, then asks the model to answer using only those passages. This reduces made-up answers and lets the app show its sources.

**Chunking.** Long text is split into small pieces (resume chunks are about 550 characters with 90 characters of overlap, split along section headings first) so that a search returns just the relevant part.

**Embeddings.** An embedding model turns a piece of text into a list of numbers so that texts with similar meaning land close together. Chroma stores these vectors on disk. Searching by meaning ("dense search") finds passages even when the words differ.

**BM25 keyword search ("sparse search").** A classic ranking function that scores passages by how many of the query's words they contain and how rare those words are. It is strong at exact terms such as "C++", "Kafka" or "OA", where embeddings can be vague.

**Hybrid search.** Run both searches and combine them, getting the benefits of each.

**Reciprocal Rank Fusion (RRF).** The combining method. Each document gets `1 / (60 + rank)` from every list it appears in; scores are added. A passage that ranks well in both lists wins, and the two lists do not need comparable score scales.

**MMR (Maximal Marginal Relevance).** After fusion, results are re-picked one at a time to maximise `0.6 x relevance - 0.4 x similarity to what is already picked`. This avoids returning five near-identical passages and gives a more varied set.

**Multi-query retrieval ("query-based" retrieval).** The model rewrites one question into several different search queries (for example "requirements", "how to prepare", "interview tips"). Each is searched and the result lists are fused with RRF, so one badly-worded question does not miss relevant passages. If the model is unavailable, a rule-based rewrite is used.

**Multi-level retrieval.** A two-step narrowing:
- Level 1 searches short **profile** summaries to decide which company/role matters (skipped when the target is already known).
- Level 2 searches the detailed **chunks**, restricted by metadata to those profiles, plus the generic profile of the same role and a "global" set of skill lessons.
This keeps search precise as the knowledge base grows to many companies.

**Metadata filtering.** Every stored passage carries labels (level, profile, type, source, resume id). Filters such as "only this resume" or "only Amazon SDE Intern" are applied inside the database.

**Grounding.** Model output is checked against the source. Skills the model lists that do not appear in the resume text are discarded, and skill levels come from fixed rules, not from the model's opinion.

**Corrective RAG.** In the chat, retrieved passages are graded for relevance; if they look weak, the search is widened once before answering.

---

## 5. The three LangGraph workflows

LangGraph models a process as a graph of steps (nodes). Each node reads a shared state, does one job and returns changes. The job runner watches the node updates to show live progress.

### 5.1 Resume graph (`rag-service/app/analysis/resume.py`)

```
parse -> chunk_and_index -> retrieve_sections -> extract -> ground_and_score
```
| Node | Action |
|---|---|
| parse | Extracts text from PDF (pypdf), DOCX (python-docx, including tables) or TXT. Rejects files with almost no text. |
| chunk_and_index | Splits the text by section headings (skills, projects, experience, education, certifications, achievements), then into chunks, embeds them and stores them in the resume collection tagged with the resume id. |
| retrieve_sections | For five section queries, runs hybrid search + MMR + multi-query, filtered to this resume only. |
| extract | Sends the retrieved excerpts to the local model, asking for JSON (name, skills, projects, experience, education, certifications, achievements). Output is validated and repaired by pydantic models. If the model fails, the pipeline continues with keyword matching only and adds a warning. |
| ground_and_score | Verifies model output against the resume text, adds skills found by the keyword taxonomy, assigns levels from evidence (section 6.1) and adds implied prerequisites. |

### 5.2 Analysis graph (`rag-service/app/graphs/analysis_graph.py`)

```
ensure_knowledge -> resolve_target -> (web_ingest, only for unknown companies) -> requirements
   -> gap_analysis -> roadmap -> schedule -> mentor -> assemble
```
| Node | Action |
|---|---|
| ensure_knowledge | Indexes the built-in knowledge base (about 235 passages) the first time, or again if the data or embedding model changed. |
| resolve_target | Maps free text ("SDE Intern at Amazon") to a role id and company id, using aliases and fuzzy matching. |
| web_ingest | Conditional branch for unknown companies (section 3.7). |
| requirements | Builds the required-skill list in layers: generic role, then company overrides, then web-learned data. |
| gap_analysis | Compares the profile with the requirements (section 6.2). |
| roadmap | Orders the missing skills by prerequisites and groups them in three phases (6.3). |
| schedule | Turns the roadmap into dated sessions (6.4). |
| mentor | Retrieves context (multi-level + multi-query + resume search) and asks the model for structured advice; falls back to rule-based advice if the model returns nothing usable. |
| assemble | Packs everything into one result, including warnings and which models were used. |

### 5.3 Mentor chat graph (`rag-service/app/graphs/mentor_graph.py`)

```
rewrite -> retrieve -> grade --(relevant)--> generate
                         \--(weak, first try)--> broaden -> retrieve
```
| Node | Action |
|---|---|
| rewrite | Uses the chat history to turn a follow-up ("what about that one?") into a standalone question. |
| retrieve | Multi-level retrieval pinned to the target profile, plus hybrid search over the student's resume. |
| grade | Counts the results as relevant if the best cosine similarity reaches 0.30, or if any passage was found by both dense and keyword search. |
| broaden | If results are weak, drops the profile pin and searches the whole knowledge base once. |
| generate | Answers using only the context; says so when unsure; returns the sources. If even the broadened search is weak, adds a note that the answer is general guidance. |

---

## 6. The scoring rules (exact)

### 6.1 Resume skill levels (1 to 4)
Evidence points per skill, from where it appears in the resume:
- skills section: 1.0; each project: 2.0; each work experience: 3.0; certifications or achievements: 1.5; summary/header: 0.5; elsewhere in the text: 0.75 to 1.0.

Level rules: in experience with 7+ points = 4, in experience with fewer = 3; otherwise 2 or more projects, or 4+ points = 3; one project, or 2+ points = 2; otherwise 1 (listed only). Skills implied by others (React implies JavaScript and HTML/CSS) get level 1 to 2, marked "implied", and never override an explicit mention. Level names: 1 familiar, 2 working, 3 proficient, 4 expert.

### 6.2 Gap score
Each requirement has an importance weight (must 3, should 2, nice 1) and a target level. Coverage = `min(your level / target level, 1)`. Match score = `round(100 x sum(weight x coverage) / sum(weight))`. Status: *meets target* (level at or above target), *partly there* (level 1 or more but below), *missing* (not on the resume). Verdict: 85+ with all must-haves met = "Interview-ready"; 65+ = "Strong foundation"; 40+ = "Solid start"; below = "Early stage". Some requirements accept alternatives (for example "Java, C++ or Python"): your strongest one counts; if you have none, the cheapest to learn is recommended.

### 6.3 Roadmap
- Hours per skill = `max(4, round(full hours x (target - current) / 3))`.
- Unmet prerequisites (below level 2) are added automatically, with a note "Prerequisite for X".
- Skills are ordered topologically (prerequisites first); ties are broken by importance, then technical before interview-prep skills, then cheaper first.
- Three phases are cut by cumulative hours into thirds: Foundation, Build depth, Interview and polish. The last phase also gets 6 hours of mock interviews and portfolio polish.

### 6.4 Timetable
- Each skill is split into learn (40%), practice (40%) and milestone (the rest) steps.
- Daily time = hours per week divided across your study days, rounded down to half hours, with leftover half hours given to the first study days so the week totals what you asked for.
- Steps are placed in order into days. A step that spans several days is labelled "part 2/5".
- If the plan does not fit, the app reports the coverage percent, the skills not yet scheduled, and how many weeks the full plan would need.

### 6.5 Retrieval settings (defaults)
Fetch 24 candidates per search, return 6, MMR lambda 0.6, three query rewrites plus the original, RRF constant 60. Change them in `rag-service/.env`.

### 6.6 Progress
- Percent = hours of completed sessions / hours planned.
- Streak = consecutive days (ending today or yesterday) with at least one completed session.
- Behind schedule = sessions dated before today that are not completed.
- Projected match = the gap score recomputed assuming each skill's remaining gap shrinks in proportion to the share of that skill's sessions completed.

---

## 7. Folder-by-folder guide

```
skillbridge/
  README.md                  quick start
  docs/PROJECT_EXPLAINED.md  this file
  package.json               convenience scripts (setup, build, start)
  docker-compose.yml         optional MongoDB container
  rag-service/               Python AI service
  server/                    Node.js API
  client/                    React app
```

### 7.1 `rag-service/` (Python)
| File | What it is for |
|---|---|
| `requirements.txt` | Python dependencies (LangChain, LangGraph, Chroma, BM25, FastAPI, parsers). |
| `.env.example` | Settings template: Ollama address and models, retrieval tuning, web ingestion switch. |
| `app/main.py` | The FastAPI web server. Endpoints for health, catalog, resume parsing, analysis, mentor chat, job status, web ingestion. |
| `app/config.py` | Reads settings from environment variables. |
| `app/llm.py` | Creates the Ollama chat and embedding clients, forces JSON output, repairs malformed JSON, checks that Ollama and the models exist before a long job starts. |
| `app/models.py` | Pydantic schemas that validate and clean model output (for example turning a stray string into a list). |
| `app/jobs.py` | A small thread-pool job runner so slow work never blocks requests. |
| `app/stores.py` | Opens the two Chroma collections (knowledge and resumes). The collection name includes the embedding model, so switching models never mixes incompatible vectors. |
| `app/testing.py` | Deterministic stand-ins for Ollama, used only by tests (`SKILLBRIDGE_FAKE_MODELS=true`). |
| `app/retrieval/store.py` | `KnowledgeStore`: Chroma for meaning search, BM25 for keyword search, metadata filters, upsert and delete. |
| `app/retrieval/fusion.py` | The RRF and MMR algorithms. |
| `app/retrieval/hybrid.py` | `HybridMMRRetriever`: dense + BM25, then RRF, then MMR. |
| `app/retrieval/multi_query.py` | `MultiQueryFusionRetriever`: query rewriting and fusion, with a rule-based fallback. |
| `app/retrieval/multilevel.py` | `MultiLevelRetriever`: profile level, then chunk level, with inheritance (a company profile also searches the generic role and global lessons). |
| `app/knowledge/data/skills.json` | 63 skills: aliases, prerequisites, hours, practice tasks, milestone, resources. |
| `app/knowledge/data/roles.json` | 9 roles: required skills with importance and level, interview format, tips, project ideas. |
| `app/knowledge/data/companies.json` | 6 companies: culture, interview style and role-specific adjustments. Add a company here without touching code. |
| `app/knowledge/taxonomy.py` | Finds skills in free text using aliases with exact word boundaries (so "java" does not match "javascript"). |
| `app/knowledge/catalog.py` | Role and company lookup with fuzzy matching, plus web-learned overlays. |
| `app/knowledge/builder.py` | Turns the JSON data into profile and chunk documents and keeps the vector store in sync (re-indexes only when data or the model changed). |
| `app/ingest/resume_parser.py` | PDF/DOCX/TXT text extraction, section detection and chunking. |
| `app/ingest/web.py` | Web search, safe page download (blocks private and local addresses), LLM extraction, indexing. |
| `app/analysis/resume.py` | The resume graph. |
| `app/analysis/requirements.py` | Layered requirement resolution. |
| `app/analysis/gap.py` | Gap scoring. |
| `app/analysis/roadmap.py` | Phases and timetable. |
| `app/analysis/mentor.py` | Mentor recommendations and the rule-based fallback. |
| `app/graphs/analysis_graph.py` | The analysis graph. |
| `app/graphs/mentor_graph.py` | The chat graph. |
| `tests/` | 12 automated tests (retrieval maths, matching, scoring, full pipeline through the API). |

### 7.2 `server/` (Node.js)
| File | What it is for |
|---|---|
| `package.json`, `.env.example` | Dependencies and settings (port, MongoDB address, JWT secrets, RAG address). |
| `src/index.js` | Starts the server: connects to MongoDB, resumes watching unfinished jobs, listens on the port. |
| `src/app.js` | Builds the Express app: security headers, CORS, JSON parsing, routes, serves the built React app when present. |
| `src/config.js` | Validates settings. In production it refuses to start with weak secrets. |
| `src/models/User.js`, `Resume.js`, `Analysis.js` | MongoDB collections (section 9). |
| `src/routes/auth.js` | Register, login, refresh, logout, current user. |
| `src/routes/resumes.js` | Upload, list, view, delete resumes. |
| `src/routes/analyses.js` | Create and list analyses, mark sessions, progress, chat. |
| `src/middleware/auth.js` | Checks the access token; validates ids. |
| `src/services/rag.js` | The only place that calls the Python service; turns failures into clear messages. |
| `src/services/jobs.js` | Polls AI jobs and copies progress and results into MongoDB; resumes after a restart. |
| `src/services/progress.js` | Calculates the progress numbers. |
| `src/utils/errors.js`, `tokens.js` | Error handling and token helpers. |
| `test/e2e.mjs` | 25 end-to-end checks against a real database and the RAG service. |

### 7.3 `client/` (React)
| File | What it is for |
|---|---|
| `src/main.jsx`, `App.jsx` | Entry point and routes; protected pages redirect to login. |
| `src/lib/api.js` | Fetch helper with automatic token refresh. |
| `src/lib/auth.jsx` | Login state shared across the app. |
| `src/lib/format.js` | Labels, colours and date helpers. |
| `src/pages/Login.jsx` | Sign in and create account. |
| `src/pages/Home.jsx` | Resume upload, target selection, plan settings, recent plans. |
| `src/pages/Plans.jsx` | All saved plans. |
| `src/pages/Analysis.jsx` | Progress view while running, then the six tabs. |
| `src/components/Span.jsx` | The bridge visual (section 8). |
| `src/components/Ruler.jsx` | The level gauge. |
| `src/components/tabs/*.jsx` | Overview, Skill gap, Roadmap, Timetable, Resources, AI mentor. |
| `tailwind.config.js`, `src/index.css` | Colours, font and shared styles. |
| `vite.config.js` | Dev server; forwards `/api` to port 5000. |

---

## 8. The UI elements explained

- **The bridge ("span").** One plank per requirement. Plank *height* shows importance (tall = must-have). *Green* = you meet the target. *Amber, partly filled* = you have some of it, and the fill height shows how close you are. *Dashed red, open hole* = nothing on your resume yet. Click a plank for details and the resume evidence behind it.
- **Match score.** The weighted percentage from section 6.2, with a plain-language verdict.
- **Level ruler.** A gauge from none to expert: solid colour is your level, red hatching is the distance still to cover, and the black tick is the level the role expects.
- **Badge "Raised for this company".** The requirement's level or importance is higher at this company than for the generic role.
- **Do these first.** The mentor's ordered actions for the next two weeks.
- **By area.** Match score per skill category.
- **Roadmap phases.** A numbered sequence (the order is real). Expand a skill to see why it is there, what it builds on, practice tasks, the "done when" milestone and resource links.
- **Timetable.** Today's tasks on top, then one week at a time. Tick a task, or "Mark day done". "Overdue" marks earlier days not completed. The side panel shows percent, streak, how far behind you are and the match score now versus if you finish.
- **Resources.** Grouped by phase; "Free only" hides paid items.
- **AI mentor.** Left: written advice and "Knowledge used" (the passages the advice came from). Right: chat with expandable sources per answer. A note tells you if the advice came from the model or from the built-in rule-based fallback.
- **Processing view.** Shows each stage of the analysis graph as it completes.

---

## 9. Database models (MongoDB)

- **User:** name, email (unique, lowercase), password hash, up to 5 hashed refresh tokens with expiry, preferences (hours, weeks).
- **Resume:** owner, file name, size, status (`processing`, `ready`, `failed`), steps, error, RAG job id, extracted profile.
- **Analysis:** owner, resume, company, role, plan settings, status, steps, error, RAG job id, the full result, `completedAt` (a map of session id to completion time), chat messages.

Every query is filtered by the logged-in user's id, so users can never read each other's data.

---

## 10. API reference

All routes except auth and health need `Authorization: Bearer <access token>`.

| Method and path | Purpose |
|---|---|
| `POST /api/auth/register`, `/login` | Create account, sign in. |
| `POST /api/auth/refresh`, `/logout` | Rotate session, sign out. |
| `GET /api/auth/me` | Current user. |
| `GET /api/health` | Server and AI service status. |
| `GET /api/catalog` | Roles, companies and skills. |
| `POST /api/resumes` (multipart `file`) | Upload a resume. |
| `GET /api/resumes`, `GET /api/resumes/:id`, `DELETE /api/resumes/:id` | List, view, delete. |
| `POST /api/analyses` | Start an analysis (`resumeId`, `company`, `role`, `hoursPerWeek`, `weeks`, `startDate`, `studyDays`). |
| `GET /api/analyses`, `GET /api/analyses/:id`, `DELETE /api/analyses/:id` | List, view, delete. |
| `POST /api/analyses/:id/sessions` | Mark sessions done or undone. |
| `GET /api/analyses/:id/progress` | Progress numbers. |
| `POST /api/analyses/:id/chat`, `DELETE ...` | Ask the mentor, clear the conversation. |

RAG service (port 8000, used by the API; you can call it directly for testing): `GET /health`, `GET /catalog`, `POST /resume/parse`, `POST /analyze`, `POST /mentor/ask`, `GET /jobs/{id}`, `POST /knowledge/sync`, `POST /knowledge/ingest-web`, `DELETE /resume/{id}`.

---

## 11. Configuration reference

`server/.env`: `PORT` (5000), `MONGO_URI`, `JWT_ACCESS_SECRET` and `JWT_REFRESH_SECRET` (long random strings), `ACCESS_TOKEN_TTL` (15m), `REFRESH_TOKEN_TTL_DAYS` (7), `CLIENT_ORIGIN` (allowed browser origin(s), comma separated), `RAG_URL`, `NODE_ENV`.

`rag-service/.env`: `OLLAMA_BASE_URL`, `OLLAMA_CHAT_MODEL`, `OLLAMA_EMBED_MODEL`, `OLLAMA_NUM_CTX`, `OLLAMA_TIMEOUT`, `RAG_DATA_DIR` (where vectors and caches live), `RETRIEVAL_FETCH_K`, `RETRIEVAL_K`, `MMR_LAMBDA`, `MULTI_QUERY_N`, `ALLOW_WEB_INGEST`, `WEB_MAX_PAGES`, `RAG_WORKERS`, `SKILLBRIDGE_FAKE_MODELS` (tests only; never use for real analysis).

---

## 12. Security measures

Passwords hashed with bcrypt; access token in memory; refresh token in an httpOnly, SameSite cookie, rotated every use, with theft detection; input validation on every route; per-user data isolation; upload type and size limits; rate limits (30 auth attempts per 15 minutes per address, 30 AI requests per hour per user); security headers (Helmet); web ingestion only fetches public http(s) addresses; the server refuses weak JWT secrets in production. Set `NODE_ENV=production` behind HTTPS so cookies are marked Secure.

---

## 13. Tests: what they prove and what they do not

- `rag-service/tests` (12 tests): RRF and MMR behave correctly; skill matching respects word boundaries; company overrides raise requirements; gap, roadmap ordering (prerequisites first) and timetable limits hold; the whole pipeline (upload a PDF, extract, analyse, chat) works through the API.
- `server/test/e2e.mjs` (25 checks): registration, login, refresh rotation and theft detection, upload validation, the full analysis through the real RAG service, progress updates, chat persistence, user isolation.
- The AI tests use deterministic stand-in models. They prove the **wiring and rules** are correct. They do **not** measure how accurate or helpful a real Ollama model is. Judge that by uploading real resumes.

---

## 14. Limits and how to extend

Limits: no OCR for scanned PDFs; skill levels are estimated from resume text, not verified; the six built-in companies' notes are summaries to be checked; small local models can mis-structure output (the app validates, falls back and warns); one analysis runs at a time per user; the job list is in memory, so a restart of the Python service loses unfinished jobs (the app reports this and you can retry).

Easy extensions: add companies in `companies.json`; add roles in `roles.json`; add skills in `skills.json`; swap models in `rag-service/.env`; raise `RAG_WORKERS` if your hardware can run parallel jobs; add OCR (for example Tesseract) in `resume_parser.py`; add retrieval evaluation (a small set of questions with the passages that should be found) to tune the retrieval settings.
