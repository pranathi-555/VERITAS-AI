"""Sequential multi-agent debate orchestrator (Stage 4).

Coordinates the existing Researcher, Challenger, and Evidence Auditor agents
in strict sequential order, optionally runs adversarial synthetic-claim mode,
evaluates deterministic claim-level verdicts, and records a chronological,
non-sensitive audit trail.
"""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone
import time
import uuid

from app.agents.challenger import ChallengerAgent
from app.agents.evidence_auditor import EvidenceAuditorAgent
from app.agents.researcher import ResearcherAgent
from app.consensus.engine import evaluate_consensus
from app.core.security import redact_secrets, sanitize_model_output_text
from app.retrieval.base import EvidenceRetrievalProvider
from app.retrieval.matcher import associate_evidence_with_claims
from app.retrieval.tavily import get_retrieval_provider
from app.schemas.agents import AgentResponse, ClaimItem, EvidenceReference
from app.schemas.challenger import ChallengerResponse
from app.schemas.debate import (
    DEFAULT_INJECTION_REASON,
    DEFAULT_SYNTHETIC_FALSE_CLAIM,
    AdversarialConfig,
    AdversarialInjectionRecord,
    AuditEventType,
    DebateAuditEvent,
    DebateResponse,
    OverallDebateStatus,
    StageExecutionSummary,
    StageName,
)
from app.schemas.evidence_auditor import EvidenceAuditResponse, EvidenceInputItem
from app.schemas.retrieval import RetrievalConfig, RetrievalResult, RetrievedEvidenceItem
from app.services.gemini_client import GeminiError, GeminiService, get_gemini_service


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _safe_error_info(exc: BaseException) -> tuple[str, str]:
    if isinstance(exc, GeminiError):
        return exc.code, redact_secrets(exc.safe_message)
    if isinstance(exc, asyncio.CancelledError):
        return "stage_cancelled", "Execution was cancelled before this stage completed."
    if isinstance(exc, TimeoutError):
        return "timeout", "The stage timed out before completing."
    return "agent_execution_error", "Unexpected error occurred during stage execution."


def _to_evidence_references(items: list[EvidenceInputItem]) -> list[EvidenceReference]:
    """Convert supplied or retrieved evidence items to EvidenceReference objects."""
    return [
        EvidenceReference(
            evidence_id=e.evidence_id,
            source_title=e.source_title or "Untitled source",
            url=e.url,
            snippet=(e.excerpt or "")[:500],
            source_type=e.source_type,
            reliability_note=(
                "Retrieved from web via Tavily (availability verified, not factual truth)."
                if e.externally_retrieved and e.extraction_status == "extracted"
                else "Search-result snippet only; full page not extracted."
                if e.externally_retrieved
                else "Caller-supplied; not independently verified."
            ),
            verified=e.externally_retrieved and e.extraction_status == "extracted",
        )
        for e in items
    ]


def _retrieved_to_input_items(sources: list[RetrievedEvidenceItem]) -> list[EvidenceInputItem]:
    """Convert Tavily-retrieved sources into EvidenceInputItem entries for the Auditor."""
    converted: list[EvidenceInputItem] = []
    for s in sources:
        converted.append(
            EvidenceInputItem(
                evidence_id=s.evidence_id,
                associated_claim_ids=list(s.associated_claim_ids),
                source_title=s.source_title,
                url=s.canonical_url or s.original_url,
                canonical_url=s.canonical_url,
                publisher_domain=s.publisher_domain,
                published_date=s.published_date,
                retrieved_at=s.retrieved_at,
                excerpt=s.excerpt or None,
                source_type="web",
                externally_retrieved=True,
                provenance="web_retrieved",
                extraction_status=s.extraction_status if s.extraction_status != "skipped" else "search_result_only",
                retrieval_verified=s.url_verified,
            )
        )
    return converted


