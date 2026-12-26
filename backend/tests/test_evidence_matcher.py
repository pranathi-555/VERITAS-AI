"""Tests for strict evidence-to-claim matching and unmatched evidence isolation."""

from __future__ import annotations

from datetime import datetime, timezone

from pydantic import SecretStr

from app.agents.evidence_auditor import EvidenceAuditorAgent
from app.consensus.engine import evaluate_consensus
from app.core.config import DEFAULT_GEMINI_MODEL, Settings
from app.orchestration.debate import DebateOrchestrator
from app.retrieval.matcher import UNASSIGNED_LIMITATION_NOTE, associate_evidence_with_claims
from app.schemas.agents import (
    AgentResponse,
    ClaimItem,
    ExecutionMetadata,
    UncertaintyAssessment,
)
from app.schemas.challenger import ChallengerResponse, ClaimChallenge
from app.schemas.debate import AdversarialConfig
from app.schemas.evidence_auditor import (
    EvidenceAssessmentDraft,
    EvidenceAuditorDraftOutput,
    EvidenceInputItem,
)
from app.schemas.retrieval import RetrievalConfig, RetrievalResult, RetrievedEvidenceItem
from app.services.gemini_client import CallMetadata, GeminiService


def _make_source(
    ev_id: str,
    title: str,
    snippet: str,
    *,
    extracted: str | None = None,
) -> RetrievedEvidenceItem:
    return RetrievedEvidenceItem(
        evidence_id=ev_id,
        source_title=title,
        original_url=f"https://example.org/{ev_id.lower()}?utm_source=test",
        canonical_url=f"https://example.org/{ev_id.lower()}",
        publisher_domain="example.org",
        published_date="2025-05-01",
        retrieved_at=datetime.now(timezone.utc).isoformat(),
        snippet=snippet,
        extracted_content=extracted,
        excerpt=extracted or snippet,
        extraction_status="extracted" if extracted else "search_result_only",
        provenance="web_retrieved",
        url_verified=extracted is not None,
    )


def _exec_meta(req_id: str = "req-m1") -> ExecutionMetadata:
    return ExecutionMetadata(
        request_id=req_id,
        model=DEFAULT_GEMINI_MODEL,
        latency_ms=10.0,
        attempts=1,
        timestamp=datetime.now(timezone.utc).isoformat(),
        external_retrieval_used=False,
    )


def test_unrelated_source_stays_unassigned_and_preserves_metadata() -> None:
    claims = [
        ClaimItem(
            claim_id="CLM-001",
            claim_text="Solar photovoltaic panels reduce lifecycle carbon emissions compared with coal.",
            claim_type="causal",
        )
    ]
    unrelated = _make_source(
        "WEB-UNREL",
        "Artisan Sourdough Baking Guide",
        "Fermentation temperature and hydration ratio affect bread crust texture.",
        extracted="Flour, water, salt, and wild yeast create airy sourdough crumb.",
    )

    result = associate_evidence_with_claims(sources=[unrelated], claims=claims)
    assert len(result) == 1
    out = result[0]
    assert out.associated_claim_ids == []
    # Original evidence and metadata preserved verbatim
    assert out.evidence_id == "WEB-UNREL"
    assert out.source_title == unrelated.source_title
    assert out.original_url == unrelated.original_url
    assert out.canonical_url == unrelated.canonical_url
    assert out.publisher_domain == "example.org"
    assert out.published_date == "2025-05-01"
    assert out.excerpt == unrelated.extracted_content
    assert UNASSIGNED_LIMITATION_NOTE in out.limitations


def test_weak_single_token_overlap_does_not_assign_to_top_claim() -> None:
    claims = [
        ClaimItem(
            claim_id="CLM-001",
            claim_text="Electric vehicles lower urban tailpipe emissions during daily commuting.",
            claim_type="causal",
        )
    ]
    weak = _make_source(
        "WEB-WEAK",
        "Urban Planning Report",
        "City parks improve pedestrian access across dense neighborhoods.",
    )
    out = associate_evidence_with_claims(sources=[weak], claims=claims)[0]
    assert out.associated_claim_ids == []


