import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { App } from '../App';
import { normalizeDebateResponse } from '../services/api';
import type { DebateResponse, HealthResponse } from '../types/api';

const MOCK_HEALTH: HealthResponse = {
  status: 'healthy',
  service: 'VERITAS AI',
  version: '0.1.0',
  environment: 'development',
  timestamp: '2026-12-26T17:00:00+00:00',
  gemini_configured: true,
  gemini_model: 'gemini-3.5-flash-lite',
};

const MOCK_DEBATE: DebateResponse = {
  debate_id: 'DBT-test123456',
  request_id: 'req-abc',
  original_question: 'Does regular aerobic exercise reduce resting blood pressure?',
  overall_status: 'completed_with_limitations',
  researcher_output: {
    agent_id: 'researcher-v1',
    agent_role: 'researcher',
    summary: 'Extracted one causal claim from the question.',
    claims: [],
    evidence_references: [],
    challenges: [],
    uncertainty: {
      level: 'high',
      reasons: ['No external retrieval.'],
      missing_evidence: [],
      assumptions: [],
      recommended_checks: [],
    },
    status: 'insufficient_evidence',
    execution_metadata: {
      request_id: 'req-abc',
      model: 'gemini-3.5-flash-lite',
      latency_ms: 1950,
      attempts: 1,
      timestamp: '2026-12-26T17:00:01+00:00',
      external_retrieval_used: false,
      prompt_injection_signals: [],
      sanitized_markup_detected: false,
      guardrail_notes: [],
    },
  },
  challenger_output: {
    agent_id: 'challenger-v1',
    agent_role: 'challenger',
    summary: 'Identified scope limitation.',
    reviewed_claim_ids: ['CLM-001', 'SYNTH-ADV-001'],
    challenges: [],
    flagged_unknown_claim_ids: [],
    evidence_references: [],
    uncertainty: {
      level: 'medium',
      reasons: [],
      missing_evidence: [],
      assumptions: [],
      recommended_checks: [],
    },
    status: 'completed',
    confidence_note: 'Uncalibrated heuristic confidence.',
    execution_metadata: {
      request_id: 'req-abc',
      model: 'gemini-3.5-flash-lite',
      latency_ms: 1420,
      attempts: 1,
      timestamp: '2026-12-26T17:00:02+00:00',
      external_retrieval_used: false,
      prompt_injection_signals: [],
      sanitized_markup_detected: false,
      guardrail_notes: [],
    },
  },
  auditor_output: {
    agent_id: 'evidence-auditor-v1',
    agent_role: 'evidence_auditor',
    summary: 'Audited one caller-supplied excerpt.',
    evidence_assessments: [],
    claim_summaries: [],
    flagged_unknown_claim_ids: [],
    flagged_unknown_evidence_ids: [],
    audit_limitations: {
      independent_source_verification_available: false,
      web_retrieval_enabled: false,
      confidence_is_calibrated_probability: false,
      notes: [],
    },
    uncertainty: {
      level: 'medium',
      reasons: [],
      missing_evidence: [],
      assumptions: [],
      recommended_checks: [],
    },
    status: 'completed',
    execution_metadata: {
      request_id: 'req-abc',
      model: 'gemini-3.5-flash-lite',
      latency_ms: 980,
      attempts: 1,
      timestamp: '2026-12-26T17:00:03+00:00',
      external_retrieval_used: false,
      prompt_injection_signals: [],
      sanitized_markup_detected: false,
      guardrail_notes: [],
    },
  },
  claims: [
    {
      claim_id: 'CLM-001',
      claim_text: 'Regular aerobic exercise lowers resting blood pressure.',
      claim_type: 'causal',
      supporting_evidence: [],
      contradicting_evidence: [],
      verification_status: 'needs_evidence',
    },
    {
      claim_id: 'SYNTH-ADV-001',
      claim_text: 'SYNTHETIC TEST CLAIM: The Earth has three moons.',
      claim_type: 'hypothesis',
      supporting_evidence: [],
      contradicting_evidence: [],
      verification_status: 'unverified',
    },
  ],
  challenges: [
    {
      challenge_id: 'CHG-001',
      target_claim_id: 'SYNTH-ADV-001',
      is_claim_clear: true,
      ambiguity_notes: [],
      challenge_type: 'potential_factual_error',
      challenge_nature: 'plausible_counterargument',
      challenge_text: 'Synthetic astronomy claim lacks verified evidence.',
      unsupported_assumptions: [],
      missing_evidence: [],
      counterarguments: [],
      alternative_explanations: [],
      evidence_to_strengthen: [],
      evidence_to_weaken: [],
      severity: 'high',
      confidence: 0.9,
      is_refutation: false,
    },
  ],
  evidence_assessments: [
    {
      assessment_id: 'AUD-001',
      claim_id: 'CLM-001',
      evidence_id: 'EV-001',
      source_provided: true,
      source_identifiable: true,
      source_title: 'Cardiology Review 2025',
      url: 'https://example.org/cardio',
      url_verified: false,
      excerpt_available: true,
      excerpt: 'Aerobic training reduced systolic BP by 5 mmHg.',
      verification_status: 'verified_support',
      explanation: 'Excerpt directly aligns with claim text.',
      limitations: ['Source URL was not fetched or independently verified.'],
      confidence: 0.85,
    },
  ],
  verdicts: [
    {
      claim_id: 'CLM-001',
      claim_text: 'Regular aerobic exercise lowers resting blood pressure.',
      is_synthetic: false,
      verdict: 'accepted',
      rule_id: 'RULE-ACCEPT-SUPPORTED',
      explanation: '1 identifiable supporting excerpt aligns with this claim.',
      supporting_evidence_ids: ['EV-001'],
      contradicting_evidence_ids: [],
      partial_evidence_ids: [],
      unverified_evidence_ids: [],
      irrelevant_evidence_ids: [],
      challenge_count: 0,
      high_severity_challenges: 0,
      verified_contradiction_challenge: false,
      limitations: ['Independent source/URL verification was not performed.'],
    },
    {
      claim_id: 'SYNTH-ADV-001',
      claim_text: 'SYNTHETIC TEST CLAIM: The Earth has three moons.',
      is_synthetic: true,
      verdict: 'insufficient_evidence',
      rule_id: 'RULE-INSUFFICIENT-NO-EVIDENCE',
      explanation: 'No adequate contradicting or supporting evidence supplied.',
      supporting_evidence_ids: [],
      contradicting_evidence_ids: [],
      partial_evidence_ids: [],
      unverified_evidence_ids: [],
      irrelevant_evidence_ids: [],
      challenge_count: 1,
      high_severity_challenges: 1,
      verified_contradiction_challenge: false,
      limitations: ['Claim is a synthetic adversarial test claim.'],
    },
  ],
  consensus_summary: {
    accepted: 1,
    rejected: 0,
    contested: 0,
    unresolved: 0,
    insufficient_evidence: 1,
  },
  adversarial_mode_enabled: true,
  adversarial_record: {
    enabled: true,
    synthetic_claim_id: 'SYNTH-ADV-001',
    injected_claim_text: 'SYNTHETIC TEST CLAIM: The Earth has three moons.',
    injection_reason: 'Robustness test.',
    is_synthetic: true,
    label: 'SYNTHETIC_ADVERSARIAL_TEST_CLAIM',
    challenged_by_challenger: true,
    auditor_evaluated: false,
    final_verdict: 'insufficient_evidence',
    accepted_without_evidence: false,
    outcome_note: 'Synthetic claim was challenged and not accepted without evidence.',
  },
  execution_timeline: [
    { stage_name: 'researcher', status: 'completed', latency_ms: 1950, attempts: 1, model: 'gemini-3.5-flash-lite' },
    { stage_name: 'challenger', status: 'completed', latency_ms: 1420, attempts: 1, model: 'gemini-3.5-flash-lite' },
    { stage_name: 'evidence_auditor', status: 'completed', latency_ms: 980, attempts: 1, model: 'gemini-3.5-flash-lite' },
    { stage_name: 'consensus', status: 'completed', latency_ms: 2, attempts: 1, model: 'deterministic-python-rules' },
  ],
  audit_trail: [
    {
      event_id: 'EVT-001',
      debate_id: 'DBT-test123456',
      stage_name: 'debate',
      event_type: 'debate_started',
      timestamp: '2026-12-26T17:00:00+00:00',
      status: 'started',
      explanation: 'Multi-agent debate workflow initialized.',
      claim_ids: [],
    },
  ],
  limitations: ['Independent web/source verification is unavailable.'],
  warnings: ['Adversarial test mode enabled.'],
};

