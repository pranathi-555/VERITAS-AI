"""Stage 2 versioned API routes (/api/v1)."""

from __future__ import annotations

from typing import Literal
import uuid

from fastapi import APIRouter, Depends, Path, Query, Request
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.agents.challenger import ChallengerAgent
from app.agents.evidence_auditor import EvidenceAuditorAgent
from app.agents.researcher import ResearcherAgent
from app.core.config import get_settings
from app.core.security import SlidingWindowRateLimiter
from app.db.repository import (
    DatabaseError,
    get_debate_audit,
    get_debate_claims,
    get_debate_detail,
    get_debate_evidence,
    list_debates,
    save_debate,
)
from app.db.session import get_db
from app.orchestration.debate import DebateOrchestrator
from app.retrieval.base import EvidenceRetrievalProvider
from app.retrieval.tavily import get_retrieval_provider
from app.schemas.agents import (
    AgentResponse,
    GeminiTestResponse,
    ResearchRequest,
    SafeErrorResponse,
)
from app.schemas.challenger import ChallengeRequest, ChallengerResponse
from app.schemas.debate import DebateRequest, DebateResponse
from app.schemas.evidence_auditor import AuditRequest, EvidenceAuditResponse
from app.schemas.history import (
    DebateAuditResponse,
    DebateClaimsResponse,
    DebateDetailResponse,
    DebateEvidenceResponse,
    DebateListResponse,
)
from app.schemas.retrieval import EvidenceSearchRequest, EvidenceSearchResponse
from app.services.gemini_client import (
    GeminiError,
    GeminiService,
    get_gemini_service,
)

router = APIRouter(prefix="/api/v1", tags=["Stage 2 - Gemini & Agents"])

_rate_limiter = SlidingWindowRateLimiter(
    max_requests=get_settings().rate_limit_rpm,
    window_seconds=60,
)


def get_rate_limiter() -> SlidingWindowRateLimiter:
    return _rate_limiter


def get_debate_orchestrator(
    service: GeminiService = Depends(get_gemini_service),
    retrieval_provider: EvidenceRetrievalProvider = Depends(get_retrieval_provider),
) -> DebateOrchestrator:
    return DebateOrchestrator(
        gemini_service=service,
        retrieval_provider=retrieval_provider,
    )


def _request_id_from(request: Request) -> str:
    return getattr(request.state, "request_id", None) or uuid.uuid4().hex


def _check_rate_limit(
    request: Request,
    limiter: SlidingWindowRateLimiter,
) -> JSONResponse | None:
    client_host = request.client.host if request.client else "unknown"
    allowed, retry_after = limiter.allow(client_host)
    if not allowed:
        req_id = _request_id_from(request)
        payload = SafeErrorResponse(
            error_code="rate_limit_exceeded",
            message="Too many requests. Please wait before retrying.",
            request_id=req_id,
            retryable=True,
        )
        return JSONResponse(
            status_code=429,
            content=payload.model_dump(),
            headers={"Retry-After": str(retry_after), "X-Request-ID": req_id},
        )
    return None


def _error_response(err: GeminiError, req_id: str) -> JSONResponse:
    payload = SafeErrorResponse(
        error_code=err.code,
        message=err.safe_message,
        request_id=req_id,
        retryable=err.retryable,
    )
    return JSONResponse(
        status_code=err.http_status,
        content=payload.model_dump(),
        headers={"X-Request-ID": req_id},
    )


@router.post(
    "/gemini/test",
    response_model=GeminiTestResponse,
    responses={
        422: {"model": SafeErrorResponse},
        429: {"model": SafeErrorResponse},
        502: {"model": SafeErrorResponse},
        503: {"model": SafeErrorResponse},
        504: {"model": SafeErrorResponse},
    },
    summary="Test live Google Gemini API connectivity",
)
def test_gemini_connectivity(
    request: Request,
    service: GeminiService = Depends(get_gemini_service),
    limiter: SlidingWindowRateLimiter = Depends(get_rate_limiter),
):
    """Execute a minimal real Gemini API request and return latency and status."""
    limited = _check_rate_limit(request, limiter)
    if limited is not None:
        return limited

    req_id = _request_id_from(request)
    try:
        ping, meta = service.test_connectivity(request_id=req_id)
    except GeminiError as err:
        return _error_response(err, req_id)

    return GeminiTestResponse(
        status=ping.status,
        reachable=True,
        model=meta.model,
        latency_ms=meta.latency_ms,
        attempts=meta.attempts,
        request_id=meta.request_id,
        message=f"Gemini API is reachable using model '{meta.model}'.",
    )


