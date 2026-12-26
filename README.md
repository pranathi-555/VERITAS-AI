# VERITAS AI
**Adversarial Multi-Agent Intelligence and Evidence Verification System** *(PS 02 – Multi-Agent Debate & Consensus)*

VERITAS AI evaluates factual questions through three independent AI agents (**Researcher**, **Challenger**, and **Evidence Auditor**), optional real web evidence retrieval (**Tavily**), an explainable deterministic consensus engine, and local **SQLite** debate history persistence.

## Project Structure
```text
VERITAS-AI/
├── .env.example          # Environment variable template (never commit .env)
├── .gitignore            # Excludes .env, venv, backend/data/, *.db, node_modules
├── README.md
├── backend/
│   ├── requirements.txt  # Python dependencies (incl. SQLAlchemy 2.x)
│   ├── venv/             # Python virtual environment (local only)
│   ├── data/             # Local SQLite database (auto-created, excluded from Git)
│   ├── app/
│   │   ├── main.py            # FastAPI entrypoint (runs idempotent DB init on startup)
│   │   ├── core/              # Settings, env loading & security helpers
│   │   ├── db/                # SQLAlchemy models, session PRAGMAs, migrations & repository
│   │   ├── schemas/           # Pydantic v2 models
│   │   ├── api/               # Versioned /api/v1 routes
│   │   ├── agents/            # Researcher, Challenger & Evidence Auditor
│   │   ├── retrieval/         # SSRF-safe URL validator, Tavily provider & claim matcher
│   │   ├── orchestration/     # Sequential multi-agent debate orchestrator
│   │   ├── consensus/         # Deterministic Python consensus engine
│   │   └── services/          # Shared Google Gemini client service
│   └── tests/                 # Automated pytest suite (isolated temp SQLite DBs)
└── frontend/                  # React 19 + TypeScript + Vite + Tailwind CSS UI
```

## Implemented Endpoints (Stages 1–8)
- `GET /` — Service welcome and metadata
- `GET /health` — Safe config readiness (`gemini_configured`, `tavily_configured`, model name)
- `GET /docs` — Interactive Swagger UI documentation
- `POST /api/v1/gemini/test` — Minimal live Gemini API connectivity check
- `POST /api/v1/agents/research` — Researcher Agent
- `POST /api/v1/agents/challenge` — Challenger Agent
- `POST /api/v1/agents/audit` — Evidence Auditor Agent
- `POST /api/v1/evidence/search` — Tavily web evidence search & extraction
- `POST /api/v1/debate` — Sequential debate workflow + atomic SQLite persistence
- `GET /api/v1/debates` — Paginated debate history (`limit`, `offset`, `sort=newest|oldest`, `search`, `status`, `verdict`)
- `GET /api/v1/debates/{debate_id}` — Reopen a complete saved debate (zero Gemini/Tavily calls)
- `GET /api/v1/debates/{debate_id}/audit` — Ordered UTC audit events
- `GET /api/v1/debates/{debate_id}/evidence` — Evidence sources (including unassigned)
- `GET /api/v1/debates/{debate_id}/claims` — Claims with deterministic verdicts and assigned evidence IDs

## SQLite Persistence Architecture (Stage 8)
- **Database file:** `backend/data/veritas_ai.db` (excluded from Git via `.gitignore`). Override with `DATABASE_URL` in `.env`.
- **Engine & reliability:** SQLAlchemy 2.x with `PRAGMA foreign_keys = ON`, `PRAGMA journal_mode = WAL`, and `PRAGMA busy_timeout = 5000`.
- **Schema versioning:** Explicit idempotent `schema_migrations` runner (`app/db/migrations.py`) executes automatically inside FastAPI `lifespan` startup — zero manual setup required.
- **Tables:** `schema_migrations`, `debates`, `claims`, `evidence_sources`, `claim_evidence_links`, `agent_assessments`, `audit_events`.
- **Unassigned evidence invariant:** Unmatched web sources are persisted with `is_unassigned = true` and **zero** rows in `claim_evidence_links`, ensuring they are preserved for auditability without affecting claim-specific verdicts.
- **No secrets stored:** API keys, `.env` values, and raw credentials are never written to the database.

## Running Backend, Frontend & Tests (Windows PowerShell)
```powershell
# Terminal 1 — Backend (port 8010)
cd backend
.\venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8010

# Terminal 2 — Frontend (port 5173)
cd frontend
npm run dev

# Backend tests (uses isolated temp SQLite DBs; live tests deselected by default)
cd backend
.\venv\Scripts\python.exe -m pytest -v

# Frontend tests & production build
cd frontend
npm test
npm run build
```
To inspect saved history directly: visit `http://127.0.0.1:8010/api/v1/debates` or open the Command Center at `http://localhost:5173/#/dashboard`.

## Judge Demonstration & Documentation Kit
- [JUDGE_DEMO_GUIDE.md](docs/JUDGE_DEMO_GUIDE.md) — 30-second pitch, step-by-step live demo scenarios, consensus guide, and offline SQLite backup plan
- [JUDGE_QA.md](docs/JUDGE_QA.md) — 21 concise, technically accurate answers for judges
- [RUN_AND_RECOVER.md](docs/RUN_AND_RECOVER.md) — exact Windows PowerShell startup, health check, restart, and recovery commands

## Current Limitations
- Single-node local SQLite persistence (no multi-instance Postgres/user auth yet).
- Single-request sequential debate execution (not streaming).
- Rate limiting is in-memory.
- Retrieval confirms source availability only, not factual truth.