def test_ambiguous_low_coverage_tie_remains_unassigned() -> None:
    claims = [
        ClaimItem(
            claim_id="CLM-001",
            claim_text="Solar panels cut greenhouse gas emissions.",
            claim_type="causal",
        ),
        ClaimItem(
            claim_id="CLM-002",
            claim_text="Wind turbines cut greenhouse gas emissions.",
            claim_type="causal",
        ),
    ]
    # 2 overlapping tokens out of 6 each -> coverage 0.333 (passes 0.25 floor, < 0.50 tie ceiling).
    ambiguous = _make_source(
        "WEB-AMBIG",
        "Policy Brief",
        "Recent policy discusses greenhouse gas rules globally.",
    )
    out = associate_evidence_with_claims(sources=[ambiguous], claims=claims)[0]
    assert out.associated_claim_ids == []
    assert any("Ambiguous low-coverage match" in lim for lim in out.limitations)


def test_paraphrased_claim_without_shared_terms_remains_unassigned() -> None:
    # Honest limitation of lexical matching: disjoint synonyms must NOT guess CLM-001.
    claims = [
        ClaimItem(
            claim_id="CLM-001",
            claim_text="Regular aerobic workouts decrease resting arterial tension.",
            claim_type="causal",
        )
    ]
    paraphrased = _make_source(
        "WEB-PARA",
        "Cardiology Study",
        "Daily jogging and cycling reliably lower blood pressure in adults.",
    )
    out = associate_evidence_with_claims(sources=[paraphrased], claims=claims)[0]
    assert out.associated_claim_ids == []
    assert UNASSIGNED_LIMITATION_NOTE in out.limitations


def test_synthetic_adversarial_claim_ignores_weak_overlap_and_unrelated_sources() -> None:
    claims = [
        ClaimItem(
            claim_id="CLM-001",
            claim_text="Nitrogen is the most abundant gas in Earth's atmosphere.",
            claim_type="factual",
        ),
        ClaimItem(
            claim_id="SYNTH-ADV-001",
            claim_text="SYNTHETIC TEST CLAIM: The Earth has three naturally occurring moons in stable orbit.",
            claim_type="hypothesis",
        ),
    ]
    # Shares only "earth" with the synthetic claim (< 2 tokens, < 40% coverage).
    source = _make_source(
        "WEB-ATM",
        "Atmospheric Composition",
        "Nitrogen makes up about 78 percent of Earth's atmosphere gas mixture.",
        extracted="Dry air on Earth consists primarily of nitrogen gas and oxygen.",
    )
    out = associate_evidence_with_claims(
        sources=[source],
        claims=claims,
        synthetic_claim_ids={"SYNTH-ADV-001"},
    )[0]
    assert "CLM-001" in out.associated_claim_ids
    assert "SYNTH-ADV-001" not in out.associated_claim_ids


def test_unmatched_web_evidence_cannot_influence_auditor_or_consensus_verdict() -> None:
    class _MisbehavingAuditorGemini(GeminiService):
        def __init__(self):
            super().__init__(settings=Settings(gemini_api_key=SecretStr("stub-key-123456")))

        def generate_structured_json(self, **kwargs):
            # Model improperly tries to mark the unassigned source as supporting CLM-001!
            draft = EvidenceAuditorDraftOutput(
                summary="Improperly attached unassigned web source.",
                evidence_assessments=[
                    EvidenceAssessmentDraft(
                        claim_id="CLM-001",
                        evidence_id="WEB-UNASSIGNED",
                        verification_status="verified_support",
                        explanation="Should be blocked by Auditor guardrail.",
                    )
                ],
            )
            return draft, CallMetadata(
                request_id="req-aud",
                model=DEFAULT_GEMINI_MODEL,
                latency_ms=10.0,
                attempts=1,
                timestamp=datetime.now(timezone.utc).isoformat(),
            )

    researcher = AgentResponse(
        agent_id="researcher-v1",
        agent_role="researcher",
        summary="Claim extracted.",
        claims=[
            ClaimItem(
                claim_id="CLM-001",
                claim_text="Solar photovoltaic panels reduce lifecycle carbon emissions compared with coal.",
                claim_type="causal",
            )
        ],
        uncertainty=UncertaintyAssessment(level="high"),
        status="insufficient_evidence",
        execution_metadata=_exec_meta(),
    )
    challenger = ChallengerResponse(
        agent_id="challenger-v1",
        summary="Material challenge raised.",
        reviewed_claim_ids=["CLM-001"],
        challenges=[
            ClaimChallenge(
                challenge_id="CHG-001",
                target_claim_id="CLM-001",
                challenge_type="missing_evidence",
                challenge_nature="missing_evidence",
                challenge_text="Needs comparative LCA dataset.",
                severity="medium",
            )
        ],
        uncertainty=UncertaintyAssessment(level="medium"),
        status="completed",
        execution_metadata=_exec_meta(),
    )
    unassigned_ev = EvidenceInputItem(
        evidence_id="WEB-UNASSIGNED",
        associated_claim_ids=[],
        source_title="Artisan Sourdough Baking Guide",
        url="https://example.org/sourdough",
        excerpt="Fermentation temperature affects crust texture.",
        externally_retrieved=True,
        provenance="web_retrieved",
        extraction_status="extracted",
        retrieval_verified=True,
    )

    auditor = EvidenceAuditorAgent(gemini_service=_MisbehavingAuditorGemini())
    audit_res = auditor.audit(
        question="Solar vs coal?",
        researcher_output=researcher,
        challenger_output=challenger,
        evidence_items=[unassigned_ev],
    )
    assert audit_res.evidence_assessments == []
    assert any("unassigned web source" in n for n in audit_res.execution_metadata.guardrail_notes)

    consensus = evaluate_consensus(
        researcher_output=researcher,
        challenger_output=challenger,
        auditor_output=audit_res,
    )
    verdict = consensus.verdicts[0]
    assert verdict.verdict == "insufficient_evidence"
    assert verdict.supporting_evidence_ids == []
    assert verdict.unverified_evidence_ids == []