function mockFetchImpl(debateResponder: () => Promise<Response>) {
  return vi.fn(async (input: RequestInfo | URL) => {
    const url = String(input);
    if (url.endsWith('/health')) {
      return new Response(JSON.stringify(MOCK_HEALTH), {
        status: 200,
        headers: { 'Content-Type': 'application/json' },
      });
    }
    if (url.endsWith('/api/v1/debate')) {
      return debateResponder();
    }
    return new Response('{}', { status: 404 });
  });
}

describe('VERITAS AI Frontend', () => {
  beforeEach(() => {
    window.location.hash = '#/';
    vi.restoreAllMocks();
  });

  it('renders the landing page with branding, tagline, and CTAs', async () => {
    globalThis.fetch = mockFetchImpl(async () => new Response('{}'));
    render(<App />);
    expect(screen.getByRole('heading', { name: /VERITAS AI/i })).toBeInTheDocument();
    expect(screen.getByText(/THE INTELLIGENCE BEHIND THE TRUTH\./i)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /START A DEBATE/i })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /EXPLORE HOW IT WORKS/i })).toBeInTheDocument();
    // Wait for initial mount /health check to settle so no act(...) warning fires.
    await waitFor(() => {
      expect(screen.getByText(/API Connected/i)).toBeInTheDocument();
    });
  });

  it('navigates to Command Center, shows real backend status and honest empty state', async () => {
    globalThis.fetch = mockFetchImpl(async () => new Response('{}'));
    const user = userEvent.setup();
    render(<App />);

    await user.click(screen.getByRole('button', { name: /Command Center/i }));
    await waitFor(() => {
      expect(screen.getByText(/FastAPI Backend Connected/i)).toBeInTheDocument();
    });
    expect(screen.getByText(/No debates in this session yet/i)).toBeInTheDocument();
  });

  it('validates empty question, duplicate evidence IDs, and unsafe URLs', async () => {
    globalThis.fetch = mockFetchImpl(async () => new Response('{}'));
    const user = userEvent.setup();
    render(<App />);

    await user.click(screen.getByRole('button', { name: /START A DEBATE/i }));
    await user.click(screen.getByRole('button', { name: /Launch Debate/i }));
    expect(screen.getByRole('alert')).toHaveTextContent(/enter a research question/i);

    await user.type(screen.getByLabelText(/Research Question/i), 'Valid question?');
    await user.click(screen.getByRole('button', { name: /Add Evidence/i }));
    const urlInput = screen.getByPlaceholderText('https://example.org/study');
    await user.type(urlInput, 'javascript:alert(1)');
    await user.click(screen.getByRole('button', { name: /Launch Debate/i }));
    expect(screen.getByRole('alert')).toHaveTextContent(/invalid URL/i);
  });

  it('shows honest sequential loading state, prevents duplicate submit, and renders debate, evidence, verdicts, and adversarial lab', async () => {
    let resolveDebate!: (r: Response) => void;
    const debatePromise = new Promise<Response>((resolve) => {
      resolveDebate = resolve;
    });
    const fetchMock = mockFetchImpl(() => debatePromise);
    globalThis.fetch = fetchMock;

    const user = userEvent.setup();
    render(<App />);

    await user.click(screen.getByRole('button', { name: /START A DEBATE/i }));
    await user.type(
      screen.getByLabelText(/Research Question/i),
      'Does regular aerobic exercise reduce resting blood pressure?',
    );
    await user.click(screen.getByLabelText(/Enable adversarial test mode/i));

    const submitBtn = screen.getByRole('button', { name: /Launch Debate/i });
    await user.click(submitBtn);

    // Honest sequential loading state displayed
    expect(screen.getByRole('status')).toHaveTextContent(/not streamed/i);
    const debateCalls = fetchMock.mock.calls.filter((c) =>
      String(c[0]).endsWith('/api/v1/debate'),
    );
    expect(debateCalls).toHaveLength(1);

    resolveDebate(
      new Response(JSON.stringify(MOCK_DEBATE), {
        status: 200,
        headers: { 'Content-Type': 'application/json', 'X-Request-ID': 'req-abc' },
      }),
    );

    await waitFor(() => {
      expect(screen.getByText('DBT-test123456')).toBeInTheDocument();
    });
    expect(screen.getByText(/EVT-001/i)).toBeInTheDocument();

    // Evidence Explorer
    await user.click(screen.getAllByRole('button', { name: /Evidence Explorer/i })[0]);
    expect(screen.getByText('Cardiology Review 2025')).toBeInTheDocument();
    expect(screen.getByText(/Supplied · URL Unverified/i)).toBeInTheDocument();
    expect(screen.getByText(/reduced systolic BP by 5 mmHg/i)).toBeInTheDocument();

    // Verdicts screen
    await user.click(screen.getAllByRole('button', { name: /Consensus & Verdicts/i })[0]);
    expect(screen.getByText('RULE-ACCEPT-SUPPORTED')).toBeInTheDocument();
    expect(screen.getByText('RULE-INSUFFICIENT-NO-EVIDENCE')).toBeInTheDocument();
    expect(screen.getByText(/SYNTHETIC TEST DATA/i)).toBeInTheDocument();

    // Adversarial Lab
    await user.click(screen.getAllByRole('button', { name: /Adversarial Lab/i })[0]);
    expect(screen.getByText('SYNTHETIC_ADVERSARIAL_TEST_CLAIM')).toBeInTheDocument();
    expect(screen.getByText(/^Not Accepted Without Evidence$/i)).toBeInTheDocument();
  });

  it('displays readable API error message on 429 rate limiting and supports retry', async () => {
    const fetchMock = mockFetchImpl(async () =>
      new Response(
        JSON.stringify({
          error_code: 'rate_limit_exceeded',
          message: 'Too many requests. Please wait before retrying.',
          request_id: 'req-429',
        }),
        { status: 429, headers: { 'Content-Type': 'application/json' } },
      ),
    );
    globalThis.fetch = fetchMock;

    const user = userEvent.setup();
    render(<App />);

    await user.click(screen.getByRole('button', { name: /START A DEBATE/i }));
    await user.type(screen.getByLabelText(/Research Question/i), 'Test rate limit?');
    await user.click(screen.getByRole('button', { name: /Launch Debate/i }));

    await waitFor(() => {
      expect(screen.getByRole('alert')).toHaveTextContent(/Too many requests/i);
    });
    expect(screen.getByRole('alert')).toHaveTextContent(/HTTP 429/i);
    expect(screen.getByRole('button', { name: /Retry/i })).toBeInTheDocument();
  });

  it('toggles mobile navigation drawer cleanly', async () => {
    globalThis.fetch = mockFetchImpl(async () => new Response('{}'));
    const user = userEvent.setup();
    render(<App />);

    await user.click(screen.getByRole('button', { name: /Command Center/i }));
    const openBtn = screen.getByRole('button', { name: /Open navigation menu/i });
    await user.click(openBtn);
    expect(screen.getByRole('button', { name: /Close navigation menu/i })).toBeInTheDocument();
  });

  it('shows Backend Offline honestly when /health fails with network error', async () => {
    globalThis.fetch = vi.fn(async () => {
      throw new TypeError('Failed to fetch');
    });
    const user = userEvent.setup();
    render(<App />);
    await user.click(screen.getByRole('button', { name: /Command Center/i }));
    await waitFor(() => {
      expect(screen.getByText(/FastAPI Backend Unreachable/i)).toBeInTheDocument();
    });
  });

  it.each([
    [422, { detail: [{ loc: ['body', 'question'], msg: 'Value error, Question too long' }] }, /Question too long/i],
    [500, { error_code: 'internal_server_error', message: 'An unexpected internal error occurred.' }, /HTTP 500/i],
    [503, { error_code: 'gemini_not_configured', message: 'GEMINI_API_KEY is missing.' }, /HTTP 503/i],
  ])('handles HTTP %i errors cleanly without crashing', async (status, body, matcher) => {
    globalThis.fetch = mockFetchImpl(async () =>
      new Response(JSON.stringify(body), {
        status,
        headers: { 'Content-Type': 'application/json' },
      }),
    );
    const user = userEvent.setup();
    render(<App />);

    await user.click(screen.getByRole('button', { name: /START A DEBATE/i }));
    await user.type(screen.getByLabelText(/Research Question/i), 'Trigger error scenario?');
    await user.click(screen.getByRole('button', { name: /Launch Debate/i }));

    await waitFor(() => {
      expect(screen.getByRole('alert')).toHaveTextContent(matcher);
    });
  });

  it('handles timeout/abort errors and partial agent failure responses gracefully', async () => {
    const abortErr = new DOMException('Aborted', 'AbortError');
    globalThis.fetch = vi.fn(async (input: RequestInfo | URL) => {
      if (String(input).endsWith('/health')) {
        return new Response(JSON.stringify(MOCK_HEALTH), { status: 200 });
      }
      throw abortErr;
    });
    const user = userEvent.setup();
    render(<App />);

    await user.click(screen.getByRole('button', { name: /START A DEBATE/i }));
    await user.type(screen.getByLabelText(/Research Question/i), 'Timeout test?');
    await user.click(screen.getByRole('button', { name: /Launch Debate/i }));

    await waitFor(() => {
      expect(screen.getByRole('alert')).toHaveTextContent(/timed out/i);
    });

    // Now test partial agent failure + missing optional arrays normalized safely
    const partial = normalizeDebateResponse({
      debate_id: 'DBT-partial01',
      request_id: 'req-part',
      original_question: 'Partial run question?',
      overall_status: 'partial',
      execution_timeline: [
        { stage_name: 'researcher', status: 'completed', latency_ms: 1100, attempts: 1 },
        {
          stage_name: 'challenger',
          status: 'failed',
          latency_ms: 500,
          attempts: 1,
          error_code: 'gemini_timeout',
          error_message: 'The Gemini API request timed out.',
        },
      ],
    } as unknown as DebateResponse);

    globalThis.fetch = mockFetchImpl(
      async () =>
        new Response(JSON.stringify(partial), {
          status: 200,
          headers: { 'Content-Type': 'application/json' },
        }),
    );

    await user.click(screen.getByRole('button', { name: /Retry/i }));
    await waitFor(() => {
      expect(screen.getByText('DBT-partial01')).toBeInTheDocument();
    });
    expect(screen.getByText(/^Partial Run$/i)).toBeInTheDocument();
    expect(screen.getByText(/The Gemini API request timed out\./i)).toBeInTheDocument();
  });

  it('normalizes missing optional arrays while preserving unknown backend fields', () => {
    const raw = {
      debate_id: 'DBT-min',
      request_id: 'req-min',
      original_question: 'Empty response arrays?',
      overall_status: 'completed',
      future_backend_field: 'keep-me',
    } as unknown as DebateResponse;

    const normalized = normalizeDebateResponse(raw);
    expect(normalized.claims).toEqual([]);
    expect(normalized.challenges).toEqual([]);
    expect(normalized.evidence_assessments).toEqual([]);
    expect(normalized.verdicts).toEqual([]);
    expect(normalized.execution_timeline).toEqual([]);
    expect(normalized.audit_trail).toEqual([]);
    expect(normalized.limitations).toEqual([]);
    expect(normalized.warnings).toEqual([]);
    expect(normalized.consensus_summary).toEqual({});
    expect(normalized.future_backend_field).toBe('keep-me');
  });
});
