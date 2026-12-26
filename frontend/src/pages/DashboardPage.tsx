import {
  ArrowRight,
  BrainCircuit,
  History,
  Loader2,
  PlusCircle,
  RefreshCw,
  Scale,
  SearchCheck,
  ShieldAlert,
} from 'lucide-react';
import { EmptyState } from '../components/EmptyState';
import { ErrorBanner } from '../components/ErrorBanner';
import { OverallStatusBadge, VerdictBadge } from '../components/StatusBadge';
import type { BackendHealthState } from '../hooks/useBackendHealth';
import type { ApiError } from '../services/api';
import type {
  AppRoute,
  PersistedDebateSummary,
  VerdictStatus,
} from '../types/api';
import { formatUtcTime, humanizeLabel } from '../utils/format';

interface DashboardPageProps {
  healthState: BackendHealthState;
  history: PersistedDebateSummary[];
  historyTotal: number;
  historyLoading: boolean;
  historyError: ApiError | null;
  onRefreshHistory: () => void;
  onOpenDebate: (debateId: string) => void;
  onNavigate: (route: AppRoute) => void;
}

const VALID_VERDICTS = new Set<string>([
  'accepted',
  'rejected',
  'contested',
  'unresolved',
  'insufficient_evidence',
]);

function formatShortDate(iso: string): string {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleString([], {
    year: 'numeric',
    month: 'short',
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  });
}

