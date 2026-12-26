"""Transactional SQLAlchemy 2.x repository for VERITAS AI debates (Stage 8).

Uses parameterized ORM queries exclusively, enforces atomic transactions,
rejects overwriting existing debate IDs, preserves unassigned evidence without
fabricating claim links, and never exposes raw DB exceptions or secrets.
"""

from __future__ import annotations

from datetime import datetime, timezone
import json

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.db.models import (
    AgentAssessmentRecord,
    AuditEventRecord,
    ClaimEvidenceLink,
    ClaimRecord,
    DebateRecord,
    EvidenceSourceRecord,
)
from app.schemas.agents import AgentResponse
from app.schemas.challenger import ChallengerResponse
from app.schemas.debate import (
    AdversarialInjectionRecord,
    ClaimVerdict,
    DebateAuditEvent,
    DebateResponse,
    StageExecutionSummary,
)
from app.schemas.evidence_auditor import (
    EvidenceAssessment,
    EvidenceAuditResponse,
    EvidenceInputItem,
)
from app.schemas.history import (
    DebateAuditResponse,
    DebateClaimsResponse,
    DebateDetailResponse,
    DebateEvidenceResponse,
    DebateListResponse,
    PersistedClaimItem,
    PersistedDebateSummary,
    PersistedEvidenceItem,
)
from app.schemas.retrieval import RetrievalResult


class DatabaseError(Exception):
    """Base safe database exception carrying client-facing message & HTTP code."""

    def __init__(self, *, code: str, safe_message: str, http_status: int = 500) -> None:
        super().__init__(safe_message)
        self.code = code
        self.safe_message = safe_message
        self.http_status = http_status


class DebateNotFoundError(DatabaseError):
    def __init__(self, debate_id: str) -> None:
        super().__init__(
            code="debate_not_found",
            safe_message=f"Debate '{debate_id}' was not found.",
            http_status=404,
        )


class DuplicateDebateError(DatabaseError):
    def __init__(self, debate_id: str) -> None:
        super().__init__(
            code="debate_already_exists",
            safe_message=f"Debate '{debate_id}' already exists and cannot be overwritten.",
            http_status=409,
        )


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _dumps(obj: object) -> str:
    return json.dumps(obj, ensure_ascii=False)


def _loads(raw: str | None, default):
    if not raw:
        return default
    return json.loads(raw)


def compute_overall_verdict(debate: DebateResponse) -> str:
    """Derive a deterministic overall verdict label from claim verdicts."""
    if debate.overall_status == "failed":
        return "failed"
    if not debate.verdicts:
        return "no_claims"
    distinct = {v.verdict for v in debate.verdicts}
    if len(distinct) == 1:
        return next(iter(distinct))
    return "mixed"


def _collect_evidence_rows(
    *,
    debate: DebateResponse,
    supplied_evidence: list[EvidenceInputItem] | None,
) -> list[dict[str, object]]:
    """Combine retrieved sources and caller-supplied evidence without dropping unassigned items."""
    by_id: dict[str, dict[str, object]] = {}

    if debate.retrieval_result is not None:
        for src in debate.retrieval_result.sources:
            by_id[src.evidence_id] = {
                "evidence_id": src.evidence_id,
                "source_title": src.source_title,
                "original_url": src.original_url,
                "canonical_url": src.canonical_url,
                "publisher_domain": src.publisher_domain,
                "published_date": src.published_date,
                "retrieved_at": src.retrieved_at,
                "snippet": src.snippet,
                "extracted_content": src.extracted_content,
                "excerpt": src.excerpt,
                "provenance": src.provenance,
                "extraction_status": src.extraction_status,
                "relevance_score": src.relevance_score,
                "url_verified": src.url_verified,
                "associated_claim_ids": list(src.associated_claim_ids),
                "limitations": list(src.limitations),
            }

    for item in supplied_evidence or []:
        if item.evidence_id in by_id:
            continue
        by_id[item.evidence_id] = {
            "evidence_id": item.evidence_id,
            "source_title": item.source_title,
            "original_url": item.url,
            "canonical_url": item.canonical_url or item.url,
            "publisher_domain": item.publisher_domain,
            "published_date": item.published_date,
            "retrieved_at": item.retrieved_at,
            "snippet": "",
            "extracted_content": None,
            "excerpt": item.excerpt or "",
            "provenance": item.provenance,
            "extraction_status": item.extraction_status,
            "relevance_score": None,
            "url_verified": item.retrieval_verified,
            "associated_claim_ids": list(item.associated_claim_ids),
            "limitations": [],
        }

    # Include any audited evidence assessment whose ID was not already present.
    for assess in debate.evidence_assessments:
        existing = by_id.get(assess.evidence_id)
        if existing is None:
            by_id[assess.evidence_id] = {
                "evidence_id": assess.evidence_id,
                "source_title": assess.source_title,
                "original_url": assess.url,
                "canonical_url": assess.canonical_url or assess.url,
                "publisher_domain": assess.publisher_domain,
                "published_date": assess.published_date,
                "retrieved_at": assess.retrieved_at,
                "snippet": "",
                "extracted_content": assess.excerpt if assess.extraction_status == "extracted" else None,
                "excerpt": assess.excerpt or "",
                "provenance": assess.provenance,
                "extraction_status": assess.extraction_status,
                "relevance_score": None,
                "url_verified": assess.url_verified,
                "associated_claim_ids": [assess.claim_id] if assess.claim_id else [],
                "limitations": list(assess.limitations),
            }
        else:
            # Merge limitations cleanly without fabricating associations for unassigned web sources.
            merged_lims = sorted(set(existing["limitations"]) | set(assess.limitations))  # type: ignore[arg-type]
            existing["limitations"] = merged_lims

    return list(by_id.values())


