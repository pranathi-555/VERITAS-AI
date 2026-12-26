# VERITAS AI – Multi-Agent Debate & Consensus Platform

<p align="center">
  <strong>Think. Challenge. Verify. Reach Evidence-Based Consensus.</strong>
</p>

<p align="center">
  <a href="https://veritas-ai-sable.vercel.app/">Live Demo</a> •
  <a href="https://github.com/pranathi-555/VERITAS-AI">GitHub Repository</a> •
  <a href="https://veritas-ai-backend-8v5x.onrender.com/docs">API Documentation</a>
</p>

---

## Overview

**VERITAS AI** is an AI-powered multi-agent debate and consensus platform designed to evaluate complex questions through independent reasoning, adversarial challenges, evidence verification, and deterministic consensus.

Instead of relying on a single AI response, VERITAS AI uses multiple specialized agents that independently analyze a question, challenge claims, examine supporting evidence, and contribute to an evidence-based final verdict.

The platform prioritizes factual reliability, transparent evidence provenance, and responsible handling of uncertainty.

## Key Features

- **Multi-Agent Collaboration:** Specialized AI agents work together to investigate and evaluate claims.
- **Independent Research:** The Researcher identifies key claims, assumptions, and evidence requirements.
- **Adversarial Challenge:** The Challenger identifies weaknesses, contradictions, and alternative perspectives.
- **Evidence Auditing:** The Evidence Auditor evaluates source credibility and whether evidence actually supports a claim.
- **Deterministic Consensus:** A rule-based Python consensus engine evaluates claims without relying on simple majority voting.
- **Adversarial Testing:** Tests how the system handles intentionally introduced false or unsupported claims.
- **Evidence Explorer:** Explore evidence sources, provenance, and claim associations.
- **Debate History:** Save and revisit previous debates using persistent database storage.
- **Secure Architecture:** Includes input validation, prompt-injection protections, and URL safety checks.

## Multi-Agent Architecture

| Agent / Component | Responsibility |
|---|---|
| Researcher | Independently investigates the question and identifies claims. |
| Challenger | Finds counterarguments, contradictions, and weaknesses. |
| Evidence Auditor | Checks evidence provenance and claim-support relationships. |
| Consensus Engine | Produces deterministic claim-level outcomes. |

### How It Works

1. **Submit a Question:** The user enters a topic for investigation.
2. **Research:** The Researcher identifies claims and evidence requirements.
3. **Challenge:** The Challenger evaluates opposing arguments and potential weaknesses.
4. **Evidence Retrieval:** Relevant external sources are retrieved and examined.
5. **Audit:** The Evidence Auditor evaluates evidence quality and relevance.
6. **Consensus:** The deterministic engine evaluates each claim.
7. **Final Verdict:** The platform presents findings, supporting evidence, and uncertainty.

### Consensus Outcomes

The system supports five claim-level outcomes:

- Accepted
- Rejected
- Contested
- Unresolved
- Insufficient Evidence

**Important:** The system does not assume that a claim is false simply because evidence is unavailable. Likewise, finding a source does not automatically mean that the source supports the claim.

## Technology Stack

| Layer | Technologies |
|---|---|
| Frontend | React 19, TypeScript, Vite |
| Backend | Python, FastAPI |
| AI Integration | Google Gemini API |
| Agent Orchestration | LangGraph |
| Evidence Retrieval | Tavily Search and Extract |
| Database | PostgreSQL, SQLAlchemy |
| Local Development Database | SQLite |
| Testing | Pytest, Vitest |
| Frontend Deployment | Vercel |
| Backend Deployment | Render |
| Cloud Database | Supabase |

## Application Modules

- Landing Page
- Dashboard / Command Center
- New Debate
- Live Debate Room
- Evidence Explorer
- Consensus & Verdicts
- Adversarial Lab

## System Architecture

```text
                 USER
                   |
                   v
          React Frontend
             (Vercel)
                   |
                   v
             FastAPI API
              (Render)
                   |
          Debate Orchestrator
              (LangGraph)
                   |
        +----------+----------+
        |          |          |
        v          v          v
    Researcher  Challenger  Evidence
                           Auditor
        |          |          |
        +----------+----------+
                   |
                   v
          Evidence Retrieval
             (Tavily)
                   |
                   v
        Deterministic Consensus
              Engine
                   |
                   v
          Final Verdict
                   |
                   v
          PostgreSQL Database
              (Supabase)
                   |
                   v
             Dashboard
```

## Local Installation

### Prerequisites

