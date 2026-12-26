/**
 * Typed contracts mirroring the actual VERITAS AI FastAPI Pydantic v2 schemas.
 * Index signatures preserve any extra/unknown fields returned by the backend.
 */

export type VerdictStatus =
  | 'accepted'
  | 'rejected'
  | 'contested'
  | 'unresolved'
  | 'insufficient_evidence';

export type OverallDebateStatus =
  | 'completed'
  | 'completed_with_limitations'
  | 'partial'
  | 'failed';

export type StageStatus = 'completed' | 'skipped' | 'failed' | 'cancelled';

export type EvidenceAuditStatus =
  | 'verified_support'
  | 'partial_support'
  | 'contradicts_claim'
  | 'irrelevant'
  | 'unverified_source'
  | 'insufficient_evidence'
  | 'not_assessable';

export interface HealthResponse {
  status: string;
  service: string;
  version: string;
  environment: string;
  timestamp: string;
  gemini_configured: boolean;
  gemini_model: string;
  tavily_configured?: boolean;
  [key: string]: unknown;
}

export interface TokenUsage {
  prompt_tokens?: number | null;
  output_tokens?: number | null;
  total_tokens?: number | null;
  [key: string]: unknown;
}

export interface ExecutionMetadata {
  request_id: string;
  model: string;
  latency_ms: number;
  attempts: number;
  timestamp: string;
  external_retrieval_used: boolean;
  prompt_injection_signals: string[];
  sanitized_markup_detected: boolean;
  guardrail_notes: string[];
  usage?: TokenUsage | null;
  [key: string]: unknown;
}

export interface UncertaintyAssessment {
  level: 'low' | 'medium' | 'high' | 'very_high';
  reasons: string[];
  missing_evidence: string[];
  assumptions: string[];
  recommended_checks: string[];
  [key: string]: unknown;
}

export interface EvidenceReference {
  evidence_id: string;
  source_title: string;
  url?: string | null;
  snippet?: string;
  source_type?: string;
  reliability_note?: string;
  verified?: boolean;
  [key: string]: unknown;
}

export interface ClaimItem {
  claim_id: string;
  claim_text: string;
  claim_type: string;
  supporting_evidence: string[];
  contradicting_evidence: string[];
  verification_status: string;
  is_hypothesis?: boolean;
  needed_evidence?: string[];
  [key: string]: unknown;
}

export interface ChallengeItem {
  challenge_id: string;
  target_claim_id?: string | null;
  challenge_text: string;
  challenge_type?: string;
  severity?: 'low' | 'medium' | 'high';
  [key: string]: unknown;
}

export interface AgentResponse {
  agent_id: string;
  agent_role: 'researcher' | 'challenger' | 'evidence_auditor';
  summary: string;
  claims: ClaimItem[];
  evidence_references: EvidenceReference[];
  challenges: ChallengeItem[];
  uncertainty: UncertaintyAssessment;
  status: 'completed' | 'insufficient_evidence' | 'refused' | 'error';
  execution_metadata: ExecutionMetadata;
  [key: string]: unknown;
}

export interface CounterargumentItem {
  argument_text: string;
  basis: string;
  referenced_evidence_ids: string[];
  [key: string]: unknown;
}

export interface ClaimChallenge {
  challenge_id: string;
  target_claim_id: string;
  is_claim_clear: boolean;
  ambiguity_notes: string[];
  challenge_type: string;
  challenge_nature: string;
  challenge_text: string;
  unsupported_assumptions: string[];
  missing_evidence: string[];
  counterarguments: CounterargumentItem[];
  alternative_explanations: string[];
  evidence_to_strengthen: string[];
  evidence_to_weaken: string[];
  severity: 'low' | 'medium' | 'high';
  confidence: number;
  is_refutation: boolean;
  [key: string]: unknown;
}

export interface ChallengerResponse {
  agent_id: string;
  agent_role: 'challenger';
  summary: string;
  reviewed_claim_ids: string[];
  challenges: ClaimChallenge[];
  flagged_unknown_claim_ids: string[];
  evidence_references: EvidenceReference[];
  uncertainty: UncertaintyAssessment;
  status: 'completed' | 'insufficient_evidence' | 'refused' | 'error';
  confidence_note: string;
  execution_metadata: ExecutionMetadata;
  [key: string]: unknown;
}

