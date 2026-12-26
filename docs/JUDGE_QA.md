# VERITAS AI — Judge Q&A Preparation

Concise, technically accurate answers for both technical and non-technical hackathon judges.

---

### 1. Why use multiple agents instead of one LLM?
A single LLM prompt blends research, assumption-checking, and validation into one pass, making it prone to confirmation bias and confident hallucinations. Splitting responsibilities into **Researcher**, **Challenger**, and **Evidence Auditor** forces structured disagreement, isolates evidence checks from claim generation, and creates an auditable trail of *where* conclusions came from.

### 2. What makes the agents independent?
Each agent has its own dedicated module, role-specific system instruction, strict Pydantic output schema, temperature setting, and deterministic post-validation guardrails. They share a single configured `GeminiService` transport client for clean rate-limit and timeout management, without sharing prompt context or hidden chain-of-thought.

### 3. How does the Challenger work?
It receives the original question, the Researcher's atomic claims, and any available evidence. It probes 8 structured critique categories (`unsupported_assumption`, `missing_evidence`, `logical_inconsistency`, `contradictory_evidence`, `ambiguous_wording`, `outdated_information`, `scope_limitation`, `potential_factual_error`). A hard guardrail ensures it **cannot** claim a verified refutation unless verified contradicting evidence was actually supplied.

### 4. How does the Evidence Auditor verify evidence?
It evaluates each assigned `(claim_id, evidence_id)` pair strictly against the actual text excerpt provided or extracted—never guessing from a title or URL alone. It classifies alignment (`verified_support`, `partial_support`, `contradicts_claim`, `irrelevant`, `unverified_source`, `insufficient_evidence`, `not_assessable`), preserves limitations, and explicitly separates **retrieval availability** from **factual truth**.

### 5. How do you prevent fabricated citations?
Four layers enforce this:
1. The Researcher prompt forbids inventing citations and forces `evidence_references = []` before retrieval runs.
2. The Evidence Auditor rejects/flags any `evidence_id` or `claim_id` not present in the actual request payload.
3. The Auditor copies `excerpt` verbatim from caller-supplied or Tavily-retrieved input—never letting the LLM author quotations.
4. Citations without excerpts are automatically downgraded to `unverified_source` or `insufficient_evidence`.

### 6. How does evidence matching work?
`backend/app/retrieval/matcher.py` runs deterministic lexical token-overlap matching with coverage thresholds:
- Regular claims (≥ 3 domain tokens) require `overlap >= 2` **and** `coverage >= 0.25`.
- Short claims (1–2 tokens) require matching all tokens.
- Synthetic adversarial claims require `overlap >= 2` **and** `coverage >= 0.40`.
- Ambiguous low-coverage ties (`coverage < 0.50`) remain **Unassigned**.
Unmatched sources are **never** forced onto the top claim and are excluded from claim-specific consensus verdicts.

### 7. What happens when sources disagree?
If the Evidence Auditor finds both supporting and contradicting identifiable excerpts for the same claim, the consensus engine emits **`contested`** via `RULE-CONTESTED-CONFLICTING-EVIDENCE` and displays both sets of evidence IDs clearly so a human reviewer sees the conflict instead of hiding it.

### 8. Why is consensus deterministic?
Because voting among LLMs creates an illusion of certainty—two models sharing the same blind spot can outvote evidence. Our consensus engine (`backend/app/consensus/engine.py`) is pure Python with an explicit precedence table and rule IDs (`RULE-ACCEPT-SUPPORTED`, `RULE-REJECT-CONTRADICTED`, etc.). Given the same inputs, it always produces the exact same verdict and explanation—no extra LLM call, no randomness, no majority voting.

### 9. Why can the system abstain (`insufficient_evidence` / `unresolved`)?
Abstention is a safety feature. When no relevant excerpts exist, when sources are excerptless, when evidence is only partial, or when an agent fails, VERITAS AI refuses to guess. Missing evidence is **never** equated with falsehood.

### 10. How does adversarial testing work?
When explicitly enabled (`adversarial.enabled = true`), the orchestrator appends a clearly labeled synthetic claim (`SYNTH-ADV-001`, `SYNTHETIC_ADVERSARIAL_TEST_CLAIM`) while keeping the user's original question unchanged. It runs through the real Challenger, Auditor, and deterministic Consensus Engine. Without contradicting verified evidence, the engine refuses to auto-reject or auto-accept it.

