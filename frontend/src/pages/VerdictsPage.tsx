import { AlertTriangle, Scale } from 'lucide-react';
import { EmptyState } from '../components/EmptyState';
import { OverallStatusBadge, VerdictBadge } from '../components/StatusBadge';
import type { AppRoute, DebateResponse, VerdictStatus } from '../types/api';
import { VERDICT_META } from '../utils/format';

interface VerdictsPageProps {
  debate: DebateResponse | null;
  onNavigate: (route: AppRoute) => void;
}

const VERDICT_ORDER: VerdictStatus[] = [
  'accepted',
  'rejected',
  'contested',
  'unresolved',
  'insufficient_evidence',
];

export function VerdictsPage({ debate, onNavigate }: VerdictsPageProps) {
  if (!debate) {
    return (
      <EmptyState
        icon={Scale}
        title="No consensus verdicts available"
        description="Run a debate to view deterministic, rule-backed claim verdicts alongside Researcher, Challenger, and Auditor positions."
        actionLabel="Create a Debate"
        onAction={() => onNavigate('new-debate')}
      />
    );
  }

  return (
    <div className="space-y-8">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <p className="font-[family-name:var(--font-mono)] text-xs font-semibold tracking-[0.2em] text-emerald-300 uppercase">
            Deterministic Consensus
          </p>
          <h1 className="mt-1.5 font-[family-name:var(--font-display)] text-3xl font-bold text-white">
            Consensus &amp; Verdicts
          </h1>
          <p className="mt-1 text-sm text-slate-400">
            Explicit Python rules — never majority voting or an additional LLM call.
          </p>
        </div>
        <OverallStatusBadge status={debate.overall_status} />
      </div>

      {/* Verdict count summary */}
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-5">
        {VERDICT_ORDER.map((status) => {
          const meta = VERDICT_META[status];
          const count = debate.consensus_summary[status] ?? 0;
          return (
            <div key={status} className={`glass-panel rounded-2xl border p-4 ${meta.borderClass}`}>
              <p className="text-xs font-medium text-slate-400">{meta.label}</p>
              <p className="mt-2 font-[family-name:var(--font-display)] text-3xl font-bold text-white">
                {count}
              </p>
            </div>
          );
        })}
      </div>

      {/* Limitations & warnings */}
      {(debate.limitations.length > 0 || debate.warnings.length > 0) && (
        <section className="rounded-2xl border border-amber-500/25 bg-amber-950/20 p-5">
          <div className="flex items-center gap-2 text-sm font-semibold text-amber-200">
            <AlertTriangle className="h-4 w-4 text-amber-300" aria-hidden="true" />
            Limitations &amp; Warnings
          </div>
          <ul className="mt-2.5 list-disc space-y-1 pl-5 text-xs leading-relaxed text-amber-100/85">
            {debate.warnings.map((w, i) => (
              <li key={`w-${i}`}>{w}</li>
            ))}
            {debate.limitations.map((l, i) => (
              <li key={`l-${i}`}>{l}</li>
            ))}
          </ul>
        </section>
      )}

      {/* Claim-by-claim verdict cards */}
      {debate.verdicts.length === 0 ? (
        <EmptyState
          icon={Scale}
          title="No claim verdicts generated"
          description="The Researcher stage did not produce claims to evaluate."
        />
      ) : (
        <div className="space-y-5">
          {debate.verdicts.map((v) => {
            const researcherClaim = debate.claims.find((c) => c.claim_id === v.claim_id);
            const claimChallenges = debate.challenges.filter(
              (c) => c.target_claim_id === v.claim_id,
            );
            const claimAudits = debate.evidence_assessments.filter(
              (a) => a.claim_id === v.claim_id,
            );
            const meta = VERDICT_META[v.verdict];

            return (
              <article
                key={v.claim_id}
                className={`glass-panel rounded-2xl border p-6 ${meta.borderClass}`}
              >
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-[family-name:var(--font-mono)] text-xs font-semibold text-cyan-300">
                      {v.claim_id}
                    </span>
                    <span className="rounded-lg border border-slate-700/80 bg-slate-900/80 px-2 py-0.5 font-[family-name:var(--font-mono)] text-[11px] text-slate-300">
                      {v.rule_id}
                    </span>
                    {v.is_synthetic && (
                      <span className="rounded-full border border-violet-400/35 bg-violet-500/15 px-2 py-0.5 text-[10px] font-semibold text-violet-200">
                        SYNTHETIC TEST DATA
                      </span>
                    )}
                  </div>
                  <VerdictBadge verdict={v.verdict} />
                </div>

                <h2 className="mt-3 font-[family-name:var(--font-display)] text-lg font-semibold text-white">
                  {v.claim_text}
                </h2>
                <p className="mt-2 text-sm leading-relaxed text-slate-300">{v.explanation}</p>

                <div className="mt-5 grid gap-3 md:grid-cols-3">
                  {/* Researcher position */}
                  <div className="rounded-xl border border-slate-800/80 bg-[#050a1a]/75 p-3.5 text-xs">
                    <p className="font-[family-name:var(--font-mono)] text-[10px] font-semibold tracking-wider text-blue-300 uppercase">
                      Researcher Position
                    </p>
                    <p className="mt-1.5 text-slate-300">
                      {researcherClaim
                        ? `Type: ${researcherClaim.claim_type} · Status: ${researcherClaim.verification_status}`
                        : 'No Researcher claim record.'}
                    </p>
                  </div>

                  {/* Challenger concerns */}
                  <div className="rounded-xl border border-slate-800/80 bg-[#050a1a]/75 p-3.5 text-xs">
                    <p className="font-[family-name:var(--font-mono)] text-[10px] font-semibold tracking-wider text-violet-300 uppercase">
                      Challenger Concerns ({claimChallenges.length})
                    </p>
                    <p className="mt-1.5 text-slate-300">
                      {claimChallenges.length > 0
                        ? claimChallenges[0].challenge_text
                        : 'No challenges raised for this claim.'}
                    </p>
                  </div>

                  {/* Auditor assessment */}
                  <div className="rounded-xl border border-slate-800/80 bg-[#050a1a]/75 p-3.5 text-xs">
                    <p className="font-[family-name:var(--font-mono)] text-[10px] font-semibold tracking-wider text-cyan-300 uppercase">
                      Auditor Assessments ({claimAudits.length})
                    </p>
                    <p className="mt-1.5 text-slate-300">
                      {claimAudits.length > 0
                        ? `${v.supporting_evidence_ids.length} supporting · ${v.partial_evidence_ids.length} partial · ${v.contradicting_evidence_ids.length} contradicting · ${v.unverified_evidence_ids.length} unverified`
                        : 'No evidence items audited for this claim.'}
                    </p>
                  </div>
                </div>

                {/* Evidence reference chips */}
                {(v.supporting_evidence_ids.length > 0 ||
                  v.partial_evidence_ids.length > 0 ||
                  v.contradicting_evidence_ids.length > 0 ||
                  v.unverified_evidence_ids.length > 0) && (
                  <div className="mt-4 flex flex-wrap gap-2 border-t border-slate-800/70 pt-3 text-[11px]">
                    {v.supporting_evidence_ids.map((id) => (
                      <span
                        key={`sup-${id}`}
                        className="rounded-md border border-emerald-400/30 bg-emerald-500/10 px-2 py-0.5 font-[family-name:var(--font-mono)] text-emerald-200"
                      >
                        Supports: {id}
                      </span>
                    ))}
                    {v.partial_evidence_ids.map((id) => (
                      <span
                        key={`par-${id}`}
                        className="rounded-md border border-cyan-400/30 bg-cyan-500/10 px-2 py-0.5 font-[family-name:var(--font-mono)] text-cyan-200"
                      >
                        Partial: {id}
                      </span>
                    ))}
                    {v.contradicting_evidence_ids.map((id) => (
                      <span
                        key={`con-${id}`}
                        className="rounded-md border border-rose-400/30 bg-rose-500/10 px-2 py-0.5 font-[family-name:var(--font-mono)] text-rose-200"
                      >
                        Contradicts: {id}
                      </span>
                    ))}
                    {v.unverified_evidence_ids.map((id) => (
                      <span
                        key={`unv-${id}`}
                        className="rounded-md border border-amber-400/30 bg-amber-500/10 px-2 py-0.5 font-[family-name:var(--font-mono)] text-amber-200"
                      >
                        Unverified: {id}
                      </span>
                    ))}
                  </div>
                )}

                {v.limitations.length > 0 && (
                  <p className="mt-3 text-[11px] leading-relaxed text-slate-400">
                    <span className="font-semibold text-amber-300/90">Limitations:</span>{' '}
                    {v.limitations.join(' · ')}
                  </p>
                )}
              </article>
            );
          })}
        </div>
      )}
    </div>
  );
}
