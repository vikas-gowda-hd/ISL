import { useEffect, useState } from 'react';
import {
  BarChart3,
  ChevronLeft,
  ChevronRight,
  GitCompareArrows,
  Globe,
  RefreshCw,
  Repeat2,
  Sun,
  Video,
} from 'lucide-react';
import { OnboardingModal } from './components/OnboardingModal';
import { useIssLive, type StationCoords } from './hooks/useIssLive';
import { api } from './lib/api';
import type {
  ExperienceMode,
  HealthResponse,
  StationInfo,
  TimeZoneMode,
  WorkspaceId,
} from './lib/types';
import { BenchmarkView } from './views/BenchmarkView';
import { ChangeReviewView } from './views/ChangeReviewView';
import { LabsView } from './views/LabsView';
import { MissionControlView } from './views/MissionControlView';
import { PassReplayView, type ReplayJumpTarget } from './views/PassReplayView';
import { SpaceWeatherView } from './views/SpaceWeatherView';

const NAV_ITEMS: Array<{ id: WorkspaceId; label: string; icon: typeof Globe }> = [
  { id: 'live', label: 'Live 3D Mission Control', icon: Globe },
  { id: 'replay', label: 'Pass Replay ("Did We Miss It?")', icon: Repeat2 },
  { id: 'reviews', label: 'Change & Anomaly Explorer', icon: GitCompareArrows },
  { id: 'weather', label: 'Space Weather & Altitude', icon: Sun },
  { id: 'labs', label: 'Observation & Camera Labs', icon: Video },
  { id: 'benchmark', label: 'Benchmark, TLEs & Architecture', icon: BarChart3 },
];

