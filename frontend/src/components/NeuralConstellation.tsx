import { motion, useReducedMotion } from 'framer-motion';

const NODES = [
  { id: 'researcher', label: 'RESEARCHER', sub: 'Claim Extraction', x: 115, y: 120, color: '#60a5fa' },
  { id: 'challenger', label: 'CHALLENGER', sub: 'Adversarial Critique', x: 260, y: 58, color: '#a78bfa' },
  { id: 'auditor', label: 'AUDITOR', sub: 'Excerpt Verification', x: 260, y: 185, color: '#22d3ee' },
  { id: 'consensus', label: 'CONSENSUS', sub: 'Deterministic Rules', x: 405, y: 120, color: '#34d399' },
];

const EDGES = [
  { x1: 115, y1: 120, x2: 260, y2: 58, stroke: 'url(#edge-blue-violet)', delay: 0 },
  { x1: 115, y1: 120, x2: 260, y2: 185, stroke: 'url(#edge-blue-cyan)', delay: 0.45 },
  { x1: 260, y1: 58, x2: 260, y2: 185, stroke: 'url(#edge-violet-cyan)', delay: 0.8 },
  { x1: 260, y1: 58, x2: 405, y2: 120, stroke: 'url(#edge-violet-green)', delay: 1.1 },
  { x1: 260, y1: 185, x2: 405, y2: 120, stroke: 'url(#edge-cyan-green)', delay: 1.45 },
];

const AMBIENT_POINTS = [
  [36, 48], [72, 212], [178, 22], [190, 226], [342, 28],
  [348, 218], [468, 54], [486, 178], [44, 152], [472, 122],
];

