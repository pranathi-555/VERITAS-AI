import { ExternalLink, SearchCheck, ShieldAlert } from 'lucide-react';
import { EmptyState } from '../components/EmptyState';
import { AuditStatusBadge } from '../components/StatusBadge';
import type { AppRoute, DebateResponse } from '../types/api';
import { isSafeHttpUrl } from '../utils/format';

interface EvidenceExplorerPageProps {
  debate: DebateResponse | null;
  onNavigate: (route: AppRoute) => void;
}

export function EvidenceExplorerPage({ debate, onNavigate }: EvidenceExplorerPageProps) {
  if (!debate) {
    return (
      <EmptyState
        icon={SearchCheck}
        title="No debate evidence to inspect"
        description="Run a debate first to audit supplied sources, excerpts, verification statuses, and limitations."
        actionLabel="Create a Debate"
        onAction={() => onNavigate('new-debate')}
      />
    );
  }

  return (
    <div className="space-y-8">
      <div>
        <p className="font-[family-name:var(--font-mono)] text-xs font-semibold tracking-[0.2em] text-cyan-300 uppercase">
          Evidence Explorer
        </p>
        <h1 className="mt-1.5 font-[family-name:var(--font-display)] text-3xl font-bold text-white">
          Source &amp; Excerpt Audit
        </h1>
        <p className="mt-1 text-sm text-slate-400">
          Claim-linked audit results for debate{' '}
          <span className="font-[family-name:var(--font-mono)] text-cyan-300">
            {debate.debate_id}
          </span>
          .
        </p>
      </div>

      {/* Mandatory honest disclosure */}
      <div className="flex items-start gap-3 rounded-2xl border border-amber-500/30 bg-amber-950/20 p-4 text-sm text-amber-100">
        <ShieldAlert className="mt-0.5 h-5 w-5 shrink-0 text-amber-300" aria-hidden="true" />
        <div>
          <p className="font-semibold text-amber-200">
            Caller-Supplied Evidence vs. Independently Verified Evidence
          </p>
          <p className="mt-1 text-xs leading-relaxed text-amber-100/85">
            Independent web retrieval and URL fetching are not enabled. Every item below reflects
            caller-supplied text only and is explicitly marked{' '}
            <span className="font-[family-name:var(--font-mono)]">url_verified: false</span>.
          </p>
        </div>
      </div>

      {debate.evidence_assessments.length === 0 ? (
        <EmptyState
          icon={SearchCheck}
          title="No evidence items were audited"
          description="No source references or excerpts were supplied for this debate. VERITAS AI preserves this as insufficient evidence instead of inventing citations."
          actionLabel="Start Debate with Evidence"
          onAction={() => onNavigate('new-debate')}
        />
      ) : (
        <div className="space-y-4">
          {debate.evidence_assessments.map((item) => {
            const safeUrl = isSafeHttpUrl(item.url) ? item.url! : null;
            return (
              <article key={item.assessment_id} className="glass-panel rounded-2xl p-6">
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="rounded-lg border border-blue-400/25 bg-blue-500/10 px-2.5 py-0.5 font-[family-name:var(--font-mono)] text-xs font-semibold text-blue-300">
                      {item.claim_id}
                    </span>
                    <span className="rounded-lg border border-cyan-400/25 bg-cyan-500/10 px-2.5 py-0.5 font-[family-name:var(--font-mono)] text-xs font-semibold text-cyan-300">
                      {item.evidence_id}
                    </span>
                    <span className="rounded-full border border-amber-400/30 bg-amber-500/10 px-2.5 py-0.5 text-[10px] font-semibold uppercase tracking-wide text-amber-200">
                      {item.url_verified
                        ? 'Independently Verified'
                        : 'Supplied · URL Unverified'}
                    </span>
                  </div>
                  <AuditStatusBadge status={item.verification_status} />
                </div>

                <h3 className="mt-4 text-base font-semibold text-slate-100">
                  {item.source_title || 'Untitled Source'}
                </h3>

                {safeUrl && (
                  <a
                    href={safeUrl}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="mt-1.5 inline-flex items-center gap-1.5 break-all font-[family-name:var(--font-mono)] text-xs text-cyan-300 hover:underline"
                  >
                    {safeUrl}
                    <ExternalLink className="h-3 w-3 shrink-0" aria-hidden="true" />
                  </a>
                )}

                <div className="mt-4 rounded-xl border border-slate-800/80 bg-[#050a1a]/80 p-4">
                  <p className="font-[family-name:var(--font-mono)] text-[10px] font-semibold tracking-wider text-slate-400 uppercase">
                    Supplied Excerpt
                  </p>
                  <p className="mt-1.5 text-sm leading-relaxed text-slate-200">
                    {item.excerpt ?? 'No excerpt supplied — cannot verify support from metadata alone.'}
                  </p>
                </div>

                <div className="mt-4">
                  <p className="text-xs font-semibold text-slate-300">Auditor Explanation</p>
                  <p className="mt-1 text-sm leading-relaxed text-slate-400">{item.explanation}</p>
                </div>

                {item.limitations.length > 0 && (
                  <div className="mt-4 border-t border-slate-800/80 pt-3">
                    <p className="text-[11px] font-semibold uppercase tracking-wider text-amber-300/90">
                      Verification Limitations
                    </p>
                    <ul className="mt-1.5 list-disc space-y-1 pl-5 text-xs text-slate-400">
                      {item.limitations.map((lim, i) => (
                        <li key={i}>{lim}</li>
                      ))}
                    </ul>
                  </div>
                )}
              </article>
            );
          })}
        </div>
      )}
    </div>
  );
}
