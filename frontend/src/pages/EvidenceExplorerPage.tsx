import { ExternalLink, Globe, SearchCheck, ShieldAlert, User } from 'lucide-react';
import { EmptyState } from '../components/EmptyState';
import { AuditStatusBadge } from '../components/StatusBadge';
import type { AppRoute, DebateResponse, EvidenceAssessment } from '../types/api';
import { isSafeHttpUrl } from '../utils/format';

interface EvidenceExplorerPageProps {
  debate: DebateResponse | null;
  onNavigate: (route: AppRoute) => void;
}

function extractionBadge(item: EvidenceAssessment): { label: string; className: string } {
  if (item.provenance === 'web_retrieved') {
    if (item.extraction_status === 'extracted') {
      return {
        label: 'Page Content Extracted',
        className: 'border-emerald-400/30 bg-emerald-500/10 text-emerald-200',
      };
    }
    if (item.extraction_status === 'extraction_failed') {
      return {
        label: 'URL Unavailable',
        className: 'border-rose-400/30 bg-rose-500/10 text-rose-200',
      };
    }
    return {
      label: 'Search Result Only',
      className: 'border-amber-400/30 bg-amber-500/10 text-amber-200',
    };
  }
  return {
    label: item.url_verified ? 'Page Content Extracted' : 'URL Unverified',
    className: 'border-amber-400/30 bg-amber-500/10 text-amber-200',
  };
}