export function DashboardPage({
  healthState,
  history,
  historyTotal,
  historyLoading,
  historyError,
  onRefreshHistory,
  onOpenDebate,
  onNavigate,
}: DashboardPageProps) {
  const ready = healthState.status === 'online' && Boolean(healthState.health?.gemini_configured);

  const agents = [
    {
      name: 'Researcher Agent',
      role: 'researcher-v1',
      icon: BrainCircuit,
      accent: 'text-blue-300 border-blue-400/25 bg-blue-500/10',
      detail: 'Extracts atomic claims & hypotheses without fabricating citations.',
    },
    {
      name: 'Challenger Agent',
      role: 'challenger-v1',
      icon: ShieldAlert,
      accent: 'text-violet-300 border-violet-400/25 bg-violet-500/10',
      detail: 'Audits assumptions, ambiguity, and plausible counterarguments.',
    },
    {
      name: 'Evidence Auditor',
      role: 'evidence-auditor-v1',
      icon: SearchCheck,
      accent: 'text-cyan-300 border-cyan-400/25 bg-cyan-500/10',
      detail: 'Evaluates supplied & retrieved excerpts honestly; isolates unassigned sources.',
    },
    {
      name: 'Consensus Engine',
      role: 'deterministic-python-rules',
      icon: Scale,
      accent: 'text-emerald-300 border-emerald-400/25 bg-emerald-500/10',
      detail: 'Rule-backed Python verdicts — no LLM vote or majority shortcut.',
    },
  ];

  return (
    <div className="space-y-8">
      {/* Header */}
      <div className="flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <p className="font-[family-name:var(--font-mono)] text-xs font-semibold tracking-[0.2em] text-cyan-300 uppercase">
            Command Center
          </p>
          <h1 className="mt-1.5 font-[family-name:var(--font-display)] text-3xl font-bold text-white">
            Intelligence Overview
          </h1>
          <p className="mt-1 text-sm text-slate-400">
            Live backend readiness and persisted SQLite debate history.
          </p>
        </div>

        <button
          type="button"
          onClick={() => onNavigate('new-debate')}
          className="inline-flex items-center justify-center gap-2 rounded-xl bg-gradient-to-r from-blue-600 to-violet-600 px-5 py-2.5 text-sm font-semibold text-white shadow-[0_0_24px_rgba(79,70,229,0.3)] transition hover:from-blue-500 hover:to-violet-500"
        >
          <PlusCircle className="h-4 w-4" aria-hidden="true" />
          New Debate
        </button>
      </div>

      {/* Real backend connection panel */}
      <section className="glass-panel rounded-2xl p-6" aria-label="Backend connection status">
        <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <div className="flex items-center gap-2.5">
              <span
                className={`h-2.5 w-2.5 rounded-full ${
                  healthState.status === 'online'
                    ? 'bg-emerald-400 shadow-[0_0_10px_rgba(52,211,153,0.7)]'
                    : healthState.status === 'checking'
                      ? 'bg-cyan-400 animate-pulse'
                      : 'bg-rose-400'
                }`}
                aria-hidden="true"
              />
              <h2 className="font-[family-name:var(--font-display)] text-lg font-semibold text-white">
                {healthState.status === 'online'
                  ? 'FastAPI Backend Connected'
                  : healthState.status === 'checking'
                    ? 'Checking FastAPI Backend…'
                    : 'FastAPI Backend Unreachable'}
              </h2>
            </div>
            <p className="mt-1.5 text-sm text-slate-400">
              {healthState.health
                ? `Service ${healthState.health.service} v${healthState.health.version} · Model: ${healthState.health.gemini_model} · Gemini: ${healthState.health.gemini_configured ? 'Ready' : 'Not set'} · Tavily Search: ${healthState.health.tavily_configured ? 'Ready' : 'Not set'}`
                : healthState.error ?? 'Waiting for /health response from localhost:8010.'}
            </p>
            {healthState.lastChecked && (
              <p className="mt-1 font-[family-name:var(--font-mono)] text-[11px] text-slate-500">
                Last checked: {formatUtcTime(healthState.lastChecked)}
              </p>
            )}
          </div>
          <button
            type="button"
            onClick={() => void healthState.refresh()}
            disabled={healthState.status === 'checking'}
            className="inline-flex shrink-0 items-center justify-center gap-2 rounded-xl border border-slate-700/80 bg-slate-900/70 px-4 py-2 text-xs font-semibold text-slate-200 transition hover:border-cyan-400/40 disabled:opacity-60"
          >
            <RefreshCw
              className={`h-3.5 w-3.5 ${healthState.status === 'checking' ? 'animate-spin' : ''}`}
              aria-hidden="true"
            />
            Refresh Status
          </button>
        </div>
      </section>

      {/* Agent readiness cards */}
      <section aria-label="Agent readiness">
        <h2 className="mb-4 font-[family-name:var(--font-display)] text-lg font-semibold text-white">
          Pipeline Modules
        </h2>
        <div className="grid gap-4 sm:grid-cols-2">
          {agents.map(({ name, role, icon: Icon, accent, detail }) => {
            const isConsensus = role === 'deterministic-python-rules';
            const statusText = isConsensus
              ? 'Deterministic · Ready'
              : ready
                ? 'Ready (Gemini Key Set)'
                : healthState.status === 'online'
                  ? 'Awaiting Gemini Key'
                  : 'Offline';
            return (
              <div key={role} className="glass-panel rounded-2xl p-5">
                <div className="flex items-start justify-between gap-3">
                  <div className={`rounded-xl border p-2.5 ${accent}`}>
                    <Icon className="h-4 w-4" aria-hidden="true" />
                  </div>
                  <span className="rounded-full border border-slate-700/70 bg-slate-900/70 px-2.5 py-0.5 font-[family-name:var(--font-mono)] text-[10px] text-slate-300">
                    {statusText}
                  </span>
                </div>
                <h3 className="mt-4 text-sm font-semibold text-slate-100">{name}</h3>
                <p className="mt-0.5 font-[family-name:var(--font-mono)] text-[11px] text-slate-500">
                  {role}
                </p>
                <p className="mt-2 text-xs leading-relaxed text-slate-400">{detail}</p>
              </div>
            );
          })}
        </div>
      </section>

      {/* Real API-backed SQLite debate history */}
      <section aria-label="Debate history">
        <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="font-[family-name:var(--font-display)] text-lg font-semibold text-white">
              Saved Debate History
            </h2>
            <p className="text-xs text-slate-500">
              {historyTotal > 0
                ? `${historyTotal} saved debate(s) in SQLite — reopening never calls Gemini or Tavily.`
                : 'Backed by local SQLite database — click any saved debate to reopen its original audit trail.'}
            </p>
          </div>
          <button
            type="button"
            onClick={onRefreshHistory}
            disabled={historyLoading}
            className="inline-flex items-center gap-1.5 rounded-xl border border-slate-700/80 bg-slate-900/70 px-3 py-1.5 text-xs font-semibold text-slate-200 transition hover:border-cyan-400/40 disabled:opacity-60"
          >
            <RefreshCw
              className={`h-3.5 w-3.5 ${historyLoading ? 'animate-spin' : ''}`}
              aria-hidden="true"
            />
            Refresh History
          </button>
        </div>

        {historyLoading && history.length === 0 ? (
          <div
            role="status"
            className="glass-panel flex items-center justify-center gap-3 rounded-2xl px-6 py-12 text-sm text-slate-300"
          >
            <Loader2 className="h-4 w-4 animate-spin text-cyan-300" aria-hidden="true" />
            Loading saved debate history…
          </div>
        ) : historyError ? (
          <ErrorBanner error={historyError} onRetry={onRefreshHistory} />
        ) : history.length === 0 ? (
          <EmptyState
            icon={History}
            title="No saved debates yet"
            description="VERITAS AI stores completed and partial debates in SQLite without displaying fake history. Launch a debate to build your verifiable archive."
            actionLabel="Start Your First Debate"
            onAction={() => onNavigate('new-debate')}
          />
        ) : (
          <div className="space-y-3">
            {history.map((item) => (
              <button
                key={item.debate_id}
                type="button"
                onClick={() => onOpenDebate(item.debate_id)}
                className="glass-panel glass-panel-hover flex w-full flex-col gap-3 rounded-2xl p-5 text-left sm:flex-row sm:items-center sm:justify-between"
              >
                <div className="min-w-0">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-[family-name:var(--font-mono)] text-[11px] text-cyan-300">
                      {item.debate_id}
                    </span>
                    <OverallStatusBadge status={item.overall_status} />
                    {VALID_VERDICTS.has(item.overall_verdict) ? (
                      <VerdictBadge verdict={item.overall_verdict as VerdictStatus} />
                    ) : (
                      <span className="rounded-full border border-slate-600/50 bg-slate-800/70 px-2.5 py-0.5 text-[10px] font-semibold uppercase text-slate-300">
                        {humanizeLabel(item.overall_verdict)}
                      </span>
                    )}
                    {item.adversarial_enabled && (
                      <span className="rounded-full border border-violet-400/30 bg-violet-500/15 px-2 py-0.5 text-[10px] font-semibold text-violet-200">
                        Adversarial
                      </span>
                    )}
                    {item.retrieval_enabled && (
                      <span className="rounded-full border border-cyan-400/30 bg-cyan-500/10 px-2 py-0.5 text-[10px] font-semibold text-cyan-200">
                        Web Retrieved
                      </span>
                    )}
                  </div>
                  <p className="mt-2 truncate text-sm font-medium text-slate-100">
                    {item.question}
                  </p>
                  <p className="mt-1 text-xs text-slate-400">
                    {formatShortDate(item.created_at)} · {item.claim_count} claim(s) ·{' '}
                    {item.evidence_count} source(s)
                    {item.unassigned_evidence_count > 0
                      ? ` (${item.unassigned_evidence_count} unassigned)`
                      : ''}
                  </p>
                </div>
                <ArrowRight className="h-4 w-4 shrink-0 text-slate-400" aria-hidden="true" />
              </button>
            ))}
          </div>
        )}
      </section>
    </div>
  );
}
