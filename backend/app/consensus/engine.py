"""Deterministic Python consensus engine (Stage 4).

Evaluates every claim using explicit, repeatable Python rules — never an LLM
call and never majority voting. Missing evidence is never equated with
falsehood, a plausible counterargument is never equated with a verified
contradiction, and a failed agent is never treated as agreeing with another.
"""

from __future__ import annotations

from collections import defaultdict

from app.agents.helpers import find_duplicate_ids
from app.schemas.agents import AgentResponse, ClaimItem
from app.schemas.challenger import ChallengerResponse, ClaimChallenge
from app.schemas.debate import ClaimVerdict, ConsensusResult, VerdictStatus
from app.schemas.evidence_auditor import EvidenceAssessment, EvidenceAuditResponse

_VERDICT_KEYS: tuple[VerdictStatus, ...] = (
    "accepted",
    "rejected",
    "contested",
    "unresolved",
    "insufficient_evidence",
)

_MATERIAL_CHALLENGE_TYPES = frozenset(
    {
        "logical_inconsistency",
        "contradictory_evidence",
        "potential_factual_error",
    }
)


def _evaluate_single_claim(
    *,
    claim: ClaimItem,
    is_synthetic: bool,
    challenges: list[ClaimChallenge],
    assessments: list[EvidenceAssessment],
    challenger_succeeded: bool,
    auditor_succeeded: bool,
) -> ClaimVerdict:
    """Apply deterministic precedence rules to produce one claim verdict."""
    supporting_ids: list[str] = []
    contradicting_ids: list[str] = []
    partial_ids: list[str] = []
    unverified_ids: list[str] = []
    irrelevant_ids: list[str] = []
    limitations: list[str] = []

    if auditor_succeeded:
        for a in assessments:
            if not a.url_verified and a.url:
                limitations.append(
                    "Independent source/URL verification was not performed."
                )
            if (
                a.verification_status == "verified_support"
                and a.source_identifiable
                and a.excerpt_available
            ):
                supporting_ids.append(a.evidence_id)
            elif (
                a.verification_status == "contradicts_claim"
                and a.source_identifiable
                and a.excerpt_available
            ):
                contradicting_ids.append(a.evidence_id)
            elif (
                a.verification_status == "partial_support"
                and a.source_identifiable
                and a.excerpt_available
            ):
                partial_ids.append(a.evidence_id)
            elif a.verification_status == "irrelevant":
                irrelevant_ids.append(a.evidence_id)
            elif a.verification_status in (
                "unverified_source",
                "verified_support",
                "contradicts_claim",
                "partial_support",
            ):
                # Support/contradiction lacking identifiable source or excerpt cannot verify.
                unverified_ids.append(a.evidence_id)
            else:
                # insufficient_evidence or not_assessable
                unverified_ids.append(a.evidence_id)

    high_challenges = [c for c in challenges if c.severity == "high"]
    material_challenges = [
        c
        for c in challenges
        if c.severity in ("medium", "high") or c.challenge_type in _MATERIAL_CHALLENGE_TYPES
    ]
    verified_contradiction_challenge = any(
        (c.challenge_nature == "verified_contradiction" or c.is_refutation)
        and any(ref_id in contradicting_ids for ca in c.counterarguments for ref_id in ca.referenced_evidence_ids)
        for c in challenges
    )

    if not challenger_succeeded:
        limitations.append("Challenger stage did not complete; adversarial critique is incomplete.")
    if not auditor_succeeded:
        limitations.append("Evidence Auditor stage did not complete; evidence verification is unavailable.")
    if is_synthetic:
        limitations.append("Claim is a synthetic adversarial test claim, not extracted from the original question.")

    # Deterministic precedence table (first matching rule wins):
    if not auditor_succeeded:
        verdict: VerdictStatus = "unresolved"
        rule_id = "RULE-UNRESOLVED-AUDITOR-FAILED"
        explanation = (
            "Evidence Auditor did not complete successfully; a failed agent cannot "
            "be treated as verification or agreement, so the claim remains unresolved."
        )
    elif supporting_ids and contradicting_ids:
        verdict = "contested"
        rule_id = "RULE-CONTESTED-CONFLICTING-EVIDENCE"
        explanation = (
            f"Both supporting ({len(supporting_ids)}) and contradicting "
            f"({len(contradicting_ids)}) excerpt(s) were found; the claim is contested."
        )
    elif contradicting_ids and not supporting_ids:
        verdict = "rejected"
        rule_id = "RULE-REJECT-CONTRADICTED"
        explanation = (
            f"{len(contradicting_ids)} identifiable excerpt(s) directly contradict "
            "this claim with no contradicting support; rejected within the scope of supplied evidence."
        )
    elif supporting_ids and high_challenges and challenger_succeeded:
        verdict = "contested"
        rule_id = "RULE-CONTESTED-CHALLENGE-VS-SUPPORT"
        explanation = (
            f"Claim has {len(supporting_ids)} supporting excerpt(s) but also faces "
            f"{len(high_challenges)} high-severity challenge(s); marked contested pending further review."
        )
    elif supporting_ids and not challenger_succeeded:
        verdict = "unresolved"
        rule_id = "RULE-UNRESOLVED-CHALLENGER-FAILED-WITH-SUPPORT"
        explanation = (
            f"Claim has {len(supporting_ids)} supporting excerpt(s), but the Challenger "
            "agent failed; it cannot be accepted without adversarial critique."
        )
    elif supporting_ids:
        verdict = "accepted"
        rule_id = "RULE-ACCEPT-SUPPORTED"
        explanation = (
            f"{len(supporting_ids)} identifiable supporting excerpt(s) align with this claim "
            "with no contradicting evidence or unresolved high-severity challenge."
        )
    elif partial_ids:
        verdict = "unresolved"
        rule_id = "RULE-UNRESOLVED-PARTIAL-EVIDENCE"
        explanation = (
            f"Only partial supporting excerpt(s) ({len(partial_ids)}) were provided; "
            "evidence is insufficient to definitively accept or reject the claim."
        )
    elif unverified_ids and material_challenges:
        verdict = "unresolved"
        rule_id = "RULE-UNRESOLVED-MATERIAL-CHALLENGE"
        explanation = (
            "No verifiable excerpt supports or refutes this claim, and material "
            f"challenge(s) ({len(material_challenges)}) remain unanswered."
        )
    elif not supporting_ids and not contradicting_ids and not partial_ids:
        verdict = "insufficient_evidence"
        rule_id = "RULE-INSUFFICIENT-NO-EVIDENCE"
        if challenges:
            explanation = (
                "No adequate supporting or contradicting evidence was supplied. "
                "Challenger disagreement alone is not proof that the claim is false."
            )
        elif irrelevant_ids:
            explanation = (
                f"Only irrelevant evidence ({len(irrelevant_ids)}) was supplied; "
                "missing relevant evidence is not proof that the claim is false."
            )
        elif unverified_ids:
            explanation = (
                f"Only unverified or excerptless source(s) ({len(unverified_ids)}) were "
                "supplied; unverified references cannot establish truth or falsehood."
            )
        else:
            explanation = (
                "No evidence was supplied for this claim; missing evidence is not "
                "proof that the claim is false."
            )
    else:  # pragma: no cover - defensive fallback
        verdict = "unresolved"
        rule_id = "RULE-UNRESOLVED-FALLBACK"
        explanation = "Available information is insufficient to settle this claim."

    return ClaimVerdict(
        claim_id=claim.claim_id,
        claim_text=claim.claim_text,
        is_synthetic=is_synthetic,
        verdict=verdict,
        rule_id=rule_id,
        explanation=explanation,
        supporting_evidence_ids=sorted(set(supporting_ids)),
        contradicting_evidence_ids=sorted(set(contradicting_ids)),
        partial_evidence_ids=sorted(set(partial_ids)),
        unverified_evidence_ids=sorted(set(unverified_ids)),
        irrelevant_evidence_ids=sorted(set(irrelevant_ids)),
        challenge_count=len(challenges),
        high_severity_challenges=len(high_challenges),
        verified_contradiction_challenge=verified_contradiction_challenge,
        limitations=sorted(set(limitations)),
    )


