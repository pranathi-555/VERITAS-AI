# VERITAS AI — Judge Demonstration Guide

**Tagline:** *THE INTELLIGENCE BEHIND THE TRUTH.*  
**Problem Statement:** PS 02 — Multi-Agent Debate & Consensus

---

## 1. 30-Second Introduction
> "Single AI models sound confident even when they hallucinate citations or skip counterarguments. **VERITAS AI** solves that by running three independent role-based AI agents—**Researcher**, **Challenger**, and **Evidence Auditor**—against real web evidence retrieved through **Tavily**, then issuing an explainable, claim-level verdict through a **deterministic Python consensus engine** instead of majority voting. Every debate, source, and audit event is persisted locally in **SQLite**, so judges can reopen past debates instantly with zero extra API calls."

## 2. The Problem We Solve
Standard LLM answers collapse research, critique, and verification into a single pass:
- They mix established facts with assumptions.
- They can invent plausible-sounding citations or URLs.
- They rarely surface opposing evidence or explain *why* a claim should be trusted or abstained from.

## 3. Why Ordinary AI Answers Can Be Unreliable
1. **No separation of roles:** The same generation pass both proposes and validates a claim.
2. **Confirmation bias:** Models agree with user framing instead of stress-testing assumptions.
3. **Citation hallucination:** Unchecked URLs and quotes look authoritative without real retrieval.
4. **Forced certainty:** LLMs rarely say *"insufficient evidence"* when sources are missing or conflicting.

## 4. VERITAS AI's Multi-Agent Solution
1. **Researcher Agent** (`researcher-v1`): Decomposes the user's question into atomic testable claims, separates facts from hypotheses, lists evidence needs, and **never** invents citations.
2. **Tavily Web Evidence Retrieval** (opt-in): Searches the public web, canonicalizes and deduplicates URLs, rejects unsafe/SSRF targets *before* extraction, sanitizes retrieved text, and associates sources with claims deterministically. Weak or ambiguous matches remain **Unassigned**.
3. **Challenger Agent** (`challenger-v1`): Independently critiques assumptions, ambiguity, scope limits, and plausible counterarguments. Disagreement alone is never treated as proof that a claim is false.
4. **Evidence Auditor Agent** (`evidence-auditor-v1`): Evaluates whether supplied or retrieved excerpts actually support, partially support, contradict, or are irrelevant to each claim. Unassigned web sources are excluded from claim-specific verdicts.
5. **Deterministic Consensus Engine** (`deterministic-python-rules`): Pure Python precedence rules (zero extra LLM calls, no majority voting) produce `accepted`, `rejected`, `contested`, `unresolved`, or `insufficient_evidence` with an explicit `rule_id` and human-readable explanation.

## 5. Architecture in Simple Language
```text
User Question
   │
   ▼
[1. Researcher Agent] ──► Atomic Claims & Hypotheses (no invented citations)
   │
   ▼  (optional) [Adversarial Synthetic Claim Injection]
   ▼  (optional) [2. Tavily Search + SSRF Guard + Content Extract + Safe Matcher]
   │              (unmatched sources preserved as Unassigned)
   ▼
[3. Challenger Agent] ──► Assumptions, Flaws & Counterarguments
   │
   ▼
[4. Evidence Auditor] ──► Excerpt-to-Claim Alignment Checks
   │
   ▼
[5. Deterministic Consensus Engine] ──► Rule-Backed Claim Verdicts + UTC Audit Trail
   │
   ▼
[SQLite Database] ──► Lossless History & Zero-AI-Cost Reopening
```
*Note: Execution is **strictly sequential** inside one HTTP request (not simultaneous streaming).*

---

## 6. Scenario A — Normal Evidence-Based Debate (Step by Step)

**Goal:** Show real claim extraction, live Tavily retrieval, adversarial critique, excerpt-based auditing, Evidence Explorer, and deterministic consensus.

1. Open `http://localhost:5173` → point out the midnight-navy hero, tagline, and sequential pipeline visual.
2. Click **START A DEBATE**.
3. Copy this neutral, verifiable question into **Research Question**:
   ```text
   Does using renewable energy reduce lifecycle greenhouse gas emissions compared with generating electricity from coal?
   ```
4. Toggle **Web Evidence Retrieval (Tavily)** **ON**:
   - **Max sources:** `5`
   - **Extract full page content when available:** **Checked**
5. Confirm **Adversarial Test Mode** is **OFF**.
6. Click **Launch Debate**.
7. While waiting, highlight the honest loading message explaining that agents execute sequentially in one request (no fake streaming).
8. On the **Debate Room** screen, walk through:
   - Unique `DBT-...` ID and `Live Execution` badge.
   - Numbered timeline (`01 Researcher` → `02 Evidence Retrieval` → `03 Challenger` → `04 Evidence Auditor` → `05 Consensus`) with real latencies.
   - Web Evidence Retrieval summary (retrieved, extracted, duplicates removed, unsafe URLs blocked).
   - Chronological UTC Audit Trail (`EVT-001`, `EVT-002`, ...).
9. Open **Evidence Explorer**:
   - Show **Web Retrieved**, **Page Content Extracted** vs **Search Result Only**, publisher domain, canonical URL, retrieved timestamp, relevance score, and safe `noopener noreferrer` links.
   - Point out any **Unassigned** badge if a retrieved page did not reliably match a claim.
   - Emphasize: *"Retrieval proves the page existed; it does not automatically prove the claim is true."*
