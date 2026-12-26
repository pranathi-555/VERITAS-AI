import {
  Activity,
  Archive,
  BrainCircuit,
  Clock,
  Globe,
  Loader2,
  Scale,
  SearchCheck,
  ShieldAlert,
  Sparkles,
} from 'lucide-react';
import { EmptyState } from '../components/EmptyState';
import { ErrorBanner } from '../components/ErrorBanner';
import {
  OverallStatusBadge,
  StageStatusBadge,
  VerdictBadge,
} from '../components/StatusBadge';
import type { ApiError } from '../services/api';
import type { AppRoute, DebateResponse } from '../types/api';
import { formatLatency, formatUtcTime, humanizeLabel } from '../utils/format';

interface LiveDebatePageProps {
  debate: DebateResponse | null;
  isLoading: boolean;
  loadingMode?: 'live' | 'reopened';
  debateSource?: 'live' | 'reopened' | null;
  error: ApiError | null;
  onRetry?: () => void;
  onNavigate: (route: AppRoute) => void;
}

const STAGE_ICON = {
  researcher: BrainCircuit,
  evidence_retrieval: Globe,
  challenger: ShieldAlert,
  evidence_auditor: SearchCheck,
  consensus: Scale,
};

export function LiveDebatePage({
  debate,
  isLoading,
  loadingMode = 'live',
  debateSource = null,
  error,
  onRetry,
  onNavigate,
}: LiveDebatePageProps) {
  if (isLoading) {
    const isReopening = loadingMode === 'reopened';
    return (
      <div
        className="glass-panel flex flex-col items-center justify-center rounded-3xl px-6 py-20 text-center"
        role="status"
        aria-live="polite"
      >
        <div className="relative flex h-16 w-16 items-center justify-center rounded-2xl border border-cyan-400/35 bg-cyan-500/10">
          <Loader2 className="h-7 w-7 animate-spin text-cyan-300" aria-hidden="true" />
        </div>
        <h2 className="mt-6 font-[family-name:var(--font-display)] text-2xl font-semibold text-white">
          {isReopening ? 'Loading Saved Debate from SQLite…' : 'Executing Multi-Agent Debate…'}
        </h2>
        <p className="mt-3 max-w-lg text-sm leading-relaxed text-slate-400">
          {isReopening ? (
            <>
              Restoring the original claims, evidence, assessments, verdicts, and audit trail
              directly from the database. <strong className="text-slate-200">Zero Gemini or Tavily calls</strong> are made.
            </>
          ) : (
            <>
              The backend runs <strong className="text-slate-200">Researcher</strong> →{' '}
              <strong className="text-slate-200">Optional Web Retrieval</strong> →{' '}
              <strong className="text-slate-200">Challenger</strong> →{' '}
              <strong className="text-slate-200">Evidence Auditor</strong> →{' '}
              <strong className="text-slate-200">Deterministic Consensus</strong> sequentially
              inside one HTTP request (not streamed). Actual results and latencies will appear as
              soon as the response completes.
            </>
          )}
        </p>
      </div>
    );
  }

  if (error && !debate) {
    return (
      <div className="space-y-6">
        <h1 className="font-[family-name:var(--font-display)] text-3xl font-bold text-white">
          Debate Room
        </h1>
        <ErrorBanner error={error} onRetry={onRetry} />
      </div>
    );
  }

  if (!debate) {
    return (
      <EmptyState
        icon={Activity}
        title="No active debate loaded"
        description="Launch a debate to inspect real sequential execution timelines, agent outputs, and the chronological UTC audit trail."
        actionLabel="Create a Debate"
        onAction={() => onNavigate('new-debate')}
      />
    );
  }

  return (
    <div className="space-y-8">
      {/* Header */}
      <div className="flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
        <div>
          <div className="flex flex-wrap items-center gap-2.5">
            <span className="font-[family-name:var(--font-mono)] text-xs font-semibold text-cyan-300">
              {debate.debate_id}
            </span>
            <OverallStatusBadge status={debate.overall_status} />
            {debateSource === 'reopened' ? (
              <span className="inline-flex items-center gap-1 rounded-full border border-slate-500/40 bg-slate-800/80 px-2.5 py-0.5 text-xs font-semibold text-slate-200">
                <Archive className="h-3 w-3 text-cyan-300" aria-hidden="true" />
                Saved Archive · Reopened
              </span>
            ) : debateSource === 'live' ? (
              <span className="inline-flex items-center gap-1 rounded-full border border-emerald-400/30 bg-emerald-500/10 px-2.5 py-0.5 text-xs font-semibold text-emerald-200">
                <Sparkles className="h-3 w-3" aria-hidden="true" />
                Live Execution
              </span>
            ) : null}
            {debate.adversarial_mode_enabled && (
              <span className="rounded-full border border-violet-400/35 bg-violet-500/15 px-2.5 py-0.5 text-xs font-semibold text-violet-200">
                Adversarial Test Mode
              </span>
            )}
          </div>
          <h1 className="mt-2 font-[family-name:var(--font-display)] text-2xl font-bold text-white sm:text-3xl">
            {debate.original_question}
          </h1>
          <p className="mt-1 font-[family-name:var(--font-mono)] text-[11px] text-slate-500">
            request_id: {debate.request_id}
          </p>
        </div>

        <div className="flex shrink-0 flex-wrap gap-2">
          <button
            type="button"
            onClick={() => onNavigate('evidence')}
            className="whitespace-nowrap rounded-xl border border-slate-700/80 bg-slate-900/70 px-4 py-2 text-xs font-semibold text-slate-200 transition hover:border-cyan-400/40"
          >
            Evidence Explorer
          </button>
          <button
            type="button"
            onClick={() => onNavigate('verdicts')}
            className="whitespace-nowrap rounded-xl bg-gradient-to-r from-blue-600 to-violet-600 px-4 py-2 text-xs font-semibold text-white transition hover:from-blue-500 hover:to-violet-500"
          >
            View Verdicts
          </button>
        </div>
      </div>

      {error && <ErrorBanner error={error} onRetry={onRetry} />}

      {/* Sequential execution timeline */}
      <section className="glass-panel rounded-2xl p-6" aria-label="Execution timeline">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="font-[family-name:var(--font-display)] text-lg font-semibold text-white">
            Sequential Execution Timeline
          </h2>
          <span className="font-[family-name:var(--font-mono)] text-[10px] tracking-wider text-slate-400 uppercase">
            Strict sequential order · not simultaneous
          </span>
        </div>
        <div className="mt-4 grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
          {debate.execution_timeline.map((stage, idx) => {
            const Icon = STAGE_ICON[stage.stage_name] ?? Activity;
            return (
              <div
                key={stage.stage_name}
                className="rounded-xl border border-slate-800/80 bg-[#050a1a]/80 p-4"
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="inline-flex items-center gap-1.5">
                    <span className="font-[family-name:var(--font-mono)] text-[10px] font-semibold text-slate-500">
                      0{idx + 1}
                    </span>
                    <Icon className="h-4 w-4 text-cyan-300" aria-hidden="true" />
                  </span>
                  <StageStatusBadge status={stage.status} />
                </div>
                <p className="mt-3 text-sm font-semibold text-slate-100">
                  {humanizeLabel(stage.stage_name)}
                </p>
                <p className="mt-1 font-[family-name:var(--font-mono)] text-xs text-slate-400">
                  {formatLatency(stage.latency_ms)} · {stage.attempts} attempt(s)
                </p>
                {stage.model && (
                  <p className="mt-1 truncate font-[family-name:var(--font-mono)] text-[10px] text-slate-500">
                    {stage.model}
                  </p>
                )}
                {stage.error_message && (
                  <p className="mt-2 text-xs text-rose-300">{stage.error_message}</p>
                )}
              </div>
            );
          })}
        </div>
      </section>

      {/* Web Retrieval Summary (when enabled) */}
      {debate.retrieval_result && (
        <section className="glass-panel rounded-2xl border-cyan-500/20 p-6" aria-label="Web retrieval results">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="flex items-center gap-2 font-[family-name:var(--font-display)] text-lg font-semibold text-cyan-200">
              <Globe className="h-4 w-4 text-cyan-400" aria-hidden="true" />
              Web Evidence Retrieval ({debate.retrieval_result.provider})
            </h2>
            <span className="rounded-full border border-cyan-400/30 bg-cyan-500/10 px-2.5 py-0.5 font-[family-name:var(--font-mono)] text-[10px] font-semibold uppercase text-cyan-200">
              {debate.retrieval_result.status} · {formatLatency(debate.retrieval_result.latency_ms)}
            </span>
          </div>
          <p className="mt-2 text-xs text-slate-300">
            Retrieved {debate.retrieval_result.sources.length} source(s) across{' '}
            {debate.retrieval_result.queries_executed.length} quer
            {debate.retrieval_result.queries_executed.length === 1 ? 'y' : 'ies'} ·{' '}
            {debate.retrieval_result.sources.filter((s) => s.extraction_status === 'extracted').length}{' '}
            extracted · {debate.retrieval_result.duplicate_urls_removed} duplicate(s) removed ·{' '}
            {debate.retrieval_result.skipped_unsafe_urls.length} unsafe URL(s) blocked.
          </p>
          {debate.retrieval_result.error_message && (
            <p className="mt-2 rounded-lg border border-amber-500/30 bg-amber-950/25 px-3 py-2 text-xs text-amber-200">
              {debate.retrieval_result.error_message}
            </p>
          )}
        </section>
      )}

      {/* Agent outputs */}
      <section className="grid gap-5 lg:grid-cols-2" aria-label="Agent outputs">
        {/* Researcher */}
        <article className="glass-panel rounded-2xl p-6">
          <div className="flex items-center justify-between">
            <h3 className="flex items-center gap-2 font-[family-name:var(--font-display)] text-lg font-semibold text-blue-200">
              <BrainCircuit className="h-5 w-5 text-blue-400" aria-hidden="true" />
              Researcher Agent
            </h3>
            <span className="font-[family-name:var(--font-mono)] text-[11px] text-slate-400">
              {debate.claims.length} claim(s)
            </span>
          </div>
          <p className="mt-3 text-sm leading-relaxed text-slate-300">
            {debate.researcher_output?.summary ?? 'Researcher stage did not complete.'}
          </p>
          {debate.claims.length > 0 && (
            <ul className="mt-4 space-y-2.5">
              {debate.claims.map((claim) => (
                <li
                  key={claim.claim_id}
                  className="rounded-xl border border-slate-800/80 bg-[#050a1a]/75 p-3 text-xs"
                >
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-[family-name:var(--font-mono)] font-semibold text-blue-300">
                      {claim.claim_id}
                    </span>
                    <span className="rounded bg-slate-800 px-1.5 py-0.5 text-[10px] text-slate-300">
                      {humanizeLabel(claim.claim_type)}
                    </span>
                    {claim.claim_id.startsWith('SYNTH-') && (
                      <span className="rounded border border-violet-400/35 bg-violet-500/15 px-1.5 py-0.5 text-[10px] font-semibold text-violet-200">
                        SYNTHETIC
                      </span>
                    )}
                  </div>
                  <p className="mt-1.5 leading-relaxed text-slate-200">{claim.claim_text}</p>
                </li>
              ))}
            </ul>
          )}
        </article>

        {/* Challenger */}
        <article className="glass-panel rounded-2xl p-6">
          <div className="flex items-center justify-between">
            <h3 className="flex items-center gap-2 font-[family-name:var(--font-display)] text-lg font-semibold text-violet-200">
              <ShieldAlert className="h-5 w-5 text-violet-400" aria-hidden="true" />
              Challenger Agent
            </h3>
            <span className="font-[family-name:var(--font-mono)] text-[11px] text-slate-400">
              {debate.challenges.length} challenge(s)
            </span>
          </div>
          <p className="mt-3 text-sm leading-relaxed text-slate-300">
            {debate.challenger_output?.summary ?? 'Challenger stage did not complete.'}
          </p>
          {debate.challenges.length > 0 ? (
            <ul className="mt-4 space-y-2.5">
              {debate.challenges.map((ch) => (
                <li
                  key={ch.challenge_id}
                  className="rounded-xl border border-slate-800/80 bg-[#050a1a]/75 p-3 text-xs"
                >
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-[family-name:var(--font-mono)] font-semibold text-violet-300">
                      {ch.challenge_id} → {ch.target_claim_id}
                    </span>
                    <span className="rounded bg-violet-500/15 px-1.5 py-0.5 text-[10px] text-violet-200">
                      {humanizeLabel(ch.challenge_type)}
                    </span>
                    <span className="rounded bg-slate-800 px-1.5 py-0.5 text-[10px] text-slate-300">
                      {ch.severity.toUpperCase()}
                    </span>
                  </div>
                  <p className="mt-1.5 leading-relaxed text-slate-200">{ch.challenge_text}</p>
                </li>
              ))}
            </ul>
          ) : (
            <p className="mt-4 text-xs text-slate-500">
              No challenges recorded for this debate.
            </p>
          )}
        </article>

        {/* Evidence Auditor */}
        <article className="glass-panel rounded-2xl p-6">
          <div className="flex items-center justify-between">
            <h3 className="flex items-center gap-2 font-[family-name:var(--font-display)] text-lg font-semibold text-cyan-200">
              <SearchCheck className="h-5 w-5 text-cyan-400" aria-hidden="true" />
              Evidence Auditor
            </h3>
            <span className="font-[family-name:var(--font-mono)] text-[11px] text-slate-400">
              {debate.evidence_assessments.length} assessment(s)
            </span>
          </div>
          <p className="mt-3 text-sm leading-relaxed text-slate-300">
            {debate.auditor_output?.summary ?? 'Evidence Auditor stage did not complete.'}
          </p>
          <p className="mt-3 rounded-xl border border-amber-500/25 bg-amber-950/20 px-3 py-2 text-xs text-amber-200/90">
            {debate.retrieval_result && debate.retrieval_result.sources.length > 0
              ? 'Retrieval confirms source availability only — it does not guarantee factual accuracy.'
              : 'No web content was extracted for this debate. Supplied URLs remain unverified.'}
          </p>
        </article>

        {/* Consensus Snapshot */}
        <article className="glass-panel rounded-2xl p-6">
          <div className="flex items-center justify-between">
            <h3 className="flex items-center gap-2 font-[family-name:var(--font-display)] text-lg font-semibold text-emerald-200">
              <Scale className="h-5 w-5 text-emerald-400" aria-hidden="true" />
              Consensus Engine
            </h3>
            <span className="font-[family-name:var(--font-mono)] text-[11px] text-slate-400">
              deterministic-python-rules
            </span>
          </div>
          {debate.verdicts.length > 0 ? (
            <ul className="mt-4 space-y-2.5">
              {debate.verdicts.map((v) => (
                <li
                  key={v.claim_id}
                  className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-slate-800/80 bg-[#050a1a]/75 p-3 text-xs"
                >
                  <span className="font-[family-name:var(--font-mono)] text-slate-200">
                    {v.claim_id} · <span className="text-slate-400">{v.rule_id}</span>
                  </span>
                  <VerdictBadge verdict={v.verdict} />
                </li>
              ))}
            </ul>
          ) : (
            <p className="mt-4 text-xs text-slate-500">No verdicts generated.</p>
          )}
        </article>
      </section>

      {/* Audit trail */}
      <section className="glass-panel rounded-2xl p-6" aria-label="Audit trail">
        <h2 className="flex items-center gap-2 font-[family-name:var(--font-display)] text-lg font-semibold text-white">
          <Clock className="h-4 w-4 text-cyan-300" aria-hidden="true" />
          Chronological Audit Trail (UTC)
        </h2>
        <ol className="mt-4 space-y-3 border-l border-slate-800 pl-5">
          {debate.audit_trail.map((ev) => (
            <li key={ev.event_id} className="relative">
              <span
                className="absolute top-1.5 -left-[25px] h-2.5 w-2.5 rounded-full border border-cyan-400/60 bg-[#070d20]"
                aria-hidden="true"
              />
              <div className="flex flex-wrap items-center gap-2 text-xs">
                <span className="font-[family-name:var(--font-mono)] text-cyan-300">
                  {ev.event_id}
                </span>
                <span className="font-semibold text-slate-100">
                  {humanizeLabel(ev.event_type)}
                </span>
                <span className="font-[family-name:var(--font-mono)] text-[11px] text-slate-500">
                  {formatUtcTime(ev.timestamp)}
                </span>
                {ev.duration_ms !== undefined && ev.duration_ms !== null && (
                  <span className="font-[family-name:var(--font-mono)] text-[11px] text-slate-400">
                    ({formatLatency(ev.duration_ms)})
                  </span>
                )}
              </div>
              <p className="mt-1 text-xs text-slate-400">{ev.explanation}</p>
            </li>
          ))}
        </ol>
      </section>
    </div>
  );
}