def save_debate(
    session: Session,
    debate: DebateResponse,
    *,
    supplied_evidence: list[EvidenceInputItem] | None = None,
) -> DebateRecord:
    """Persist a complete (or partial/failed) debate atomically inside one transaction."""
    now = _utc_now()
    existing = session.get(DebateRecord, debate.debate_id)
    if existing is not None:
        raise DuplicateDebateError(debate.debate_id)

    verdict_by_claim: dict[str, ClaimVerdict] = {v.claim_id: v for v in debate.verdicts}
    created_ts = debate.audit_trail[0].timestamp if debate.audit_trail else now
    completed_ts = debate.audit_trail[-1].timestamp if debate.audit_trail else now
    confidence_note = (
        debate.challenger_output.confidence_note if debate.challenger_output else None
    )

    try:
        record = DebateRecord(
            debate_id=debate.debate_id,
            request_id=debate.request_id,
            question=debate.original_question,
            overall_status=debate.overall_status,
            overall_verdict=compute_overall_verdict(debate),
            confidence_note=confidence_note,
            limitations_json=_dumps(debate.limitations),
            warnings_json=_dumps(debate.warnings),
            consensus_summary_json=_dumps(debate.consensus_summary),
            adversarial_enabled=debate.adversarial_mode_enabled,
            retrieval_enabled=debate.retrieval_result is not None,
            adversarial_record_json=(
                debate.adversarial_record.model_dump_json()
                if debate.adversarial_record is not None
                else None
            ),
            retrieval_result_json=(
                debate.retrieval_result.model_dump_json()
                if debate.retrieval_result is not None
                else None
            ),
            execution_timeline_json=_dumps(
                [s.model_dump() for s in debate.execution_timeline]
            ),
            researcher_output_json=(
                debate.researcher_output.model_dump_json()
                if debate.researcher_output is not None
                else None
            ),
            challenger_output_json=(
                debate.challenger_output.model_dump_json()
                if debate.challenger_output is not None
                else None
            ),
            auditor_output_json=(
                debate.auditor_output.model_dump_json()
                if debate.auditor_output is not None
                else None
            ),
            created_at=created_ts,
            updated_at=now,
            completed_at=completed_ts,
        )
        session.add(record)
        session.flush()

        # Save claims
        claim_row_by_id: dict[str, ClaimRecord] = {}
        for claim in debate.claims:
            v = verdict_by_claim.get(claim.claim_id)
            c_row = ClaimRecord(
                debate_id=debate.debate_id,
                claim_id=claim.claim_id,
                claim_text=claim.claim_text,
                claim_type=claim.claim_type,
                is_synthetic=bool(v.is_synthetic) if v else claim.claim_id.startswith("SYNTH-"),
                verification_status=claim.verification_status,
                final_status=v.verdict if v else "unresolved",
                rule_id=v.rule_id if v else None,
                confidence=None,  # Claim-level consensus does not invent a probability score.
                explanation=v.explanation if v else "",
                claim_json=claim.model_dump_json(),
                verdict_json=v.model_dump_json() if v else None,
            )
            session.add(c_row)
            claim_row_by_id[claim.claim_id] = c_row
        session.flush()

        # Save evidence sources (including unassigned!) and ONLY real claim links.
        ev_rows = _collect_evidence_rows(
            debate=debate,
            supplied_evidence=supplied_evidence,
        )
        for ev in ev_rows:
            raw_assoc = ev["associated_claim_ids"]
            valid_assoc = sorted(
                {cid for cid in raw_assoc if isinstance(cid, str) and cid in claim_row_by_id}  # type: ignore[union-attr]
            )
            is_unassigned = len(valid_assoc) == 0
            ev_row = EvidenceSourceRecord(
                debate_id=debate.debate_id,
                evidence_id=str(ev["evidence_id"]),
                source_title=str(ev["source_title"]),
                original_url=ev["original_url"],  # type: ignore[arg-type]
                canonical_url=ev["canonical_url"],  # type: ignore[arg-type]
                publisher_domain=ev["publisher_domain"],  # type: ignore[arg-type]
                published_date=ev["published_date"],  # type: ignore[arg-type]
                retrieved_at=ev["retrieved_at"],  # type: ignore[arg-type]
                snippet=str(ev["snippet"]),
                extracted_content=ev["extracted_content"],  # type: ignore[arg-type]
                excerpt=str(ev["excerpt"]),
                provenance=str(ev["provenance"]),
                extraction_status=str(ev["extraction_status"]),
                relevance_score=ev["relevance_score"],  # type: ignore[arg-type]
                url_verified=bool(ev["url_verified"]),
                is_unassigned=is_unassigned,
                limitations_json=_dumps(ev["limitations"]),
            )
            session.add(ev_row)
            session.flush()

            # Unassigned evidence intentionally receives ZERO rows in claim_evidence_links.
            for cid in valid_assoc:
                session.add(
                    ClaimEvidenceLink(
                        debate_id=debate.debate_id,
                        claim_record_id=claim_row_by_id[cid].id,
                        evidence_record_id=ev_row.id,
                    )
                )

        # Save structured agent assessments (Challenger, Evidence Auditor, Consensus)
        for ch in debate.challenges:
            ref_ids = sorted(
                {eid for ca in ch.counterarguments for eid in ca.referenced_evidence_ids}
            )
            session.add(
                AgentAssessmentRecord(
                    debate_id=debate.debate_id,
                    assessment_id=f"CH-{ch.challenge_id}",
                    agent_role="challenger",
                    claim_id=ch.target_claim_id,
                    assessment_status=ch.challenge_nature,
                    explanation=ch.challenge_text,
                    referenced_evidence_ids_json=_dumps(ref_ids),
                    payload_json=ch.model_dump_json(),
                    created_at=now,
                )
            )
        for aud in debate.evidence_assessments:
            session.add(
                AgentAssessmentRecord(
                    debate_id=debate.debate_id,
                    assessment_id=f"EA-{aud.assessment_id}",
                    agent_role="evidence_auditor",
                    claim_id=aud.claim_id,
                    assessment_status=aud.verification_status,
                    explanation=aud.explanation,
                    referenced_evidence_ids_json=_dumps([aud.evidence_id]),
                    payload_json=aud.model_dump_json(),
                    created_at=now,
                )
            )
        for v in debate.verdicts:
            ev_refs = sorted(
                set(v.supporting_evidence_ids)
                | set(v.contradicting_evidence_ids)
                | set(v.partial_evidence_ids)
                | set(v.unverified_evidence_ids)
                | set(v.irrelevant_evidence_ids)
            )
            session.add(
                AgentAssessmentRecord(
                    debate_id=debate.debate_id,
                    assessment_id=f"CV-{v.claim_id}",
                    agent_role="consensus",
                    claim_id=v.claim_id,
                    assessment_status=v.verdict,
                    explanation=v.explanation,
                    referenced_evidence_ids_json=_dumps(ev_refs),
                    payload_json=v.model_dump_json(),
                    created_at=now,
                )
            )

        # Save ordered UTC audit trail events
        for evt in debate.audit_trail:
            session.add(
                AuditEventRecord(
                    debate_id=debate.debate_id,
                    event_id=evt.event_id,
                    stage_name=evt.stage_name,
                    event_type=evt.event_type,
                    status=evt.status,
                    explanation=evt.explanation,
                    related_entity_ids_json=_dumps(evt.claim_ids),
                    duration_ms=evt.duration_ms,
                    timestamp=evt.timestamp,
                )
            )

        session.commit()
        return record
    except IntegrityError:
        session.rollback()
        raise DuplicateDebateError(debate.debate_id) from None
    except SQLAlchemyError:
        session.rollback()
        raise DatabaseError(
            code="database_write_error",
            safe_message="Failed to persist debate results to the local database.",
            http_status=500,
        ) from None


