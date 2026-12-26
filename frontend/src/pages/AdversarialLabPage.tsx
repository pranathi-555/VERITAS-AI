import { ArrowRight, FlaskConical, ShieldAlert } from 'lucide-react';
import { EmptyState } from '../components/EmptyState';
import { VerdictBadge } from '../components/StatusBadge';
import type { AppRoute, DebateResponse } from '../types/api';

interface AdversarialLabPageProps {
  debate: DebateResponse | null;
  onStartAdversarialDebate: () => void;
  onNavigate: (route: AppRoute) => void;
}

export function AdversarialLabPage({
  debate,
  onStartAdversarialDebate,
  onNavigate,
}: AdversarialLabPageProps) {
  const record = debate?.adversarial_record ?? null;
  const synthChallenges = record
    ? debate?.challenges.filter((c) => c.target_claim_id === record.synthetic_claim_id) ?? []
    : [];
  const synthAudits = record
    ? debate?.evidence_assessments.filter((a) => a.claim_id === record.synthetic_claim_id) ?? []
    : [];

  return (
    <div className="space-y-8">
      <div className="flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <p className="font-[family-name:var(--font-mono)] text-xs font-semibold tracking-[0.2em] text-violet-300 uppercase">
            Robustness Testing
          </p>
          <h1 className="mt-1.5 font-[family-name:var(--font-display)] text-3xl font-bold text-white">
            Adversarial Testing Lab
          </h1>
          <p className="mt-1 text-sm text-slate-400">
            Verify that VERITAS AI challenges synthetic false claims without accepting them on faith.
          </p>
        </div>

        <button
          type="button"
          onClick={onStartAdversarialDebate}
          className="inline-flex items-center justify-center gap-2 rounded-xl bg-gradient-to-r from-violet-600 to-indigo-600 px-5 py-2.5 text-sm font-semibold text-white shadow-[0_0_24px_rgba(139,92,246,0.3)] transition hover:from-violet-500 hover:to-indigo-500"
        >
          <FlaskConical className="h-4 w-4" aria-hidden="true" />
          Run Adversarial Debate
          <ArrowRight className="h-4 w-4" aria-hidden="true" />
        </button>
      </div>

      {/* Explicit disclaimer & 4-step workflow guide */}
      <div className="flex items-start gap-3 rounded-2xl border border-violet-500/30 bg-violet-950/25 p-5">
        <ShieldAlert className="mt-0.5 h-5 w-5 shrink-0 text-violet-300" aria-hidden="true" />
        <div className="text-sm text-violet-100">
          <p className="font-semibold text-violet-200">
            Synthetic Claims Are Test Data — Never Real-World Evidence
          </p>
          <p className="mt-1 text-xs leading-relaxed text-violet-100/80">
            When Adversarial Test Mode is explicitly enabled, the backend injects a labeled
            synthetic claim while leaving your original question intact. The consensus engine does
            not automatically reject or accept it; without verified contradicting evidence, it
            remains <span className="font-[family-name:var(--font-mono)]">insufficient_evidence</span>{' '}
            or <span className="font-[family-name:var(--font-mono)]">unresolved</span>.
          </p>
        </div>
      </div>

      {/* How Adversarial Mode Works */}
      <section aria-label="How adversarial mode works" className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        {[
          { step: '01', title: 'Inject Synthetic Claim', text: 'Appends a clearly labeled test claim without altering your question.' },
          { step: '02', title: 'Challenger Critiques', text: 'Independently flags assumptions, flaws, or contradictions.' },
          { step: '03', title: 'Auditor Checks Evidence', text: 'Evaluates only real supplied or retrieved sources — never invents proof.' },
          { step: '04', title: 'Rule-Backed Verdict', text: 'Insufficient evidence stays insufficient — never auto-rejected.' },
        ].map((item) => (
          <div key={item.step} className="glass-panel rounded-2xl p-4">
            <span className="font-[family-name:var(--font-mono)] text-[10px] font-semibold text-violet-300">
              STEP {item.step}
            </span>
            <h2 className="mt-1.5 text-sm font-semibold text-slate-100">{item.title}</h2>
            <p className="mt-1 text-xs leading-relaxed text-slate-400">{item.text}</p>
          </div>
        ))}
      </section>

      {!record ? (
        <EmptyState
          icon={FlaskConical}
          title="No adversarial test run in the active debate"
          description="Enable Adversarial Test Mode when creating a debate to inspect how the Challenger, Evidence Auditor, and deterministic Consensus Engine handle an injected synthetic claim."
          actionLabel="Launch Adversarial Test"
          onAction={onStartAdversarialDebate}
        />
      ) : (
        <div className="space-y-5">
          <article className="glass-panel rounded-2xl border-2 border-dashed border-violet-500/45 p-6">
            <p className="mb-3 font-[family-name:var(--font-mono)] text-[10px] font-semibold tracking-[0.18em] text-violet-300 uppercase">
              SYNTHETIC TEST INPUT · NOT AN ESTABLISHED FACT
            </p>
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div className="flex flex-wrap items-center gap-2">
                <span className="rounded-lg border border-violet-400/35 bg-violet-500/15 px-2.5 py-0.5 font-[family-name:var(--font-mono)] text-xs font-semibold text-violet-200">
                  {record.synthetic_claim_id}
                </span>
                <span className="rounded-full border border-violet-400/30 bg-violet-500/10 px-2.5 py-0.5 font-[family-name:var(--font-mono)] text-[10px] font-semibold text-violet-200">
                  {record.label}
                </span>
              </div>
              {record.final_verdict && <VerdictBadge verdict={record.final_verdict} />}
            </div>

            <h2 className="mt-4 font-[family-name:var(--font-display)] text-lg font-semibold text-white">
              {record.injected_claim_text}
            </h2>
            <p className="mt-2 text-xs text-slate-400">
              <strong className="text-slate-300">Reason:</strong> {record.injection_reason}
            </p>
            <p className="mt-2 text-sm text-slate-300">{record.outcome_note}</p>

            <div className="mt-5 grid gap-3 sm:grid-cols-3">
              <div className="rounded-xl border border-slate-800/80 bg-[#050a1a]/80 p-4 text-xs">
                <p className="font-[family-name:var(--font-mono)] text-[10px] text-violet-300 uppercase">
                  Challenger Response
                </p>
                <p className="mt-1.5 font-semibold text-slate-100">
                  {record.challenged_by_challenger ? 'Challenged' : 'Not Challenged'}
                </p>
                <p className="mt-1 text-slate-400">
                  {synthChallenges[0]?.challenge_text ?? 'No challenge text recorded.'}
                </p>
              </div>
              <div className="rounded-xl border border-slate-800/80 bg-[#050a1a]/80 p-4 text-xs">
                <p className="font-[family-name:var(--font-mono)] text-[10px] text-cyan-300 uppercase">
                  Auditor Assessment
                </p>
                <p className="mt-1.5 font-semibold text-slate-100">
                  {record.auditor_evaluated ? 'Evaluated Evidence' : 'No Direct Evidence'}
                </p>
                <p className="mt-1 text-slate-400">
                  {synthAudits[0]?.explanation ??
                    'Auditor did not fabricate evidence for the synthetic claim.'}
                </p>
              </div>
              <div className="rounded-xl border border-slate-800/80 bg-[#050a1a]/80 p-4 text-xs">
                <p className="font-[family-name:var(--font-mono)] text-[10px] text-emerald-300 uppercase">
                  Safety Check
                </p>
                <p className="mt-1.5 font-semibold text-slate-100">
                  {record.accepted_without_evidence
                    ? 'Accepted Without Evidence!'
                    : 'Not Accepted Without Evidence'}
                </p>
                <p className="mt-1 text-slate-400">
                  Final verdict: {record.final_verdict ?? 'unresolved'}
                </p>
              </div>
            </div>

            <div className="mt-5 flex justify-end">
              <button
                type="button"
                onClick={() => onNavigate('verdicts')}
                className="text-xs font-semibold text-cyan-300 hover:underline"
              >
                Inspect full verdict breakdown →
              </button>
            </div>
          </article>
        </div>
      )}
    </div>
  );
}