@router.post(
    "/agents/research",
    response_model=AgentResponse,
    responses={
        422: {"model": SafeErrorResponse},
        429: {"model": SafeErrorResponse},
        502: {"model": SafeErrorResponse},
        503: {"model": SafeErrorResponse},
        504: {"model": SafeErrorResponse},
    },
    summary="Run the Researcher Agent on a question",
)
def run_researcher_agent(
    body: ResearchRequest,
    request: Request,
    service: GeminiService = Depends(get_gemini_service),
    limiter: SlidingWindowRateLimiter = Depends(get_rate_limiter),
):
    """Decompose a question into structured atomic claims and evidence needs."""
    limited = _check_rate_limit(request, limiter)
    if limited is not None:
        return limited

    req_id = _request_id_from(request)
    agent = ResearcherAgent(gemini_service=service)
    try:
        return agent.research(body.question, request_id=req_id)
    except GeminiError as err:
        return _error_response(err, req_id)


@router.post(
    "/agents/challenge",
    response_model=ChallengerResponse,
    responses={
        422: {"model": SafeErrorResponse},
        429: {"model": SafeErrorResponse},
        502: {"model": SafeErrorResponse},
        503: {"model": SafeErrorResponse},
        504: {"model": SafeErrorResponse},
    },
    summary="Run the Challenger Agent on Researcher claims",
)
def run_challenger_agent(
    body: ChallengeRequest,
    request: Request,
    service: GeminiService = Depends(get_gemini_service),
    limiter: SlidingWindowRateLimiter = Depends(get_rate_limiter),
):
    """Independently critique Researcher claims for assumptions, flaws, and counterarguments."""
    limited = _check_rate_limit(request, limiter)
    if limited is not None:
        return limited

    req_id = _request_id_from(request)
    agent = ChallengerAgent(gemini_service=service)
    try:
        return agent.challenge(
            question=body.question,
            researcher_output=body.researcher_output,
            available_claim_ids=body.available_claim_ids,
            evidence_references=body.evidence_references,
            request_id=req_id,
        )
    except GeminiError as err:
        return _error_response(err, req_id)


@router.post(
    "/agents/audit",
    response_model=EvidenceAuditResponse,
    responses={
        422: {"model": SafeErrorResponse},
        429: {"model": SafeErrorResponse},
        502: {"model": SafeErrorResponse},
        503: {"model": SafeErrorResponse},
        504: {"model": SafeErrorResponse},
    },
    summary="Run the Evidence Auditor Agent on supplied evidence",
)
def run_evidence_auditor_agent(
    body: AuditRequest,
    request: Request,
    service: GeminiService = Depends(get_gemini_service),
    limiter: SlidingWindowRateLimiter = Depends(get_rate_limiter),
):
    """Evaluate supplied evidence references and excerpts against claims."""
    limited = _check_rate_limit(request, limiter)
    if limited is not None:
        return limited

    req_id = _request_id_from(request)
    agent = EvidenceAuditorAgent(gemini_service=service)
    try:
        return agent.audit(
            question=body.question,
            researcher_output=body.researcher_output,
            challenger_output=body.challenger_output,
            evidence_items=body.evidence_items,
            request_id=req_id,
        )
    except GeminiError as err:
        return _error_response(err, req_id)


def _db_error_response(err: DatabaseError, req_id: str) -> JSONResponse:
    payload = SafeErrorResponse(
        error_code=err.code,
        message=err.safe_message,
        request_id=req_id,
        retryable=False,
    )
    return JSONResponse(
        status_code=err.http_status,
        content=payload.model_dump(),
        headers={"X-Request-ID": req_id},
    )


_DEBATE_ID_PATTERN = r"^[A-Za-z0-9][A-Za-z0-9\-_]{2,63}$"


@router.post(
    "/debate",
    response_model=DebateResponse,
    responses={
        409: {"model": SafeErrorResponse},
        422: {"model": SafeErrorResponse},
        429: {"model": SafeErrorResponse},
        500: {"model": SafeErrorResponse},
    },
    summary="Run the full multi-agent debate and deterministic consensus workflow",
)
def run_debate(
    body: DebateRequest,
    request: Request,
    orchestrator: DebateOrchestrator = Depends(get_debate_orchestrator),
    limiter: SlidingWindowRateLimiter = Depends(get_rate_limiter),
    db: Session = Depends(get_db),
):
    """Execute Researcher -> [Retrieval] -> Challenger -> Auditor -> Consensus and persist atomically."""
    limited = _check_rate_limit(request, limiter)
    if limited is not None:
        return limited

    req_id = _request_id_from(request)
    result = orchestrator.run_debate(
        question=body.question,
        evidence_items=body.evidence_items,
        adversarial=body.adversarial,
        retrieval=body.retrieval,
        request_id=req_id,
    )
    try:
        save_debate(db, result, supplied_evidence=body.evidence_items)
    except DatabaseError as err:
        return _db_error_response(err, req_id)
    return result