def evaluate_consensus(
    *,
    researcher_output: AgentResponse | None,
    challenger_output: ChallengerResponse | None,
    auditor_output: EvidenceAuditResponse | None,
    challenger_succeeded: bool | None = None,
    auditor_succeeded: bool | None = None,
    synthetic_claim_ids: set[str] | None = None,
) -> ConsensusResult:
    """Compute deterministic claim-level verdicts from completed agent outputs.

    Raises `ValueError` if duplicate claim IDs exist in `researcher_output.claims`.
    """
    summary: dict[str, int] = {k: 0 for k in _VERDICT_KEYS}
    limitations: list[str] = [
        "Independent web/source verification is unavailable; assessments rely on caller-supplied excerpts.",
        "Model confidence scores are uncalibrated heuristics and are not used as consensus votes.",
    ]

    if researcher_output is None:
        limitations.append("Researcher stage did not complete; no claims available for consensus.")
        return ConsensusResult(
            verdicts=[],
            summary=summary,
            flagged_unknown_claim_ids=[],
            limitations=limitations,
        )

    dup_claims = find_duplicate_ids(c.claim_id for c in researcher_output.claims)
    if dup_claims:
        raise ValueError(f"Duplicate claim_id(s) in researcher_output: {dup_claims}")

    c_ok = (challenger_output is not None) if challenger_succeeded is None else challenger_succeeded
    a_ok = (auditor_output is not None) if auditor_succeeded is None else auditor_succeeded
    synthetic_ids = synthetic_claim_ids or set()

    known_claim_ids = {c.claim_id for c in researcher_output.claims}
    unknown_ids: set[str] = set()

    challenges_by_claim: dict[str, list[ClaimChallenge]] = defaultdict(list)
    if challenger_output is not None and c_ok:
        for ch in challenger_output.challenges:
            if ch.target_claim_id in known_claim_ids:
                challenges_by_claim[ch.target_claim_id].append(ch)
            else:
                unknown_ids.add(ch.target_claim_id)

    assessments_by_claim: dict[str, list[EvidenceAssessment]] = defaultdict(list)
    if auditor_output is not None and a_ok:
        for item in auditor_output.evidence_assessments:
            if item.claim_id in known_claim_ids:
                assessments_by_claim[item.claim_id].append(item)
            else:
                unknown_ids.add(item.claim_id)

    verdicts: list[ClaimVerdict] = []
    for claim in researcher_output.claims:
        verdict = _evaluate_single_claim(
            claim=claim,
            is_synthetic=claim.claim_id in synthetic_ids,
            challenges=challenges_by_claim.get(claim.claim_id, []),
            assessments=assessments_by_claim.get(claim.claim_id, []),
            challenger_succeeded=c_ok,
            auditor_succeeded=a_ok,
        )
        verdicts.append(verdict)
        summary[verdict.verdict] += 1

    if unknown_ids:
        limitations.append(
            f"Ignored unknown claim ID(s) not present in Researcher output: {sorted(unknown_ids)}."
        )

    return ConsensusResult(
        verdicts=verdicts,
        summary=summary,
        flagged_unknown_claim_ids=sorted(unknown_ids),
        limitations=limitations,
    )
