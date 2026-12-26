interface BrandMarkProps {
  compact?: boolean;
}

export function BrandMark({ compact = false }: BrandMarkProps) {
  return (
    <div className="inline-flex items-center gap-3 select-none">
      <div className="relative flex h-9 w-9 items-center justify-center rounded-xl border border-cyan-400/30 bg-gradient-to-br from-blue-500/20 via-violet-500/20 to-cyan-500/15 shadow-[0_0_24px_rgba(59,130,246,0.22)]">
        <svg
          width="20"
          height="20"
          viewBox="0 0 24 24"
          fill="none"
          aria-hidden="true"
          className="text-cyan-300"
        >
          <path
            d="M12 2.5L20 6.8V13.2C20 17.6 16.6 20.6 12 22C7.4 20.6 4 17.6 4 13.2V6.8L12 2.5Z"
            stroke="url(#veritas-grad)"
            strokeWidth="1.75"
            strokeLinejoin="round"
          />
          <path
            d="M8.5 10.5L12 16L15.5 10.5"
            stroke="#e2e8f0"
            strokeWidth="1.9"
            strokeLinecap="round"
            strokeLinejoin="round"
          />
          <circle cx="12" cy="7.5" r="1.35" fill="#22d3ee" />
          <defs>
            <linearGradient id="veritas-grad" x1="4" y1="2.5" x2="20" y2="22" gradientUnits="userSpaceOnUse">
              <stop stopColor="#60a5fa" />
              <stop offset="0.5" stopColor="#a78bfa" />
              <stop offset="1" stopColor="#22d3ee" />
            </linearGradient>
          </defs>
        </svg>
      </div>
      {!compact && (
        <div className="flex flex-col leading-none">
          <span className="font-[family-name:var(--font-display)] text-base font-bold tracking-[0.14em] text-slate-100">
            VERITAS <span className="text-cyan-300">AI</span>
          </span>
          <span className="mt-1 text-[10px] font-medium tracking-[0.18em] text-slate-400 uppercase">
            Evidence Intelligence
          </span>
        </div>
      )}
    </div>
  );
}
