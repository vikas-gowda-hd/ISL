import { useState } from 'react';
import { ArrowRight, ChevronLeft, ChevronRight, X } from 'lucide-react';

const STEPS = [
  {
    title: '1. Orbits Drift',
    tag: 'Step 1 of 4',
    summary:
      'Every day, the International Space Station slows slightly in upper-atmosphere drag and occasionally fires reboost thrusters. Satellite orbit files (TLEs) get updated to keep predictions aligned with reality.',
    metric: 'Typical shift: 0.1 s — occasional jumps > 160 s',
  },
  {
    title: '2. Silent Shifts',
    tag: 'Step 2 of 4',
    summary:
      'An AI anomaly detector (Isolation Forest) checks combinations of orbit elements and space weather across 2024–2026 solutions. Orbit Witness runs an independent period-step rule alongside it to catch updates the model did not flag.',
    metric: 'Modern archive: 2,870 scored transitions (2024 fit · 2025 cal · 2026 test)',
  },
  {
    title: '3. 30-Second Camera Test',
    tag: 'Step 3 of 4',
    summary:
      'A closer peak time does not always change whether a planned camera window catches the station. We replay each pass with a 30-second slot centered on the predicted peak and measure actual overlap with a later estimate.',
    metric: '2026 Bengaluru (n=902): 901 equal · 1 improved · 0 worsened',
  },
  {
    title: '4. Real Proof & Limits',
    tag: 'Step 4 of 4',
    summary:
      'Every chart here reads live SGP4 propagation or the verified post_audit_verified evidence bundle. There are no independent camera sightings in the archive — comparisons measure consistency between orbit estimates.',
    metric: 'Run ID: post_audit_verified · 100% offline reproducible',
  },
];

