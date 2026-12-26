"""Comprehensive tests for Stage 8 SQLite persistence & history APIs."""

from __future__ import annotations

from datetime import datetime, timezone
from unittest.mock import patch

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.orm import Session

from app.api.v1 import get_debate_orchestrator, get_rate_limiter
from app.core.config import DEFAULT_GEMINI_MODEL
from app.core.security import SlidingWindowRateLimiter
from app.db.migrations import CURRENT_SCHEMA_VERSION, init_db
from app.db.models import (
    ClaimEvidenceLink,
    ClaimRecord,
    DebateRecord,
    EvidenceSourceRecord,
    SchemaMigration,
)
from app.db.repository import (
    DatabaseError,
    DebateNotFoundError,
    DuplicateDebateError,
    get_debate_detail,
    list_debates,
    save_debate,
)
from app.db.session import get_db, get_engine, get_session_factory
from app.main import app
from app.schemas.agents import (
    AgentResponse,
    ClaimItem,
    ExecutionMetadata,
    UncertaintyAssessment,
)
from app.schemas.challenger import ChallengerResponse, ClaimChallenge
from app.schemas.debate import (
    ClaimVerdict,
    DebateAuditEvent,
    DebateResponse,
    StageExecutionSummary,
)
from app.schemas.evidence_auditor import (
    AuditLimitations,
    EvidenceAssessment,
    EvidenceAuditResponse,
)
from app.schemas.retrieval import RetrievalResult, RetrievedEvidenceItem


def _exec_meta(req_id: str = "req-db-1") -> ExecutionMetadata:
    return ExecutionMetadata(
        request_id=req_id,
        model=DEFAULT_GEMINI_MODEL,
        latency_ms=10.0,
        attempts=1,
        timestamp=datetime.now(timezone.utc).isoformat(),
        external_retrieval_used=True,
    )