def _require_debate(session: Session, debate_id: str) -> DebateRecord:
    record = session.get(DebateRecord, debate_id)
    if record is None:
        raise DebateNotFoundError(debate_id)
    return record


def list_debates(
    session: Session,
    *,
    limit: int = 20,
    offset: int = 0,
    sort: str = "newest",
    search: str | None = None,
    status: str | None = None,
    verdict: str | None = None,
) -> DebateListResponse:
    """Return a paginated, filtered, predictably sorted list of saved debates."""
    order_clause = (
        (DebateRecord.created_at.asc(), DebateRecord.debate_id.asc())
        if sort == "oldest"
        else (DebateRecord.created_at.desc(), DebateRecord.debate_id.desc())
    )
    filters = []
    if search and search.strip():
        escaped = (
            search.strip()
            .replace("\\", "\\\\")
            .replace("%", "\\%")
            .replace("_", "\\_")
        )
        filters.append(DebateRecord.question.ilike(f"%{escaped}%", escape="\\"))
    if status and status.strip():
        filters.append(DebateRecord.overall_status == status.strip())
    if verdict and verdict.strip():
        filters.append(DebateRecord.overall_verdict == verdict.strip())

    try:
        count_stmt = select(func.count()).select_from(DebateRecord)
        rows_stmt = select(DebateRecord)
        if filters:
            count_stmt = count_stmt.where(*filters)
            rows_stmt = rows_stmt.where(*filters)

        total = session.scalar(count_stmt) or 0
        rows = session.scalars(
            rows_stmt.order_by(*order_clause).limit(limit).offset(offset)
        ).all()

        items: list[PersistedDebateSummary] = []
        for row in rows:
            claim_count = (
                session.scalar(
                    select(func.count())
                    .select_from(ClaimRecord)
                    .where(ClaimRecord.debate_id == row.debate_id)
                )
                or 0
            )
            ev_count = (
                session.scalar(
                    select(func.count())
                    .select_from(EvidenceSourceRecord)
                    .where(EvidenceSourceRecord.debate_id == row.debate_id)
                )
                or 0
            )
            unassigned_count = (
                session.scalar(
                    select(func.count())
                    .select_from(EvidenceSourceRecord)
                    .where(
                        EvidenceSourceRecord.debate_id == row.debate_id,
                        EvidenceSourceRecord.is_unassigned.is_(True),
                    )
                )
                or 0
            )
            items.append(
                PersistedDebateSummary(
                    debate_id=row.debate_id,
                    request_id=row.request_id,
                    question=row.question,
                    overall_status=row.overall_status,  # type: ignore[arg-type]
                    overall_verdict=row.overall_verdict,
                    adversarial_enabled=row.adversarial_enabled,
                    retrieval_enabled=row.retrieval_enabled,
                    claim_count=claim_count,
                    evidence_count=ev_count,
                    unassigned_evidence_count=unassigned_count,
                    consensus_summary=_loads(row.consensus_summary_json, {}),
                    created_at=row.created_at,
                    updated_at=row.updated_at,
                    completed_at=row.completed_at,
                )
            )
    except SQLAlchemyError:
        raise DatabaseError(
            code="database_read_error",
            safe_message="Unable to read debate history from the local database.",
            http_status=500,
        ) from None

    return DebateListResponse(
        items=items,
        total=total,
        limit=limit,
        offset=offset,
        has_more=(offset + len(items)) < total,
        sort="oldest" if sort == "oldest" else "newest",
    )


