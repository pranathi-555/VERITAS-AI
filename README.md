# VERITAS AI
**Adversarial Multi-Agent Intelligence and Evidence Verification System** *(PS 02 – Multi-Agent Debate & Consensus)*

VERITAS AI evaluates factual questions through three independent AI agents (**Researcher**, **Challenger**, and **Evidence Auditor**), optional real web evidence retrieval (**Tavily**), and an explainable, deterministic claim-level consensus engine.

## Project Structure
```text
VERITAS-AI/
├── .env.example          # Environment variable template (never commit .env)
├── .gitignore            # Git ignore rules (excludes .env, venv, DBs, node_modules)
├── README.md
├── backend/
│   ├── requirements.txt  # Python dependencies
│   ├── venv/             # Python virtual environment (local only)
│   ├── app/
│   │   ├── main.py            # FastAPI entrypoint
│   │   ├── core/              # Settings, env loading & security helpers
│   │   ├── schemas/           # Pydantic v2 models
│   │   ├── api/               # Versioned /api/v1 routes
│   │   ├── agents/            # Researcher, Challenger & Evidence Auditor
│   │   ├── retrieval/         # SSRF-safe URL validator, Tavily provider & claim matcher
│   │   ├── orchestration/     # Sequential multi-agent debate orchestrator
│   │   ├── consensus/         # Deterministic Python consensus engine
│   │   └── services/          # Shared Google Gemini client service
│   └── tests/                 # Automated pytest suite (mocked + opt-in live tests)
└── frontend/                  # React 19 + TypeScript + Vite + Tailwind CSS UI
```

## Implemented Endpoints (Stages 1–7)
- `GET /` — Service welcome and metadata
- `GET /health` — Safe config readiness (`gemini_configured`, `tavily_configured`, model name; never exposes keys)
- `GET /docs` — Interactive Swagger UI documentation
- `POST /api/v1/gemini/test` — Minimal live Gemini API connectivity check
- `POST /api/v1/agents/research` — Researcher Agent (atomic claims, no fabricated citations)
- `POST /api/v1/agents/challenge` — Challenger Agent (assumptions, counterarguments, ambiguity detection)
- `POST /api/v1/agents/audit` — Evidence Auditor Agent (strict excerpt/source auditing)
- `POST /api/v1/evidence/search` — Real web evidence search & extraction via Tavily
- `POST /api/v1/debate` — Sequential debate workflow + optional web retrieval + adversarial mode + deterministic consensus

## Web Evidence Retrieval (Tavily — Stage 7)
When enabled (`"retrieval": {"enabled": true}` on `/api/v1/debate` or via `/api/v1/evidence/search`), the backend:
1. Calls Tavily's documented `POST /search` endpoint with bounded retries and timeouts.
2. Deduplicates sources by canonical URL and rejects unsafe URLs (non-`http(s)`, `localhost`, loopback, private/link-local/reserved IPs, embedded credentials).
3. Optionally calls `POST /extract` **only** on already-validated public URLs to retrieve page text.
4. Treats all retrieved content as untrusted data (HTML neutralized, prompt-injection signals flagged).
5. Associates retrieved sources with relevant claims deterministically without attaching unrelated pages to synthetic adversarial test claims.

### Retrieval Verification vs. Factual Verification
- **Retrieval verification** confirms only that a public URL existed and content/snippets were fetched at retrieval time.
- It does **not** prove a claim is true.
- Search-result-only snippets are labeled `Search Result Only` and downgraded from full-page `verified_support` to `partial_support` by the Evidence Auditor.

### Local API Key Configuration
Copy `.env.example` to `.env` (never commit `.env` or place API keys in `frontend/`):
```env
GEMINI_API_KEY=your_gemini_api_key_here
GEMINI_MODEL=gemini-3.5-flash-lite
TAVILY_API_KEY=your_tavily_api_key_here
```

## Current Limitations
- No database persistence yet (debates live in browser session memory).
- Single-request sequential execution (not streaming).
- Rate limiting is in-memory (single-process local/hackathon use).
- Model confidence scores are uncalibrated heuristics and are not used as consensus votes.
- Search-result snippets and extracted web pages reflect source availability at retrieval time only.

## Running Backend, Frontend & Tests (Windows PowerShell)
```powershell
# Terminal 1 — Backend (port 8010)
cd backend
.\venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8010

# Terminal 2 — Frontend (port 5173)
cd frontend
npm run dev

# Backend tests (mocked; live tests deselected by default)
cd backend
.\venv\Scripts\python.exe -m pytest -v

# Opt-in live Tavily test (consumes real credits)
.\venv\Scripts\python.exe -m pytest -m live tests/test_tavily_live.py -v

# Frontend tests & production build
cd frontend
npm test
npm run build
```