export function OnboardingModal({
  open,
  onClose,
  onExplore2026Replay,
  onTry1998Replay,
}: {
  open: boolean;
  onClose: () => void;
  onExplore2026Replay: () => void;
  onTry1998Replay: () => void;
}) {
  const [step, setStep] = useState(0);
  if (!open) return null;

  const cur = STEPS[step];

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-[#070B12]/80 backdrop-blur-sm p-4"
      role="dialog"
      aria-modal="true"
      aria-labelledby="onboarding-title"
    >
      <div className="panel-enter w-full max-w-3xl rounded-2xl bg-[#0E1624] border border-[#1F2D40] p-6 flex flex-col gap-5">
        {/* Header */}
        <div className="flex items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <div className="w-8 h-8 rounded-lg bg-[#152033] border border-[#1F2D40] flex items-center justify-center">
              <svg width="18" height="18" viewBox="0 0 24 24" fill="none" aria-hidden="true">
                <circle cx="12" cy="12" r="4.5" stroke="#D4AF37" strokeWidth="1.5" />
                <ellipse
                  cx="12"
                  cy="12"
                  rx="10"
                  ry="4.2"
                  transform="rotate(-28 12 12)"
                  stroke="#D4AF37"
                  strokeWidth="1.5"
                />
                <circle cx="19.5" cy="7.8" r="1.8" fill="#38BDF8" />
              </svg>
            </div>
            <div>
              <h2 id="onboarding-title" className="text-lg font-semibold text-[#E6EDF7] font-display">
                How Orbit Witness Works
              </h2>
              <p className="text-xs text-[#94A3B8]">30-Second Mission Briefing · ISS (NORAD 25544)</p>
            </div>
          </div>
          <div className="flex items-center gap-2">
            <span className="px-2.5 py-1 rounded-full bg-[#2F2608] text-[#F5E193] border border-[#D4AF37]/45 font-mono text-[11px]">
              {cur.tag}
            </span>
            <button
              type="button"
              onClick={onClose}
              aria-label="Close tour"
              className="w-8 h-8 rounded-lg flex items-center justify-center text-[#94A3B8] hover:text-[#E6EDF7] hover:bg-[#152033] snap-control"
            >
              <X className="w-4 h-4" />
            </button>
          </div>
        </div>

        {/* Step selector */}
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
          {STEPS.map((s, i) => {
            const active = i === step;
            return (
              <button
                key={s.title}
                type="button"
                onClick={() => setStep(i)}
                className={`rounded-xl px-3 py-2 text-left border snap-control ${
                  active
                    ? 'bg-[#2F2608]/80 border-[#D4AF37] text-[#F5E193]'
                    : 'bg-[#0B111C] border-[#1F2D40] text-[#94A3B8] hover:border-[#38BDF8]/50'
                }`}
              >
                <div className="font-mono text-[10px] opacity-80">Step {i + 1}</div>
                <div className="text-xs font-semibold truncate">{s.title.replace(/^\d+\.\s*/, '')}</div>
              </button>
            );
          })}
        </div>

        {/* Animated SVG stage (obsidian + amber + cyan + gold — zero purple) */}
        <div className="rounded-xl bg-[#0B111C] border border-[#1F2D40] overflow-hidden">
          <svg viewBox="0 0 720 230" className="w-full h-auto block" role="img" aria-label="Orbital drift illustration">
            <defs>
              <radialGradient id="owEarth" cx="50%" cy="100%" r="85%">
                <stop offset="0%" stopColor="#152847" />
                <stop offset="68%" stopColor="#0C1729" />
                <stop offset="100%" stopColor="#070B12" />
              </radialGradient>
            </defs>
            <rect width="720" height="230" fill="#070B12" />
            {[
              [84, 38],
              [195, 28],
              [310, 48],
              [520, 34],
              [645, 62],
              [420, 22],
              [140, 86],
              [590, 92],
            ].map(([x, y], i) => (
              <circle key={i} cx={x} cy={y} r={i % 2 === 0 ? 1.2 : 0.9} fill="#E6EDF7" fillOpacity={0.4} />
            ))}
            <path d="M -40 245 Q 360 115 760 245" stroke="#38BDF8" strokeOpacity="0.24" strokeWidth="9" fill="none" />
            <path d="M -40 250 Q 360 120 760 250 L 760 265 L -40 265 Z" fill="url(#owEarth)" stroke="#38BDF8" strokeOpacity="0.5" strokeWidth="1.5" />

            {/* Prior Amber track */}
            <path
              d="M 60 140 Q 310 35 650 88"
              stroke="#F59E0B"
              strokeWidth={step === 0 || step === 2 ? 2.5 : 1.6}
              strokeDasharray="6 5"
              fill="none"
              opacity={step >= 1 ? 0.95 : 0.7}
            />
            {/* Updated Cyan track */}
            <path
              d="M 60 140 Q 370 50 670 124"
              stroke="#38BDF8"
              strokeWidth="3"
              fill="none"
              opacity={0.95}
            />

            {/* Sightline cone */}
            <polygon
              points="360,178 456,82 472,91"
              fill="#38BDF8"
              opacity={step === 2 ? 0.34 : 0.16}
            />
            <line
              x1="360"
              y1="178"
              x2="464"
              y2="87"
              stroke="#38BDF8"
              strokeWidth="1.8"
              strokeDasharray="5 3"
            />
            {step >= 1 && (
              <line
                x1="360"
                y1="178"
                x2="230"
                y2="80"
                stroke="#F59E0B"
                strokeWidth="1.4"
                strokeDasharray="4 4"
                opacity="0.65"
              />
            )}

            {/* Prior marker */}
            <g transform="translate(230, 80)">
              <circle r="7" fill="#F59E0B" fillOpacity="0.2" />
              <circle r="3.5" fill="#F59E0B" />
              <text x="10" y="-8" fill="#FDE68A" fontSize="11" fontFamily="JetBrains Mono, monospace">
                Prior TLE
              </text>
            </g>

            {/* Updated marker */}
            <g transform="translate(464, 87)">
              <circle r="12" fill="#38BDF8" fillOpacity="0.2" />
              <rect x="-11" y="-5" width="4" height="10" fill="#38BDF8" rx="1" />
              <rect x="7" y="-5" width="4" height="10" fill="#38BDF8" rx="1" />
              <rect x="-7" y="-2" width="14" height="4" fill="#E6EDF7" rx="1" />
              <circle r="2" fill="#D4AF37" />
              <text x="16" y="-8" fill="#BAE6FD" fontSize="11" fontFamily="JetBrains Mono, monospace">
                Updated TLE
              </text>
            </g>

            {/* Bengaluru beacon */}
            <g transform="translate(360, 178)">
              <circle r="9" fill="#D4AF37" fillOpacity="0.24" />
              <circle r="4.5" fill="#D4AF37" stroke="#070B12" strokeWidth="1.5" />
              <text x="0" y="20" textAnchor="middle" fill="#F5E193" fontSize="11" fontFamily="JetBrains Mono, monospace">
                Bengaluru · 12.97°N, 77.59°E
              </text>
            </g>
          </svg>
        </div>

        {/* Copy */}
        <div className="rounded-xl bg-[#0B111C] border border-[#1F2D40] p-4 flex flex-col gap-2">
          <p className="text-sm leading-relaxed text-[#E6EDF7]">{cur.summary}</p>
          <div className="font-mono text-xs text-[#38BDF8]">{cur.metric}</div>
        </div>

        {/* Footer actions */}
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2">
            <button
              type="button"
              disabled={step === 0}
              onClick={() => setStep((s) => Math.max(0, s - 1))}
              className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg border border-[#1F2D40] bg-[#0B111C] text-xs font-medium text-[#E6EDF7] disabled:opacity-40 hover:bg-[#152033] snap-control"
            >
              <ChevronLeft className="w-3.5 h-3.5" />
              Prev
            </button>
            <button
              type="button"
              disabled={step === STEPS.length - 1}
              onClick={() => setStep((s) => Math.min(STEPS.length - 1, s + 1))}
              className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg border border-[#1F2D40] bg-[#0B111C] text-xs font-medium text-[#E6EDF7] disabled:opacity-40 hover:bg-[#152033] snap-control"
            >
              Next
              <ChevronRight className="w-3.5 h-3.5" />
            </button>
          </div>
          <div className="flex flex-wrap items-center gap-3">
            <button
              type="button"
              onClick={() => {
                onClose();
                onTry1998Replay();
              }}
              className="text-xs font-medium text-[#94A3B8] hover:text-[#38BDF8] underline underline-offset-4 snap-control"
            >
              Or view 1998 Shift Case
            </button>
            <button
              type="button"
              onClick={() => {
                onClose();
                onExplore2026Replay();
              }}
              className="inline-flex items-center gap-2 px-4 py-2 rounded-full bg-[#2F2608] text-[#F5E193] border border-[#D4AF37] text-xs font-semibold hover:bg-[#D4AF37] hover:text-[#1C1600] snap-control"
            >
              Explore 2026 Pass Replay
              <ArrowRight className="w-3.5 h-3.5" />
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