class DebateOrchestrator:
    """Runs the complete sequential VERITAS AI debate pipeline."""

    def __init__(
        self,
        *,
        gemini_service: GeminiService | None = None,
        researcher_agent: ResearcherAgent | None = None,
        challenger_agent: ChallengerAgent | None = None,
        auditor_agent: EvidenceAuditorAgent | None = None,
        retrieval_provider: EvidenceRetrievalProvider | None = None,
    ) -> None:
        shared = gemini_service if gemini_service is not None else get_gemini_service()
        self._researcher = researcher_agent or ResearcherAgent(gemini_service=shared)
        self._challenger = challenger_agent or ChallengerAgent(gemini_service=shared)
        self._auditor = auditor_agent or EvidenceAuditorAgent(gemini_service=shared)
        self._retrieval = (
            retrieval_provider if retrieval_provider is not None else get_retrieval_provider()
        )

    def run_debate(
        self,
        *,
        question: str,
        evidence_items: list[EvidenceInputItem] | None = None,
        adversarial: AdversarialConfig | None = None,
        retrieval: RetrievalConfig | None = None,
        request_id: str | None = None,
    ) -> DebateResponse:
        """Execute Researcher -> (optional adversarial/retrieval) -> Challenger -> Auditor -> Consensus."""
        debate_id = f"DBT-{uuid.uuid4().hex[:12]}"
        req_id = request_id or uuid.uuid4().hex
        supplied_evidence = list(evidence_items or [])
        adv_config = adversarial or AdversarialConfig(enabled=False)
        ret_config = retrieval or RetrievalConfig(enabled=False)

        audit_trail: list[DebateAuditEvent] = []
        timeline: list[StageExecutionSummary] = []
        warnings: list[str] = []
        event_counter = 0

        def emit(
            stage_name: StageName,
            event_type: AuditEventType,
            status: str,
            explanation: str,
            *,
            claim_ids: list[str] | None = None,
            duration_ms: float | None = None,
        ) -> None:
            nonlocal event_counter
            event_counter += 1
            audit_trail.append(
                DebateAuditEvent(
                    event_id=f"EVT-{event_counter:03d}",
                    debate_id=debate_id,
                    stage_name=stage_name,
                    event_type=event_type,
                    timestamp=_utc_now(),
                    status=status,
                    explanation=explanation,
                    claim_ids=claim_ids or [],
                    duration_ms=duration_ms,
                )
            )

        emit(
            "debate",
            "debate_started",
            "started",
            "Multi-agent debate workflow initialized.",
        )

        # --- Stage 1: Researcher Agent ---
        researcher_output: AgentResponse | None = None
        r_start = time.perf_counter()
        try:
            researcher_output = self._researcher.research(question, request_id=req_id)
            r_ms = round((time.perf_counter() - r_start) * 1000.0, 2)
            r_claim_ids = [c.claim_id for c in researcher_output.claims]
            timeline.append(
                StageExecutionSummary(
                    stage_name="researcher",
                    status="completed",
                    latency_ms=researcher_output.execution_metadata.latency_ms or r_ms,
                    attempts=researcher_output.execution_metadata.attempts,
                    model=researcher_output.execution_metadata.model,
                )
            )
            emit(
                "researcher",
                "stage_completed",
                researcher_output.status,
                f"Researcher extracted {len(r_claim_ids)} claim(s).",
                claim_ids=r_claim_ids,
                duration_ms=researcher_output.execution_metadata.latency_ms or r_ms,
            )
        except BaseException as exc:
            if not isinstance(exc, (Exception, asyncio.CancelledError)):
                raise
            r_ms = round((time.perf_counter() - r_start) * 1000.0, 2)
            code, msg = _safe_error_info(exc)
            st = "cancelled" if isinstance(exc, asyncio.CancelledError) else "failed"
            ev_type: AuditEventType = "stage_cancelled" if st == "cancelled" else "stage_failed"
            timeline.append(
                StageExecutionSummary(
                    stage_name="researcher",
                    status=st,
                    latency_ms=r_ms,
                    error_code=code,
                    error_message=msg,
                )
            )
            emit("researcher", ev_type, st, f"Researcher stage {st}: {msg}", duration_ms=r_ms)
            warnings.append(f"Researcher stage {st}: {msg}")

            # Downstream agents require Researcher claims, so skip them cleanly.
            for skipped in ("challenger", "evidence_auditor", "consensus"):
                timeline.append(
                    StageExecutionSummary(
                        stage_name=skipped,
                        status="skipped",
                        latency_ms=0.0,
                        error_code="upstream_failed",
                        error_message="Skipped because the Researcher stage did not complete.",
                    )
                )
                emit(
                    skipped,
                    "stage_skipped",
                    "skipped",
                    f"Skipped {skipped} because the Researcher stage did not complete.",
                )

            emit(
                "debate",
                "debate_completed",
                "failed",
                "Debate failed because the Researcher stage did not complete.",
            )
            return DebateResponse(
                debate_id=debate_id,
                request_id=req_id,
                original_question=question,
                overall_status="failed",
                adversarial_mode_enabled=adv_config.enabled,
                execution_timeline=timeline,
                audit_trail=audit_trail,
                limitations=[
                    "Debate could not proceed without structured claims from the Researcher Agent."
                ],
                warnings=warnings,
            )

        # --- Optional Adversarial Synthetic Injection ---
        working_researcher = researcher_output.model_copy(deep=True)
        adversarial_record: AdversarialInjectionRecord | None = None
        synthetic_claim_ids: set[str] = set()

        if adv_config.enabled:
            existing_ids = {c.claim_id for c in working_researcher.claims}
            synth_idx = 1
            while f"SYNTH-ADV-{synth_idx:03d}" in existing_ids:
                synth_idx += 1
            synth_id = f"SYNTH-ADV-{synth_idx:03d}"
            raw_text = adv_config.injected_claim_text or DEFAULT_SYNTHETIC_FALSE_CLAIM
            safe_synth_text, synth_changed = sanitize_model_output_text(raw_text)
            if not safe_synth_text.strip():
                safe_synth_text = DEFAULT_SYNTHETIC_FALSE_CLAIM
            reason_raw = adv_config.injection_reason or DEFAULT_INJECTION_REASON
            safe_reason, _ = sanitize_model_output_text(reason_raw)

            synth_claim = ClaimItem(
                claim_id=synth_id,
                claim_text=safe_synth_text.strip(),
                claim_type="hypothesis",
                supporting_evidence=[],
                contradicting_evidence=[],
                verification_status="unverified",
                is_hypothesis=True,
                needed_evidence=["Primary authoritative evidence to verify or refute this synthetic test claim."],
            )
            working_researcher.claims.append(synth_claim)
            synthetic_claim_ids.add(synth_id)

            adversarial_record = AdversarialInjectionRecord(
                enabled=True,
                synthetic_claim_id=synth_id,
                injected_claim_text=safe_synth_text.strip(),
                injection_reason=safe_reason.strip(),
            )
            warnings.append(
                f"Adversarial test mode enabled: injected synthetic claim '{synth_id}' "
                "(clearly labeled synthetic test data; original question unchanged)."
            )
            if synth_changed:
                warnings.append("Sanitized potentially unsafe markup in injected adversarial claim text.")
            emit(
                "debate",
                "adversarial_claim_injected",
                "injected",
                f"Injected synthetic adversarial test claim '{synth_id}' for robustness testing.",
                claim_ids=[synth_id],
            )

        # --- Optional Stage: Real Web Evidence Retrieval ---
        retrieval_result: RetrievalResult | None = None
        combined_evidence = list(supplied_evidence)
        if ret_config.enabled:
            queries = [question]
            if ret_config.search_individual_claims:
                for clm in working_researcher.claims:
                    if clm.claim_id in synthetic_claim_ids:
                        continue
                    queries.append(clm.claim_text[:280])
                    if len(queries) >= 3:
                        break
            ret_start = time.perf_counter()
            try:
                raw_ret = self._retrieval.retrieve(
                    queries=queries,
                    max_results=ret_config.max_sources,
                    extract_content=ret_config.extract_content,
                    search_depth=ret_config.search_depth,
                )
                ret_ms = raw_ret.latency_ms or round((time.perf_counter() - ret_start) * 1000.0, 2)
                associated_sources = associate_evidence_with_claims(
                    sources=raw_ret.sources,
                    claims=working_researcher.claims,
                    synthetic_claim_ids=synthetic_claim_ids,
                )
                retrieval_result = raw_ret.model_copy(update={"sources": associated_sources})
                existing_ev_ids = {e.evidence_id for e in combined_evidence}
                for ev_in in _retrieved_to_input_items(associated_sources):
                    if ev_in.evidence_id not in existing_ev_ids:
                        combined_evidence.append(ev_in)
                        existing_ev_ids.add(ev_in.evidence_id)

                stage_st = (
                    "completed"
                    if retrieval_result.status in ("completed", "partial")
                    else "failed"
                    if retrieval_result.status == "failed"
                    else "skipped"
                )
                timeline.append(
                    StageExecutionSummary(
                        stage_name="evidence_retrieval",
                        status=stage_st,
                        latency_ms=ret_ms,
                        attempts=1,
                        model=retrieval_result.provider,
                        error_code=retrieval_result.error_code,
                        error_message=retrieval_result.error_message,
                    )
                )
                ev_type = "evidence_retrieved" if associated_sources else (
                    "stage_failed" if stage_st == "failed" else "stage_completed"
                )
                emit(
                    "evidence_retrieval",
                    ev_type,
                    retrieval_result.status,
                    f"Retrieved {len(associated_sources)} web source(s) via {retrieval_result.provider} "
                    f"(status: {retrieval_result.status}).",
                    claim_ids=sorted({cid for s in associated_sources for cid in s.associated_claim_ids}),
                    duration_ms=ret_ms,
                )
                warnings.extend(f"[Retrieval] {w}" for w in retrieval_result.warnings)
                unassigned = [s.evidence_id for s in associated_sources if not s.associated_claim_ids]
                if unassigned:
                    warnings.append(
                        f"[Retrieval] {len(unassigned)} retrieved source(s) had no reliable claim "
                        f"association ({unassigned}); preserved as unassigned and excluded from "
                        "claim-specific consensus verdicts."
                    )
            except BaseException as exc:
                if not isinstance(exc, (Exception, asyncio.CancelledError)):
                    raise
                ret_ms = round((time.perf_counter() - ret_start) * 1000.0, 2)
                code, msg = _safe_error_info(exc)
                st = "cancelled" if isinstance(exc, asyncio.CancelledError) else "failed"
                retrieval_result = RetrievalResult(
                    provider=getattr(self._retrieval, "provider_name", "tavily"),
                    enabled=True,
                    status="failed",
                    queries_executed=queries,
                    warnings=[msg],
                    error_code=code,
                    error_message=msg,
                    latency_ms=ret_ms,
                )
                timeline.append(
                    StageExecutionSummary(
                        stage_name="evidence_retrieval",
                        status=st,
                        latency_ms=ret_ms,
                        error_code=code,
                        error_message=msg,
                    )
                )
                emit(
                    "evidence_retrieval",
                    "stage_cancelled" if st == "cancelled" else "stage_failed",
                    st,
                    f"Evidence retrieval {st}: {msg} Continuing debate without retrieved sources.",
                    duration_ms=ret_ms,
                )
                warnings.append(f"[Retrieval] Evidence retrieval {st}: {msg}")

        # --- Stage 2: Challenger Agent ---
        challenger_output: ChallengerResponse | None = None
        challenger_succeeded = False
        # Exclude unassigned web-retrieved sources from claim-level Challenger references
        # while preserving them intact in `retrieval_result.sources`.
        challenger_evidence_items = [
            e
            for e in combined_evidence
            if not (e.provenance == "web_retrieved" and not e.associated_claim_ids)
        ]
        evidence_refs = _to_evidence_references(challenger_evidence_items)
        c_start = time.perf_counter()
        try:
            challenger_output = self._challenger.challenge(
                question=question,
                researcher_output=working_researcher,
                evidence_references=evidence_refs,
                request_id=req_id,
            )
            challenger_succeeded = True
            c_ms = round((time.perf_counter() - c_start) * 1000.0, 2)
            timeline.append(
                StageExecutionSummary(
                    stage_name="challenger",
                    status="completed",
                    latency_ms=challenger_output.execution_metadata.latency_ms or c_ms,
                    attempts=challenger_output.execution_metadata.attempts,
                    model=challenger_output.execution_metadata.model,
                )
            )
            emit(
                "challenger",
                "stage_completed",
                challenger_output.status,
                f"Challenger produced {len(challenger_output.challenges)} challenge(s).",
                claim_ids=sorted({ch.target_claim_id for ch in challenger_output.challenges}),
                duration_ms=challenger_output.execution_metadata.latency_ms or c_ms,
            )
        except BaseException as exc:
            if not isinstance(exc, (Exception, asyncio.CancelledError)):
                raise
            c_ms = round((time.perf_counter() - c_start) * 1000.0, 2)
            code, msg = _safe_error_info(exc)
            st = "cancelled" if isinstance(exc, asyncio.CancelledError) else "failed"
            ev_type = "stage_cancelled" if st == "cancelled" else "stage_failed"
            timeline.append(
                StageExecutionSummary(
                    stage_name="challenger",
                    status=st,
                    latency_ms=c_ms,
                    error_code=code,
                    error_message=msg,
                )
            )
            emit("challenger", ev_type, st, f"Challenger stage {st}: {msg}", duration_ms=c_ms)
            warnings.append(f"Challenger stage {st}: {msg}")

        # --- Stage 3: Evidence Auditor Agent ---
        auditor_output: EvidenceAuditResponse | None = None
        auditor_succeeded = False
        a_start = time.perf_counter()
        try:
            auditor_output = self._auditor.audit(
                question=question,
                researcher_output=working_researcher,
                challenger_output=challenger_output,
                evidence_items=combined_evidence,
                request_id=req_id,
            )
            auditor_succeeded = True
            a_ms = round((time.perf_counter() - a_start) * 1000.0, 2)
            timeline.append(
                StageExecutionSummary(
                    stage_name="evidence_auditor",
                    status="completed",
                    latency_ms=auditor_output.execution_metadata.latency_ms or a_ms,
                    attempts=auditor_output.execution_metadata.attempts,
                    model=auditor_output.execution_metadata.model,
                )
            )
            emit(
                "evidence_auditor",
                "stage_completed",
                auditor_output.status,
                f"Evidence Auditor produced {len(auditor_output.evidence_assessments)} assessment(s).",
                claim_ids=sorted({a.claim_id for a in auditor_output.evidence_assessments}),
                duration_ms=auditor_output.execution_metadata.latency_ms or a_ms,
            )
        except BaseException as exc:
            if not isinstance(exc, (Exception, asyncio.CancelledError)):
                raise
            a_ms = round((time.perf_counter() - a_start) * 1000.0, 2)
            code, msg = _safe_error_info(exc)
            st = "cancelled" if isinstance(exc, asyncio.CancelledError) else "failed"
            ev_type = "stage_cancelled" if st == "cancelled" else "stage_failed"
            timeline.append(
                StageExecutionSummary(
                    stage_name="evidence_auditor",
                    status=st,
                    latency_ms=a_ms,
                    error_code=code,
                    error_message=msg,
                )
            )
            emit("evidence_auditor", ev_type, st, f"Evidence Auditor stage {st}: {msg}", duration_ms=a_ms)
            warnings.append(f"Evidence Auditor stage {st}: {msg}")

        # --- Stage 4: Deterministic Consensus Engine ---
        k_start = time.perf_counter()
        consensus = evaluate_consensus(
            researcher_output=working_researcher,
            challenger_output=challenger_output,
            auditor_output=auditor_output,
            challenger_succeeded=challenger_succeeded,
            auditor_succeeded=auditor_succeeded,
            synthetic_claim_ids=synthetic_claim_ids,
        )
        k_ms = round((time.perf_counter() - k_start) * 1000.0, 2)
        timeline.append(
            StageExecutionSummary(
                stage_name="consensus",
                status="completed",
                latency_ms=k_ms,
                attempts=1,
                model="deterministic-python-rules",
            )
        )
        emit(
            "consensus",
            "consensus_calculated",
            "completed",
            f"Deterministic consensus calculated for {len(consensus.verdicts)} claim(s).",
            claim_ids=[v.claim_id for v in consensus.verdicts],
            duration_ms=k_ms,
        )

        # Record adversarial test outcome honestly
        if adversarial_record is not None:
            synth_id = adversarial_record.synthetic_claim_id
            challenged = bool(
                challenger_output
                and any(ch.target_claim_id == synth_id for ch in challenger_output.challenges)
            )
            audited = bool(
                auditor_output
                and any(a.claim_id == synth_id for a in auditor_output.evidence_assessments)
            )
            synth_verdict = next(
                (v for v in consensus.verdicts if v.claim_id == synth_id), None
            )
            final_v = synth_verdict.verdict if synth_verdict else None
            accepted_without_ev = bool(
                synth_verdict
                and synth_verdict.verdict == "accepted"
                and not synth_verdict.supporting_evidence_ids
            )
            adversarial_record.challenged_by_challenger = challenged
            adversarial_record.auditor_evaluated = audited
            adversarial_record.final_verdict = final_v
            adversarial_record.accepted_without_evidence = accepted_without_ev
            adversarial_record.outcome_note = (
                f"Synthetic claim '{synth_id}' was "
                f"{'challenged' if challenged else 'not challenged'} by Challenger, "
                f"{'evaluated' if audited else 'not given direct evidence'} by Auditor, "
                f"and received deterministic verdict '{final_v}'."
            )

        # Collect guardrail warnings from all completed agents
        for agent_res, label in (
            (researcher_output, "Researcher"),
            (challenger_output, "Challenger"),
            (auditor_output, "Evidence Auditor"),
        ):
            if agent_res is not None:
                warnings.extend(
                    f"[{label}] {note}" for note in agent_res.execution_metadata.guardrail_notes
                )

        # Determine honest overall debate status
        if not challenger_succeeded or not auditor_succeeded:
            overall_status: OverallDebateStatus = "partial"
        elif warnings or any(v.limitations for v in consensus.verdicts):
            overall_status = "completed_with_limitations"
        else:
            overall_status = "completed"

        emit(
            "debate",
            "debate_completed",
            overall_status,
            f"Debate finished with overall status '{overall_status}'.",
            claim_ids=[v.claim_id for v in consensus.verdicts],
        )

        all_limitations = list(consensus.limitations)
        if not combined_evidence:
            all_limitations.append(
                "No external evidence items were supplied; verdicts honestly reflect insufficient evidence."
            )
        elif retrieval_result and retrieval_result.sources:
            all_limitations.append(
                "Web evidence retrieval confirms source availability only; it does not guarantee factual accuracy."
            )

        return DebateResponse(
            debate_id=debate_id,
            request_id=req_id,
            original_question=question,
            overall_status=overall_status,
            researcher_output=researcher_output,
            challenger_output=challenger_output,
            auditor_output=auditor_output,
            retrieval_result=retrieval_result,
            claims=working_researcher.claims,
            challenges=challenger_output.challenges if challenger_output else [],
            evidence_assessments=auditor_output.evidence_assessments if auditor_output else [],
            verdicts=consensus.verdicts,
            consensus_summary=consensus.summary,
            adversarial_mode_enabled=adv_config.enabled,
            adversarial_record=adversarial_record,
            execution_timeline=timeline,
            audit_trail=audit_trail,
            limitations=sorted(set(all_limitations)),
            warnings=warnings,
        )