export function NeuralConstellation() {
  const prefersReduced = useReducedMotion();

  return (
    <div
      className="relative overflow-hidden rounded-3xl border border-slate-700/40 bg-[#070d20]/70 p-4 shadow-[0_24px_80px_rgba(3,7,22,0.75)] backdrop-blur-xl sm:p-6"
      aria-label="Diagram showing sequential multi-agent flow: Researcher, Challenger, Evidence Auditor, and Deterministic Consensus Engine"
    >
      <div className="pointer-events-none absolute -top-24 left-1/2 h-48 w-72 -translate-x-1/2 rounded-full bg-blue-500/15 blur-3xl" />
      <div className="pointer-events-none absolute -bottom-24 right-8 h-44 w-56 rounded-full bg-violet-500/15 blur-3xl" />

      <svg
        viewBox="0 0 520 250"
        className="relative z-10 h-auto w-full"
        role="img"
        aria-hidden="true"
      >
        <defs>
          <linearGradient id="edge-blue-violet" x1="115" y1="120" x2="260" y2="58" gradientUnits="userSpaceOnUse">
            <stop stopColor="#60a5fa" stopOpacity="0.85" />
            <stop offset="1" stopColor="#a78bfa" stopOpacity="0.85" />
          </linearGradient>
          <linearGradient id="edge-blue-cyan" x1="115" y1="120" x2="260" y2="185" gradientUnits="userSpaceOnUse">
            <stop stopColor="#60a5fa" stopOpacity="0.7" />
            <stop offset="1" stopColor="#22d3ee" stopOpacity="0.8" />
          </linearGradient>
          <linearGradient id="edge-violet-cyan" x1="260" y1="58" x2="260" y2="185" gradientUnits="userSpaceOnUse">
            <stop stopColor="#a78bfa" stopOpacity="0.65" />
            <stop offset="1" stopColor="#22d3ee" stopOpacity="0.65" />
          </linearGradient>
          <linearGradient id="edge-violet-green" x1="260" y1="58" x2="405" y2="120" gradientUnits="userSpaceOnUse">
            <stop stopColor="#a78bfa" stopOpacity="0.75" />
            <stop offset="1" stopColor="#34d399" stopOpacity="0.85" />
          </linearGradient>
          <linearGradient id="edge-cyan-green" x1="260" y1="185" x2="405" y2="120" gradientUnits="userSpaceOnUse">
            <stop stopColor="#22d3ee" stopOpacity="0.85" />
            <stop offset="1" stopColor="#34d399" stopOpacity="0.85" />
          </linearGradient>
          <filter id="node-glow" x="-60%" y="-60%" width="220%" height="220%">
            <feGaussianBlur stdDeviation="5" result="blur" />
            <feMerge>
              <feMergeNode in="blur" />
              <feMergeNode in="SourceGraphic" />
            </feMerge>
          </filter>
        </defs>

        {/* Ambient faint constellation points */}
        {AMBIENT_POINTS.map(([cx, cy], i) => (
          <circle
            key={i}
            cx={cx}
            cy={cy}
            r={i % 2 === 0 ? 1.8 : 1.2}
            fill={i % 3 === 0 ? '#60a5fa' : '#94a3b8'}
            opacity="0.35"
          />
        ))}

        {/* Connecting beams */}
        {EDGES.map((edge, idx) => (
          <g key={idx}>
            <line
              x1={edge.x1}
              y1={edge.y1}
              x2={edge.x2}
              y2={edge.y2}
              stroke="rgba(148,163,184,0.16)"
              strokeWidth="1.5"
            />
            {prefersReduced ? (
              <line
                x1={edge.x1}
                y1={edge.y1}
                x2={edge.x2}
                y2={edge.y2}
                stroke={edge.stroke}
                strokeWidth="2"
                strokeOpacity="0.6"
              />
            ) : (
              <motion.line
                x1={edge.x1}
                y1={edge.y1}
                x2={edge.x2}
                y2={edge.y2}
                stroke={edge.stroke}
                strokeWidth="2"
                strokeDasharray="10 14"
                initial={{ strokeDashoffset: 48, opacity: 0.35 }}
                animate={{ strokeDashoffset: 0, opacity: [0.35, 0.9, 0.35] }}
                transition={{
                  duration: 3.2,
                  repeat: Infinity,
                  ease: 'linear',
                  delay: edge.delay,
                }}
              />
            )}
          </g>
        ))}

        {/* Agent nodes */}
        {NODES.map((node, idx) => (
          <g key={node.id}>
            {!prefersReduced && (
              <motion.circle
                cx={node.x}
                cy={node.y}
                r="26"
                fill={node.color}
                fillOpacity="0.08"
                stroke={node.color}
                strokeOpacity="0.28"
                strokeWidth="1"
                initial={{ scale: 0.92, opacity: 0.5 }}
                animate={{ scale: [0.94, 1.08, 0.94], opacity: [0.35, 0.72, 0.35] }}
                transition={{
                  duration: 3.8,
                  repeat: Infinity,
                  ease: 'easeInOut',
                  delay: idx * 0.4,
                }}
                style={{ transformOrigin: `${node.x}px ${node.y}px` }}
              />
            )}
            <circle
              cx={node.x}
              cy={node.y}
              r="18"
              fill="#0a1228"
              stroke={node.color}
              strokeWidth="1.8"
              filter="url(#node-glow)"
            />
            <circle cx={node.x} cy={node.y} r="5.5" fill={node.color} />
            <text
              x={node.x}
              y={node.y + 34}
              textAnchor="middle"
              fill="#f1f5f9"
              fontSize="10"
              fontWeight="600"
              letterSpacing="1.6"
              style={{ fontFamily: 'var(--font-mono)' }}
            >
              {node.label}
            </text>
            <text
              x={node.x}
              y={node.y + 47}
              textAnchor="middle"
              fill="#94a3b8"
              fontSize="9"
              style={{ fontFamily: 'var(--font-sans)' }}
            >
              {node.sub}
            </text>
          </g>
        ))}
      </svg>

      <div className="relative z-10 mt-2 flex flex-wrap items-center justify-between gap-2 border-t border-slate-800/80 pt-3 text-[11px] font-medium tracking-wide text-slate-400">
        <span className="font-[family-name:var(--font-mono)] text-cyan-300/80">
          SEQUENTIAL PIPELINE · NO MAJORITY VOTING
        </span>
        <span>Evidence-weighted deterministic rules</span>
      </div>
    </div>
  );
}
