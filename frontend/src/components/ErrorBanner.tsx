import { AlertTriangle, RefreshCw } from 'lucide-react';
import type { ApiError } from '../services/api';

interface ErrorBannerProps {
  error: ApiError | string;
  onRetry?: () => void;
}

export function ErrorBanner({ error, onRetry }: ErrorBannerProps) {
  const message = typeof error === 'string' ? error : error.message;
  const status = typeof error === 'string' ? null : error.status;
  const code = typeof error === 'string' ? null : error.code;
  const requestId = typeof error === 'string' ? undefined : error.requestId;

  return (
    <div
      role="alert"
      className="rounded-2xl border border-rose-500/35 bg-rose-950/30 p-5 backdrop-blur-md"
    >
      <div className="flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
        <div className="flex items-start gap-3">
          <div className="mt-0.5 rounded-lg border border-rose-400/30 bg-rose-500/15 p-2 text-rose-300">
            <AlertTriangle className="h-4 w-4" aria-hidden="true" />
          </div>
          <div>
            <h4 className="text-sm font-semibold text-rose-200">
              {status ? `Request Error (HTTP ${status})` : 'Request Error'}
            </h4>
            <p className="mt-1 text-sm leading-relaxed text-rose-100/90">{message}</p>
            {(code || requestId) && (
              <p className="mt-2 font-[family-name:var(--font-mono)] text-[11px] text-rose-300/75">
                {code ? `code: ${code}` : ''}
                {code && requestId ? ' · ' : ''}
                {requestId ? `request_id: ${requestId}` : ''}
              </p>
            )}
          </div>
        </div>
        {onRetry && (
          <button
            type="button"
            onClick={onRetry}
            className="inline-flex shrink-0 items-center justify-center gap-2 rounded-xl border border-rose-400/30 bg-rose-500/15 px-4 py-2 text-xs font-semibold text-rose-100 transition hover:bg-rose-500/25"
          >
            <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
            Retry
          </button>
        )}
      </div>
    </div>
  );
}
