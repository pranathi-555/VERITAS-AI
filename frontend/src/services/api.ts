import type {
  ClaimVerdict,
  DebateAuditEvent,
  DebateDetailResponse,
  DebateListResponse,
  DebateRequest,
  DebateResponse,
  EvidenceAssessment,
  EvidenceSearchRequest,
  EvidenceSearchResponse,
  HealthResponse,
  RetrievalResult,
  RetrievedEvidenceItem,
} from '../types/api';

const DEFAULT_API_BASE_URL = 'http://localhost:8010';
const DEFAULT_DEBATE_TIMEOUT_MS = 90_000;
const COLD_START_TIMEOUT_MS = 60_000;

export function getApiBaseUrl(): string {
  const configured = import.meta.env.VITE_API_BASE_URL as string | undefined;
  return (configured && configured.trim() ? configured.trim() : DEFAULT_API_BASE_URL).replace(/\/+$/, '');
}

export class ApiError extends Error {
  public readonly status: number | null;
  public readonly code: string;
  public readonly retryable: boolean;
  public readonly requestId?: string;

  constructor(options: {
    message: string;
    status?: number | null;
    code?: string;
    retryable?: boolean;
    requestId?: string;
  }) {
    super(options.message);
    this.name = 'ApiError';
    this.status = options.status ?? null;
    this.code = options.code ?? 'api_error';
    this.retryable = options.retryable ?? false;
    this.requestId = options.requestId;
  }
}

function formatValidationDetails(detail: unknown): string | null {
  if (typeof detail === 'string') return detail;
  if (Array.isArray(detail)) {
    const messages = detail
      .map((item) => {
        if (typeof item === 'object' && item !== null && 'msg' in item) {
          const loc = Array.isArray((item as { loc?: unknown }).loc)
            ? (item as { loc: unknown[] }).loc.filter((p) => p !== 'body').join('.')
            : '';
          const msg = String((item as { msg: unknown }).msg);
          return loc ? `${loc}: ${msg}` : msg;
        }
        return null;
      })
      .filter((m): m is string => Boolean(m));
    if (messages.length > 0) return messages.join(' · ');
  }
  return null;
}

async function parseErrorResponse(response: Response): Promise<ApiError> {
  const requestId = response.headers.get('X-Request-ID') ?? undefined;
  let body: Record<string, unknown> | null = null;
  try {
    const parsed: unknown = await response.json();
    if (parsed && typeof parsed === 'object') {
      body = parsed as Record<string, unknown>;
    }
  } catch {
    body = null;
  }

  const serverMessage =
    (body && typeof body.message === 'string' && body.message) ||
    (body && formatValidationDetails(body.detail)) ||
    null;

  const code =
    (body && typeof body.error_code === 'string' && body.error_code) ||
    `http_${response.status}`;

  if (response.status === 422) {
    return new ApiError({
      message: serverMessage ?? 'Your request could not be validated. Please check your inputs.',
      status: 422,
      code,
      retryable: false,
      requestId,
    });
  }
  if (response.status === 429) {
    const retryAfter = response.headers.get('Retry-After');
    return new ApiError({
      message:
        serverMessage ??
        `Rate limit reached.${retryAfter ? ` Please wait ${retryAfter}s and try again.` : ' Please wait briefly and try again.'}`,
      status: 429,
      code,
      retryable: true,
      requestId,
    });
  }
  if (response.status === 503) {
    return new ApiError({
      message: serverMessage ?? 'Backend service or Gemini API is currently unavailable.',
      status: 503,
      code,
      retryable: true,
      requestId,
    });
  }
  if (response.status >= 500) {
    return new ApiError({
      message: serverMessage ?? 'The server encountered an unexpected error. Please try again.',
      status: response.status,
      code,
      retryable: true,
      requestId,
    });
  }

  return new ApiError({
    message: serverMessage ?? `Request failed with HTTP status ${response.status}.`,
    status: response.status,
    code,
    retryable: false,
    requestId,
  });
}

async function fetchWithTimeout(
  url: string,
  options: RequestInit,
  timeoutMs: number,
): Promise<Response> {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  try {
    return await fetch(url, { ...options, signal: controller.signal });
  } catch (err) {
    if (err instanceof DOMException && err.name === 'AbortError') {
      throw new ApiError({
        message: `Request timed out after ${Math.round(timeoutMs / 1000)}s. The backend may still be processing or unreachable.`,
        code: 'timeout',
        retryable: true,
      });
    }
    throw new ApiError({
      message: `Unable to reach VERITAS AI backend at ${getApiBaseUrl()}. Verify the backend service is running and reachable (free-tier cloud instances may take up to a minute to wake up).`,
      code: 'network_error',
      retryable: true,
    });
  } finally {
    clearTimeout(timer);
  }
}

export async function fetchHealth(): Promise<HealthResponse> {
  const response = await fetchWithTimeout(
    `${getApiBaseUrl()}/health`,
    { method: 'GET', headers: { Accept: 'application/json' } },
    COLD_START_TIMEOUT_MS,
  );
  if (!response.ok) {
    throw await parseErrorResponse(response);
  }
  return (await response.json()) as HealthResponse;
}

function ensureArray<T>(value: unknown): T[] {
  return Array.isArray(value) ? (value as T[]) : [];
}

/**
 * Normalize optional/missing arrays and objects from a debate response
 * while preserving every unknown field returned by the backend.
 */