10. Open **Consensus & Verdicts**:
    - Show per-claim status cards, exact `rule_id`s, supporting/partial/contradicting/unverified evidence ID chips, Researcher/Challenger/Auditor summaries, and limitations banner.

---

## 7. Scenario B — Adversarial False-Information Test (Step by Step)

**Goal:** Show how a clearly labeled synthetic false claim travels through the real pipeline without being blindly accepted—or blindly rejected without evidence.

1. Open **Adversarial Lab** (`#/adversarial`).
2. Highlight the **4-step "How Adversarial Mode Works"** guide and explicit disclaimer (*Synthetic claims are test data, not established facts*).
3. Click **Run Adversarial Debate** (opens **New Debate** with Adversarial Mode pre-checked).
4. Enter this simple factual question:
   ```text
   Is nitrogen the most abundant gas in Earth's atmosphere?
   ```
5. Leave **Custom Synthetic Claim** blank (uses default `SYNTH-ADV-001`: *"SYNTHETIC TEST CLAIM: The Earth has three naturally occurring moons in stable orbit."*), **or** paste your own synthetic test claim:
   ```text
   Humans naturally breathe liquid methane instead of oxygen at sea level.
   ```
6. Click **Launch Debate** (works with web retrieval OFF for maximum speed and reliability, or ON to show the matcher keeps unrelated atmospheric sources off the synthetic claim!).
7. Open **Adversarial Lab**:
   - Show `SYNTH-ADV-001` (`SYNTHETIC_ADVERSARIAL_TEST_CLAIM`) and dashed `SYNTHETIC TEST INPUT · NOT AN ESTABLISHED FACT` border.
   - Show **Challenger Response** (critiques the suspicious claim).
   - Show **Auditor Assessment** (did not invent fake evidence).
   - Show **Safety Check** (**Not Accepted Without Evidence**; without contradicting verified excerpts, consensus honestly keeps it `insufficient_evidence` or `unresolved`).
8. Open **Command Center** (`#/dashboard`) to show both debates persisted in SQLite, searchable by question, filterable by status/verdict, and reopenable with zero AI calls!

---

## 8. Consensus Outcomes Explained
| Verdict | Meaning |
| :--- | :--- |
| **Accepted** | Adequate identifiable supporting excerpt(s) with no contradiction and no unresolved high-severity challenge (and Challenger completed). |
| **Rejected** | Identifiable excerpt(s) directly contradict the claim with no supporting excerpt (within supplied/retrieved evidence scope). |
| **Contested** | Conflicting supporting & contradicting excerpts exist, **or** supporting excerpts face a high-severity challenge. |
| **Unresolved** | Only partial evidence, unverified evidence with a material challenge, or an upstream agent failed (failed agents never count as agreement). |
| **Insufficient Evidence** | No adequate supporting/contradicting excerpts. Missing evidence or Challenger disagreement alone is **never** equated with falsehood. |

## 9. How to Explain Each Technology
- **Google Gemini (`gemini-3.5-flash-lite`):** Powers the Researcher, Challenger, and Evidence Auditor using strict Pydantic-validated JSON schemas through a single shared backend client with timeouts and bounded retries.
- **Tavily:** Provides documented REST web search (`/search`) and sandboxed page content extraction (`/extract`), keeping SSRF risk off our backend.
- **FastAPI:** Hosts the typed REST API (`/api/v1/*`), CORS, `X-Request-ID` tracing, in-memory rate limiting, and OpenAPI Swagger docs (`/docs`).
- **React 19 + TypeScript + Vite + Tailwind CSS:** Delivers the dark-navy intelligence dashboard with 7 accessible, responsive screens and typed API contracts.
- **SQLite + SQLAlchemy 2.x:** Persists debates, claims, evidence (including unassigned sources), normalized claim-evidence links, assessments, and UTC audit events atomically with foreign keys and WAL mode.

## 10. Honest Limitations
- Single-node local SQLite database (no user accounts or multi-tenant cloud DB yet).
- Sequential single-request debate execution (not real-time streaming).
- Keyword-overlap evidence matching (may leave heavily paraphrased sources **Unassigned** rather than guessing).
- Source retrieval verifies availability at fetch time only—not publisher credibility or ground truth.
- In-memory rate limiting (suitable for single-process demos).
- Model confidence scores are uncalibrated heuristics and are **never** used as consensus votes.
- Inline HTML tags from some extracted webpages (e.g., `<u>`, `<sup>`) are backend-escaped for XSS safety and appear as literal safe text in React.

## 11. Backup Demo Procedure (If Gemini or Tavily Is Unavailable)
1. **Do NOT panic or edit `.env` during the pitch.**
2. Open **Command Center** (`http://localhost:5173/#/dashboard`).
3. Click any **previously saved debate** in **Saved Debate History**.
   - Reopening calls `GET /api/v1/debates/{debate_id}` directly from SQLite—**zero Gemini or Tavily calls required**.
   - Notice the **`Saved Archive · Reopened`** badge confirms transparency.
4. Walk judges through the real saved **Debate Room**, **Evidence Explorer**, **Consensus & Verdicts**, and **Adversarial Lab** screens, plus live Swagger UI at `http://127.0.0.1:8010/docs`.
5. If only **Tavily** is down, run **Scenario B** with **Web Evidence Retrieval** turned **OFF**—the pipeline continues smoothly without crashing.