def get_debate_detail(session: Session, debate_id: str) -> DebateDetailResponse:
    """Reconstruct a complete saved debate without calling Gemini or Tavily."""
    try:
        row = _require_debate(session, debate_id)
        claim_rows = session.scalars(
            select(ClaimRecord)
            .where(ClaimRecord.debate_id == debate_id)
            .order_by(ClaimRecord.id.asc())
        ).all()
        audit_rows = session.scalars(
            select(AuditEventRecord)
            .where(AuditEventRecord.debate_id == debate_id)
            .order_by(AuditEventRecord.id.asc())
        ).all()
        challenge_rows = session.scalars(
            select(AgentAssessmentRecord)
            .where(
                AgentAssessmentRecord.debate_id == debate_id,
                AgentAssessmentRecord.agent_role == "challenger",
            )
            .order_by(AgentAssessmentRecord.id.asc())
        ).all()
        auditor_rows = session.scalars(
            select(AgentAssessmentRecord)
            .where(
                AgentAssessmentRecord.debate_id == debate_id,
                AgentAssessmentRecord.agent_role == "evidence_auditor",
            )
            .order_by(AgentAssessmentRecord.id.asc())
        ).all()

        from app.schemas.agents import ClaimItem
        from app.schemas.challenger import ClaimChallenge

        claims = [ClaimItem.model_validate_json(c.claim_json) for c in claim_rows]
        verdicts = [
            ClaimVerdict.model_validate_json(c.verdict_json)
            for c in claim_rows
            if c.verdict_json
        ]
        challenges = [
            ClaimChallenge.model_validate_json(ch.payload_json)
            for ch in challenge_rows
            if ch.payload_json
        ]
        evidence_assessments = [
            EvidenceAssessment.model_validate_json(ea.payload_json)
            for ea in auditor_rows
            if ea.payload_json
        ]
        audit_trail = [
            DebateAuditEvent(
                event_id=e.event_id,
                debate_id=e.debate_id,
                stage_name=e.stage_name,  # type: ignore[arg-type]
                event_type=e.event_type,  # type: ignore[arg-type]
                timestamp=e.timestamp,
                status=e.status,
                explanation=e.explanation,
                claim_ids=_loads(e.related_entity_ids_json, []),
                duration_ms=e.duration_ms,
            )
            for e in audit_rows
        ]
        timeline = [
            StageExecutionSummary.model_validate(s)
            for s in _loads(row.execution_timeline_json, [])
        ]

        debate_resp = DebateResponse(
            debate_id=row.debate_id,
            request_id=row.request_id,
            original_question=row.question,
            overall_status=row.overall_status,  # type: ignore[arg-type]
            researcher_output=(
                AgentResponse.model_validate_json(row.researcher_output_json)
                if row.researcher_output_json
                else None
            ),
            challenger_output=(
                ChallengerResponse.model_validate_json(row.challenger_output_json)
                if row.challenger_output_json
                else None
            ),
            auditor_output=(
                EvidenceAuditResponse.model_validate_json(row.auditor_output_json)
                if row.auditor_output_json
                else None
            ),
            retrieval_result=(
                RetrievalResult.model_validate_json(row.retrieval_result_json)
                if row.retrieval_result_json
                else None
            ),
            claims=claims,
            challenges=challenges,
            evidence_assessments=evidence_assessments,
            verdicts=verdicts,
            consensus_summary=_loads(row.consensus_summary_json, {}),
            adversarial_mode_enabled=row.adversarial_enabled,
            adversarial_record=(
                AdversarialInjectionRecord.model_validate_json(row.adversarial_record_json)
                if row.adversarial_record_json
                else None
            ),
            execution_timeline=timeline,
            audit_trail=audit_trail,
            limitations=_loads(row.limitations_json, []),
            warnings=_loads(row.warnings_json, []),
        )
        return DebateDetailResponse(
            debate_id=row.debate_id,
            overall_verdict=row.overall_verdict,
            created_at=row.created_at,
            updated_at=row.updated_at,
            completed_at=row.completed_at,
            adversarial_enabled=row.adversarial_enabled,
            retrieval_enabled=row.retrieval_enabled,
            debate=debate_resp,
        )
    except DebateNotFoundError:
        raise
    except SQLAlchemyError:
        raise DatabaseError(
            code="database_read_error",
            safe_message="Unable to load debate details from the local database.",
            http_status=500,
        ) from None