function normalizeRetrievalResult(raw?: RetrievalResult | null): RetrievalResult | null {
  if (!raw || typeof raw !== 'object') return null;
  return {
    ...raw,
    queries_executed: ensureArray<string>(raw.queries_executed),
    sources: ensureArray<RetrievedEvidenceItem>(raw.sources).map((s) => ({
      ...s,
      associated_claim_ids: ensureArray<string>(s.associated_claim_ids),
      limitations: ensureArray<string>(s.limitations),
      prompt_injection_signals: ensureArray<string>(s.prompt_injection_signals),
    })),
    failed_urls: ensureArray<string>(raw.failed_urls),
    skipped_unsafe_urls: ensureArray<string>(raw.skipped_unsafe_urls),
    warnings: ensureArray<string>(raw.warnings),
  };
}

export function normalizeDebateResponse(raw: DebateResponse): DebateResponse {
  return {
    ...raw,
    retrieval_result: normalizeRetrievalResult(raw.retrieval_result),
    claims: ensureArray(raw.claims),
    challenges: ensureArray(raw.challenges),
    evidence_assessments: ensureArray<EvidenceAssessment>(raw.evidence_assessments).map((item) => ({
      ...item,
      limitations: ensureArray<string>(item.limitations),
    })),
    verdicts: ensureArray<ClaimVerdict>(raw.verdicts).map((v) => ({
      ...v,
      supporting_evidence_ids: ensureArray<string>(v.supporting_evidence_ids),
      contradicting_evidence_ids: ensureArray<string>(v.contradicting_evidence_ids),
      partial_evidence_ids: ensureArray<string>(v.partial_evidence_ids),
      unverified_evidence_ids: ensureArray<string>(v.unverified_evidence_ids),
      irrelevant_evidence_ids: ensureArray<string>(v.irrelevant_evidence_ids),
      limitations: ensureArray<string>(v.limitations),
    })),
    consensus_summary:
      raw.consensus_summary && typeof raw.consensus_summary === 'object'
        ? raw.consensus_summary
        : {},
    execution_timeline: ensureArray(raw.execution_timeline),
    audit_trail: ensureArray<DebateAuditEvent>(raw.audit_trail).map((ev) => ({
      ...ev,
      claim_ids: ensureArray<string>(ev.claim_ids),
    })),
    limitations: ensureArray(raw.limitations),
    warnings: ensureArray(raw.warnings),
  };
}

export async function submitDebate(
  payload: DebateRequest,
  timeoutMs: number = DEFAULT_DEBATE_TIMEOUT_MS,
): Promise<DebateResponse> {
  const response = await fetchWithTimeout(
    `${getApiBaseUrl()}/api/v1/debate`,
    {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        Accept: 'application/json',
      },
      body: JSON.stringify(payload),
    },
    timeoutMs,
  );
  if (!response.ok) {
    throw await parseErrorResponse(response);
  }
  const raw = (await response.json()) as DebateResponse;
  return normalizeDebateResponse(raw);
}

export async function searchEvidence(
  payload: EvidenceSearchRequest,
  timeoutMs: number = 35_000,
): Promise<EvidenceSearchResponse> {
  const response = await fetchWithTimeout(
    `${getApiBaseUrl()}/api/v1/evidence/search`,
    {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        Accept: 'application/json',
      },
      body: JSON.stringify(payload),
    },
    timeoutMs,
  );
  if (!response.ok) {
    throw await parseErrorResponse(response);
  }
  const raw = (await response.json()) as EvidenceSearchResponse;
  return {
    ...raw,
    retrieval_result: normalizeRetrievalResult(raw.retrieval_result) ?? {
      provider: 'tavily',
      enabled: true,
      status: 'unavailable',
      queries_executed: [],
      sources: [],
      failed_urls: [],
      skipped_unsafe_urls: [],
      duplicate_urls_removed: 0,
      latency_ms: 0,
      warnings: [],
    },
  };
}

export async function fetchDebateHistory(options?: {
  limit?: number;
  offset?: number;
  sort?: 'newest' | 'oldest';
  search?: string;
  status?: string;
  verdict?: string;
}): Promise<DebateListResponse> {
  const params = new URLSearchParams({
    limit: String(options?.limit ?? 10),
    offset: String(options?.offset ?? 0),
    sort: options?.sort ?? 'newest',
  });
  if (options?.search && options.search.trim()) {
    params.set('search', options.search.trim());
  }
  if (options?.status && options.status !== 'all') {
    params.set('status', options.status);
  }
  if (options?.verdict && options.verdict !== 'all') {
    params.set('verdict', options.verdict);
  }
  const response = await fetchWithTimeout(
    `${getApiBaseUrl()}/api/v1/debates?${params.toString()}`,
    { method: 'GET', headers: { Accept: 'application/json' } },
    COLD_START_TIMEOUT_MS,
  );
  if (!response.ok) {
    throw await parseErrorResponse(response);
  }
  const raw = (await response.json()) as DebateListResponse;
  return {
    ...raw,
    items: ensureArray(raw.items),
  };
}

export async function fetchDebateDetail(debateId: string): Promise<DebateDetailResponse> {
  const response = await fetchWithTimeout(
    `${getApiBaseUrl()}/api/v1/debates/${encodeURIComponent(debateId)}`,
    { method: 'GET', headers: { Accept: 'application/json' } },
    COLD_START_TIMEOUT_MS,
  );
  if (!response.ok) {
    throw await parseErrorResponse(response);
  }
  const raw = (await response.json()) as DebateDetailResponse;
  return {
    ...raw,
    debate: normalizeDebateResponse(raw.debate),
  };
}