export default function App() {
  const [workspace, setWorkspace] = useState<WorkspaceId>('live');
  const [mode, setMode] = useState<ExperienceMode>('explorer');
  const [tz, setTz] = useState<TimeZoneMode>('UTC');
  const [railExpanded, setRailExpanded] = useState(false);
  const [tourOpen, setTourOpen] = useState(false);
  const [jumpTarget, setJumpTarget] = useState<ReplayJumpTarget | null>(null);

  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [stations, setStations] = useState<StationInfo[]>([]);
  const [activeStation, setActiveStation] = useState<StationCoords>({
    name: 'Bengaluru',
    lat: 12.9716,
    lon: 77.5946,
    alt_m: 920,
  });

  const [nowTick, setNowTick] = useState(() => new Date());

  const {
    packet,
    connected,
    latencyMs,
    speed,
    paused,
    timeShifted,
    setSpeed,
    togglePaused,
    resetToLive,
    flyToUtc,
    refreshTle,
  } = useIssLive(activeStation, 1);

  // Sync dual UTC/IST clock every 1s
  useEffect(() => {
    const id = window.setInterval(() => setNowTick(new Date()), 1000);
    return () => window.clearInterval(id);
  }, []);

  // Load health & stations
  useEffect(() => {
    let active = true;
    api
      .health()
      .then((h) => {
        if (active) setHealth(h);
      })
      .catch(() => {});
    api
      .stations()
      .then((s) => {
        if (!active) return;
        setStations(s.stations);
        setActiveStation(s.default);
      })
      .catch(() => {});
    return () => {
      active = false;
    };
  }, []);

  const fmtHeaderClock = (d: Date, isIst: boolean) => {
    const shifted = new Date(d.getTime() + (isIst ? 19800 * 1000 : 0));
    const mon = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'][
      shifted.getUTCMonth()
    ];
    const p = (n: number) => String(n).padStart(2, '0');
    if (isIst) {
      return `${p(shifted.getUTCHours())}:${p(shifted.getUTCMinutes())}:${p(shifted.getUTCSeconds())} IST`;
    }
    return `${p(shifted.getUTCDate())} ${mon} ${shifted.getUTCFullYear()} · ${p(shifted.getUTCHours())}:${p(
      shifted.getUTCMinutes(),
    )}:${p(shifted.getUTCSeconds())} UTC`;
  };

  const statusTone = connected
    ? packet?.tle_source_kind === 'fallback_stale'
      ? 'amber'
      : 'emerald'
    : 'amber';
  const tleAge = packet?.tle_age_hours ?? health?.tle_age_hours ?? null;
  const statusLabel = connected
    ? `SGP4 API · ${packet?.tle_source_kind === 'live' ? 'Live' : 'Cached'}${latencyMs !== null ? ` · ${latencyMs}ms` : ''}${tleAge !== null ? ` · TLE ${tleAge.toFixed(0)}h` : ''}`
    : 'API Reconnecting…';

  const explore2026 = () => {
    setJumpTarget({ archive: 'modern', autoPlay: true, nonce: Date.now() });
    setWorkspace('replay');
  };

  const jumpTo1998 = () => {
    setJumpTarget({ archive: 'assembly', autoPlay: true, nonce: Date.now() });
    setWorkspace('replay');
  };

  const jumpFromReview = (archive: 'assembly' | 'modern', updateIdx: number, minStepS: number) => {
    setJumpTarget({ archive, updateIdx, minStepS, autoPlay: true, nonce: Date.now() });
    setWorkspace('replay');
  };

  return (
    <div className="min-h-screen flex flex-col bg-[#070B12] text-[#E6EDF7]">
      {/* Sticky 64px Mission Header */}
      <header className="sticky top-0 z-30 h-16 bg-[#0E1624]/88 backdrop-blur-md border-b border-[#1F2D40] px-4 flex items-center justify-between gap-3">
        {/* Left: Gold orbital ring + title */}
        <div className="flex items-center gap-2.5 shrink-0">
          <div className="w-8 h-8 rounded-lg bg-[#152033] border border-[#1F2D40] flex items-center justify-center">
            <svg width="20" height="20" viewBox="0 0 24 24" fill="none" aria-hidden="true">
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
          <span className="font-display text-sm font-semibold tracking-wider uppercase whitespace-nowrap">
            Orbit Witness
          </span>
          <span className="hidden sm:inline-flex px-2 py-0.5 rounded-full bg-[#2F2608] text-[#F5E193] border border-[#D4AF37]/40 font-mono text-[11px] tabular-nums whitespace-nowrap">
            ISS · NORAD 25544
          </span>
        </div>

        {/* Center: Explorer vs Research toggle */}
        <div
          role="tablist"
          aria-label="Experience mode"
          className="hidden lg:inline-flex items-center p-1 rounded-full bg-[#0B111C] border border-[#1F2D40] gap-1"
        >
          <button
            type="button"
            role="tab"
            aria-selected={mode === 'explorer'}
            onClick={() => setMode('explorer')}
            className={`px-3 py-1 rounded-full text-[11px] font-semibold snap-control ${
              mode === 'explorer'
                ? 'bg-[#0C364F] text-[#BAE6FD] border border-[#38BDF8]/50'
                : 'text-[#94A3B8] hover:text-[#E6EDF7]'
            }`}
          >
            Explorer Mode (Guided)
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={mode === 'research'}
            onClick={() => setMode('research')}
            className={`px-3 py-1 rounded-full text-[11px] font-semibold snap-control ${
              mode === 'research'
                ? 'bg-[#0C364F] text-[#BAE6FD] border border-[#38BDF8]/50'
                : 'text-[#94A3B8] hover:text-[#E6EDF7]'
            }`}
          >
            Research Mode (Full Data)
          </button>
        </div>

        {/* Right: Dual clock, backend pill, refresh, 30s tour */}
        <div className="flex items-center gap-2 shrink-0">
          <div className="hidden xl:flex flex-col items-end font-mono text-[11px] tabular-nums leading-tight">
            <span className="text-[#E6EDF7]">{fmtHeaderClock(nowTick, false)}</span>
            <span className="text-[#94A3B8]">{fmtHeaderClock(nowTick, true)}</span>
          </div>

          <div
            className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full border font-mono text-[11px] tabular-nums whitespace-nowrap ${
              statusTone === 'emerald'
                ? 'bg-[#063626] text-[#A7F3D0] border-[#10B981]/45'
                : 'bg-[#3B2404] text-[#FDE68A] border-[#F59E0B]/45'
            }`}
          >
            <span
              className={`w-2 h-2 rounded-full ${
                statusTone === 'emerald' ? 'bg-[#10B981] animate-live-dot' : 'bg-[#F59E0B]'
              }`}
            />
            <span className="hidden md:inline">{statusLabel}</span>
            <span className="md:hidden">{connected ? 'API Live' : 'Offline'}</span>
            <button
              type="button"
              onClick={() => {
                refreshTle();
                api.health().then(setHealth).catch(() => {});
              }}
              title="Refresh TLE cache"
              aria-label="Refresh TLE cache"
              className="ml-0.5 hover:text-white snap-control"
            >
              <RefreshCw className="w-3 h-3" />
            </button>
          </div>

          <button
            type="button"
            onClick={() => setTourOpen(true)}
            className="px-3 py-1 rounded-full bg-[#2F2608] text-[#F5E193] border border-[#D4AF37] text-[11px] font-semibold hover:bg-[#D4AF37] hover:text-[#1C1600] whitespace-nowrap snap-control"
          >
            30s Tour
          </button>
        </div>
      </header>

      {/* Main layout: Left collapsible rail + active workspace */}
      <div className="flex-1 flex relative min-h-0">
        <nav
          aria-label="Mission workspaces"
          className={`shrink-0 sticky top-16 h-[calc(100vh-64px)] z-20 bg-[#0B111C]/95 border-r border-[#1F2D40] p-2 flex flex-col justify-between spring-panel ${
            railExpanded ? 'w-56' : 'w-[68px]'
          }`}
        >
          <div className="flex flex-col gap-1.5">
            {NAV_ITEMS.map(({ id, label, icon: Icon }) => {
              const active = workspace === id;
              return (
                <button
                  key={id}
                  type="button"
                  onClick={() => setWorkspace(id)}
                  title={label}
                  aria-label={label}
                  className={`group relative flex items-center gap-3 px-3 py-2.5 rounded-xl text-left border snap-control ${
                    active
                      ? 'bg-[#0C364F] text-[#BAE6FD] border-[#38BDF8]/50'
                      : 'border-transparent text-[#94A3B8] hover:bg-[#152033] hover:text-[#E6EDF7]'
                  }`}
                >
                  <Icon className="w-4.5 h-4.5 shrink-0" />
                  {railExpanded && <span className="text-xs font-medium truncate">{label}</span>}
                </button>
              );
            })}
          </div>

          <button
            type="button"
            onClick={() => setRailExpanded((e) => !e)}
            aria-label={railExpanded ? 'Collapse sidebar' : 'Expand sidebar'}
            className="flex items-center justify-center p-2 rounded-lg text-[#94A3B8] hover:text-[#E6EDF7] hover:bg-[#152033] snap-control"
          >
            {railExpanded ? <ChevronLeft className="w-4 h-4" /> : <ChevronRight className="w-4 h-4" />}
          </button>
        </nav>

        <main className="flex-1 min-w-0 overflow-y-auto">
          {workspace === 'live' && (
            <MissionControlView
              mode={mode}
              tz={tz}
              telemetry={packet}
              stations={stations}
              activeStation={activeStation}
              onSelectStation={setActiveStation}
              speed={speed}
              paused={paused}
              timeShifted={timeShifted}
              onSetSpeed={setSpeed}
              onTogglePaused={togglePaused}
              onResetLive={resetToLive}
              onFlyToUtc={flyToUtc}
              onSimulatePassReplay={() => {
                setJumpTarget({ archive: 'modern', autoPlay: false, nonce: Date.now() });
                setWorkspace('replay');
              }}
            />
          )}
          {workspace === 'replay' && (
            <PassReplayView
              mode={mode}
              tz={tz}
              onChangeTz={setTz}
              stations={stations}
              jumpTarget={jumpTarget}
            />
          )}
          {workspace === 'reviews' && (
            <ChangeReviewView mode={mode} onJumpToReplay={jumpFromReview} />
          )}
          {workspace === 'weather' && <SpaceWeatherView mode={mode} />}
          {workspace === 'labs' && <LabsView mode={mode} />}
          {workspace === 'benchmark' && <BenchmarkView mode={mode} />}
        </main>
      </div>

      <OnboardingModal
        open={tourOpen}
        onClose={() => setTourOpen(false)}
        onExplore2026Replay={explore2026}
        onTry1998Replay={jumpTo1998}
      />
    </div>
  );
}