def get_debate_audit(session: Session, debate_id: str) -> DebateAuditResponse:
    try:
        _require_debate(session, debate_id)
        rows = session.scalars(
            select(AuditEventRecord)
            .where(AuditEventRecord.debate_id == debate_id)
            .order_by(AuditEventRecord.id.asc())
        ).all()
        events = [
            DebateAuditEvent(
                event_id=e.event_id,
                debate_id=e.debate_id,
                stage_name=e.stage_name,  # type: ignore[arg-type]
                event_type=e.event_type,  # type: ignore[arg-type]
                timestamp=e.timestamp,
                status=e.status,
                explanation=e.explanation,
                claim_ids=_loads(e.related_entity_ids_json, []),
                duration_ms=e.duration_ms,
            )
            for e in rows
        ]
        return DebateAuditResponse(debate_id=debate_id, total=len(events), events=events)
    except DebateNotFoundError:
        raise
    except SQLAlchemyError:
        raise DatabaseError(
            code="database_read_error",
            safe_message="Unable to load audit events from the local database.",
            http_status=500,
        ) from None


def get_debate_evidence(session: Session, debate_id: str) -> DebateEvidenceResponse:
    try:
        _require_debate(session, debate_id)
        ev_rows = session.scalars(
            select(EvidenceSourceRecord)
            .where(EvidenceSourceRecord.debate_id == debate_id)
            .order_by(EvidenceSourceRecord.id.asc())
        ).all()
        link_rows = session.execute(
            select(ClaimEvidenceLink.evidence_record_id, ClaimRecord.claim_id)
            .join(ClaimRecord, ClaimEvidenceLink.claim_record_id == ClaimRecord.id)
            .where(ClaimEvidenceLink.debate_id == debate_id)
        ).all()
        claims_by_ev: dict[int, list[str]] = {}
        for ev_pk, cid in link_rows:
            claims_by_ev.setdefault(ev_pk, []).append(cid)

        items = [
            PersistedEvidenceItem(
                evidence_id=r.evidence_id,
                source_title=r.source_title,
                original_url=r.original_url,
                canonical_url=r.canonical_url,
                publisher_domain=r.publisher_domain,
                published_date=r.published_date,
                retrieved_at=r.retrieved_at,
                snippet=r.snippet,
                extracted_content=r.extracted_content,
                excerpt=r.excerpt,
                provenance=r.provenance,
                extraction_status=r.extraction_status,
                relevance_score=r.relevance_score,
                url_verified=r.url_verified,
                is_unassigned=r.is_unassigned,
                associated_claim_ids=sorted(claims_by_ev.get(r.id, [])),
                limitations=_loads(r.limitations_json, []),
            )
            for r in ev_rows
        ]
        unassigned_count = sum(1 for item in items if item.is_unassigned)
        return DebateEvidenceResponse(
            debate_id=debate_id,
            total=len(items),
            unassigned_count=unassigned_count,
            items=items,
        )
    except DebateNotFoundError:
        raise
    except SQLAlchemyError:
        raise DatabaseError(
            code="database_read_error",
            safe_message="Unable to load evidence sources from the local database.",
            http_status=500,
        ) from None