def _sample_debate(
    debate_id: str = "DBT-persist001",
    *,
    question: str = "Does solar reduce emissions vs coal?",
    created_ts: str = "2026-12-26T10:00:00+00:00",
    overall_status: str = "completed_with_limitations",
    include_unassigned: bool = True,
) -> DebateResponse:
    sources = [
        RetrievedEvidenceItem(
            evidence_id="WEB-001",
            source_title="IPCC Energy Report",
            original_url="https://ipcc.ch/report",
            canonical_url="https://ipcc.ch/report",
            publisher_domain="ipcc.ch",
            published_date="2024-03-01",
            retrieved_at=created_ts,
            snippet="Solar lifecycle emissions are lower than coal.",
            extracted_content="Extracted full page text confirming lower emissions.",
            excerpt="Extracted full page text confirming lower emissions.",
            extraction_status="extracted",
            provenance="web_retrieved",
            associated_claim_ids=["CLM-001"],
            relevance_score=0.92,
            url_verified=True,
        )
    ]
    if include_unassigned:
        sources.append(
            RetrievedEvidenceItem(
                evidence_id="WEB-UNASSIGNED",
                source_title="Sourdough Baking Guide",
                original_url="https://example.org/bread",
                canonical_url="https://example.org/bread",
                publisher_domain="example.org",
                retrieved_at=created_ts,
                snippet="Bread hydration affects crust.",
                excerpt="Bread hydration affects crust.",
                extraction_status="search_result_only",
                provenance="web_retrieved",
                associated_claim_ids=[],
                url_verified=False,
                limitations=["No reliable claim association found."],
            )
        )

    return DebateResponse(
        debate_id=debate_id,
        request_id=f"req-{debate_id}",
        original_question=question,
        overall_status=overall_status,  # type: ignore[arg-type]
        researcher_output=AgentResponse(
            agent_id="researcher-v1",
            agent_role="researcher",
            summary="Extracted claim.",
            claims=[
                ClaimItem(
                    claim_id="CLM-001",
                    claim_text="Solar produces lower lifecycle emissions than coal.",
                    claim_type="causal",
                )
            ],
            uncertainty=UncertaintyAssessment(level="medium"),
            status="completed",
            execution_metadata=_exec_meta(),
        ),
        challenger_output=ChallengerResponse(
            agent_id="challenger-v1",
            summary="Challenged scope.",
            reviewed_claim_ids=["CLM-001"],
            challenges=[
                ClaimChallenge(
                    challenge_id="CHG-001",
                    target_claim_id="CLM-001",
                    challenge_type="scope_limitation",
                    challenge_nature="plausible_counterargument",
                    challenge_text="Regional grid mixes vary.",
                    severity="low",
                )
            ],
            uncertainty=UncertaintyAssessment(level="medium"),
            status="completed",
            execution_metadata=_exec_meta(),
        ),
        auditor_output=EvidenceAuditResponse(
            agent_id="evidence-auditor-v1",
            summary="Audited matched evidence.",
            evidence_assessments=[
                EvidenceAssessment(
                    assessment_id="AUD-001",
                    claim_id="CLM-001",
                    evidence_id="WEB-001",
                    source_identifiable=True,
                    source_title="IPCC Energy Report",
                    url="https://ipcc.ch/report",
                    canonical_url="https://ipcc.ch/report",
                    publisher_domain="ipcc.ch",
                    published_date="2024-03-01",
                    retrieved_at=created_ts,
                    provenance="web_retrieved",
                    extraction_status="extracted",
                    retrieval_verified=True,
                    url_verified=True,
                    excerpt_available=True,
                    excerpt="Extracted full page text confirming lower emissions.",
                    verification_status="verified_support",
                    explanation="Directly supports claim.",
                    confidence=0.85,
                )
            ],
            audit_limitations=AuditLimitations(web_retrieval_enabled=True),
            uncertainty=UncertaintyAssessment(level="medium"),
            status="completed",
            execution_metadata=_exec_meta(),
        ),
        retrieval_result=RetrievalResult(
            provider="tavily",
            enabled=True,
            status="completed",
            queries_executed=[question],
            sources=sources,
            latency_ms=420.0,
        ),
        claims=[
            ClaimItem(
                claim_id="CLM-001",
                claim_text="Solar produces lower lifecycle emissions than coal.",
                claim_type="causal",
            )
        ],
        challenges=[
            ClaimChallenge(
                challenge_id="CHG-001",
                target_claim_id="CLM-001",
                challenge_type="scope_limitation",
                challenge_nature="plausible_counterargument",
                challenge_text="Regional grid mixes vary.",
                severity="low",
            )
        ],
        evidence_assessments=[
            EvidenceAssessment(
                assessment_id="AUD-001",
                claim_id="CLM-001",
                evidence_id="WEB-001",
                source_identifiable=True,
                source_title="IPCC Energy Report",
                url="https://ipcc.ch/report",
                canonical_url="https://ipcc.ch/report",
                publisher_domain="ipcc.ch",
                published_date="2024-03-01",
                retrieved_at=created_ts,
                provenance="web_retrieved",
                extraction_status="extracted",
                retrieval_verified=True,
                url_verified=True,
                excerpt_available=True,
                excerpt="Extracted full page text confirming lower emissions.",
                verification_status="verified_support",
                explanation="Directly supports claim.",
                confidence=0.85,
            )
        ],
        verdicts=[
            ClaimVerdict(
                claim_id="CLM-001",
                claim_text="Solar produces lower lifecycle emissions than coal.",
                verdict="accepted",
                rule_id="RULE-ACCEPT-SUPPORTED",
                explanation="1 supporting excerpt aligns with claim.",
                supporting_evidence_ids=["WEB-001"],
            )
        ],
        consensus_summary={"accepted": 1, "rejected": 0, "contested": 0, "unresolved": 0, "insufficient_evidence": 0},
        adversarial_mode_enabled=False,
        execution_timeline=[
            StageExecutionSummary(stage_name="researcher", status="completed", latency_ms=10.0, attempts=1),
            StageExecutionSummary(stage_name="consensus", status="completed", latency_ms=1.0, attempts=1),
        ],
        audit_trail=[
            DebateAuditEvent(
                event_id="EVT-001",
                debate_id=debate_id,
                stage_name="debate",
                event_type="debate_started",
                timestamp=created_ts,
                status="started",
                explanation="Debate started.",
            ),
            DebateAuditEvent(
                event_id="EVT-002",
                debate_id=debate_id,
                stage_name="debate",
                event_type="debate_completed",
                timestamp=created_ts,
                status=overall_status,
                explanation="Debate finished.",
            ),
        ],
        limitations=["Retrieval confirms availability only."],
        warnings=[],
    )


def test_init_db_is_idempotent_and_enables_foreign_keys() -> None:
    engine = get_engine()
    v1 = init_db(engine)
    v2 = init_db(engine)
    assert v1 == CURRENT_SCHEMA_VERSION
    assert v2 == CURRENT_SCHEMA_VERSION

    with Session(engine) as s:
        migrations = s.scalars(select(SchemaMigration)).all()
        assert len(migrations) == 1
        assert s.execute(text("PRAGMA foreign_keys")).scalar() == 1