export interface EvidenceInputItem {
  evidence_id: string;
  associated_claim_ids: string[];
  source_title: string;
  url: string | null;
  excerpt: string | null;
  source_type: string;
  externally_retrieved: boolean;
  canonical_url?: string | null;
  publisher_domain?: string | null;
  published_date?: string | null;
  retrieved_at?: string | null;
  provenance?: 'user_supplied' | 'web_retrieved';
  extraction_status?: 'extracted' | 'search_result_only' | 'extraction_failed' | 'skipped' | 'not_applicable';
  retrieval_verified?: boolean;
}

export interface EvidenceAssessment {
  assessment_id: string;
  claim_id: string;
  evidence_id: string;
  source_provided: boolean;
  source_identifiable: boolean;
  source_title: string;
  url?: string | null;
  canonical_url?: string | null;
  publisher_domain?: string | null;
  published_date?: string | null;
  retrieved_at?: string | null;
  provenance?: 'user_supplied' | 'web_retrieved';
  extraction_status?: 'extracted' | 'search_result_only' | 'extraction_failed' | 'skipped' | 'not_applicable';
  retrieval_verified?: boolean;
  url_verified: boolean;
  excerpt_available: boolean;
  excerpt?: string | null;
  verification_status: EvidenceAuditStatus;
  explanation: string;
  limitations: string[];
  confidence: number;
  [key: string]: unknown;
}

export interface ClaimEvidenceSummary {
  claim_id: string;
  claim_text: string;
  overall_status: EvidenceAuditStatus;
  total_evidence_items: number;
  supporting_count: number;
  partial_count: number;
  contradicting_count: number;
  irrelevant_count: number;
  unverified_count: number;
  insufficient_count: number;
  summary: string;
  limitations: string[];
  [key: string]: unknown;
}

export interface AuditLimitations {
  independent_source_verification_available: boolean;
  web_retrieval_enabled: boolean;
  confidence_is_calibrated_probability: boolean;
  notes: string[];
  [key: string]: unknown;
}

export interface EvidenceAuditResponse {
  agent_id: string;
  agent_role: 'evidence_auditor';
  summary: string;
  evidence_assessments: EvidenceAssessment[];
  claim_summaries: ClaimEvidenceSummary[];
  flagged_unknown_claim_ids: string[];
  flagged_unknown_evidence_ids: string[];
  audit_limitations: AuditLimitations;
  uncertainty: UncertaintyAssessment;
  status: 'completed' | 'insufficient_evidence' | 'refused' | 'error';
  execution_metadata: ExecutionMetadata;
  [key: string]: unknown;
}

export interface AdversarialConfig {
  enabled: boolean;
  injected_claim_text?: string | null;
  injection_reason?: string | null;
}

export interface AdversarialInjectionRecord {
  enabled: boolean;
  synthetic_claim_id: string;
  injected_claim_text: string;
  injection_reason: string;
  is_synthetic: true;
  label: string;
  challenged_by_challenger: boolean;
  auditor_evaluated: boolean;
  final_verdict?: VerdictStatus | null;
  accepted_without_evidence: boolean;
  outcome_note: string;
  [key: string]: unknown;
}

export interface RetrievalConfig {
  enabled: boolean;
  max_sources?: number;
  extract_content?: boolean;
  search_depth?: 'basic' | 'advanced';
  search_individual_claims?: boolean;
}

export interface RetrievedEvidenceItem {
  evidence_id: string;
  source_title: string;
  original_url: string;
  canonical_url: string;
  publisher_domain?: string | null;
  published_date?: string | null;
  retrieved_at: string;
  snippet: string;
  extracted_content?: string | null;
  excerpt: string;
  extraction_status: 'extracted' | 'search_result_only' | 'extraction_failed' | 'skipped';
  provenance: 'web_retrieved' | 'user_supplied';
  associated_claim_ids: string[];
  relevance_score?: number | null;
  url_verified: boolean;
  limitations: string[];
  prompt_injection_signals: string[];
  sanitized_markup_detected: boolean;
  [key: string]: unknown;
}