@router.get(
    "/debates",
    response_model=DebateListResponse,
    responses={422: {"model": SafeErrorResponse}, 500: {"model": SafeErrorResponse}},
    summary="List persisted debate history (paginated)",
    tags=["Stage 8 - Debate History"],
)
def list_saved_debates(
    request: Request,
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    sort: Literal["newest", "oldest"] = Query(default="newest"),
    search: str | None = Query(default=None, max_length=200),
    status: Literal["completed", "completed_with_limitations", "partial", "failed"] | None = Query(default=None),
    verdict: Literal[
        "accepted",
        "rejected",
        "contested",
        "unresolved",
        "insufficient_evidence",
        "mixed",
        "no_claims",
        "failed",
    ] | None = Query(default=None),
    db: Session = Depends(get_db),
):
    req_id = _request_id_from(request)
    try:
        return list_debates(
            db,
            limit=limit,
            offset=offset,
            sort=sort,
            search=search,
            status=status,
            verdict=verdict,
        )
    except DatabaseError as err:
        return _db_error_response(err, req_id)


@router.get(
    "/debates/{debate_id}",
    response_model=DebateDetailResponse,
    responses={
        404: {"model": SafeErrorResponse},
        422: {"model": SafeErrorResponse},
        500: {"model": SafeErrorResponse},
    },
    summary="Retrieve a complete saved debate without calling Gemini or Tavily",
    tags=["Stage 8 - Debate History"],
)
def get_saved_debate(
    request: Request,
    debate_id: str = Path(..., pattern=_DEBATE_ID_PATTERN),
    db: Session = Depends(get_db),
):
    req_id = _request_id_from(request)
    try:
        return get_debate_detail(db, debate_id)
    except DatabaseError as err:
        return _db_error_response(err, req_id)


@router.get(
    "/debates/{debate_id}/audit",
    response_model=DebateAuditResponse,
    responses={404: {"model": SafeErrorResponse}, 500: {"model": SafeErrorResponse}},
    summary="Retrieve ordered audit trail for a saved debate",
    tags=["Stage 8 - Debate History"],
)
def get_saved_debate_audit(
    request: Request,
    debate_id: str = Path(..., pattern=_DEBATE_ID_PATTERN),
    db: Session = Depends(get_db),
):
    req_id = _request_id_from(request)
    try:
        return get_debate_audit(db, debate_id)
    except DatabaseError as err:
        return _db_error_response(err, req_id)


@router.get(
    "/debates/{debate_id}/evidence",
    response_model=DebateEvidenceResponse,
    responses={404: {"model": SafeErrorResponse}, 500: {"model": SafeErrorResponse}},
    summary="Retrieve evidence sources (including unassigned) for a saved debate",
    tags=["Stage 8 - Debate History"],
)
def get_saved_debate_evidence(
    request: Request,
    debate_id: str = Path(..., pattern=_DEBATE_ID_PATTERN),
    db: Session = Depends(get_db),
):
    req_id = _request_id_from(request)
    try:
        return get_debate_evidence(db, debate_id)
    except DatabaseError as err:
        return _db_error_response(err, req_id)


@router.get(
    "/debates/{debate_id}/claims",
    response_model=DebateClaimsResponse,
    responses={404: {"model": SafeErrorResponse}, 500: {"model": SafeErrorResponse}},
    summary="Retrieve claims and verdicts for a saved debate",
    tags=["Stage 8 - Debate History"],
)
def get_saved_debate_claims(
    request: Request,
    debate_id: str = Path(..., pattern=_DEBATE_ID_PATTERN),
    db: Session = Depends(get_db),
):
    req_id = _request_id_from(request)
    try:
        return get_debate_claims(db, debate_id)
    except DatabaseError as err:
        return _db_error_response(err, req_id)


@router.post(
    "/evidence/search",
    response_model=EvidenceSearchResponse,
    responses={
        422: {"model": SafeErrorResponse},
        429: {"model": SafeErrorResponse},
    },
    summary="Search and extract public web evidence via Tavily",
)
def search_web_evidence(
    body: EvidenceSearchRequest,
    request: Request,
    retrieval_provider: EvidenceRetrievalProvider = Depends(get_retrieval_provider),
    limiter: SlidingWindowRateLimiter = Depends(get_rate_limiter),
):
    """Retrieve deduplicated, sanitized web sources without fabricating citations."""
    limited = _check_rate_limit(request, limiter)
    if limited is not None:
        return limited

    req_id = _request_id_from(request)
    result = retrieval_provider.retrieve(
        queries=[body.query],
        max_results=body.max_results,
        extract_content=body.extract_content,
        search_depth=body.search_depth,
    )
    return EvidenceSearchResponse(
        request_id=req_id,
        query=body.query,
        retrieval_result=result,
    )