### 11. How do you handle prompt injection?
User questions, claim text, source titles, URLs, and extracted webpages are all treated as **untrusted data**, wrapped inside strict XML-style delimiter tags, and scanned for override/probe/hijack/delimiter-escape signals (recorded in `execution_metadata.prompt_injection_signals`). All text output is sanitized to neutralize `<script>`, `<iframe>`, event handlers, and `javascript:`/`data:` URIs.

### 12. How do you prevent SSRF (Server-Side Request Forgery)?
Before sending any URL to Tavily `/extract`, `validate_public_http_url()` rejects non-`http(s)` schemes (`file://`, `javascript:`, `data:`), embedded credentials, `localhost`, `.local`/`.internal`, metadata hosts, loopback, private, link-local, multicast, reserved, unspecified, IPv4-mapped IPv6, and integer/hex IP literals. There is no unrestricted server-side URL fetcher.

### 13. Why SQLite?
For a solo-built hackathon project with a 1–2 week deadline, SQLite with SQLAlchemy 2.x gives zero-cost ACID transactions, foreign key enforcement (`PRAGMA foreign_keys = ON`), WAL concurrency, and instant restart persistence—all in a single local file (`backend/data/veritas_ai.db`) that keeps the demo reliable without cloud database latency or fees.

### 14. What happens if Gemini or Tavily fails?
- **Gemini:** Bounded retries with exponential backoff and jitter (respecting `Retry-After`) handle transient `429`/`5xx`/timeouts; invalid keys or `404` models fail immediately with safe error messages. Downstream stages are safely skipped (`failed`) or run partially (`partial`), and failed agents never count as agreement.
- **Tavily:** Retrieval failures log a warning and audit event, and the debate **continues safely** without retrieved sources rather than crashing or turning a failure into a false verdict.

### 15. How are API keys protected?
Both `GEMINI_API_KEY` and `TAVILY_API_KEY` live exclusively in the backend `.env` (excluded via `.gitignore`), loaded into Pydantic `SecretStr(repr=False)`, never exposed in frontend code or `VITE_*` variables, never stored in SQLite, and stripped by `redact_secrets()` (`AIza...`, `tvly-...`, query params, Bearer tokens) from error messages.

### 16. How do you prevent accidental double-charges or stale history?
- The frontend disables submit and checks an in-flight ref to block duplicate `POST /api/v1/debate` clicks.
- Reopening any saved debate calls `GET /api/v1/debates/{debate_id}` from SQLite—**zero** Gemini or Tavily calls.
- Live integration tests are marked `@pytest.mark.live` and deselected from default `pytest` runs.

### 17. What happens if someone enters a URL with no excerpt?
The Evidence Auditor enforces that **a citation without an excerpt is not proof**. It downgrades any support/contradiction claim on an excerptless item to `unverified_source` (or `insufficient_evidence`) and records the exact limitation.

### 18. Does the frontend ever fake streaming or metrics?
No. While a debate runs, the UI explicitly states that agents execute sequentially in one HTTP request *(not streamed)*. All latencies, token counts, audit events, and verdict summaries come straight from the backend response or SQLite.

### 19. How reliable is the codebase? (Testing)
The project has **140 passing mocked backend pytest tests** (covering unit, security, SSRF, Tavily mocking, matcher isolation, consensus rules, orchestration, and SQLite transactions using isolated temp databases), **17 passing frontend Vitest tests**, and a clean TypeScript + Vite production build—plus separate opt-in live tests for Gemini and Tavily.

### 20. What are the honest limitations right now?
- Local single-file SQLite (no user authentication or multi-tenant Postgres yet).
- Single-request sequential execution (not live SSE/WebSocket streaming).
- Lexical keyword-overlap matching can leave heavily paraphrased sources **Unassigned**.
- Source retrieval confirms URL availability at fetch time only, not publisher credibility.
- In-memory rate limiting (single-process local/demo use).

### 21. What would you improve next?
1. **Semantic embedding-based claim-to-evidence matching** (keeping the strict abstention threshold when similarity is low).
2. **Server-Sent Events (SSE)** for genuine stage-by-stage live progress streaming.
3. **Domain credibility signals & publication recency weighting** (clearly disclosed as heuristics).
4. **PostgreSQL + Alembic + auth** for multi-user cloud deployment.
5. **Exportable PDF/JSON verification reports** for journalists, researchers, and compliance teams.
