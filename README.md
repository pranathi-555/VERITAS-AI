# VERITAS AI
**Adversarial Multi-Agent Intelligence and Evidence Verification System** *(PS 02 – Multi-Agent Debate & Consensus)*

VERITAS AI evaluates factual questions through three independent AI agents (**Researcher**, **Challenger**, and **Evidence Auditor**) and computes an explainable, deterministic claim-level consensus verdict rather than relying on majority voting.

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
│   │   ├── schemas/           # Pydantic v2 models (system, agents, challenger, auditor, debate)
│   │   ├── api/               # Versioned /api/v1 routes
│   │   ├── agents/            # Researcher, Challenger & Evidence Auditor agents
│   │   ├── orchestration/     # Sequential multi-agent debate orchestrator
│   │   ├── consensus/         # Deterministic Python consensus engine
│   │   ├── db/                # Planned for later stage
│   │   └── services/          # Shared Google Gemini client service
│   └── tests/                 # Automated pytest suite (mocked + opt-in live test)
└── frontend/                  # Planned React + Vite + Tailwind CSS UI
```

## Implemented Endpoints (Stages 1–4)
- `GET /` — Service welcome and metadata
- `GET /health` — Health check and safe config status (never exposes secrets or calls Gemini)
- `GET /docs` — Interactive Swagger UI documentation
- `POST /api/v1/gemini/test` — Minimal live Gemini API connectivity check
- `POST /api/v1/agents/research` — Researcher Agent (atomic claim extraction, no fabricated citations)
- `POST /api/v1/agents/challenge` — Challenger Agent (assumptions, counterarguments, ambiguity detection)
- `POST /api/v1/agents/audit` — Evidence Auditor Agent (strict excerpt/source auditing)
- `POST /api/v1/debate` — Full sequential debate workflow + deterministic consensus + audit trail

## Debate Workflow
1. **Researcher Agent** extracts atomic factual claims and hypotheses from the question (never invents citations).
2. *(Optional)* **Adversarial Test Mode** appends a clearly labeled synthetic claim (`SYNTH-ADV-001`) while keeping the original question intact.
3. **Challenger Agent** independently critiques each claim for unsupported assumptions, missing evidence, ambiguity, and plausible counterarguments.
4. **Evidence Auditor Agent** evaluates only caller-supplied evidence references and excerpts (short-circuits to `insufficient_evidence` if none are supplied; never claims unperformed web verification).
5. **Deterministic Consensus Engine** applies explicit Python rules (no LLM call, no majority voting) to produce claim-level verdicts and an ordered UTC audit trail.

## Consensus Verdict Rules (Deterministic Python)
Claims receive one of: `accepted`, `rejected`, `contested`, `unresolved`, or `insufficient_evidence`:
- **Failed Auditor** → `unresolved` (a failed agent is never treated as agreement).
- **Conflicting supporting & contradicting excerpts** → `contested`.
- **Contradicting excerpts with no support** → `rejected` (within supplied evidence scope).
- **Supporting excerpts + high-severity challenge** → `contested`.
- **Supporting excerpts + failed Challenger** → `unresolved` (never accepted without adversarial review).
- **Supporting excerpts + no conflict/high-severity challenge** → `accepted`.
- **Partial support or unverified evidence with material challenge** → `unresolved`.
- **No adequate supporting/contradicting evidence** → `insufficient_evidence` (missing evidence or Challenger disagreement alone is never falsehood).

## Adversarial Test Mode
Pass `"adversarial": {"enabled": true}` to `POST /api/v1/debate` (optionally with `injected_claim_text` and `injection_reason`). The synthetic claim is clearly labeled (`SYNTHETIC_ADVERSARIAL_TEST_CLAIM`), passed through Challenger, Auditor, and Consensus using the exact same rules, and is **never** automatically rejected or accepted without evidence.

## Example Debate Request
```powershell
$body = @{
  question = "Does regular aerobic exercise reduce resting blood pressure?"
  evidence_items = @(
    @{
      evidence_id = "EV-001"
      associated_claim_ids = @("CLM-001")
      source_title = "Example Cardiology Meta-Analysis"
      url = "https://example.org/meta-analysis"
      excerpt = "Regular aerobic training was associated with lower resting systolic blood pressure."
      source_type = "journal"
    }
  )
  adversarial = @{ enabled = $false }
} | ConvertTo-Json -Depth 5

Invoke-RestMethod -Uri "http://127.0.0.1:8010/api/v1/debate" -Method POST -ContentType "application/json" -Body $body
```

## Current Limitations
- External web search / live URL verification is not yet implemented (`url_verified` is always `false`).
- Model confidence scores are uncalibrated heuristics, not statistical probabilities, and are not used as consensus votes.
- No database persistence or frontend UI yet (planned for later stages).
- Rate limiting is in-memory (single-process local/hackathon use).

## Running the Backend & Tests (Windows PowerShell)
```powershell
cd backend
.\venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8010
.\venv\Scripts\python.exe -m pytest -v
```
*(The opt-in live Gemini integration test is deselected by default; run `pytest -m live -v` only when you want to spend API quota.)*
