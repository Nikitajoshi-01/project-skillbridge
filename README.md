# SkillBridge

Upload a resume, pick a target such as **SDE Intern at Amazon**, and get a skill-gap analysis, a dependency-ordered roadmap, a timetable with progress tracking, learning resources and an AI mentor. All AI runs **offline on your PC** through Ollama.

```
React + Tailwind -> Express + MongoDB (JWT) -> FastAPI RAG service (LangChain + LangGraph) -> Ollama
   :5173 (dev)            :5000                          :8000                                :11434
```

Full explanation of every part: **docs/PROJECT_EXPLAINED.md**

## 1. Install these first (one time)

| Tool | Version | Download |
|---|---|---|
| Node.js | 20 or newer | https://nodejs.org |
| Python | 3.11 or 3.12 (best compatibility) | https://python.org (Windows: tick "Add Python to PATH") |
| MongoDB | 6 or newer | https://www.mongodb.com/try/download/community (or Docker: `docker compose up -d`) |
| Ollama | latest | https://ollama.com/download |

Then download the two models (needs internet once, about 2.3 GB):

```
ollama pull llama3.2:3b
ollama pull nomic-embed-text
```
Low on RAM (under 8 GB)? Keep `llama3.2:3b`. Plenty of RAM? Try `llama3.1:8b` or `qwen2.5:7b` and set `OLLAMA_CHAT_MODEL` in `rag-service/.env`.

## 2. One-time project setup

Open a terminal in the unzipped `skillbridge` folder.

### Windows (PowerShell)
```powershell
npm run setup
cd rag-service
python -m venv .venv
.venv\Scripts\python -m pip install --upgrade pip
.venv\Scripts\pip install -r requirements.txt
copy .env.example .env
cd ..\server
copy .env.example .env
cd ..
```

### macOS / Linux
```bash
npm run setup
cd rag-service
python3 -m venv .venv
.venv/bin/pip install --upgrade pip
.venv/bin/pip install -r requirements.txt
cp .env.example .env
cd ../server
cp .env.example .env
cd ..
```

### Set the two secrets
Generate two random strings (run it twice):
```
node -e "console.log(require('crypto').randomBytes(48).toString('hex'))"
```
Open `server/.env` and paste them as `JWT_ACCESS_SECRET=` and `JWT_REFRESH_SECRET=`. Also set `CLIENT_ORIGIN=http://localhost:5000` if you will use the single-port mode below.

## 3. Run it

Make sure MongoDB and Ollama are running (Ollama usually starts automatically; otherwise run `ollama serve`).

### Terminal A: the AI (RAG) service
Windows: `cd rag-service` then `.venv\Scripts\uvicorn app.main:app --port 8000`
macOS/Linux: `cd rag-service && .venv/bin/uvicorn app.main:app --port 8000`

Check it: open http://localhost:8000/health (it should say `"reachable": true` and both models available).

### Terminal B, option 1: single port (simplest)
```
npm run build
npm start
```
Open **http://localhost:5000**

### Terminal B, option 2: development with hot reload (two terminals)
```
npm run dev:server     # API on :5000  (set CLIENT_ORIGIN=http://localhost:5173 in server/.env)
npm run dev:client     # UI on :5173   open http://localhost:5173
```

## 4. Use it
1. Create an account. 2. Upload your resume (PDF, DOCX or TXT). 3. Pick company and role (type any company). 4. Set hours, weeks and study days. 5. Click **Analyze my gap**. The first run indexes the knowledge base and takes longer (a few minutes with a small model); later runs are faster.

## 5. Run the tests
```
# Python (no Ollama needed; uses stand-in models)
cd rag-service
.venv\Scripts\python -m pytest -q          # Windows
.venv/bin/python -m pytest -q              # macOS/Linux

# API end-to-end (needs MongoDB, and the RAG service started with fake models)
#   macOS/Linux:  SKILLBRIDGE_FAKE_MODELS=true .venv/bin/uvicorn app.main:app --port 8000
#   Windows:      $env:SKILLBRIDGE_FAKE_MODELS="true"; .venv\Scripts\uvicorn app.main:app --port 8000
#   then, with JWT_ACCESS_SECRET and JWT_REFRESH_SECRET set in your environment or server/.env:
npm run test:api
```

## 6. Troubleshooting
| Message or symptom | Fix |
|---|---|
| "AI (RAG) service is not reachable" | Start Terminal A; check http://localhost:8000/health |
| "Ollama is not reachable" | Run `ollama serve` |
| "Missing Ollama model(s)" | Run the two `ollama pull` commands |
| "Could not connect to MongoDB" | Start MongoDB (`docker compose up -d`) or fix `MONGO_URI` |
| Analysis very slow | Use a smaller model, or close other heavy apps; the mentor step is the slowest |
| "Almost no text could be extracted" | The PDF is a scan; use a text-based PDF or DOCX |
| `pip install` fails on a very new Python | Use Python 3.11 or 3.12 |
| Port already in use | Change `PORT` in `server/.env` or the `--port` of uvicorn (and `RAG_URL`) |

## 7. Add a company without code
Edit `rag-service/app/knowledge/data/companies.json`, restart the RAG service. Or just type any company name in the app and it will try to learn it from the web (internet needed only for that step).
