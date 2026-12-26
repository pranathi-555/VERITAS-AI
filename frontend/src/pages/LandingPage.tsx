import { motion } from 'framer-motion';
import {
  ArrowRight,
  BrainCircuit,
  Scale,
  SearchCheck,
  ShieldAlert,
  Sparkles,
} from 'lucide-react';
import { BrandMark } from '../components/BrandMark';
import { NeuralConstellation } from '../components/NeuralConstellation';
import type { AppRoute } from '../types/api';

interface LandingPageProps {
  onNavigate: (route: AppRoute) => void;
  backendOnline: boolean;
}

const ARCHITECTURE_PILLARS = [
  {
    icon: BrainCircuit,
    role: '01 · RESEARCHER AGENT',
    title: 'Atomic Claim Extraction',
    accent: 'text-blue-300 border-blue-400/25 bg-blue-500/10',
    description:
      'Breaks complex questions into testable claims, separates facts from hypotheses, and identifies exactly what evidence is needed without inventing citations.',
  },
  {
    icon: ShieldAlert,
    role: '02 · CHALLENGER AGENT',
    title: 'Adversarial Critique',
    accent: 'text-violet-300 border-violet-400/25 bg-violet-500/10',
    description:
      'Independently probes assumptions, scope limits, ambiguities, and plausible counterarguments. Disagreement alone is never treated as factual refutation.',
  },
  {
    icon: SearchCheck,
    role: '03 · EVIDENCE AUDITOR',
    title: 'Strict Source Verification',
    accent: 'text-cyan-300 border-cyan-400/25 bg-cyan-500/10',
    description:
      'Evaluates supplied excerpts directly against claims, rejects fabricated evidence IDs, and flags URL-only citations without excerpts as unverified.',
  },
  {
    icon: Scale,
    role: '04 · CONSENSUS ENGINE',
    title: 'Deterministic Verdict Rules',
    accent: 'text-emerald-300 border-emerald-400/25 bg-emerald-500/10',
    description:
      'Explicit Python decision logic — never majority voting and never another LLM call. Every verdict includes its rule ID, explanation, and limitations.',
  },
];

