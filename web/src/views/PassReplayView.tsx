import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { Download, Pause, Play, RotateCcw } from 'lucide-react';
import {
  ErrorBanner,
  ExplorerBanner,
  KpiCard,
  LoadingState,
  StatusPill,
} from '../components/ui/Primitives';
import { api } from '../lib/api';
import type {
  ExperienceMode,
  ReplayRunResponse,
  ReplayUpdatesResponse,
  StationInfo,
  TimeZoneMode,
  TimingReliabilityResponse,
} from '../lib/types';

function formatStampFull(unixS: number, tz: TimeZoneMode): string {
  const shift = tz === 'IST' ? 19800 : 0;
  const d = new Date((unixS + shift) * 1000);
  const mon = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'][
    d.getUTCMonth()
  ];
  const p = (n: number) => String(n).padStart(2, '0');
  return `${p(d.getUTCDate())} ${mon} ${d.getUTCFullYear()} ${p(d.getUTCHours())}:${p(d.getUTCMinutes())}:${p(
    d.getUTCSeconds(),
  )} ${tz}`;
}

export interface ReplayJumpTarget {
  archive: 'assembly' | 'modern';
  updateIdx?: number;
  minStepS?: number;
  autoPlay?: boolean;
  nonce: number;
}

export function PassReplayView({
  mode,
  tz,
  onChangeTz,
  stations,
  jumpTarget,
}: {
  mode: ExperienceMode;
  tz: TimeZoneMode;
  onChangeTz: (tz: TimeZoneMode) => void;
  stations: StationInfo[];
  jumpTarget: ReplayJumpTarget | null;
}) {
  const [archive, setArchive] = useState<'assembly' | 'modern'>(jumpTarget?.archive ?? 'assembly');
  const [updatesRes, setUpdatesRes] = useState<ReplayUpdatesResponse | null>(null);
  const [selectedIdx, setSelectedIdx] = useState<number | null>(jumpTarget?.updateIdx ?? null);
  const [stationName, setStationName] = useState('Bengaluru');
  const [minElev, setMinElev] = useState(10);
  const [slotSeconds, setSlotSeconds] = useState(30);
  const [minStepS, setMinStepS] = useState(jumpTarget?.minStepS ?? 0.25);
  const [passIdx, setPassIdx] = useState(0);
  const [replayData, setReplayData] = useState<ReplayRunResponse | null>(null);
  const [timingMode, setTimingMode] = useState<'operational' | 'retrospective'>('operational');
  const [timingData, setTimingData] = useState<TimingReliabilityResponse | null>(null);
  const [showTiming, setShowTiming] = useState(false);

  const [loading, setLoading] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  // Playback state
  const [playhead, setPlayhead] = useState(0);
  const [isPlaying, setIsPlaying] = useState(false);
  const [playSpeed, setPlaySpeed] = useState(5);

  const elevCanvasRef = useRef<HTMLCanvasElement>(null);
  const radarCanvasRef = useRef<HTMLCanvasElement>(null);
  const lastJumpNonceRef = useRef<number>(-1);
  const pendingPresetRef = useRef<{ matchPrefix: string; passIdx: number } | null>(null);

  const activeStation = useMemo(() => {
    const found = stations.find((s) => s.name === stationName);
    return found ?? { name: 'Bengaluru', lat: 12.9716, lon: 77.5946, alt_m: 920 };
  }, [stations, stationName]);

  const applyPreset = useCallback(
    (presetArchive: 'assembly' | 'modern', matchPrefix: string, targetPassIdx = 0) => {
      pendingPresetRef.current = { matchPrefix, passIdx: targetPassIdx };
      setStationName('Bengaluru');
      setMinElev(10);
      setSlotSeconds(30);
      setErr(null);
      if (presetArchive === archive && updatesRes) {
        const hit =
          updatesRes.featured.find((f) => f.epoch_utc.startsWith(matchPrefix) || f.label.includes(matchPrefix)) ??
          updatesRes.updates.find((u) => u.epoch_utc.startsWith(matchPrefix));
        if (hit) {
          setSelectedIdx(hit.update_idx);
          setPassIdx(targetPassIdx);
          pendingPresetRef.current = null;
          return;
        }
      }
      setArchive(presetArchive);
      setSelectedIdx(null);
      setPassIdx(targetPassIdx);
    },
    [archive, updatesRes],
  );

  // Apply external jump (from Onboarding 1998 button or Change Review Replay button, preserving F7 minStepS)
  useEffect(() => {
    if (!jumpTarget || jumpTarget.nonce === lastJumpNonceRef.current) return;
    lastJumpNonceRef.current = jumpTarget.nonce;
    setArchive(jumpTarget.archive);
    if (jumpTarget.minStepS !== undefined) setMinStepS(jumpTarget.minStepS);
    if (jumpTarget.updateIdx !== undefined) setSelectedIdx(jumpTarget.updateIdx);
    else setSelectedIdx(null);
    setPassIdx(0);
  }, [jumpTarget]);

  // Load eligible updates for archive (F10 — includes all 7 reversed arrivals on modern)
  useEffect(() => {
    let active = true;
    api
      .replayUpdates(archive)
      .then((res) => {
        if (!active) return;
        setUpdatesRes(res);
        const pending = pendingPresetRef.current;
        if (pending) {
          const hit =
            res.featured.find((f) => f.epoch_utc.startsWith(pending.matchPrefix) || f.label.includes(pending.matchPrefix)) ??
            res.updates.find((u) => u.epoch_utc.startsWith(pending.matchPrefix));
          if (hit) {
            setSelectedIdx(hit.update_idx);
            setPassIdx(pending.passIdx);
            pendingPresetRef.current = null;
            return;
          }
          pendingPresetRef.current = null;
        }
        setSelectedIdx((prev) => {
          if (prev !== null && res.updates.some((u) => u.update_idx === prev)) return prev;
          return res.featured[0]?.update_idx ?? res.updates[0]?.update_idx ?? null;
        });
      })
      .catch((e) => {
        if (active) setErr(String(e));
      });
    return () => {
      active = false;
    };
  }, [archive]);

  // Run replay whenever parameters change
  useEffect(() => {
    if (selectedIdx === null) return;
    let active = true;
    setLoading(true);
    setErr(null);
    api
      .replayRun({
        archive,
        update_idx: selectedIdx,
        lat: activeStation.lat,
        lon: activeStation.lon,
        alt_m: activeStation.alt_m,
        min_elev_deg: minElev,
        slot_seconds: slotSeconds,
        min_step_s: minStepS,
        pass_idx: passIdx,
      })
      .then((res) => {
        if (!active) return;
        setReplayData(res);
        if (jumpTarget?.autoPlay) {
          setPlayhead(0);
          setIsPlaying(true);
        } else {
          setPlayhead(Math.max(0, res.times_unix.length - 1));
          setIsPlaying(false);
        }
      })
      .catch((e) => {
        if (active) setErr(String(e));
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [archive, selectedIdx, activeStation.lat, activeStation.lon, activeStation.alt_m, minElev, slotSeconds, minStepS, passIdx]);

  // Load timing reliability panel on demand
  useEffect(() => {
    if (!showTiming) return;
    let active = true;
    api
      .timingReliability(timingMode)
      .then((res) => {
        if (active) setTimingData(res);
      })
      .catch(() => {});
    return () => {
      active = false;
    };
  }, [showTiming, timingMode]);

  // 60 fps requestAnimationFrame playback loop
  useEffect(() => {
    if (!isPlaying || !replayData) return;
    let raf = 0;
    let last = performance.now();
    const maxIdx = Math.max(0, replayData.times_unix.length - 1);
    const tick = (now: number) => {
      const dt = (now - last) / 1000;
      last = now;
      setPlayhead((prev) => {
        const next = prev + dt * playSpeed * 4;
        if (next >= maxIdx) {
          setIsPlaying(false);
          return maxIdx;
        }
        return next;
      });
      raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [isPlaying, playSpeed, replayData]);

  // Draw growing elevation canvas + synchronized polar sky-dome radar
  const drawCanvases = useCallback(() => {
    if (!replayData) return;
    const total = replayData.times_unix.length;
    if (total < 2) return;
    const idxNow = Math.min(total - 1, Math.max(0, Math.round(playhead)));
    const t0 = replayData.times_unix[0];
    const tEnd = replayData.times_unix[total - 1];
    const tCur = replayData.times_unix[idxNow];

    // 1. Elevation Player Canvas
    const eCanvas = elevCanvasRef.current;
    if (eCanvas) {
      const dpr = Math.min(window.devicePixelRatio || 1, 2);
      const rect = eCanvas.parentElement?.getBoundingClientRect();
      const cssW = Math.max(320, Math.floor(rect?.width ?? 680));
      const cssH = 290;
      if (eCanvas.width !== cssW * dpr || eCanvas.height !== cssH * dpr) {
        eCanvas.width = cssW * dpr;
        eCanvas.height = cssH * dpr;
        eCanvas.style.width = `${cssW}px`;
        eCanvas.style.height = `${cssH}px`;
      }
      const ctx = eCanvas.getContext('2d')!;
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      ctx.clearRect(0, 0, cssW, cssH);

      const padL = 48;
      const padR = 20;
      const padT = 24;
      const padB = 34;
      const cw = cssW - padL - padR;
      const ch = cssH - padT - padB;

      const allElev = [
        ...(replayData.series.prior?.elevation_deg ?? []),
        ...(replayData.series.updated?.elevation_deg ?? []),
        ...(replayData.series.later?.elevation_deg ?? []),
      ];
      const maxEl = Math.min(90, Math.max(40, Math.ceil((Math.max(...allElev, minElev + 10) + 5) / 10) * 10));
      const xOf = (t: number) => padL + ((t - t0) / Math.max(1, tEnd - t0)) * cw;
      const yOf = (el: number) => padT + ch - (Math.max(0, el) / maxEl) * ch;

      // Grid lines
      ctx.strokeStyle = '#1F2D40';
      ctx.lineWidth = 1;
      ctx.font = '10px JetBrains Mono, monospace';
      ctx.fillStyle = '#94A3B8';
      for (let el = 0; el <= maxEl; el += 20) {
        const y = yOf(el);
        ctx.beginPath();
        ctx.moveTo(padL, y);
        ctx.lineTo(cssW - padR, y);
        ctx.stroke();
        ctx.textAlign = 'right';
        ctx.fillText(`${el}°`, padL - 6, y + 3);
      }

      // Horizon mask line
      ctx.save();
      ctx.setLineDash([6, 5]);
      ctx.strokeStyle = '#64748B';
      ctx.beginPath();
      ctx.moveTo(padL, yOf(minElev));
      ctx.lineTo(cssW - padR, yOf(minElev));
      ctx.stroke();
      ctx.restore();
      ctx.textAlign = 'left';
      ctx.fillStyle = '#94A3B8';
      ctx.fillText(`${minElev}° mask`, padL + 4, yOf(minElev) - 5);

      // Camera slot shaded windows
      const drawSlot = (peakIso: string | undefined, color: string, rgb: string, label: string) => {
        if (!peakIso) return;
        const tp = Date.parse(peakIso) / 1000;
        const half = replayData.slot_seconds / 2;
        const x1 = Math.max(padL, xOf(tp - half));
        const x2 = Math.min(cssW - padR, xOf(tp + half));
        const activeNow = tCur >= tp - half && tCur <= tp + half;
        ctx.fillStyle = `rgba(${rgb}, ${activeNow ? 0.28 : 0.13})`;
        ctx.fillRect(x1, padT, Math.max(2, x2 - x1), ch);
        ctx.strokeStyle = color;
        ctx.lineWidth = activeNow ? 1.5 : 0.8;
        ctx.strokeRect(x1, padT, Math.max(2, x2 - x1), ch);
        if (activeNow) {
          ctx.fillStyle = color;
          ctx.font = 'bold 10px JetBrains Mono, monospace';
          ctx.textAlign = 'center';
          ctx.fillText(`REC ${label}`, (x1 + x2) / 2, padT - 7);
        }
      };
      drawSlot(replayData.branches.prior?.peak_utc, '#F59E0B', '245, 158, 11', 'PRIOR');
      drawSlot(replayData.branches.updated?.peak_utc, '#38BDF8', '56, 189, 248', 'UPDATED');

      // X axis time ticks
      ctx.fillStyle = '#64748B';
      ctx.font = '10px JetBrains Mono, monospace';
      for (let k = 0; k <= 4; k++) {
        const tk = t0 + ((tEnd - t0) * k) / 4;
        const full = formatStampFull(tk, tz);
        const clock = full.slice(12, 20);
        ctx.textAlign = k === 0 ? 'left' : k === 4 ? 'right' : 'center';
        ctx.fillText(clock, xOf(tk), cssH - 12);
      }

      // Draw growing elevation curves
      const drawCurve = (vals: number[] | undefined, color: string, lw: number, dashed = false) => {
        if (!vals?.length) return;
        ctx.save();
        ctx.strokeStyle = color;
        ctx.lineWidth = lw;
        if (dashed) ctx.setLineDash([5, 5]);
        ctx.beginPath();
        for (let i = 0; i <= idxNow && i < vals.length; i++) {
          const x = xOf(replayData.times_unix[i]);
          const y = yOf(vals[i]);
          if (i === 0) ctx.moveTo(x, y);
          else ctx.lineTo(x, y);
        }
        ctx.stroke();
        ctx.restore();
        const lx = xOf(tCur);
        const ly = yOf(vals[Math.min(idxNow, vals.length - 1)]);
        ctx.fillStyle = color;
        ctx.beginPath();
        ctx.arc(lx, ly, dashed ? 3.5 : 4.5, 0, Math.PI * 2);
        ctx.fill();
      };

      drawCurve(replayData.series.later?.elevation_deg, '#E6EDF7', 1.8, true);
      drawCurve(replayData.series.prior?.elevation_deg, '#F59E0B', 2.5, false);
      drawCurve(replayData.series.updated?.elevation_deg, '#38BDF8', 2.8, false);

      // Playhead line
      const px = xOf(tCur);
      ctx.strokeStyle = 'rgba(230, 237, 247, 0.38)';
      ctx.lineWidth = 1;
      ctx.beginPath();
      ctx.moveTo(px, padT);
      ctx.lineTo(px, padT + ch);
      ctx.stroke();
    }

    // 2. Polar Sky-Dome Radar Canvas
    const rCanvas = radarCanvasRef.current;
    if (rCanvas) {
      const dpr = Math.min(window.devicePixelRatio || 1, 2);
      const rect = rCanvas.parentElement?.getBoundingClientRect();
      const cssW = Math.max(240, Math.floor(rect?.width ?? 300));
      const cssH = 290;
      if (rCanvas.width !== cssW * dpr || rCanvas.height !== cssH * dpr) {
        rCanvas.width = cssW * dpr;
        rCanvas.height = cssH * dpr;
        rCanvas.style.width = `${cssW}px`;
        rCanvas.style.height = `${cssH}px`;
      }
      const ctx = rCanvas.getContext('2d')!;
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      ctx.clearRect(0, 0, cssW, cssH);

      const cx = cssW / 2;
      const cy = cssH / 2 + 4;
      const R = Math.min(cssW, cssH) * 0.4;

      const toXY = (azDeg: number, elDeg: number) => {
        const norm = Math.max(0, Math.min(1, (90 - elDeg) / 90));
        const rad = ((azDeg - 90) * Math.PI) / 180;
        return { x: cx + norm * R * Math.cos(rad), y: cy + norm * R * Math.sin(rad) };
      };

      // Rings & cardinal labels
      ctx.strokeStyle = '#1F2D40';
      ctx.lineWidth = 1;
      [0, 30, 60].forEach((el) => {
        const rr = ((90 - el) / 90) * R;
        ctx.beginPath();
        ctx.arc(cx, cy, rr, 0, Math.PI * 2);
        ctx.stroke();
      });
      ctx.beginPath();
      ctx.moveTo(cx - R, cy);
      ctx.lineTo(cx + R, cy);
      ctx.moveTo(cx, cy - R);
      ctx.lineTo(cx, cy + R);
      ctx.stroke();

      ctx.fillStyle = '#94A3B8';
      ctx.font = 'bold 11px JetBrains Mono, monospace';
      ctx.textAlign = 'center';
      ctx.fillText('N', cx, cy - R - 8);
      ctx.fillText('S', cx, cy + R + 15);
      ctx.fillText('E', cx + R + 12, cy + 4);
      ctx.fillText('W', cx - R - 12, cy + 4);

      const drawSkyTrack = (
        s: { elevation_deg: number[]; azimuth_deg: number[] } | undefined,
        color: string,
        dashed = false,
      ) => {
        if (!s) return;
        ctx.save();
        ctx.strokeStyle = color;
        ctx.lineWidth = dashed ? 1.4 : 2.2;
        if (dashed) ctx.setLineDash([4, 4]);
        ctx.beginPath();
        let started = false;
        for (let i = 0; i < s.elevation_deg.length; i += 3) {
          if (s.elevation_deg[i] < 0) {
            started = false;
            continue;
          }
          const pt = toXY(s.azimuth_deg[i], s.elevation_deg[i]);
          if (!started) {
            ctx.moveTo(pt.x, pt.y);
            started = true;
          } else {
            ctx.lineTo(pt.x, pt.y);
          }
        }
        ctx.stroke();
        ctx.restore();
      };
      drawSkyTrack(replayData.series.later, 'rgba(230,237,247,0.45)', true);
      drawSkyTrack(replayData.series.prior, '#F59E0B');
      drawSkyTrack(replayData.series.updated, '#38BDF8');

      // Moving dots + live separation arc
      const pEl = replayData.series.prior?.elevation_deg[idxNow];
      const pAz = replayData.series.prior?.azimuth_deg[idxNow];
      const uEl = replayData.series.updated?.elevation_deg[idxNow];
      const uAz = replayData.series.updated?.azimuth_deg[idxNow];

      let pPt = null;
      let uPt = null;
      if (pEl !== undefined && pAz !== undefined && pEl >= 0) {
        pPt = toXY(pAz, pEl);
        ctx.fillStyle = '#F59E0B';
        ctx.beginPath();
        ctx.arc(pPt.x, pPt.y, 5, 0, Math.PI * 2);
        ctx.fill();
      }
      if (uEl !== undefined && uAz !== undefined && uEl >= 0) {
        uPt = toXY(uAz, uEl);
        ctx.fillStyle = '#38BDF8';
        ctx.beginPath();
        ctx.arc(uPt.x, uPt.y, 5.5, 0, Math.PI * 2);
        ctx.fill();
      }
      if (pPt && uPt) {
        ctx.save();
        ctx.strokeStyle = '#D4AF37';
        ctx.lineWidth = 1.6;
        ctx.setLineDash([3, 3]);
        ctx.beginPath();
        ctx.moveTo(pPt.x, pPt.y);
        ctx.lineTo(uPt.x, uPt.y);
        ctx.stroke();
        ctx.restore();
      }
    }
  }, [replayData, playhead, minElev, tz]);

  useEffect(() => {
    drawCanvases();
  }, [drawCanvases]);

  const idxNow = replayData ? Math.min(replayData.times_unix.length - 1, Math.max(0, Math.round(playhead))) : 0;
  const curSep = replayData?.angular_separation_deg[idxNow];
  const curStamp = replayData ? formatStampFull(replayData.times_unix[idxNow], tz) : '';

  return (
    <div className="max-w-[1440px] mx-auto px-4 md:px-6 py-5 flex flex-col gap-4 panel-enter">
      {/* Header */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <div className="text-[11px] font-mono uppercase tracking-[0.14em] text-[#38BDF8]">
            02 / Counterfactual Pass Replay
          </div>
          <h1 className="text-2xl font-bold font-display text-[#E6EDF7]">
            Would We Have Missed It?
          </h1>
        </div>
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => onChangeTz(tz === 'UTC' ? 'IST' : 'UTC')}
            className="px-3 py-1.5 rounded-full bg-[#0E1624] border border-[#1F2D40] font-mono text-xs text-[#E6EDF7] hover:border-[#38BDF8]/50 snap-control"
          >
            Clock: {tz}
          </button>
          {replayData && (
            <a
              href={api.replayExportUrl({
                archive,
                update_idx: replayData.update_idx,
                lat: activeStation.lat,
                lon: activeStation.lon,
                alt_m: activeStation.alt_m,
                min_elev_deg: minElev,
                slot_seconds: slotSeconds,
                pass_idx: passIdx,
              })}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full bg-[#0C364F] border border-[#38BDF8]/50 text-[#BAE6FD] text-xs font-semibold hover:bg-[#38BDF8] hover:text-[#041D2B] snap-control"
            >
              <Download className="w-3.5 h-3.5" />
              CSV Sky Track
            </a>
          )}
        </div>
      </div>

      {mode === 'explorer' && (
        <ExplorerBanner title="How to read this replay">
          Press <strong>Play</strong> to watch both orbit predictions grow across the sky. The shaded boxes are
          camera recording slots centered on each predicted peak. Amber shows what keeping the old orbit would
          have captured; Cyan shows what accepting the update captured against a later reference estimate.
        </ExplorerBanner>
      )}

      {/* One-Click Featured Case Chips */}
      <div className="flex flex-wrap items-center gap-2">
        <span className="text-[11px] font-mono uppercase tracking-wider text-[#94A3B8] mr-1">
          Featured Cases:
        </span>
        <button
          type="button"
          onClick={() => applyPreset('modern', '2026-06-22', 0)}
          className="px-3 py-1 rounded-full bg-[#0E1624] border border-[#38BDF8]/45 text-[#BAE6FD] text-xs font-medium hover:bg-[#0C364F] snap-control"
        >
          2026 Equal-Slot (22 Jun)
        </button>
        <button
          type="button"
          onClick={() => applyPreset('modern', '2026-02-20', 3)}
          className="px-3 py-1 rounded-full bg-[#0E1624] border border-[#10B981]/45 text-[#A7F3D0] text-xs font-medium hover:bg-[#063626] snap-control"
        >
          2026 Improved-Slot (21 Feb)
        </button>
        <button
          type="button"
          onClick={() => applyPreset('assembly', '1998-11-24', 0)}
          className="px-3 py-1 rounded-full bg-[#0E1624] border border-[#D4AF37]/45 text-[#F5E193] text-xs font-medium hover:bg-[#2F2608] snap-control"
        >
          1998 Extreme Shift (+216.2 s)
        </button>
      </div>

      {/* Control Strip */}
      <div className="glass-panel rounded-2xl p-4 grid grid-cols-1 md:grid-cols-2 xl:grid-cols-6 gap-3 items-end">
        <label className="flex flex-col gap-1 text-[11px] font-mono uppercase text-[#94A3B8]">
          Archive
          <select
            value={archive}
            onChange={(e) => {
              setArchive(e.target.value as 'assembly' | 'modern');
              setSelectedIdx(null);
              setPassIdx(0);
            }}
            className="rounded-lg bg-[#0B111C] border border-[#1F2D40] px-2.5 py-1.5 text-xs text-[#E6EDF7]"
          >
            <option value="assembly">Assembly · 1998–99</option>
            <option value="modern">Modern · 2024–26</option>
          </select>
        </label>

        <label className="flex flex-col gap-1 text-[11px] font-mono uppercase text-[#94A3B8] xl:col-span-2 min-w-0">
          Orbit Update ({updatesRes?.eligible_count ?? '…'} eligible
          {archive === 'modern' && updatesRes ? ` · ${updatesRes.reversed_arrivals_eligible} rev` : ''})
          <select
            value={selectedIdx ?? ''}
            onChange={(e) => {
              setSelectedIdx(Number(e.target.value));
              setPassIdx(0);
            }}
            className="w-full min-w-0 rounded-lg bg-[#0B111C] border border-[#1F2D40] px-2.5 py-1.5 text-xs text-[#E6EDF7] font-mono"
          >
            {updatesRes?.featured.map((f) => (
              <option key={`feat-${f.update_idx}`} value={f.update_idx}>
                ★ {f.label.split(' · ')[0]} · {f.delta_s >= 0 ? '+' : ''}{f.delta_s.toFixed(2)}s · {f.review}
              </option>
            ))}
            {updatesRes?.updates.slice(0, 120).map((u) => (
              <option key={u.update_idx} value={u.update_idx}>
                {u.epoch_utc.slice(0, 10)} {u.epoch_utc.slice(11, 16)}Z · {u.delta_s >= 0 ? '+' : ''}
                {u.delta_s.toFixed(2)}s · {u.review}
                {u.reversed_arrival ? ' [REV]' : ''}
              </option>
            ))}
          </select>
        </label>

        <label className="flex flex-col gap-1 text-[11px] font-mono uppercase text-[#94A3B8]">
          Station
          <select
            value={stationName}
            onChange={(e) => setStationName(e.target.value)}
            className="rounded-lg bg-[#0B111C] border border-[#1F2D40] px-2.5 py-1.5 text-xs text-[#E6EDF7]"
          >
            {stations.map((s) => (
              <option key={s.id} value={s.name}>
                {s.name}
              </option>
            ))}
          </select>
        </label>

        <label className="flex flex-col gap-1 text-[11px] font-mono uppercase text-[#94A3B8]">
          Camera Slot: {slotSeconds} s
          <input
            type="range"
            min={10}
            max={120}
            step={5}
            value={slotSeconds}
            onChange={(e) => setSlotSeconds(Number(e.target.value))}
            className="ow-range mt-2"
          />
        </label>

        <div className="grid grid-cols-2 gap-2">
          <label className="flex flex-col gap-1 text-[11px] font-mono uppercase text-[#94A3B8]">
            Min El (°)
            <input
              type="number"
              min={5}
              max={45}
              step={5}
              value={minElev}
              onChange={(e) => setMinElev(Math.max(5, Math.min(45, Number(e.target.value))))}
              className="rounded-lg bg-[#0B111C] border border-[#1F2D40] px-2 py-1.5 text-xs font-mono text-[#E6EDF7]"
            />
          </label>
          <label className="flex flex-col gap-1 text-[11px] font-mono uppercase text-[#94A3B8]">
            Step Floor
            <input
              type="number"
              min={0.01}
              max={60}
              step={0.05}
              value={minStepS}
              onChange={(e) => setMinStepS(Math.max(0.01, Math.min(60, Number(e.target.value))))}
              className="rounded-lg bg-[#0B111C] border border-[#1F2D40] px-2 py-1.5 text-xs font-mono text-[#E6EDF7]"
            />
          </label>
        </div>
      </div>

      {err && <ErrorBanner message={err} />}
      {loading && (
        <div className="glass-panel rounded-2xl p-5 flex flex-col gap-3 animate-pulse">
          <LoadingState label="Computing counterfactual SGP4 replay…" />
          <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
            {[0, 1, 2, 3].map((k) => (
              <div key={k} className="h-16 rounded-xl bg-[#0B111C] border border-[#1F2D40]" />
            ))}
          </div>
          <div className="h-44 rounded-xl bg-[#0B111C] border border-[#1F2D40]" />
        </div>
      )}

      {!loading && replayData && (
        <>
          {/* 4 Live KPI Cards */}
          <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
            <KpiCard
              label="Peak Shift (New − Prior)"
              value={
                replayData.peak_shift_s !== null
                  ? `${replayData.peak_shift_s >= 0 ? '+' : ''}${replayData.peak_shift_s.toFixed(1)} s`
                  : 'Unpaired'
              }
              sub={
                replayData.branches.updated
                  ? tz === 'UTC'
                    ? replayData.branches.updated.peak_utc_display
                    : replayData.branches.updated.peak_ist_display
                  : 'No matched peak'
              }
              tone="gold"
            />
            <KpiCard
              label="Keep Prior Overlap"
              value={
                replayData.prior_overlap_s !== null
                  ? `${replayData.prior_overlap_s.toFixed(1)} / ${slotSeconds} s`
                  : 'Unavailable'
              }
              sub="Amber slot vs. later reference"
              tone="amber"
            />
            <KpiCard
              label="Accept Update Overlap"
              value={
                replayData.updated_overlap_s !== null
                  ? `${replayData.updated_overlap_s.toFixed(1)} / ${slotSeconds} s`
                  : 'Unavailable'
              }
              sub={`Custom ${minStepS.toFixed(2)}s: ${replayData.review_classification.custom_review} (0.25s: ${replayData.review_classification.default_review})`}
              tone="cyan"
            />
            <KpiCard
              label={archive === 'assembly' ? '2026 Benchmark (Contrast)' : '2026 Benchmark Context'}
              value={`${replayData.benchmark_context.new_closer}/${replayData.benchmark_context.pairs_2026} closer peaks`}
              sub={`30 s slot: ${replayData.benchmark_context.slot_overlap_30s.equal} equal · ${replayData.benchmark_context.slot_overlap_30s.improved} improved · ${replayData.benchmark_context.slot_overlap_30s.worsened} worsened`}
              tone="emerald"
              badge="F4"
            />
          </div>

          {/* Dual Canvas Stage */}
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
            <div className="lg:col-span-8 glass-panel rounded-2xl p-4 flex flex-col gap-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <h2 className="text-base font-semibold font-display text-[#E6EDF7]">
                    Animated Pass Elevation Replay
                  </h2>
                  <div className="text-[11px] font-mono text-[#94A3B8] tabular-nums">{curStamp}</div>
                </div>
                <div className="flex items-center gap-1.5">
                  <button
                    type="button"
                    onClick={() => {
                      if (playhead >= replayData.times_unix.length - 1) setPlayhead(0);
                      setIsPlaying((p) => !p);
                    }}
                    className="w-8 h-8 rounded-full bg-[#0C364F] border border-[#38BDF8]/50 text-[#BAE6FD] flex items-center justify-center hover:bg-[#38BDF8] hover:text-[#041D2B] snap-control"
                    aria-label={isPlaying ? 'Pause replay' : 'Play replay'}
                  >
                    {isPlaying ? <Pause className="w-3.5 h-3.5" /> : <Play className="w-3.5 h-3.5" />}
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      setPlayhead(0);
                      setIsPlaying(true);
                    }}
                    className="p-1.5 rounded-full border border-[#1F2D40] text-[#94A3B8] hover:text-[#E6EDF7] snap-control"
                    aria-label="Restart replay"
                  >
                    <RotateCcw className="w-3.5 h-3.5" />
                  </button>
                  {[1, 5, 15].map((sp) => (
                    <button
                      key={sp}
                      type="button"
                      onClick={() => setPlaySpeed(sp)}
                      className={`px-2 py-1 rounded-full font-mono text-[11px] snap-control ${
                        playSpeed === sp
                          ? 'bg-[#0C364F] text-[#BAE6FD] border border-[#38BDF8]/40'
                          : 'text-[#94A3B8] hover:text-[#E6EDF7]'
                      }`}
                    >
                      {sp}x
                    </button>
                  ))}
                </div>
              </div>
              <div className="w-full rounded-xl bg-[#0B111C] border border-[#1F2D40] overflow-hidden">
                <canvas ref={elevCanvasRef} className="block w-full" />
              </div>
              <input
                type="range"
                min={0}
                max={Math.max(0, replayData.times_unix.length - 1)}
                value={Math.round(playhead)}
                onChange={(e) => {
                  setIsPlaying(false);
                  setPlayhead(Number(e.target.value));
                }}
                className="ow-range w-full"
                aria-label="Replay timeline scrubber"
              />
            </div>

            <div className="lg:col-span-4 glass-panel rounded-2xl p-4 flex flex-col gap-3">
              <div className="flex items-center justify-between">
                <h2 className="text-base font-semibold font-display text-[#E6EDF7]">
                  Sky-Dome Radar
                </h2>
                <StatusPill tone="gold">
                  {typeof curSep === 'number' && Number.isFinite(curSep)
                    ? `Δ ${curSep.toFixed(2)}°`
                    : 'Horizon'}
                </StatusPill>
              </div>
              <div className="w-full rounded-xl bg-[#0B111C] border border-[#1F2D40] overflow-hidden">
                <canvas ref={radarCanvasRef} className="block w-full" />
              </div>
              <div className="flex items-center justify-center gap-3 text-[11px] font-mono text-[#94A3B8]">
                <span className="inline-flex items-center gap-1">
                  <span className="w-2.5 h-0.5 bg-[#F59E0B]" /> Prior
                </span>
                <span className="inline-flex items-center gap-1">
                  <span className="w-2.5 h-0.5 bg-[#38BDF8]" /> Updated
                </span>
                <span className="inline-flex items-center gap-1">
                  <span className="w-2.5 h-0.5 border-t border-dashed border-[#E6EDF7]" /> Reference
                </span>
              </div>
            </div>
          </div>

          {/* Plain-English Narrator Strip */}
          <div className="rounded-xl bg-[#0B111C] border border-[#1F2D40] px-4 py-3 text-xs leading-relaxed text-[#CBD5E1] flex flex-wrap items-center justify-between gap-2">
            <div>
              {replayData.prior_overlap_s !== null && replayData.updated_overlap_s !== null ? (
                <span>
                  <strong className="text-[#E6EDF7]">At {curStamp}:</strong>{' '}
                  {replayData.updated_overlap_s === replayData.prior_overlap_s
                    ? `Both plans share the same ${replayData.updated_overlap_s.toFixed(1)} s of the later estimate's ${minElev}° pass.`
                    : replayData.updated_overlap_s > replayData.prior_overlap_s
                      ? `Accepting the update gains ${(replayData.updated_overlap_s - replayData.prior_overlap_s).toFixed(1)} s of overlap inside the ${slotSeconds} s slot.`
                      : `Keeping the prior estimate holds ${(replayData.prior_overlap_s - replayData.updated_overlap_s).toFixed(1)} s more overlap inside the ${slotSeconds} s slot.`}{' '}
                  {replayData.max_angular_separation && (
                    <span className="text-[#F5E193]">
                      Peak sky separation: {replayData.max_angular_separation.deg.toFixed(2)}° at{' '}
                      {tz === 'UTC'
                        ? replayData.max_angular_separation.t_utc_display
                        : replayData.max_angular_separation.t_ist_display}
                      .
                    </span>
                  )}
                </span>
              ) : (
                <span>No matching later reference pass within 12 h for overlap scoring on this pass.</span>
              )}
            </div>
            {replayData.available_passes.length > 1 && (
              <select
                value={passIdx}
                onChange={(e) => setPassIdx(Number(e.target.value))}
                className="rounded-md bg-[#0E1624] border border-[#1F2D40] px-2 py-1 text-[11px] font-mono text-[#E6EDF7]"
              >
                {replayData.available_passes.map((p) => (
                  <option key={p.pass_idx} value={p.pass_idx}>
                    Pass {p.pass_idx + 1}: {tz === 'UTC' ? p.peak_utc_display : p.peak_ist_display}
                  </option>
                ))}
              </select>
            )}
          </div>

          {/* Expandable Timing Reliability Panel */}
          <div className="glass-panel rounded-2xl overflow-hidden">
            <button
              type="button"
              onClick={() => setShowTiming((s) => !s)}
              className="w-full px-4 py-3 flex items-center justify-between text-xs font-semibold text-[#E6EDF7] hover:bg-[#152033]/60 snap-control"
            >
              <span>Timing Reliability Bands, Slot Sensitivity & Operational Disagreement (F4 / F9)</span>
              <span className="font-mono text-[#38BDF8]">{showTiming ? 'Hide' : 'Expand'}</span>
            </button>

            {showTiming && timingData && (
              <div className="p-4 border-t border-[#1F2D40] flex flex-col gap-4">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="text-xs text-[#94A3B8]">
                    Position disagreement mode:
                  </div>
                  <div className="inline-flex p-0.5 rounded-full bg-[#0B111C] border border-[#1F2D40]">
                    {(['operational', 'retrospective'] as const).map((tm) => (
                      <button
                        key={tm}
                        type="button"
                        onClick={() => setTimingMode(tm)}
                        className={`px-3 py-1 rounded-full text-[11px] font-mono snap-control ${
                          timingMode === tm
                            ? 'bg-[#0C364F] text-[#BAE6FD]'
                            : 'text-[#94A3B8] hover:text-[#E6EDF7]'
                        }`}
                      >
                        {tm === 'operational' ? 'Operational Collection-Time' : 'Retrospective Epoch'}
                      </button>
                    ))}
                  </div>
                </div>

                <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
                  <div className="overflow-x-auto">
                    <table className="w-full text-xs font-mono tabular-nums">
                      <thead className="text-[#94A3B8] border-b border-[#1F2D40]">
                        <tr>
                          <th className="text-left py-1.5 pr-2">Window</th>
                          <th className="text-right py-1.5 px-2">n</th>
                          <th className="text-right py-1.5 px-2">Equal</th>
                          <th className="text-right py-1.5 px-2">Improved</th>
                          <th className="text-right py-1.5 pl-2">Worsened</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-[#1F2D40]/60 text-[#CBD5E1]">
                        {timingData.slot_overlaps.map((r) => (
                          <tr key={r.window_s}>
                            <td className="py-1.5 pr-2">{r.window_s} s</td>
                            <td className="text-right py-1.5 px-2">{r.n}</td>
                            <td className="text-right py-1.5 px-2">{r.equal}</td>
                            <td className="text-right py-1.5 px-2 text-[#10B981]">{r.improved}</td>
                            <td className="text-right py-1.5 pl-2 text-[#F59E0B]">{r.worsened}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>

                  <div className="overflow-x-auto">
                    <table className="w-full text-xs font-mono tabular-nums">
                      <thead className="text-[#94A3B8] border-b border-[#1F2D40]">
                        <tr>
                          <th className="text-left py-1.5 pr-2">Horizon</th>
                          <th className="text-right py-1.5 px-2">n</th>
                          <th className="text-right py-1.5 px-2">Median (km)</th>
                          <th className="text-right py-1.5 pl-2">P90 (km)</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-[#1F2D40]/60 text-[#CBD5E1]">
                        {timingData.position_disagreement_2026.map((r) => (
                          <tr key={r.horizon_h}>
                            <td className="py-1.5 pr-2">{r.horizon_h} h</td>
                            <td className="text-right py-1.5 px-2">{r.n}</td>
                            <td className="text-right py-1.5 px-2 text-[#38BDF8]">{r.median_km.toFixed(3)}</td>
                            <td className="text-right py-1.5 pl-2">{r.p90_km.toFixed(3)}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>
              </div>
            )}
          </div>
        </>
      )}
    </div>
  );
}
