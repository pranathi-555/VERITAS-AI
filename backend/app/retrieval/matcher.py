"""Deterministic keyword-overlap matcher associating retrieved sources with claims.

Critical invariants:
- NEVER assigns evidence to a claim simply because it is the top available claim.
- If no reliable lexical match exists (weak overlap, unrelated source, paraphrased
  vocabulary without shared terms, or ambiguous low-coverage tie), the source is
  returned with `associated_claim_ids = []` (unassigned / unmatched).
- All original evidence content and source metadata are preserved verbatim.
"""

from __future__ import annotations

import re

from app.schemas.agents import ClaimItem
from app.schemas.retrieval import RetrievedEvidenceItem

_STOP_WORDS = frozenset(
    {
        "the", "and", "for", "that", "this", "with", "from", "are", "was", "were",
        "have", "has", "had", "not", "but", "into", "over", "than", "then", "when",
        "what", "which", "who", "whom", "whose", "where", "while", "will", "would",
        "could", "should", "about", "after", "before", "their", "there", "these",
        "those", "they", "them", "its", "does", "did", "can", "may", "might", "also",
        "more", "most", "some", "such", "only", "other", "very", "used", "using",
        "compared", "claim", "synthetic", "test", "across", "under", "between",
    }
)

_TOKEN_RE = re.compile(r"[a-zA-Z0-9]{3,}")

UNASSIGNED_LIMITATION_NOTE = (
    "No reliable claim association found; preserved as unassigned evidence and "
    "excluded from claim-specific consensus verdicts."
)

_MIN_OVERLAP_STANDARD = 2
_MIN_COVERAGE_STANDARD = 0.25
_MIN_OVERLAP_SYNTHETIC = 2
_MIN_COVERAGE_SYNTHETIC = 0.40
_AMBIGUOUS_COVERAGE_CEILING = 0.50


def _tokenize(text: str) -> set[str]:
    return {
        tok.lower()
        for tok in _TOKEN_RE.findall(text or "")
        if tok.lower() not in _STOP_WORDS
    }


def _is_reliable_match(
    *,
    overlap: int,
    claim_token_count: int,
    is_synthetic: bool,
) -> tuple[bool, float]:
    """Return `(is_reliable, coverage_ratio)` for a candidate source-claim pair."""
    if claim_token_count <= 0 or overlap <= 0:
        return False, 0.0

    coverage = overlap / claim_token_count
    if is_synthetic:
        return overlap >= _MIN_OVERLAP_SYNTHETIC and coverage >= _MIN_COVERAGE_SYNTHETIC, coverage

    # Very short claims (1-2 domain tokens) require matching all of their tokens.
    if claim_token_count <= 2:
        return overlap == claim_token_count, coverage

    return overlap >= _MIN_OVERLAP_STANDARD and coverage >= _MIN_COVERAGE_STANDARD, coverage


def associate_evidence_with_claims(
    *,
    sources: list[RetrievedEvidenceItem],
    claims: list[ClaimItem],
    synthetic_claim_ids: set[str] | None = None,
) -> list[RetrievedEvidenceItem]:
    """Attach each retrieved web source to reliably matched claim ID(s).

    Returns sources in their original order with all metadata preserved.
    Unmatched or ambiguously tied low-coverage sources keep `associated_claim_ids=[]`
    and receive an explanatory limitation note.
    """
    if not sources:
        return []

    synth_ids = synthetic_claim_ids or set()
    claim_tokens = {c.claim_id: _tokenize(c.claim_text) for c in claims}

    updated: list[RetrievedEvidenceItem] = []
    for source in sources:
        src_tokens = _tokenize(
            f"{source.source_title} {source.snippet} {(source.extracted_content or '')[:1200]}"
        )
        matched: list[tuple[int, float, str]] = []
        for c in claims:
            c_toks = claim_tokens[c.claim_id]
            overlap = len(src_tokens & c_toks)
            reliable, coverage = _is_reliable_match(
                overlap=overlap,
                claim_token_count=len(c_toks),
                is_synthetic=c.claim_id in synth_ids,
            )
            if reliable:
                matched.append((overlap, coverage, c.claim_id))

        # Sort by strongest overlap, then highest coverage, then deterministic ID.
        matched.sort(key=lambda item: (-item[0], -item[1], item[2]))

        assoc_ids: list[str] = []
        limitations = list(source.limitations)
        if matched:
            top_overlap, top_coverage, _ = matched[0]
            top_ties = [
                item
                for item in matched
                if item[0] == top_overlap and abs(item[1] - top_coverage) < 1e-6
            ]
            # Ambiguous low-coverage tie across multiple claims: leave unassigned rather than guess.
            if len(top_ties) > 1 and top_coverage < _AMBIGUOUS_COVERAGE_CEILING:
                assoc_ids = []
                ambig_note = (
                    f"Ambiguous low-coverage match tied across {[t[2] for t in top_ties]}; "
                    "preserved as unassigned evidence and excluded from claim-specific consensus verdicts."
                )
                if ambig_note not in limitations:
                    limitations.append(ambig_note)
            else:
                assoc_ids = [cid for _, _, cid in matched[:3]]
        else:
            if UNASSIGNED_LIMITATION_NOTE not in limitations:
                limitations.append(UNASSIGNED_LIMITATION_NOTE)

        updated.append(
            source.model_copy(
                update={
                    "associated_claim_ids": assoc_ids,
                    "limitations": limitations,
                }
            )
        )

    return updated
