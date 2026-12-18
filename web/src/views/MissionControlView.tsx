import { useEffect, useState } from 'react';
import {
  ChevronDown,
  ChevronRight,
  ChevronUp,
  Compass,
  Crosshair,
  Globe,
  LocateFixed,
  MapPin,
  Pause,
  Play,
  RotateCcw,
  Sun,
  Moon,
} from 'lucide-react';
import { EarthGlobe3D, type CameraPreset } from '../components/EarthGlobe3D';
import { ErrorBanner, ExplorerBanner, StatusPill } from '../components/ui/Primitives';
import { api } from '../lib/api';
import type {
  ExperienceMode,
  PassesResponse,
  StationInfo,
  TelemetryPacket,
  TimeZoneMode,
  TrackPoint,
} from '../lib/types';
import type { StationCoords } from '../hooks/useIssLive';

const SPEEDS = [1, 10, 60, 300];

export function MissionControlView({
  mode,
  tz,
  telemetry,
  stations,
  activeStation,
  onSelectStation,
  speed,
  paused,
  timeShifted,
  onSetSpeed,
  onTogglePaused,
  onResetLive,
  onFlyToUtc,
  onSimulatePassReplay,
}: {
  mode: ExperienceMode;
  tz: TimeZoneMode;
  telemetry: TelemetryPacket | null;
  stations: StationInfo[];
  activeStation: StationCoords;
  onSelectStation: (s: StationCoords) => void;
  speed: number;
  paused: boolean;
  timeShifted: boolean;
  onSetSpeed: (s: number) => void;
  onTogglePaused: () => void;
  onResetLive: () => void;
  onFlyToUtc: (atUtcIso: string, speed?: number) => void;
  onSimulatePassReplay: () => void;
}) {
  const [cameraPreset, setCameraPreset] = useState<CameraPreset>('globe');
  const [trackSegments, setTrackSegments] = useState<TrackPoint[][]>([]);
  const [passes, setPasses] = useState<PassesResponse | null>(null);
  const [panelCollapsed, setPanelCollapsed] = useState(false);
  const [passesOpen, setPassesOpen] = useState(false);
  const [customOpen, setCustomOpen] = useState(false);
  const [custLat, setCustLat] = useState(String(activeStation.lat));
  const [custLon, setCustLon] = useState(String(activeStation.lon));
  const [custAlt, setCustAlt] = useState(String(activeStation.alt_m));
  const [err, setErr] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    api
      .track({ minutes: 105, step_s: 30 })
      .then((res) => {
        if (active) setTrackSegments(res.segments);
      })
      .catch((e) => {
        if (active) setErr(String(e));
      });
    return () => {
      active = false;
    };
  }, [telemetry?.tle_epoch_utc]);

  useEffect(() => {
    if (!passesOpen) return;
    let active = true;
    api
      .passes({
        lat: activeStation.lat,
        lon: activeStation.lon,
        alt_m: activeStation.alt_m,
        hours: 48,
        min_elev_deg: 10,
      })
      .then((res) => {
        if (active) setPasses(res);
      })
      .catch((e) => {
        if (active) setErr(String(e));
      });
    return () => {
      active = false;
    };
  }, [passesOpen, activeStation.lat, activeStation.lon, activeStation.alt_m, telemetry?.tle_epoch_utc]);

  const applyCustomStation = () => {
    const lat = Number(custLat);
    const lon = Number(custLon);
    const alt = Number(custAlt);
    if (!Number.isFinite(lat) || lat < -90 || lat > 90 || !Number.isFinite(lon) || lon < -180 || lon > 180) {
      setErr('Enter valid WGS-84 latitude (-90..90) and longitude (-180..180).');
      return;
    }
    setErr(null);
    onSelectStation({ name: 'Custom Site', lat, lon, alt_m: Number.isFinite(alt) ? alt : 0 });
    setCustomOpen(false);
  };

  const useGeolocation = () => {
    if (!navigator.geolocation) {
      setErr('Browser geolocation is unavailable.');
      return;
    }
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        onSelectStation({
          name: 'My Location',
          lat: Number(pos.coords.latitude.toFixed(4)),
          lon: Number(pos.coords.longitude.toFixed(4)),
          alt_m: Math.round(pos.coords.altitude ?? 0),
        });
      },
      () => setErr('Location permission denied or unavailable.'),
    );
  };

  const fmtCountdown = (sec: number) => {
    const h = Math.floor(sec / 3600);
    const m = Math.floor((sec % 3600) / 60);
    const s = Math.floor(sec % 60);
    return h > 0 ? `${h}h ${String(m).padStart(2, '0')}m` : `${m}m ${String(s).padStart(2, '0')}s`;
  };

  return (
    <div className="relative w-full h-[calc(100vh-64px)] min-h-[680px] overflow-hidden bg-[#070B12]">
      {/* Full-bleed 3D Globe */}
      <EarthGlobe3D
        telemetry={telemetry}
        trackSegments={trackSegments}
        station={activeStation}
        cameraPreset={cameraPreset}
      />

      {/* Top-left subtle Explorer plain-English banner */}
      {mode === 'explorer' && telemetry && (
        <div className="absolute top-4 left-4 z-20 max-w-md pointer-events-auto">
          <ExplorerBanner title="What am I looking at?">
            {telemetry.status_sentence}
          </ExplorerBanner>
        </div>
      )}

      {err && (
        <div className="absolute top-4 left-1/2 -translate-x-1/2 z-30 max-w-md">
          <ErrorBanner message={err} />
        </div>
      )}

      {/* Floating Right Live Telemetry Glass Card */}
      <aside className="absolute top-4 right-4 z-20 w-[336px] max-w-[calc(100vw-2rem)] flex flex-col gap-3">
        <div className="glass-panel rounded-2xl overflow-hidden spring-panel">
          <div className="px-4 py-3 border-b border-[#1F2D40] flex items-center justify-between gap-2">
            <div className="flex items-center gap-2 min-w-0">
              <span
                className={`w-2 h-2 rounded-full shrink-0 ${
                  telemetry?.stale_policy_exceeded ? 'bg-[#F59E0B]' : 'bg-[#10B981] animate-live-dot'
                }`}
              />
              <h2 className="text-[11px] font-semibold tracking-[0.1em] uppercase text-[#E6EDF7] truncate">
                Live ISS Telemetry
              </h2>
            </div>
            <button
              type="button"
              onClick={() => setPanelCollapsed((c) => !c)}
              className="p-1 rounded-md text-[#94A3B8] hover:text-[#E6EDF7] hover:bg-[#152033] snap-control"
              aria-label={panelCollapsed ? 'Expand telemetry panel' : 'Collapse telemetry panel'}
            >
              {panelCollapsed ? <ChevronDown className="w-4 h-4" /> : <ChevronUp className="w-4 h-4" />}
            </button>
          </div>

          {!panelCollapsed && (
            <div className="p-4 flex flex-col gap-3.5">
              {!telemetry ? (
                <div className="text-xs text-[#94A3B8] py-4 text-center">Waiting for WebSocket telemetry…</div>
              ) : (
                <>
                  {/* Primary numeric grid */}
                  <div className="grid grid-cols-2 gap-2.5">
                    <div className="rounded-xl bg-[#0B111C] border border-[#1F2D40] p-3">
                      <div className="text-[10px] uppercase tracking-wider text-[#94A3B8]">Altitude (WGS-84)</div>
                      <div className="font-mono text-lg font-semibold text-[#38BDF8] tabular-nums">
                        {telemetry.alt_km.toFixed(1)} km
                      </div>
                    </div>
                    <div className="rounded-xl bg-[#0B111C] border border-[#1F2D40] p-3">
                      <div className="text-[10px] uppercase tracking-wider text-[#94A3B8]">Velocity</div>
                      <div className="font-mono text-lg font-semibold text-[#E6EDF7] tabular-nums">
                        {telemetry.velocity_kms.toFixed(2)} km/s
                      </div>
                    </div>
                    <div className="rounded-xl bg-[#0B111C] border border-[#1F2D40] p-3 col-span-2 flex items-center justify-between gap-2">
                      <div>
                        <div className="text-[10px] uppercase tracking-wider text-[#94A3B8]">Sub-Satellite Point</div>
                        <div className="font-mono text-xs font-medium text-[#E6EDF7] tabular-nums mt-0.5">
                          {Math.abs(telemetry.lat).toFixed(2)}°{telemetry.lat >= 0 ? 'N' : 'S'},{' '}
                          {Math.abs(telemetry.lon).toFixed(2)}°{telemetry.lon >= 0 ? 'E' : 'W'}
                        </div>
                      </div>
                      <StatusPill tone={telemetry.sunlit ? 'gold' : 'neutral'}>
                        {telemetry.sunlit ? (
                          <>
                            <Sun className="w-3 h-3" /> Sunlit
                          </>
                        ) : (
                          <>
                            <Moon className="w-3 h-3" /> Eclipse
                          </>
                        )}
                      </StatusPill>
                    </div>
                  </div>

                  {/* Station look readout */}
                  <div className="rounded-xl bg-[#0B111C] border border-[#1F2D40] p-3 flex flex-col gap-1.5">
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-[10px] uppercase tracking-wider text-[#94A3B8]">
                        From {activeStation.name}
                      </span>
                      <StatusPill tone={telemetry.station_look.in_line_of_sight ? 'emerald' : 'neutral'}>
                        {telemetry.station_look.in_line_of_sight ? 'LOS LOCK' : 'Below Horizon'}
                      </StatusPill>
                    </div>
                    <div className="grid grid-cols-3 gap-2 font-mono text-xs tabular-nums pt-0.5">
                      <div>
                        <span className="text-[#64748B] block text-[10px]">EL</span>
                        <span className="text-[#E6EDF7]">{telemetry.station_look.elevation_deg.toFixed(1)}°</span>
                      </div>
                      <div>
                        <span className="text-[#64748B] block text-[10px]">AZ</span>
                        <span className="text-[#E6EDF7]">{telemetry.station_look.azimuth_deg.toFixed(1)}°</span>
                      </div>
                      <div>
                        <span className="text-[#64748B] block text-[10px]">RNG</span>
                        <span className="text-[#E6EDF7]">{Math.round(telemetry.station_look.range_km)} km</span>
                      </div>
                    </div>
                  </div>

                  {/* Next pass */}
                  {telemetry.next_pass && (
                    <div className="rounded-xl bg-[#0B111C] border border-[#D4AF37]/30 p-3 flex flex-col gap-2">
                      <div className="flex items-center justify-between">
                        <span className="text-xs font-semibold text-[#F5E193]">
                          Next Pass · {activeStation.name}
                        </span>
                        <span className="font-mono text-xs text-[#D4AF37] tabular-nums">
                          {telemetry.next_pass.active_now
                            ? 'IN PROGRESS'
                            : `T−${fmtCountdown(telemetry.next_pass.countdown_s)}`}
                        </span>
                      </div>
                      <div className="text-[11px] font-mono text-[#94A3B8] tabular-nums">
                        Peak {telemetry.next_pass.peak_elevation_deg.toFixed(1)}° ·{' '}
                        {(tz === 'UTC' ? telemetry.next_pass.peak_utc : telemetry.next_pass.peak_ist)
                          .replace('T', ' ')
                          .slice(0, 19)}{' '}
                        {tz}
                      </div>
                      <button
                        type="button"
                        onClick={onSimulatePassReplay}
                        className="w-full inline-flex items-center justify-center gap-1.5 rounded-lg bg-[#0C364F] border border-[#38BDF8]/50 text-[#BAE6FD] py-1.5 text-xs font-semibold hover:bg-[#38BDF8] hover:text-[#041D2B] snap-control"
                      >
                        Simulate in Pass Replay
                        <ChevronRight className="w-3.5 h-3.5" />
                      </button>
                    </div>
                  )}

                  {/* Explicit TLE freshness & computed timestamp (F13) */}
                  <div className="rounded-lg bg-[#070B12]/70 border border-[#1F2D40] px-3 py-2 text-[10px] font-mono text-[#94A3B8] leading-relaxed tabular-nums">
                    <div>
                      Epoch: <span className="text-[#E6EDF7]">{telemetry.tle_epoch_utc.replace('T', ' ').slice(0, 19)} UTC</span>
                    </div>
                    <div>
                      Age: <span className={telemetry.stale_policy_exceeded ? 'text-[#F59E0B]' : 'text-[#10B981]'}>
                        {telemetry.tle_age_hours.toFixed(1)} h
                      </span>
                      {telemetry.stale_policy_exceeded && ' · Archived snapshot (>72h)'}
                    </div>
                    <div>
                      Computed: <span className="text-[#CBD5E1]">{telemetry.computed_at_utc.replace('T', ' ').slice(0, 19)} UTC</span>
                    </div>
                  </div>

                  {/* Upcoming passes drawer toggle */}
                  <button
                    type="button"
                    onClick={() => setPassesOpen((o) => !o)}
                    className="w-full flex items-center justify-between px-3 py-2 rounded-lg border border-[#1F2D40] bg-[#0B111C] text-xs font-medium text-[#CBD5E1] hover:border-[#38BDF8]/40 snap-control"
                  >
                    <span>Upcoming Passes (48 h, ≥10°)</span>
                    <ChevronDown className={`w-4 h-4 transition-transform ${passesOpen ? 'rotate-180' : ''}`} />
                  </button>

                  {passesOpen && passes && (
                    <div className="max-h-48 overflow-y-auto rounded-lg border border-[#1F2D40] bg-[#070B12]/90 divide-y divide-[#1F2D40]">
                      {passes.passes.length === 0 ? (
                        <div className="p-3 text-[11px] text-[#94A3B8]">No passes ≥ 10° in next 48 hours.</div>
                      ) : (
                        passes.passes.map((p) => (
                          <div key={p.index} className="p-2.5 text-[11px] font-mono tabular-nums">
                            <div className="flex items-center justify-between gap-2">
                              <span className="text-[#38BDF8] font-semibold">
                                Peak {p.max_elevation_deg.toFixed(1)}°
                              </span>
                              <span
                                className={`text-[10px] px-1.5 py-0.5 rounded-full border ${
                                  p.window_clipped
                                    ? 'bg-[#3B2404] text-[#FDE68A] border-[#F59E0B]/40'
                                    : 'bg-[#063626] text-[#A7F3D0] border-[#10B981]/40'
                                }`}
                              >
                                {p.window_clipped ? 'CLIPPED' : 'COMPLETE'}
                              </span>
                            </div>
                            <div className="text-[#CBD5E1] mt-0.5">
                              Start/AOS: {tz === 'UTC' ? p.rise_utc_display : p.rise_ist_display}
                              {p.rise_clipped ? ' (clipped)' : ''}
                            </div>
                            <div className="text-[#94A3B8]">
                              End/LOS: {tz === 'UTC' ? p.set_utc_display : p.set_ist_display}
                              {p.set_clipped ? ' (clipped)' : ''}
                            </div>
                            <button
                              type="button"
                              onClick={() => {
                                const startMinus30 = new Date(Date.parse(p.rise_utc) - 30_000).toISOString();
                                onFlyToUtc(startMinus30, 10);
                                setCameraPreset('iss');
                              }}
                              className="mt-1.5 inline-flex items-center gap-1 px-2 py-0.5 rounded-md bg-[#0C364F] border border-[#38BDF8]/45 text-[#BAE6FD] text-[10px] font-semibold hover:bg-[#38BDF8] hover:text-[#041D2B] snap-control"
                            >
                              Fly in 3D →
                            </button>
                          </div>
                        ))
                      )}
                    </div>
                  )}
                </>
              )}
            </div>
          )}
        </div>
      </aside>

      {/* Unified Bottom Control Row (prevents overlap on 1280–1366px viewports) */}
      <div className="absolute bottom-4 inset-x-0 z-20 px-4 flex flex-wrap lg:flex-nowrap items-end lg:items-center justify-between gap-3 pointer-events-none">
        {/* Bottom-left Station Switcher (relative anchor so Custom popover never shifts the dock) */}
        <div className="pointer-events-auto relative flex flex-col gap-2 shrink-0 max-w-full">
          {customOpen && (
            <div className="glass-panel rounded-xl p-3 flex flex-col gap-2 panel-enter w-[320px] absolute bottom-full left-0 mb-2 z-30 shadow-xl">
              <div className="text-[10px] uppercase tracking-wider font-semibold text-[#94A3B8]">
                Custom WGS-84 Station
              </div>
              <div className="grid grid-cols-3 gap-2 text-xs font-mono">
                <label className="flex flex-col gap-1">
                  <span className="text-[9px] uppercase tracking-wider text-[#94A3B8]">Lat (°)</span>
                  <input
                    value={custLat}
                    onChange={(e) => setCustLat(e.target.value)}
                    placeholder="12.9716"
                    className="rounded-md bg-[#0B111C] border border-[#1F2D40] px-2 py-1 text-[#E6EDF7] w-full"
                  />
                </label>
                <label className="flex flex-col gap-1">
                  <span className="text-[9px] uppercase tracking-wider text-[#94A3B8]">Lon (°)</span>
                  <input
                    value={custLon}
                    onChange={(e) => setCustLon(e.target.value)}
                    placeholder="77.5946"
                    className="rounded-md bg-[#0B111C] border border-[#1F2D40] px-2 py-1 text-[#E6EDF7] w-full"
                  />
                </label>
                <label className="flex flex-col gap-1">
                  <span className="text-[9px] uppercase tracking-wider text-[#94A3B8]">Alt (m WGS-84)</span>
                  <input
                    value={custAlt}
                    onChange={(e) => setCustAlt(e.target.value)}
                    placeholder="920"
                    className="rounded-md bg-[#0B111C] border border-[#1F2D40] px-2 py-1 text-[#E6EDF7] w-full"
                  />
                </label>
              </div>
              <button
                type="button"
                onClick={applyCustomStation}
                className="rounded-md bg-[#0C364F] border border-[#38BDF8]/50 text-[#BAE6FD] py-1 text-xs font-semibold hover:bg-[#38BDF8] hover:text-[#041D2B] snap-control"
              >
                Apply Station
              </button>
            </div>
          )}
          <div className="glass-panel rounded-full px-2 py-1.5 flex items-center gap-0.5 flex-nowrap whitespace-nowrap w-fit">
            <MapPin className="w-3.5 h-3.5 text-[#D4AF37] ml-1 mr-0.5 shrink-0" />
            {stations.map((s) => (
              <button
                key={s.id}
                type="button"
                onClick={() => onSelectStation({ name: s.name, lat: s.lat, lon: s.lon, alt_m: s.alt_m })}
                className={`px-2 xl:px-2.5 py-1 rounded-full text-[11px] font-medium whitespace-nowrap shrink-0 snap-control ${
                  activeStation.name === s.name
                    ? 'bg-[#2F2608] text-[#F5E193] border border-[#D4AF37]/50'
                    : 'text-[#94A3B8] hover:text-[#E6EDF7]'
                }`}
              >
                {s.name.split(' ')[0]}
              </button>
            ))}
            <button
              type="button"
              onClick={() => setCustomOpen((o) => !o)}
              className="px-2 py-1 rounded-full text-[11px] text-[#94A3B8] hover:text-[#E6EDF7] whitespace-nowrap shrink-0 snap-control"
              title="Custom WGS-84 coordinates"
            >
              Custom
            </button>
            <div className="h-4 w-px bg-[#1F2D40] mx-0.5 shrink-0" />
            <button
              type="button"
              onClick={useGeolocation}
              className="p-1.5 rounded-full text-[#94A3B8] hover:text-[#38BDF8] shrink-0 snap-control"
              title="Use browser location"
              aria-label="Use browser location"
            >
              <LocateFixed className="w-3.5 h-3.5" />
            </button>
          </div>
        </div>

        {/* Time-Warp & Camera Dock */}
        <div className="pointer-events-auto glass-panel rounded-full px-2.5 xl:px-3 py-1.5 flex items-center gap-1.5 xl:gap-2 max-w-full overflow-x-auto shrink-0">
          <button
            type="button"
            onClick={onTogglePaused}
            className="w-8 h-8 rounded-full bg-[#0C364F] border border-[#38BDF8]/50 text-[#BAE6FD] flex items-center justify-center hover:bg-[#38BDF8] hover:text-[#041D2B] snap-control shrink-0"
            aria-label={paused ? 'Play orbital simulation' : 'Pause orbital simulation'}
          >
            {paused ? <Play className="w-3.5 h-3.5" /> : <Pause className="w-3.5 h-3.5" />}
          </button>
          {timeShifted && (
            <button
              type="button"
              onClick={() => {
                onResetLive();
                setCameraPreset('globe');
              }}
              className="px-2.5 py-1 rounded-full bg-[#2F2608] border border-[#D4AF37] text-[#F5E193] text-[11px] font-semibold whitespace-nowrap shrink-0 hover:bg-[#D4AF37] hover:text-[#1C1600] snap-control"
            >
              Return to Live
            </button>
          )}
          <button
            type="button"
            onClick={onResetLive}
            className="p-1.5 rounded-full text-[#94A3B8] hover:text-[#E6EDF7] hover:bg-[#152033] snap-control shrink-0"
            title="Reset to live"
            aria-label="Reset to live"
          >
            <RotateCcw className="w-3.5 h-3.5" />
          </button>

          <div className="h-5 w-px bg-[#1F2D40] mx-0.5 shrink-0" />

          {SPEEDS.map((sp) => (
            <button
              key={sp}
              type="button"
              onClick={() => onSetSpeed(sp)}
              className={`px-2 xl:px-2.5 py-1 rounded-full font-mono text-[11px] tabular-nums snap-control shrink-0 ${
                speed === sp
                  ? 'bg-[#0C364F] text-[#BAE6FD] border border-[#38BDF8]/50'
                  : 'text-[#94A3B8] hover:text-[#E6EDF7]'
              }`}
            >
              {sp === 1 ? 'Live 1x' : `${sp}x`}
            </button>
          ))}

          <div className="h-5 w-px bg-[#1F2D40] mx-0.5 shrink-0" />

          {[
            { id: 'globe' as const, label: 'Free 3D Globe', icon: Globe },
            { id: 'iss' as const, label: 'Follow ISS', icon: Crosshair },
            { id: 'sky' as const, label: 'Station Sky', icon: Compass },
          ].map(({ id, label, icon: Icon }) => (
            <button
              key={id}
              type="button"
              onClick={() => setCameraPreset(id)}
              className={`inline-flex items-center gap-1 px-2 xl:px-2.5 py-1 rounded-full text-[11px] font-medium whitespace-nowrap snap-control shrink-0 ${
                cameraPreset === id
                  ? 'bg-[#2F2608] text-[#F5E193] border border-[#D4AF37]/50'
                  : 'text-[#94A3B8] hover:text-[#E6EDF7]'
              }`}
            >
              <Icon className="w-3 h-3" />
              <span className="hidden md:inline">{label}</span>
            </button>
          ))}
        </div>

        {/* Right spacer to visually balance center dock on wide viewports */}
        <div className="hidden xl:block flex-1 max-w-[140px]" aria-hidden="true" />
      </div>
    </div>
  );
}
