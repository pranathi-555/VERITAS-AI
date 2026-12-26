import { useState, type ReactNode } from 'react';
import {
  Activity,
  FlaskConical,
  LayoutDashboard,
  Menu,
  PlusCircle,
  Scale,
  SearchCheck,
  X,
} from 'lucide-react';
import { BrandMark } from '../components/BrandMark';
import type { BackendHealthState } from '../hooks/useBackendHealth';
import type { AppRoute } from '../types/api';

interface CommandLayoutProps {
  route: AppRoute;
  onNavigate: (route: AppRoute) => void;
  healthState: BackendHealthState;
  hasActiveDebate: boolean;
  children: ReactNode;
}

const NAV_ITEMS: { id: AppRoute; label: string; icon: typeof LayoutDashboard }[] = [
  { id: 'dashboard', label: 'Command Center', icon: LayoutDashboard },
  { id: 'new-debate', label: 'New Debate', icon: PlusCircle },
  { id: 'live-debate', label: 'Debate Room', icon: Activity },
  { id: 'evidence', label: 'Evidence Explorer', icon: SearchCheck },
  { id: 'verdicts', label: 'Consensus & Verdicts', icon: Scale },
  { id: 'adversarial', label: 'Adversarial Lab', icon: FlaskConical },
];

export function CommandLayout({
  route,
  onNavigate,
  healthState,
  hasActiveDebate,
  children,
}: CommandLayoutProps) {
  const [mobileOpen, setMobileOpen] = useState(false);

  const handleNav = (target: AppRoute) => {
    onNavigate(target);
    setMobileOpen(false);
  };

  const connectionColor =
    healthState.status === 'online'
      ? 'bg-emerald-400'
      : healthState.status === 'checking'
        ? 'bg-cyan-400 animate-pulse'
        : 'bg-rose-400';

  const connectionLabel =
    healthState.status === 'online'
      ? 'Backend Online'
      : healthState.status === 'checking'
        ? 'Checking Backend…'
        : 'Backend Offline';

  const sidebarContent = (
    <div className="flex h-full flex-col justify-between p-5">
      <div>
        <button
          type="button"
          onClick={() => handleNav('landing')}
          className="mb-8 block rounded-xl text-left transition hover:opacity-90"
          aria-label="Return to VERITAS AI landing page"
        >
          <BrandMark />
        </button>

        <nav aria-label="Primary Navigation" className="space-y-1.5">
          {NAV_ITEMS.map(({ id, label, icon: Icon }) => {
            const active = route === id;
            const showDot =
              hasActiveDebate && (id === 'live-debate' || id === 'evidence' || id === 'verdicts');
            return (
              <button
                key={id}
                type="button"
                onClick={() => handleNav(id)}
                aria-current={active ? 'page' : undefined}
                className={`flex w-full items-center justify-between rounded-xl px-3.5 py-2.5 text-sm font-medium transition ${
                  active
                    ? 'border border-blue-400/30 bg-gradient-to-r from-blue-600/20 to-violet-600/15 text-white shadow-[0_0_20px_rgba(59,130,246,0.12)]'
                    : 'border border-transparent text-slate-400 hover:bg-slate-800/45 hover:text-slate-100'
                }`}
              >
                <span className="flex items-center gap-3">
                  <Icon
                    className={`h-4 w-4 ${active ? 'text-cyan-300' : 'text-slate-500'}`}
                    aria-hidden="true"
                  />
                  {label}
                </span>
                {showDot && (
                  <span
                    className="h-1.5 w-1.5 rounded-full bg-cyan-300"
                    title="Active debate loaded"
                    aria-hidden="true"
                  />
                )}
              </button>
            );
          })}
        </nav>
      </div>

      <div className="mt-8 rounded-2xl border border-slate-800/80 bg-[#060b1c]/80 p-4">
        <div className="flex items-center gap-2.5">
          <span className={`h-2 w-2 rounded-full ${connectionColor}`} aria-hidden="true" />
          <span className="text-xs font-semibold text-slate-200">{connectionLabel}</span>
        </div>
        <p className="mt-2 font-[family-name:var(--font-mono)] text-[11px] text-slate-400">
          {healthState.health
            ? `Model: ${healthState.health.gemini_model}`
            : 'No live connection yet'}
        </p>
        <p className="mt-1 text-[11px] text-slate-500">
          {healthState.health?.gemini_configured
            ? 'Gemini API key configured'
            : healthState.status === 'online'
              ? 'Gemini key not configured'
              : 'Backend not yet reachable'}
        </p>
      </div>
    </div>
  );

  return (
    <div className="min-h-screen lg:flex">
      {/* Desktop sidebar */}
      <aside className="hidden lg:fixed lg:inset-y-0 lg:left-0 lg:z-30 lg:block lg:w-68 lg:border-r lg:border-slate-800/70 lg:bg-[#050918]/90 lg:backdrop-blur-xl">
        {sidebarContent}
      </aside>

      {/* Mobile top bar */}
      <header className="sticky top-0 z-30 flex items-center justify-between border-b border-slate-800/70 bg-[#050918]/90 px-4 py-3 backdrop-blur-xl lg:hidden">
        <button
          type="button"
          onClick={() => handleNav('landing')}
          className="rounded-lg text-left"
          aria-label="Go to landing page"
        >
          <BrandMark />
        </button>
        <button
          type="button"
          onClick={() => setMobileOpen((prev) => !prev)}
          className="inline-flex h-10 w-10 items-center justify-center rounded-xl border border-slate-700/70 bg-slate-900/70 text-slate-200"
          aria-label={mobileOpen ? 'Close navigation menu' : 'Open navigation menu'}
          aria-expanded={mobileOpen}
        >
          {mobileOpen ? <X className="h-5 w-5" /> : <Menu className="h-5 w-5" />}
        </button>
      </header>

      {/* Mobile navigation drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-40 lg:hidden">
          <div
            className="absolute inset-0 bg-black/70 backdrop-blur-sm"
            onClick={() => setMobileOpen(false)}
            aria-hidden="true"
          />
          <aside className="relative h-full w-72 border-r border-slate-800/80 bg-[#050918]">
            <button
              type="button"
              onClick={() => setMobileOpen(false)}
              className="absolute top-4 right-4 rounded-lg p-2 text-slate-400 hover:text-white"
              aria-label="Close menu"
            >
              <X className="h-5 w-5" />
            </button>
            {sidebarContent}
          </aside>
        </div>
      )}

      {/* Main workspace */}
      <main className="flex-1 lg:pl-68">
        <div className="mx-auto max-w-6xl px-4 py-6 sm:px-6 lg:px-10 lg:py-9">{children}</div>
      </main>
    </div>
  );
}