def test_foreign_key_constraints_reject_orphan_claim() -> None:
    factory = get_session_factory()
    with factory() as s:
        s.add(
            ClaimRecord(
                debate_id="NONEXISTENT-DBT",
                claim_id="CLM-1",
                claim_text="Orphan",
                claim_type="factual",
                verification_status="unverified",
                final_status="unresolved",
                claim_json="{}",
            )
        )
        with pytest.raises(IntegrityError):
            s.commit()
        s.rollback()


def test_save_retrieve_and_preserve_unassigned_evidence_without_link() -> None:
    factory = get_session_factory()
    debate = _sample_debate()
    with factory() as s:
        save_debate(s, debate)

        # Verify normalized join table links ONLY WEB-001 (never WEB-UNASSIGNED!)
        links = s.scalars(select(ClaimEvidenceLink)).all()
        assert len(links) == 1

        ev_unassigned = s.scalar(
            select(EvidenceSourceRecord).where(
                EvidenceSourceRecord.evidence_id == "WEB-UNASSIGNED"
            )
        )
        assert ev_unassigned is not None
        assert ev_unassigned.is_unassigned is True

        # Reject silent overwrite of duplicate debate_id
        with pytest.raises(DuplicateDebateError):
            save_debate(s, debate)

        detail = get_debate_detail(s, debate.debate_id)
        assert detail.debate.debate_id == debate.debate_id
        assert detail.overall_verdict == "accepted"
        assert len(detail.debate.claims) == 1
        assert len(detail.debate.audit_trail) == 2


def test_transaction_rollback_leaves_no_partial_debate() -> None:
    factory = get_session_factory()
    debate = _sample_debate("DBT-rollback01")
    with factory() as s:
        with patch.object(s, "commit", side_effect=OperationalError("stmt", {}, Exception("disk locked"))):
            with pytest.raises(DatabaseError) as exc_info:
                save_debate(s, debate)
            assert exc_info.value.code == "database_write_error"

    with factory() as s:
        count = s.scalar(select(func.count()).select_from(DebateRecord))
        assert count == 0


def test_partial_and_failed_debates_persist_cleanly() -> None:
    factory = get_session_factory()
    failed = DebateResponse(
        debate_id="DBT-failed001",
        request_id="req-fail",
        original_question="Will this fail?",
        overall_status="failed",
        execution_timeline=[
            StageExecutionSummary(
                stage_name="researcher",
                status="failed",
                latency_ms=50.0,
                error_code="gemini_timeout",
                error_message="Timed out.",
            )
        ],
        audit_trail=[
            DebateAuditEvent(
                event_id="EVT-001",
                debate_id="DBT-failed001",
                stage_name="researcher",
                event_type="stage_failed",
                timestamp="2026-12-26T11:00:00+00:00",
                status="failed",
                explanation="Timed out.",
            )
        ],
    )
    with factory() as s:
        save_debate(s, failed)
        detail = get_debate_detail(s, "DBT-failed001")
        assert detail.overall_verdict == "failed"
        assert detail.debate.overall_status == "failed"