def get_debate_claims(session: Session, debate_id: str) -> DebateClaimsResponse:
    try:
        _require_debate(session, debate_id)
        claim_rows = session.scalars(
            select(ClaimRecord)
            .where(ClaimRecord.debate_id == debate_id)
            .order_by(ClaimRecord.id.asc())
        ).all()
        link_rows = session.execute(
            select(ClaimEvidenceLink.claim_record_id, EvidenceSourceRecord.evidence_id)
            .join(
                EvidenceSourceRecord,
                ClaimEvidenceLink.evidence_record_id == EvidenceSourceRecord.id,
            )
            .where(ClaimEvidenceLink.debate_id == debate_id)
        ).all()
        evs_by_claim: dict[int, list[str]] = {}
        for claim_pk, eid in link_rows:
            evs_by_claim.setdefault(claim_pk, []).append(eid)

        items = [
            PersistedClaimItem(
                claim_id=r.claim_id,
                claim_text=r.claim_text,
                claim_type=r.claim_type,
                is_synthetic=r.is_synthetic,
                verification_status=r.verification_status,
                final_status=r.final_status,
                rule_id=r.rule_id,
                confidence=r.confidence,
                explanation=r.explanation,
                assigned_evidence_ids=sorted(evs_by_claim.get(r.id, [])),
            )
            for r in claim_rows
        ]
        return DebateClaimsResponse(debate_id=debate_id, total=len(items), items=items)
    except DebateNotFoundError:
        raise
    except SQLAlchemyError:
        raise DatabaseError(
            code="database_read_error",
            safe_message="Unable to load claims from the local database.",
            http_status=500,
        ) from None