export function LandingPage({ onNavigate, backendOnline }: LandingPageProps) {
  const scrollToHowItWorks = () => {
    document.getElementById('how-it-works')?.scrollIntoView({ behavior: 'smooth' });
  };

  return (
    <div className="relative min-h-screen overflow-x-clip">
      <div className="grid-backdrop pointer-events-none fixed inset-0 opacity-40" aria-hidden="true" />

      {/* Top Navigation */}
      <header className="relative z-20 mx-auto flex max-w-6xl items-center justify-between px-4 py-6 sm:px-6 lg:px-8">
        <BrandMark />
        <div className="flex items-center gap-3">
          <span className="hidden items-center gap-2 rounded-full border border-slate-700/70 bg-slate-900/60 px-3 py-1.5 text-xs text-slate-300 sm:inline-flex">
            <span
              className={`h-1.5 w-1.5 rounded-full ${backendOnline ? 'bg-emerald-400' : 'bg-slate-500'}`}
              aria-hidden="true"
            />
            {backendOnline ? 'API Connected' : 'Local API Standby'}
          </span>
          <button
            type="button"
            onClick={() => onNavigate('dashboard')}
            className="rounded-xl border border-slate-700/80 bg-slate-900/70 px-4 py-2 text-xs font-semibold text-slate-200 transition hover:border-cyan-400/40 hover:text-white"
          >
            Command Center
          </button>
        </div>
      </header>

      {/* Hero Section */}
      <section className="relative z-10 mx-auto max-w-6xl px-4 pt-10 pb-20 sm:px-6 lg:px-8 lg:pt-16">
        <div className="grid items-center gap-12 lg:grid-cols-12">
          <motion.div
            initial={{ opacity: 0, y: 18 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.55, ease: 'easeOut' }}
            className="lg:col-span-6"
          >
            <div className="inline-flex items-center gap-2 rounded-full border border-cyan-400/25 bg-cyan-500/10 px-3.5 py-1.5 text-[11px] font-semibold tracking-[0.16em] text-cyan-200 uppercase">
              <Sparkles className="h-3.5 w-3.5" aria-hidden="true" />
              PS 02 · Multi-Agent Debate &amp; Consensus
            </div>

            <h1 className="mt-6 font-[family-name:var(--font-display)] text-4xl font-bold tracking-tight text-white sm:text-5xl lg:text-[3.5rem] lg:leading-[1.08]">
              <span className="text-gradient-veritas">VERITAS AI</span>
            </h1>

            <p className="mt-3 font-[family-name:var(--font-mono)] text-xs font-semibold tracking-[0.22em] text-blue-300/90 uppercase sm:text-sm">
              THE INTELLIGENCE BEHIND THE TRUTH.
            </p>

            <p className="mt-6 max-w-xl text-base leading-relaxed text-slate-300 sm:text-lg">
              Three independent AI agents investigate, challenge, and audit claims against
              supplied evidence before a deterministic consensus engine issues an explainable,
              rule-backed verdict.
            </p>

            <div className="mt-9 flex flex-wrap items-center gap-4">
              <button
                type="button"
                onClick={() => onNavigate('new-debate')}
                className="inline-flex items-center justify-center gap-2.5 rounded-2xl bg-gradient-to-r from-blue-600 via-indigo-600 to-violet-600 px-6 py-3.5 text-sm font-semibold tracking-wide text-white shadow-[0_0_32px_rgba(79,70,229,0.4)] transition hover:from-blue-500 hover:to-violet-500"
              >
                START A DEBATE
                <ArrowRight className="h-4 w-4" aria-hidden="true" />
              </button>

              <button
                type="button"
                onClick={scrollToHowItWorks}
                className="inline-flex items-center justify-center rounded-2xl border border-slate-700/80 bg-slate-900/60 px-6 py-3.5 text-sm font-semibold tracking-wide text-slate-200 backdrop-blur-md transition hover:border-cyan-400/40 hover:text-white"
              >
                EXPLORE HOW IT WORKS
              </button>
            </div>
          </motion.div>

          <motion.div
            initial={{ opacity: 0, scale: 0.97 }}
            animate={{ opacity: 1, scale: 1 }}
            transition={{ duration: 0.65, ease: 'easeOut', delay: 0.1 }}
            className="lg:col-span-6"
          >
            <NeuralConstellation />
          </motion.div>
        </div>
      </section>

      {/* Architecture Section */}
      <section
        id="how-it-works"
        className="relative z-10 mx-auto max-w-6xl px-4 py-16 sm:px-6 lg:px-8"
      >
        <div className="max-w-2xl">
          <p className="font-[family-name:var(--font-mono)] text-xs font-semibold tracking-[0.2em] text-cyan-300 uppercase">
            System Architecture
          </p>
          <h2 className="mt-3 font-[family-name:var(--font-display)] text-3xl font-bold tracking-tight text-white sm:text-4xl">
            Built to verify evidence, not reward consensus bias.
          </h2>
          <p className="mt-3 text-sm leading-relaxed text-slate-400 sm:text-base">
            Every claim runs sequentially through specialized roles with strict JSON validation,
            prompt-injection guards, and transparent audit trails.
          </p>
        </div>

        <div className="mt-10 grid gap-5 md:grid-cols-2">
          {ARCHITECTURE_PILLARS.map(({ icon: Icon, role, title, accent, description }) => (
            <article
              key={role}
              className="glass-panel glass-panel-hover rounded-2xl p-6"
            >
              <div className={`inline-flex rounded-xl border p-2.5 ${accent}`}>
                <Icon className="h-5 w-5" aria-hidden="true" />
              </div>
              <p className="mt-4 font-[family-name:var(--font-mono)] text-[11px] font-semibold tracking-[0.16em] text-slate-400">
                {role}
              </p>
              <h3 className="mt-1.5 font-[family-name:var(--font-display)] text-xl font-semibold text-slate-100">
                {title}
              </h3>
              <p className="mt-2.5 text-sm leading-relaxed text-slate-400">{description}</p>
            </article>
          ))}
        </div>
      </section>

      {/* Footer */}
      <footer className="relative z-10 mt-12 border-t border-slate-800/70 bg-[#040712]/80">
        <div className="mx-auto flex max-w-6xl flex-col items-start justify-between gap-4 px-4 py-8 text-xs text-slate-500 sm:flex-row sm:items-center sm:px-6 lg:px-8">
          <div className="flex items-center gap-3">
            <BrandMark compact />
            <span>VERITAS AI — Adversarial Multi-Agent Intelligence &amp; Evidence Verification</span>
          </div>
          <span className="font-[family-name:var(--font-mono)] text-slate-400">
            Deterministic Rules · Unverified URLs Clearly Disclosed
          </span>
        </div>
      </footer>
    </div>
  );
}