def test_orchestrator_preserves_unmatched_source_and_excludes_from_challenger() -> None:
    unrelated = _make_source(
        "WEB-BAKERY",
        "Sourdough Baking Guide",
        "Bread hydration and starter feeding schedule.",
        extracted="Bake at 450F in a preheated Dutch oven.",
    )
    seen_challenger_refs: list[str] = []

    class _R:
        def research(self, question, *, request_id=None):
            return AgentResponse(
                agent_id="researcher-v1",
                agent_role="researcher",
                summary="One claim.",
                claims=[
                    ClaimItem(
                        claim_id="CLM-001",
                        claim_text="Solar energy reduces greenhouse gas emissions compared with coal.",
                        claim_type="causal",
                    )
                ],
                uncertainty=UncertaintyAssessment(level="high"),
                status="insufficient_evidence",
                execution_metadata=_exec_meta(request_id or "req-1"),
            )

    class _C:
        def challenge(self, *, question, researcher_output, evidence_references=None, request_id=None):
            seen_challenger_refs.extend(e.evidence_id for e in (evidence_references or []))
            return ChallengerResponse(
                agent_id="challenger-v1",
                summary="Done.",
                reviewed_claim_ids=["CLM-001"],
                challenges=[],
                uncertainty=UncertaintyAssessment(level="medium"),
                status="completed",
                execution_metadata=_exec_meta(request_id or "req-1"),
            )

    class _Prov:
        provider_name = "tavily"
        configured = True

        def retrieve(self, **kwargs):
            return RetrievalResult(status="completed", queries_executed=["q"], sources=[unrelated])

    class _StubGem(GeminiService):
        def __init__(self):
            super().__init__(settings=Settings(gemini_api_key=SecretStr("stub-key-123456")))

        def generate_structured_json(self, **kwargs):
            return EvidenceAuditorDraftOutput(summary="No matching evidence."), CallMetadata(
                request_id="req-1",
                model=DEFAULT_GEMINI_MODEL,
                latency_ms=5.0,
                attempts=1,
                timestamp=datetime.now(timezone.utc).isoformat(),
            )

    orch = DebateOrchestrator(
        researcher_agent=_R(),
        challenger_agent=_C(),
        auditor_agent=EvidenceAuditorAgent(gemini_service=_StubGem()),
        retrieval_provider=_Prov(),
    )
    res = orch.run_debate(
        question="Solar vs coal?",
        adversarial=AdversarialConfig(enabled=False),
        retrieval=RetrievalConfig(enabled=True),
    )
    # Preserved in retrieval_result.sources with empty associated_claim_ids
    assert res.retrieval_result is not None
    assert len(res.retrieval_result.sources) == 1
    assert res.retrieval_result.sources[0].evidence_id == "WEB-BAKERY"
    assert res.retrieval_result.sources[0].associated_claim_ids == []
    # Excluded from Challenger claim-level references and verdicts
    assert seen_challenger_refs == []
    assert res.evidence_assessments == []
    assert res.consensus_summary["insufficient_evidence"] == 1
    assert any("unassigned" in w.lower() for w in res.warnings)