def test_pagination_sorting_and_history_endpoints_without_ai_calls() -> None:
    factory = get_session_factory()
    with factory() as s:
        save_debate(s, _sample_debate("DBT-page001", created_ts="2026-12-26T08:00:00+00:00", include_unassigned=False))
        save_debate(s, _sample_debate("DBT-page002", created_ts="2026-12-26T09:00:00+00:00"))
        save_debate(s, _sample_debate("DBT-page003", created_ts="2026-12-26T10:00:00+00:00", include_unassigned=False))

    limiter = SlidingWindowRateLimiter(max_requests=50, window_seconds=60)
    app.dependency_overrides[get_rate_limiter] = lambda: limiter
    try:
        with TestClient(app) as tc:
            # Newest first, paginated
            p1 = tc.get("/api/v1/debates?limit=2&offset=0&sort=newest")
            assert p1.status_code == 200
            d1 = p1.json()
            assert d1["total"] == 3
            assert d1["has_more"] is True
            assert [i["debate_id"] for i in d1["items"]] == ["DBT-page003", "DBT-page002"]

            # Oldest first
            p_old = tc.get("/api/v1/debates?limit=1&offset=0&sort=oldest")
            assert p_old.status_code == 200
            assert p_old.json()["items"][0]["debate_id"] == "DBT-page001"

            # Reopen full debate WITHOUT Gemini or Tavily
            with (
                patch("app.services.gemini_client.GeminiService.generate_structured_json") as mock_gem,
                patch("app.retrieval.tavily.TavilyRetrievalProvider.retrieve") as mock_tav,
            ):
                detail = tc.get("/api/v1/debates/DBT-page002")
                assert detail.status_code == 200
                assert detail.json()["debate"]["debate_id"] == "DBT-page002"
                assert mock_gem.call_count == 0
                assert mock_tav.call_count == 0

            # Sub-resource endpoints
            aud = tc.get("/api/v1/debates/DBT-page002/audit")
            assert aud.status_code == 200
            assert aud.json()["total"] == 2

            ev = tc.get("/api/v1/debates/DBT-page002/evidence")
            assert ev.status_code == 200
            assert ev.json()["total"] == 2
            assert ev.json()["unassigned_count"] == 1
            unassigned = next(i for i in ev.json()["items"] if i["evidence_id"] == "WEB-UNASSIGNED")
            assert unassigned["is_unassigned"] is True
            assert unassigned["associated_claim_ids"] == []

            clm = tc.get("/api/v1/debates/DBT-page002/claims")
            assert clm.status_code == 200
            assert clm.json()["items"][0]["assigned_evidence_ids"] == ["WEB-001"]

            # Unknown ID -> 404, invalid ID -> 422
            assert tc.get("/api/v1/debates/DBT-missing999").status_code == 404
            assert tc.get("/api/v1/debates/bad!id;drop").status_code == 422
    finally:
        app.dependency_overrides.clear()


def test_post_debate_persists_and_returns_500_on_db_write_failure() -> None:
    class _FakeOrch:
        def run_debate(self, **kwargs):
            return _sample_debate("DBT-api001")

    limiter = SlidingWindowRateLimiter(max_requests=20, window_seconds=60)
    app.dependency_overrides[get_rate_limiter] = lambda: limiter
    app.dependency_overrides[get_debate_orchestrator] = lambda: _FakeOrch()
    try:
        with TestClient(app) as tc:
            ok = tc.post("/api/v1/debate", json={"question": "Solar vs coal?"})
            assert ok.status_code == 200
            assert tc.get("/api/v1/debates/DBT-api001").status_code == 200

            # Simulate DB write failure — MUST return 500, never fake success
            with patch("app.api.v1.save_debate", side_effect=DatabaseError(code="database_write_error", safe_message="Failed to persist.", http_status=500)):
                fail = tc.post("/api/v1/debate", json={"question": "Solar vs coal?"})
                assert fail.status_code == 500
                assert fail.json()["error_code"] == "database_write_error"
    finally:
        app.dependency_overrides.clear()


def test_debate_history_search_and_filters_escape_wildcards() -> None:
    factory = get_session_factory()
    with factory() as s:
        save_debate(
            s,
            _sample_debate(
                "DBT-flt001",
                question="Does solar energy cut 50% of coal emissions?",
                overall_status="completed_with_limitations",
            ),
        )
        save_debate(
            s,
            _sample_debate(
                "DBT-flt002",
                question="Does aerobic exercise lower blood pressure?",
                overall_status="partial",
            ),
        )

    limiter = SlidingWindowRateLimiter(max_requests=50, window_seconds=60)
    app.dependency_overrides[get_rate_limiter] = lambda: limiter
    try:
        with TestClient(app) as tc:
            # Literal % must match only the question containing '%'
            pct = tc.get("/api/v1/debates?search=50%25")
            assert pct.status_code == 200
            assert pct.json()["total"] == 1
            assert pct.json()["items"][0]["debate_id"] == "DBT-flt001"

            # Filter by status
            st = tc.get("/api/v1/debates?status=partial")
            assert st.status_code == 200
            assert st.json()["total"] == 1
            assert st.json()["items"][0]["debate_id"] == "DBT-flt002"

            # Filter by verdict
            vd = tc.get("/api/v1/debates?verdict=accepted")
            assert vd.status_code == 200
            assert vd.json()["total"] == 2

            # Empty match
            none = tc.get("/api/v1/debates?search=quantum+bananas")
            assert none.status_code == 200
            assert none.json()["total"] == 0
    finally:
        app.dependency_overrides.clear()