- Python 3.11+
- Node.js and npm
- Git
- Gemini API key
- Tavily API key

### 1. Clone the Repository

```bash
git clone https://github.com/pranathi-555/VERITAS-AI.git
cd VERITAS-AI
```

### 2. Backend Setup

```bash
cd backend
python -m venv venv
```

Activate the virtual environment.

**Windows PowerShell:**

```powershell
.\venv\Scripts\Activate.ps1
```

Install dependencies:

```bash
pip install -r requirements.txt
```

Configure the environment variables using a local `.env` file in the project root:

```env
GEMINI_API_KEY=your_gemini_api_key
GEMINI_MODEL=gemini-3.5-flash-lite
TAVILY_API_KEY=your_tavily_api_key
APP_ENV=development
```

For local development, the application uses SQLite by default. Configure `DATABASE_URL` only when using a different database.

Start the backend:

```bash
uvicorn app.main:app --reload --host 127.0.0.1 --port 8010
```

Backend URL:

```text
http://localhost:8010
```

API documentation:

```text
http://localhost:8010/docs
```

### 3. Frontend Setup

Open another terminal:

```bash
cd frontend
npm install
npm run dev
```

Frontend URL:

```text
http://localhost:5173
```

### 4. Environment Variables

| Variable | Description |
|---|---|
| `GEMINI_API_KEY` | Google Gemini API authentication |
| `GEMINI_MODEL` | Gemini model selection |
| `TAVILY_API_KEY` | Tavily search authentication |
| `DATABASE_URL` | Optional database connection string |
| `APP_ENV` | Application environment |
| `CORS_ORIGINS` | Allowed frontend origins |
| `VITE_API_BASE_URL` | Backend URL used by the frontend |

Never commit API keys, passwords, or private database connection strings. Keep `.env` files out of Git.

## Deployment

VERITAS AI is deployed using the following services:

| Component | Platform |
|---|---|
| Frontend | Vercel |
| Backend | Render |
| PostgreSQL Database | Supabase |
| Source Code | GitHub |

**Live Application:**  
https://veritas-ai-sable.vercel.app/

**Backend API:**  
https://veritas-ai-backend-8v5x.onrender.com/

**API Documentation:**  
https://veritas-ai-backend-8v5x.onrender.com/docs

## Testing & Validation

The project includes automated backend and frontend tests.

| Test Suite | Last recorded result |
|---|---:|
| Backend Pytest | 150 passed |
| Frontend Vitest | 17 passed |
| Frontend Production Build | Passed |
| Deployment Readiness Tests | Passed |

Additional validation included:

- Database persistence and migration checks.
- API endpoint testing.
- Evidence provenance and claim matching tests.
- Adversarial claim handling.
- Frontend desktop and mobile responsiveness.
- Production configuration checks.

*These are the recorded pre-deployment validation results, not a guarantee of future test runs.*

## Security & Reliability

- API credentials are stored as environment variables.
- Prompt-injection protection is applied to retrieved content.
- URL validation helps prevent unsafe external requests.
- Evidence is not automatically treated as proof of a claim.
- Unsupported claims can remain unresolved or receive insufficient-evidence outcomes.
- Consensus is determined by explicit rules rather than simple agent voting.

## Project Structure

```text
VERITAS-AI/
│
├── backend/
│   ├── app/
│   │   ├── api/
│   │   ├── agents/
│   │   ├── core/
│   │   ├── db/
│   │   └── main.py
│   ├── tests/
│   └── requirements.txt
│
├── frontend/
│   ├── src/
│   │   ├── components/
│   │   ├── layouts/
│   │   ├── pages/
│   │   └── services/
│   └── package.json
│
├── docs/
│   ├── JUDGE_DEMO_GUIDE.md
│   ├── JUDGE_QA.md
│   └── RUN_AND_RECOVER.md
│
├── .gitignore
└── README.md
```

## Future Improvements

- More specialized domain-specific agents.
- Advanced evidence credibility scoring.
- Expanded multilingual debate support.
- Improved visual analytics and debate comparisons.
- Additional integrations for authoritative research sources.

## Author

**Pranathi Kurapati**

- GitHub: https://github.com/pranathi-555
- LinkedIn: https://www.linkedin.com/in/pranathi-kurapati-7923822bb

## Acknowledgements

Built using modern AI, agent orchestration, evidence retrieval, and full-stack technologies.

---

<p align="center">
  <strong>VERITAS AI</strong><br>
  Evidence over opinions. Verification over assumptions. Consensus through reasoning.
</p>