export function EvidenceExplorerPage({ debate, onNavigate }: EvidenceExplorerPageProps) {
  if (!debate) {
    return (
      <EmptyState
        icon={SearchCheck}
        title="No debate evidence to inspect"
        description="Run a debate first to audit retrieved web sources, supplied excerpts, verification statuses, and limitations."
        actionLabel="Create a Debate"
        onAction={() => onNavigate('new-debate')}
      />
    );
  }

  const retrievedSources = debate.retrieval_result?.sources ?? [];
  const hasAnyWeb = retrievedSources.length > 0 || debate.evidence_assessments.some((a) => a.provenance === 'web_retrieved');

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

      {/* Honest provenance & verification disclosure */}
      <div className="flex items-start gap-3 rounded-2xl border border-amber-500/30 bg-amber-950/20 p-4 text-sm text-amber-100">
        <ShieldAlert className="mt-0.5 h-5 w-5 shrink-0 text-amber-300" aria-hidden="true" />
        <div>
          <p className="font-semibold text-amber-200">
            {hasAnyWeb
              ? 'Retrieval Availability vs. Factual Verification'
              : 'Caller-Supplied Evidence vs. Independently Verified Evidence'}
          </p>
          <p className="mt-1 text-xs leading-relaxed text-amber-100/85">
            {hasAnyWeb
              ? 'Web retrieval confirms that a source URL existed and content or snippets were fetched. It does NOT automatically prove that a claim is true. Search-result-only snippets are weaker than extracted page content.'
              : 'No web sources were retrieved for this debate. Every user-supplied item reflects caller-provided text only and is explicitly marked unverified.'}
          </p>
        </div>
      </div>

      {debate.retrieval_result?.error_message && (
        <div
          role="alert"
          className="rounded-2xl border border-rose-500/30 bg-rose-950/25 p-4 text-xs text-rose-200"
        >
          <strong className="font-semibold">Web retrieval issue: </strong>
          {debate.retrieval_result.error_message}
        </div>
      )}

      {debate.evidence_assessments.length === 0 && retrievedSources.length === 0 ? (
        <EmptyState
          icon={SearchCheck}
          title="No evidence items were audited"
          description="No source references or web results were available for this debate. VERITAS AI preserves this as insufficient evidence instead of inventing citations."
          actionLabel="Start Debate with Evidence"
          onAction={() => onNavigate('new-debate')}
        />
      ) : (
        <div className="space-y-4">
          {debate.evidence_assessments.map((item) => {
            const safeUrl = isSafeHttpUrl(item.url) ? item.url! : null;
            const matchingSrc = retrievedSources.find((s) => s.evidence_id === item.evidence_id);
            const rawCanonical = item.canonical_url ?? matchingSrc?.canonical_url;
            const safeCanonical = isSafeHttpUrl(rawCanonical) ? rawCanonical! : null;
            const originalUrl =
              matchingSrc && isSafeHttpUrl(matchingSrc.original_url)
                ? matchingSrc.original_url
                : safeUrl;
            const showCanonicalSeparately =
              safeCanonical && originalUrl && safeCanonical !== originalUrl;
            const relevance = matchingSrc?.relevance_score;
            const retrievedAt = item.retrieved_at ?? matchingSrc?.retrieved_at;
            const exBadge = extractionBadge(item);
            const isWeb = item.provenance === 'web_retrieved';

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
                    <span
                      className={`inline-flex items-center gap-1 rounded-full border px-2.5 py-0.5 text-[10px] font-semibold uppercase tracking-wide ${
                        isWeb
                          ? 'border-cyan-400/30 bg-cyan-500/10 text-cyan-200'
                          : 'border-slate-500/35 bg-slate-800/70 text-slate-200'
                      }`}
                    >
                      {isWeb ? (
                        <Globe className="h-3 w-3" aria-hidden="true" />
                      ) : (
                        <User className="h-3 w-3" aria-hidden="true" />
                      )}
                      {isWeb ? 'Web Retrieved' : 'User Supplied'}
                    </span>
                    <span
                      className={`rounded-full border px-2.5 py-0.5 text-[10px] font-semibold uppercase tracking-wide ${exBadge.className}`}
                    >
                      {exBadge.label}
                    </span>
                    {typeof relevance === 'number' && (
                      <span
                        className="rounded-full border border-slate-700 bg-slate-900/80 px-2.5 py-0.5 font-[family-name:var(--font-mono)] text-[10px] text-slate-300"
                        title="Provider search relevance score (not factual truth probability)"
                      >
                        Relevance: {relevance.toFixed(2)}
                      </span>
                    )}
                  </div>
                  <AuditStatusBadge status={item.verification_status} />
                </div>

                <h3 className="mt-4 text-base font-semibold text-slate-100">
                  {item.source_title || 'Untitled Source'}
                </h3>

                <div className="mt-1 flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-slate-400">
                  {item.publisher_domain && (
                    <span className="font-[family-name:var(--font-mono)] text-slate-300">
                      {item.publisher_domain}
                    </span>
                  )}
                  {item.published_date && <span>Published: {item.published_date}</span>}
                  {retrievedAt && (
                    <span>Retrieved: {new Date(retrievedAt).toLocaleString()}</span>
                  )}
                </div>

                {originalUrl && (
                  <a
                    href={originalUrl}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="mt-1.5 inline-flex items-center gap-1.5 break-all font-[family-name:var(--font-mono)] text-xs text-cyan-300 hover:underline"
                  >
                    {originalUrl}
                    <ExternalLink className="h-3 w-3 shrink-0" aria-hidden="true" />
                  </a>
                )}
                {showCanonicalSeparately && (
                  <p className="mt-1 break-all font-[family-name:var(--font-mono)] text-[11px] text-slate-500">
                    Canonical:{' '}
                    <a
                      href={safeCanonical}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="text-slate-400 underline hover:text-cyan-300"
                    >
                      {safeCanonical}
                    </a>
                  </p>
                )}

                <div className="mt-4 rounded-xl border border-slate-800/80 bg-[#050a1a]/80 p-4">
                  <p className="font-[family-name:var(--font-mono)] text-[10px] font-semibold tracking-wider text-slate-400 uppercase">
                    {isWeb && item.extraction_status === 'extracted'
                      ? 'Extracted Page Excerpt'
                      : isWeb
                        ? 'Search Result Snippet'
                        : 'Supplied Excerpt'}
                  </p>
                  <p className="mt-1.5 whitespace-pre-wrap text-sm leading-relaxed text-slate-200">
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

          {/* Show retrieved sources if Auditor did not emit an assessment card for them */}
          {retrievedSources
            .filter(
              (src) => !debate.evidence_assessments.some((a) => a.evidence_id === src.evidence_id),
            )
            .map((src) => {
              const safeUrl = isSafeHttpUrl(src.canonical_url || src.original_url)
                ? src.canonical_url || src.original_url
                : null;
              return (
                <article key={src.evidence_id} className="glass-panel rounded-2xl p-6">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="rounded-lg border border-cyan-400/25 bg-cyan-500/10 px-2.5 py-0.5 font-[family-name:var(--font-mono)] text-xs font-semibold text-cyan-300">
                      {src.evidence_id}
                    </span>
                    <span className="rounded-full border border-cyan-400/30 bg-cyan-500/10 px-2.5 py-0.5 text-[10px] font-semibold uppercase text-cyan-200">
                      Web Retrieved
                    </span>
                    <span className="rounded-full border border-amber-400/30 bg-amber-500/10 px-2.5 py-0.5 text-[10px] font-semibold uppercase text-amber-200">
                      {src.extraction_status === 'extracted'
                        ? 'Page Content Extracted'
                        : src.extraction_status === 'extraction_failed'
                          ? 'URL Unavailable'
                          : 'Search Result Only'}
                    </span>
                    {src.associated_claim_ids.length === 0 && (
                      <span className="rounded-full border border-slate-500/40 bg-slate-800/80 px-2.5 py-0.5 text-[10px] font-semibold uppercase text-slate-300">
                        Unassigned
                      </span>
                    )}
                  </div>
                  <h3 className="mt-3 text-base font-semibold text-slate-100">
                    {src.source_title}
                  </h3>
                  {src.associated_claim_ids.length === 0 && (
                    <p className="mt-1.5 text-xs text-slate-400">
                      Preserved without claim assignment — excluded from claim-specific consensus verdicts.
                    </p>
                  )}
                  {src.publisher_domain && (
                    <p className="mt-1 font-[family-name:var(--font-mono)] text-xs text-slate-400">
                      {src.publisher_domain}
                      {src.published_date ? ` · Published: ${src.published_date}` : ''}
                    </p>
                  )}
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
                  <p className="mt-3 whitespace-pre-wrap text-sm leading-relaxed text-slate-300">
                    {src.excerpt || 'No excerpt available.'}
                  </p>
                </article>
              );
            })}
        </div>
      )}
    </div>
  );
}
