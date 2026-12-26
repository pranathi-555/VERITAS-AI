import type {
  EvidenceAuditStatus,
  OverallDebateStatus,
  StageStatus,
  VerdictStatus,
} from '../types/api';
import { AUDIT_STATUS_META, OVERALL_STATUS_META, VERDICT_META } from '../utils/format';

export function VerdictBadge({ verdict }: { verdict: VerdictStatus }) {
  const meta = VERDICT_META[verdict];
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-xs font-semibold tracking-wide ${meta.badgeClass}`}
    >
      <span className="h-1.5 w-1.5 rounded-full bg-current" aria-hidden="true" />
      {meta.label}
    </span>
  );
}

export function AuditStatusBadge({ status }: { status: EvidenceAuditStatus }) {
  const meta = AUDIT_STATUS_META[status];
  return (
    <span
      className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs font-medium ${meta.badgeClass}`}
    >
      {meta.label}
    </span>
  );
}

export function OverallStatusBadge({ status }: { status: OverallDebateStatus }) {
  const meta = OVERALL_STATUS_META[status];
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full border px-3 py-1 text-xs font-semibold ${meta.badgeClass}`}
    >
      <span className="h-1.5 w-1.5 rounded-full bg-current" aria-hidden="true" />
      {meta.label}
    </span>
  );
}

const STAGE_CLASSES: Record<StageStatus, string> = {
  completed: 'bg-emerald-500/15 text-emerald-300 border-emerald-400/30',
  skipped: 'bg-slate-500/20 text-slate-300 border-slate-400/25',
  failed: 'bg-rose-500/15 text-rose-300 border-rose-400/30',
  cancelled: 'bg-amber-500/15 text-amber-300 border-amber-400/30',
};

export function StageStatusBadge({ status }: { status: StageStatus }) {
  return (
    <span
      className={`inline-flex items-center rounded-full border px-2 py-0.5 font-[family-name:var(--font-mono)] text-[10px] font-semibold uppercase tracking-wider ${STAGE_CLASSES[status]}`}
    >
      {status}
    </span>
  );
}