export interface RetrievalResult {
  provider: string;
  enabled: boolean;
  status: 'completed' | 'partial' | 'unavailable' | 'failed' | 'skipped';
  queries_executed: string[];
  sources: RetrievedEvidenceItem[];
  failed_urls: string[];
  skipped_unsafe_urls: string[];
  duplicate_urls_removed: number;
  latency_ms: number;
  warnings: string[];
  error_code?: string | null;
  error_message?: string | null;
  [key: string]: unknown;
}

export interface EvidenceSearchRequest {
  query: string;
  max_results?: number;
  extract_content?: boolean;
  search_depth?: 'basic' | 'advanced';
}

export interface EvidenceSearchResponse {
  request_id: string;
  query: string;
  retrieval_result: RetrievalResult;
  [key: string]: unknown;
}

export interface StageExecutionSummary {
  stage_name:
    | 'researcher'
    | 'evidence_retrieval'
    | 'challenger'
    | 'evidence_auditor'
    | 'consensus';
  status: StageStatus;
  latency_ms: number;
  attempts: number;
  model?: string | null;
  error_code?: string | null;
  error_message?: string | null;
  [key: string]: unknown;
}

export interface DebateAuditEvent {
  event_id: string;
  debate_id: string;
  stage_name: string;
  event_type: string;
  timestamp: string;
  status: string;
  explanation: string;
  claim_ids: string[];
  duration_ms?: number | null;
  [key: string]: unknown;
}

export interface ClaimVerdict {
  claim_id: string;
  claim_text: string;
  is_synthetic: boolean;
  verdict: VerdictStatus;
  rule_id: string;
  explanation: string;
  supporting_evidence_ids: string[];
  contradicting_evidence_ids: string[];
  partial_evidence_ids: string[];
  unverified_evidence_ids: string[];
  irrelevant_evidence_ids: string[];
  challenge_count: number;
  high_severity_challenges: number;
  verified_contradiction_challenge: boolean;
  limitations: string[];
  [key: string]: unknown;
}

export interface ConsensusResult {
  verdicts: ClaimVerdict[];
  summary: Record<string, number>;
  flagged_unknown_claim_ids: string[];
  limitations: string[];
  methodology_note: string;
  [key: string]: unknown;
}

export interface DebateRequest {
  question: string;
  evidence_items: EvidenceInputItem[];
  adversarial: AdversarialConfig;
  retrieval?: RetrievalConfig;
}

export interface DebateResponse {
  debate_id: string;
  request_id: string;
  original_question: string;
  overall_status: OverallDebateStatus;
  researcher_output?: AgentResponse | null;
  challenger_output?: ChallengerResponse | null;
  auditor_output?: EvidenceAuditResponse | null;
  retrieval_result?: RetrievalResult | null;
  claims: ClaimItem[];
  challenges: ClaimChallenge[];
  evidence_assessments: EvidenceAssessment[];
  verdicts: ClaimVerdict[];
  consensus_summary: Record<string, number>;
  adversarial_mode_enabled: boolean;
  adversarial_record?: AdversarialInjectionRecord | null;
  execution_timeline: StageExecutionSummary[];
  audit_trail: DebateAuditEvent[];
  limitations: string[];
  warnings: string[];
  [key: string]: unknown;
}

export interface PersistedDebateSummary {
  debate_id: string;
  request_id: string;
  question: string;
  overall_status: OverallDebateStatus;
  overall_verdict: string;
  adversarial_enabled: boolean;
  retrieval_enabled: boolean;
  claim_count: number;
  evidence_count: number;
  unassigned_evidence_count: number;
  consensus_summary: Record<string, number>;
  created_at: string;
  updated_at: string;
  completed_at?: string | null;
  [key: string]: unknown;
}

export interface DebateListResponse {
  items: PersistedDebateSummary[];
  total: number;
  limit: number;
  offset: number;
  has_more: boolean;
  sort: 'newest' | 'oldest';
  [key: string]: unknown;
}

export interface DebateDetailResponse {
  debate_id: string;
  overall_verdict: string;
  created_at: string;
  updated_at: string;
  completed_at?: string | null;
  adversarial_enabled: boolean;
  retrieval_enabled: boolean;
  debate: DebateResponse;
  [key: string]: unknown;
}

export type AppRoute =
  | 'landing'
  | 'dashboard'
  | 'new-debate'
  | 'live-debate'
  | 'evidence'
  | 'verdicts'
  | 'adversarial';
