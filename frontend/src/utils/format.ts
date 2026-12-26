import type { EvidenceAuditStatus, OverallDebateStatus, VerdictStatus } from '../types/api';

export function isSafeHttpUrl(url?: string | null): boolean {
  if (!url) return false;
  try {
    const parsed = new URL(url.trim());
    return parsed.protocol === 'http:' || parsed.protocol === 'https:';
  } catch {
    return false;
  }
}

export function formatLatency(ms?: number | null): string {
  if (ms === undefined || ms === null || Number.isNaN(ms)) return '—';
  if (ms >= 1000) return `${(ms / 1000).toFixed(2)}s`;
  return `${Math.round(ms)}ms`;
}

export function formatUtcTime(iso?: string): string {
  if (!iso) return '—';
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return iso;
  return date.toLocaleTimeString([], {
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
    hour12: false,
  });
}

export function humanizeLabel(value: string): string {
  return value.replace(/_/g, ' ').replace(/\b\w/g, (c) => c.toUpperCase());
}

export const VERDICT_META: Record<
  VerdictStatus,
  { label: string; badgeClass: string; borderClass: string; description: string }
> = {
  accepted: {
    label: 'Accepted',
    badgeClass: 'bg-emerald-500/15 text-emerald-300 border-emerald-400/30',
    borderClass: 'border-emerald-500/25',
    description: 'Adequate supporting excerpt(s) with no unresolved contradiction.',
  },
  rejected: {
    label: 'Rejected',
    badgeClass: 'bg-rose-500/15 text-rose-300 border-rose-400/30',
    borderClass: 'border-rose-500/25',
    description: 'Directly contradicted by identifiable supplied excerpt(s).',
  },
  contested: {
    label: 'Contested',
    badgeClass: 'bg-amber-500/15 text-amber-300 border-amber-400/30',
    borderClass: 'border-amber-500/25',
    description: 'Conflicting evidence or high-severity challenge against support.',
  },
  unresolved: {
    label: 'Unresolved',
    badgeClass: 'bg-violet-500/15 text-violet-300 border-violet-400/30',
    borderClass: 'border-violet-500/25',
    description: 'Partial evidence, material challenge, or incomplete agent run.',
  },
  insufficient_evidence: {
    label: 'Insufficient Evidence',
    badgeClass: 'bg-slate-500/20 text-slate-300 border-slate-400/25',
    borderClass: 'border-slate-500/20',
    description: 'Not enough verified evidence to accept or reject the claim.',
  },
};

export const AUDIT_STATUS_META: Record<
  EvidenceAuditStatus,
  { label: string; badgeClass: string }
> = {
  verified_support: {
    label: 'Supports (Excerpt)',
    badgeClass: 'bg-emerald-500/15 text-emerald-300 border-emerald-400/30',
  },
  partial_support: {
    label: 'Partial Support',
    badgeClass: 'bg-cyan-500/15 text-cyan-300 border-cyan-400/30',
  },
  contradicts_claim: {
    label: 'Contradicts Claim',
    badgeClass: 'bg-rose-500/15 text-rose-300 border-rose-400/30',
  },
  irrelevant: {
    label: 'Irrelevant',
    badgeClass: 'bg-slate-500/20 text-slate-300 border-slate-400/25',
  },
  unverified_source: {
    label: 'Unverified Source',
    badgeClass: 'bg-amber-500/15 text-amber-300 border-amber-400/30',
  },
  insufficient_evidence: {
    label: 'Insufficient Evidence',
    badgeClass: 'bg-slate-500/20 text-slate-300 border-slate-400/25',
  },
  not_assessable: {
    label: 'Not Assessable',
    badgeClass: 'bg-violet-500/15 text-violet-300 border-violet-400/30',
  },
};

export const OVERALL_STATUS_META: Record<
  OverallDebateStatus,
  { label: string; badgeClass: string }
> = {
  completed: {
    label: 'Completed',
    badgeClass: 'bg-emerald-500/15 text-emerald-300 border-emerald-400/30',
  },
  completed_with_limitations: {
    label: 'Completed with Limitations',
    badgeClass: 'bg-cyan-500/15 text-cyan-300 border-cyan-400/30',
  },
  partial: {
    label: 'Partial Run',
    badgeClass: 'bg-amber-500/15 text-amber-300 border-amber-400/30',
  },
  failed: {
    label: 'Failed',
    badgeClass: 'bg-rose-500/15 text-rose-300 border-rose-400/30',
  },
};
