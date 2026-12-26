"""VERITAS AI FastAPI application entrypoint.

Stage 1 endpoints (preserved):
- GET /       -> Service metadata
- GET /health -> Health status (safe, no secrets, never calls Gemini)
- GET /docs   -> Interactive Swagger UI documentation (built into FastAPI)

Stage 2 endpoints:
- POST /api/v1/gemini/test     -> Minimal live Gemini connectivity check
- POST /api/v1/agents/research -> Researcher Agent structured claim extraction

Stage 3 endpoints:
- POST /api/v1/agents/challenge -> Challenger Agent independent critique
- POST /api/v1/agents/audit     -> Evidence Auditor Agent excerpt/source audit

Stage 4 endpoint:
- POST /api/v1/debate           -> Sequential debate orchestration + deterministic consensus

Stage 7 endpoint:
- POST /api/v1/evidence/search  -> Tavily web evidence search and safe content extraction

Stage 8 endpoints (SQLite persistence):
- GET /api/v1/debates                       -> Paginated debate history
- GET /api/v1/debates/{debate_id}           -> Complete saved debate
- GET /api/v1/debates/{debate_id}/audit     -> Ordered audit trail
- GET /api/v1/debates/{debate_id}/evidence  -> Evidence including unassigned sources
- GET /api/v1/debates/{debate_id}/claims    -> Claims with verdicts and links
"""

from contextlib import asynccontextmanager
from datetime import datetime, timezone
import re
import uuid

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.v1 import router as v1_router
from app.core.config import get_settings
from app.db.migrations import init_db
from app.db.session import get_engine
from app.schemas.agents import SafeErrorResponse
from app.schemas.system import HealthResponse, RootResponse

settings = get_settings()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Initialize SQLite schema migrations cleanly on startup."""
    init_db(get_engine())
    yield


app = FastAPI(
    title=settings.app_name,
    description=(
        "Adversarial Multi-Agent Intelligence and Evidence Verification System "
        "(PS 02 – Multi-Agent Debate & Consensus)."
    ),
    version=settings.app_version,
    docs_url="/docs",
    redoc_url="/redoc",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


_MAX_REQUEST_ID_LENGTH = 128
_SAFE_REQUEST_ID_RE = re.compile(r"^[A-Za-z0-9._:\-]+$")


def normalize_request_id(raw_value: str | None) -> str:
    """Accept safe client X-Request-ID values capped at 128 chars, else generate UUID hex."""
    if not raw_value:
        return uuid.uuid4().hex
    cleaned = raw_value.strip()
    if not cleaned:
        return uuid.uuid4().hex
    if len(cleaned) > _MAX_REQUEST_ID_LENGTH:
        cleaned = cleaned[:_MAX_REQUEST_ID_LENGTH]
    if not _SAFE_REQUEST_ID_RE.match(cleaned):
        return uuid.uuid4().hex
    return cleaned


@app.middleware("http")
async def attach_request_id(request: Request, call_next):
    """Attach a bounded, safe X-Request-ID header to every request/response."""
    req_id = normalize_request_id(request.headers.get("X-Request-ID"))
    request.state.request_id = req_id
    response = await call_next(request)
    response.headers["X-Request-ID"] = req_id
    return response


@app.exception_handler(Exception)
async def safe_unhandled_exception_handler(request: Request, exc: Exception):
    """Prevent stack traces or internal secrets from leaking to API clients."""
    req_id = getattr(request.state, "request_id", None) or uuid.uuid4().hex
    payload = SafeErrorResponse(
        error_code="internal_server_error",
        message="An unexpected internal error occurred.",
        request_id=req_id,
        retryable=False,
    )
    return JSONResponse(
        status_code=500,
        content=payload.model_dump(),
        headers={"X-Request-ID": req_id},
    )


app.include_router(v1_router)


@app.get("/", response_model=RootResponse, tags=["System"])
def read_root() -> RootResponse:
    """Return basic service information and links to key endpoints."""
    return RootResponse(
        service=settings.app_name,
        tagline="Adversarial Multi-Agent Intelligence and Evidence Verification System",
        version=settings.app_version,
        status="online",
        docs_url="/docs",
        health_url="/health",
    )


@app.get("/health", response_model=HealthResponse, tags=["System"])
def health_check() -> HealthResponse:
    """Return backend health and safe configuration readiness status."""
    current = get_settings()
    return HealthResponse(
        status="healthy",
        service=current.app_name,
        version=current.app_version,
        environment=current.app_env,
        timestamp=datetime.now(timezone.utc).isoformat(),
        gemini_configured=current.gemini_configured,
        gemini_model=current.gemini_model,
        tavily_configured=current.tavily_configured,
    )
