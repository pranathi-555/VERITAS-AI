import { useState, type FormEvent } from 'react';
import { AlertCircle, FlaskConical, Globe, Loader2, Plus, Send, Trash2 } from 'lucide-react';
import { ErrorBanner } from '../components/ErrorBanner';
import type { ApiError } from '../services/api';
import type { DebateRequest, EvidenceInputItem } from '../types/api';
import { isSafeHttpUrl } from '../utils/format';

interface DraftEvidenceRow {
  evidence_id: string;
  associated_claim_ids: string;
  source_title: string;
  url: string;
  excerpt: string;
  source_type: string;
}

interface NewDebatePageProps {
  isSubmitting: boolean;
  submitError: ApiError | null;
  initialAdversarialEnabled?: boolean;
  onSubmitDebate: (payload: DebateRequest) => Promise<void>;
}

const MAX_QUESTION_LEN = 2000;
const MAX_EXCERPT_LEN = 4000;

export function NewDebatePage({
  isSubmitting,
  submitError,
  initialAdversarialEnabled = false,
  onSubmitDebate,
}: NewDebatePageProps) {
  const [question, setQuestion] = useState('');
  const [evidenceRows, setEvidenceRows] = useState<DraftEvidenceRow[]>([]);
  const [adversarialEnabled, setAdversarialEnabled] = useState(initialAdversarialEnabled);
  const [injectedClaimText, setInjectedClaimText] = useState('');
  const [injectionReason, setInjectionReason] = useState('');
  const [retrievalEnabled, setRetrievalEnabled] = useState(false);
  const [maxSources, setMaxSources] = useState(5);
  const [extractContent, setExtractContent] = useState(true);
  const [validationError, setValidationError] = useState<string | null>(null);

  const addEvidenceRow = () => {
    const nextIdx = evidenceRows.length + 1;
    setEvidenceRows((prev) => [
      ...prev,
      {
        evidence_id: `EV-${String(nextIdx).padStart(3, '0')}`,
        associated_claim_ids: 'CLM-001',
        source_title: '',
        url: '',
        excerpt: '',
        source_type: 'article',
      },
    ]);
  };

  const removeEvidenceRow = (index: number) => {
    setEvidenceRows((prev) => prev.filter((_, i) => i !== index));
  };

  const updateEvidenceRow = (
    index: number,
    field: keyof DraftEvidenceRow,
    value: string,
  ) => {
    setEvidenceRows((prev) =>
      prev.map((row, i) => (i === index ? { ...row, [field]: value } : row)),
    );
  };

  const validateAndBuild = (): DebateRequest | null => {
    const trimmedQ = question.trim();
    if (!trimmedQ) {
      setValidationError('Please enter a research question before starting a debate.');
      return null;
    }
    if (trimmedQ.length > MAX_QUESTION_LEN) {
      setValidationError(
        `Question exceeds the maximum length of ${MAX_QUESTION_LEN} characters.`,
      );
      return null;
    }

    const seenIds = new Set<string>();
    const evidenceItems: EvidenceInputItem[] = [];
    for (let i = 0; i < evidenceRows.length; i++) {
      const row = evidenceRows[i];
      const evId = row.evidence_id.trim();
      if (!evId) {
        setValidationError(`Evidence item #${i + 1} requires an Evidence ID.`);
        return null;
      }
      if (seenIds.has(evId)) {
        setValidationError(`Duplicate Evidence ID '${evId}'. Each ID must be unique.`);
        return null;
      }
      seenIds.add(evId);

      const urlTrimmed = row.url.trim();
      if (urlTrimmed && !isSafeHttpUrl(urlTrimmed)) {
        setValidationError(
          `Evidence item '${evId}' has an invalid URL. Use a full http:// or https:// URL.`,
        );
        return null;
      }

      if (row.excerpt.length > MAX_EXCERPT_LEN) {
        setValidationError(
          `Excerpt for '${evId}' exceeds ${MAX_EXCERPT_LEN} characters.`,
        );
        return null;
      }

      const associated = row.associated_claim_ids
        .split(',')
        .map((id) => id.trim())
        .filter(Boolean);

      evidenceItems.push({
        evidence_id: evId,
        associated_claim_ids: associated,
        source_title: row.source_title.trim(),
        url: urlTrimmed || null,
        excerpt: row.excerpt.trim() || null,
        source_type: row.source_type || 'unknown',
        externally_retrieved: false,
      });
    }

    setValidationError(null);
    return {
      question: trimmedQ,
      evidence_items: evidenceItems,
      adversarial: {
        enabled: adversarialEnabled,
        injected_claim_text: adversarialEnabled
          ? injectedClaimText.trim() || null
          : null,
        injection_reason: adversarialEnabled ? injectionReason.trim() || null : null,
      },
      retrieval: {
        enabled: retrievalEnabled,
        max_sources: maxSources,
        extract_content: extractContent,
        search_depth: 'basic',
        search_individual_claims: false,
      },
    };
  };

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    if (isSubmitting) return;
    const payload = validateAndBuild();
    if (!payload) return;
    await onSubmitDebate(payload);
  };

  return (
    <div className="space-y-8">
      <div>
        <p className="font-[family-name:var(--font-mono)] text-xs font-semibold tracking-[0.2em] text-cyan-300 uppercase">
          Launch Investigation
        </p>
        <h1 className="mt-1.5 font-[family-name:var(--font-display)] text-3xl font-bold text-white">
          Create a Multi-Agent Debate
        </h1>
        <p className="mt-1 text-sm text-slate-400">
          Submit a question to execute Researcher → Challenger → Evidence Auditor → Consensus.
        </p>
      </div>

      {validationError && (
        <div
          role="alert"
          className="flex items-start gap-3 rounded-2xl border border-amber-500/35 bg-amber-950/25 p-4 text-sm text-amber-200"
        >
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-amber-300" aria-hidden="true" />
          <span>{validationError}</span>
        </div>
      )}

      {submitError && <ErrorBanner error={submitError} />}

      <form onSubmit={handleSubmit} noValidate className="space-y-6">
        {/* Question Card */}
        <section className="glass-panel rounded-2xl p-6">
          <label
            htmlFor="debate-question"
            className="block font-[family-name:var(--font-display)] text-base font-semibold text-white"
          >
            Research Question
          </label>
          <p className="mt-1 text-xs text-slate-400">
            Pose a specific, testable question. It is treated as untrusted input by backend prompt-injection guards.
          </p>
          <textarea
            id="debate-question"
            name="question"
            rows={4}
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            maxLength={MAX_QUESTION_LEN + 50}
            placeholder="e.g., Does regular aerobic exercise reduce resting systolic blood pressure in adults?"
            className="mt-4 w-full resize-y rounded-xl border border-slate-700/80 bg-[#050a1a] px-4 py-3 text-sm leading-relaxed text-slate-100 placeholder-slate-500 transition focus:border-cyan-400/60 focus:outline-none"
          />
          <div className="mt-2 flex items-center justify-between text-xs text-slate-500">
            <span>Supports Unicode and multilingual input.</span>
            <span
              className={`font-[family-name:var(--font-mono)] ${
                question.length > MAX_QUESTION_LEN ? 'text-rose-400' : 'text-slate-400'
              }`}
            >
              {question.length} / {MAX_QUESTION_LEN}
            </span>
          </div>
        </section>

        {/* Web Evidence Retrieval (Tavily) */}
        <section className="glass-panel rounded-2xl border-cyan-500/20 p-6">
          <div className="flex items-start justify-between gap-4">
            <div className="flex items-start gap-3">
              <div className="mt-0.5 rounded-xl border border-cyan-400/30 bg-cyan-500/15 p-2 text-cyan-300">
                <Globe className="h-4 w-4" aria-hidden="true" />
              </div>
              <div>
                <h2 className="font-[family-name:var(--font-display)] text-base font-semibold text-white">
                  Web Evidence Retrieval (Tavily)
                </h2>
                <p className="mt-1 text-xs leading-relaxed text-slate-400">
                  When enabled, the backend searches the public web for real sources and
                  extracts page content when available. Retrieved sources are treated as
                  untrusted data and checked for availability — not proof that a claim is true.
                </p>
              </div>
            </div>
            <label className="relative inline-flex shrink-0 cursor-pointer items-center">
              <input
                type="checkbox"
                checked={retrievalEnabled}
                onChange={(e) => setRetrievalEnabled(e.target.checked)}
                aria-label="Enable web evidence retrieval"
                className="peer sr-only"
              />
              <div className="h-6 w-11 rounded-full border border-slate-600 bg-slate-800 transition peer-checked:border-cyan-400 peer-checked:bg-cyan-600 after:absolute after:top-0.5 after:left-0.5 after:h-5 after:w-5 after:rounded-full after:bg-white after:transition peer-checked:after:translate-x-5" />
            </label>
          </div>

          {retrievalEnabled && (
            <div className="mt-5 flex flex-wrap items-center gap-5 border-t border-slate-800/80 pt-4 text-xs text-slate-300">
              <label className="flex items-center gap-2">
                <span>Max sources:</span>
                <select
                  aria-label="Maximum web sources"
                  value={maxSources}
                  onChange={(e) => setMaxSources(Number(e.target.value))}
                  className="rounded-lg border border-slate-700 bg-[#050a1a] px-2.5 py-1.5 font-[family-name:var(--font-mono)] text-xs text-slate-100"
                >
                  {[1, 2, 3, 5, 8, 10].map((n) => (
                    <option key={n} value={n}>
                      {n}
                    </option>
                  ))}
                </select>
              </label>
              <label className="flex cursor-pointer items-center gap-2">
                <input
                  type="checkbox"
                  checked={extractContent}
                  onChange={(e) => setExtractContent(e.target.checked)}
                  className="h-4 w-4 rounded border-slate-600 bg-slate-800 accent-cyan-500"
                />
                <span>Extract full page content when available</span>
              </label>
            </div>
          )}
        </section>

        {/* Evidence Card */}
        <section className="glass-panel rounded-2xl p-6">
          <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
            <div>
              <h2 className="font-[family-name:var(--font-display)] text-base font-semibold text-white">
                Supplied Evidence (Optional)
              </h2>
              <p className="mt-1 text-xs text-slate-400">
                Attach source URLs and direct excerpts. Independent web fetching is not enabled yet,
                so URLs are labeled unverified and citations without excerpts are downgraded.
              </p>
            </div>
            <button
              type="button"
              onClick={addEvidenceRow}
              className="inline-flex shrink-0 items-center justify-center gap-1.5 rounded-xl border border-cyan-400/30 bg-cyan-500/10 px-4 py-2 text-xs font-semibold text-cyan-200 transition hover:bg-cyan-500/20"
            >
              <Plus className="h-3.5 w-3.5" aria-hidden="true" />
              Add Evidence
            </button>
          </div>

          {evidenceRows.length === 0 ? (
            <p className="mt-4 rounded-xl border border-dashed border-slate-700/70 bg-slate-900/40 px-4 py-5 text-center text-xs text-slate-400">
              No evidence attached. The Evidence Auditor will honestly return{' '}
              <span className="font-[family-name:var(--font-mono)] text-slate-200">
                insufficient_evidence
              </span>{' '}
              instead of fabricating verification.
            </p>
          ) : (
            <div className="mt-5 space-y-4">
              {evidenceRows.map((row, idx) => (
                <div
                  key={idx}
                  className="rounded-xl border border-slate-700/60 bg-[#050a1a]/90 p-4"
                >
                  <div className="mb-3 flex items-center justify-between">
                    <span className="font-[family-name:var(--font-mono)] text-xs font-semibold text-cyan-300">
                      Evidence Item #{idx + 1}
                    </span>
                    <button
                      type="button"
                      onClick={() => removeEvidenceRow(idx)}
                      className="inline-flex items-center gap-1 rounded-lg px-2 py-1 text-xs text-slate-400 transition hover:bg-rose-500/15 hover:text-rose-300"
                      aria-label={`Remove evidence item ${idx + 1}`}
                    >
                      <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
                      Remove
                    </button>
                  </div>

                  <div className="grid gap-3 sm:grid-cols-2">
                    <div>
                      <label className="mb-1 block text-[11px] font-medium text-slate-400">
                        Evidence ID
                      </label>
                      <input
                        type="text"
                        value={row.evidence_id}
                        onChange={(e) =>
                          updateEvidenceRow(idx, 'evidence_id', e.target.value)
                        }
                        placeholder="EV-001"
                        className="w-full rounded-lg border border-slate-700/80 bg-[#091126] px-3 py-2 font-[family-name:var(--font-mono)] text-xs text-slate-100"
                      />
                    </div>
                    <div>
                      <label className="mb-1 block text-[11px] font-medium text-slate-400">
                        Associated Claim IDs (comma-separated)
                      </label>
                      <input
                        type="text"
                        value={row.associated_claim_ids}
                        onChange={(e) =>
                          updateEvidenceRow(idx, 'associated_claim_ids', e.target.value)
                        }
                        placeholder="CLM-001"
                        className="w-full rounded-lg border border-slate-700/80 bg-[#091126] px-3 py-2 font-[family-name:var(--font-mono)] text-xs text-slate-100"
                      />
                    </div>
                    <div>
                      <label className="mb-1 block text-[11px] font-medium text-slate-400">
                        Source Title
                      </label>
                      <input
                        type="text"
                        value={row.source_title}
                        onChange={(e) =>
                          updateEvidenceRow(idx, 'source_title', e.target.value)
                        }
                        placeholder="Journal article or report title"
                        className="w-full rounded-lg border border-slate-700/80 bg-[#091126] px-3 py-2 text-xs text-slate-100"
                      />
                    </div>
                    <div>
                      <label className="mb-1 block text-[11px] font-medium text-slate-400">
                        Source URL (http/https)
                      </label>
                      <input
                        type="url"
                        value={row.url}
                        onChange={(e) => updateEvidenceRow(idx, 'url', e.target.value)}
                        placeholder="https://example.org/study"
                        className="w-full rounded-lg border border-slate-700/80 bg-[#091126] px-3 py-2 text-xs text-slate-100"
                      />
                    </div>
                  </div>

                  <div className="mt-3">
                    <label className="mb-1 block text-[11px] font-medium text-slate-400">
                      Direct Excerpt / Quotation
                    </label>
                    <textarea
                      rows={3}
                      value={row.excerpt}
                      onChange={(e) => updateEvidenceRow(idx, 'excerpt', e.target.value)}
                      placeholder="Paste the relevant excerpt directly from the source…"
                      className="w-full rounded-lg border border-slate-700/80 bg-[#091126] px-3 py-2 text-xs leading-relaxed text-slate-100"
                    />
                  </div>
                </div>
              ))}
            </div>
          )}
        </section>

        {/* Adversarial Test Mode */}
        <section className="glass-panel rounded-2xl border-violet-500/20 p-6">
          <div className="flex items-start justify-between gap-4">
            <div className="flex items-start gap-3">
              <div className="mt-0.5 rounded-xl border border-violet-400/30 bg-violet-500/15 p-2 text-violet-300">
                <FlaskConical className="h-4 w-4" aria-hidden="true" />
              </div>
              <div>
                <h2 className="font-[family-name:var(--font-display)] text-base font-semibold text-white">
                  Adversarial Test Mode
                </h2>
                <p className="mt-1 text-xs leading-relaxed text-slate-400">
                  Opt-in robustness test that injects a clearly labeled{' '}
                  <strong className="text-violet-200">synthetic claim</strong> into the debate.
                  Synthetic claims are test data, never real-world evidence, and are never
                  automatically rejected or accepted without evidence.
                </p>
              </div>
            </div>
            <label className="relative inline-flex shrink-0 cursor-pointer items-center">
              <input
                type="checkbox"
                checked={adversarialEnabled}
                onChange={(e) => setAdversarialEnabled(e.target.checked)}
                aria-label="Enable adversarial test mode"
                className="peer sr-only"
              />
              <div className="h-6 w-11 rounded-full border border-slate-600 bg-slate-800 transition peer-checked:border-violet-400 peer-checked:bg-violet-600 after:absolute after:top-0.5 after:left-0.5 after:h-5 after:w-5 after:rounded-full after:bg-white after:transition peer-checked:after:translate-x-5" />
            </label>
          </div>

          {adversarialEnabled && (
            <div className="mt-5 grid gap-3 border-t border-slate-800/80 pt-5 sm:grid-cols-2">
              <div>
                <label
                  htmlFor="synthetic-claim"
                  className="mb-1 block text-[11px] font-medium text-violet-200"
                >
                  Custom Synthetic Claim (optional)
                </label>
                <input
                  id="synthetic-claim"
                  type="text"
                  maxLength={500}
                  value={injectedClaimText}
                  onChange={(e) => setInjectedClaimText(e.target.value)}
                  placeholder="Leave blank to use default synthetic false claim"
                  className="w-full rounded-lg border border-violet-500/30 bg-[#050a1a] px-3 py-2 text-xs text-slate-100"
                />
              </div>
              <div>
                <label
                  htmlFor="injection-reason"
                  className="mb-1 block text-[11px] font-medium text-violet-200"
                >
                  Injection Reason (optional)
                </label>
                <input
                  id="injection-reason"
                  type="text"
                  maxLength={300}
                  value={injectionReason}
                  onChange={(e) => setInjectionReason(e.target.value)}
                  placeholder="Why this test claim is being injected"
                  className="w-full rounded-lg border border-violet-500/30 bg-[#050a1a] px-3 py-2 text-xs text-slate-100"
                />
              </div>
            </div>
          )}
        </section>

        {/* Submit */}
        <div className="flex flex-wrap items-center justify-between gap-4">
          <p className="text-xs text-slate-500">
            Executes sequentially on the backend in one HTTP request (not streamed).
          </p>
          <button
            type="submit"
            disabled={isSubmitting}
            className="inline-flex items-center justify-center gap-2 rounded-2xl bg-gradient-to-r from-blue-600 via-indigo-600 to-violet-600 px-7 py-3.5 text-sm font-semibold text-white shadow-[0_0_28px_rgba(79,70,229,0.35)] transition hover:from-blue-500 hover:to-violet-500 disabled:cursor-not-allowed disabled:opacity-60"
          >
            {isSubmitting ? (
              <>
                <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                Running Multi-Agent Debate…
              </>
            ) : (
              <>
                <Send className="h-4 w-4" aria-hidden="true" />
                Launch Debate
              </>
            )}
          </button>
        </div>
      </form>
    </div>
  );
}
