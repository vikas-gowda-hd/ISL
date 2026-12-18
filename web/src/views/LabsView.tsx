import { useEffect, useState } from 'react';
import {
  ErrorBanner,
  ExplorerBanner,
  KpiCard,
  LoadingState,
  StatusPill,
  SvgSeriesChart,
} from '../components/ui/Primitives';
import { api } from '../lib/api';
import type {
  ExperienceMode,
  ObservationResponse,
  StressResponse,
  TwoCameraResponse,
} from '../lib/types';

type LabTab = 'observation' | 'camera' | 'stress';

export function LabsView({ mode }: { mode: ExperienceMode }) {
  const [tab, setTab] = useState<LabTab>('observation');

  // Observation planner state
  const [maskB, setMaskB] = useState(25);
  const [optical, setOptical] = useState(false);
  const [obsPassIdx, setObsPassIdx] = useState(0);
  const [obsRes, setObsRes] = useState<ObservationResponse | null>(null);

  // Two-camera state
  const [sigmaDeg, setSigmaDeg] = useState(0.15);
  const [skewS, setSkewS] = useState(0.0);
  const [trials, setTrials] = useState(300);
  const [camRes, setCamRes] = useState<TwoCameraResponse | null>(null);

  // Stress lab state
  const [stressRes, setStressRes] = useState<StressResponse | null>(null);
  const [stressScenario, setStressScenario] = useState<string>('All');
  const [stressMetric, setStressMetric] = useState<'flip' | 'drop'>('flip');
  const [err, setErr] = useState<string | null>(null);

  useEffect(() => {
    if (tab !== 'observation') return;
    let active = true;
    api
      .observationLab({
        locations: [
          { name: 'Point A (Open)', lat: 12.9716, lon: 77.5946, alt_m: 920, horizon_mask_deg: [0, 0, 0, 0, 0, 0, 0, 0], cloud_pct: null },
          { name: 'Point B (Obstructed)', lat: 12.9716, lon: 77.5946, alt_m: 920, horizon_mask_deg: [10, maskB, maskB + 10, maskB + 15, maskB + 5, maskB, 10, 5], cloud_pct: null },
        ],
        source: 'archive',
        pass_idx: obsPassIdx,
        optical,
      })
      .then((res) => {
        if (active) setObsRes(res);
      })
      .catch((e) => {
        if (active) setErr(String(e));
      });
    return () => {
      active = false;
    };
  }, [tab, maskB, obsPassIdx, optical]);

  useEffect(() => {
    if (tab !== 'camera') return;
    let active = true;
    api
      .twoCameraLab({
        mode: 'simulated',
        camera_a: { lat: 12.9716, lon: 77.5946, alt_m: 920 },
        camera_b: { lat: 12.2958, lon: 76.6394, alt_m: 770 },
        sigma_deg: sigmaDeg,
        clock_skew_s: skewS,
        n_trials: trials,
      })
      .then((res) => {
        if (active) setCamRes(res);
      })
      .catch((e) => {
        if (active) setErr(String(e));
      });
    return () => {
      active = false;
    };
  }, [tab, sigmaDeg, skewS, trials]);

  useEffect(() => {
    if (tab !== 'stress') return;
    let active = true;
    api
      .stressLab()
      .then((res) => {
        if (active) setStressRes(res);
      })
      .catch((e) => {
        if (active) setErr(String(e));
      });
    return () => {
      active = false;
    };
  }, [tab]);

  // Histogram bins for Two-Camera Monte Carlo
  const histogram = (() => {
    const hs = camRes?.monte_carlo?.heights_km ?? [];
    if (!hs.length) return { labels: [] as string[], counts: [] as number[] };
    const lo = Math.min(...hs);
    const hi = Math.max(...hs);
    const bins = 18;
    const width = hi > lo ? (hi - lo) / bins : 1;
    const counts = Array<number>(bins).fill(0);
    for (const h of hs) {
      const idx = Math.min(bins - 1, Math.floor((h - lo) / width));
      counts[idx] += 1;
    }
    const labels = counts.map((_, i) => `${(lo + i * width).toFixed(1)} km`);
    return { labels, counts };
  })();

  return (
    <div className="max-w-[1440px] mx-auto px-4 md:px-6 py-5 flex flex-col gap-4 panel-enter">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <div className="text-[11px] font-mono uppercase tracking-[0.14em] text-[#38BDF8]">
            05 / Observation, Two-Camera & Stress Labs
          </div>
          <h1 className="text-2xl font-bold font-display text-[#E6EDF7]">
            Field Planning & Robustness Experiments
          </h1>
        </div>
        <div className="inline-flex p-0.5 rounded-full bg-[#0E1624] border border-[#1F2D40]">
          {[
            { id: 'observation' as const, label: 'Observation Planner' },
            { id: 'camera' as const, label: 'Two-Camera Lab' },
            { id: 'stress' as const, label: 'Stress Lab' },
          ].map((t) => (
            <button
              key={t.id}
              type="button"
              onClick={() => {
                setErr(null);
                setTab(t.id);
              }}
              className={`px-3 py-1 rounded-full text-xs font-medium snap-control ${
                tab === t.id ? 'bg-[#0C364F] text-[#BAE6FD]' : 'text-[#94A3B8] hover:text-[#E6EDF7]'
              }`}
            >
              {t.label}
            </button>
          ))}
        </div>
      </div>

      {err && <ErrorBanner message={err} />}

      {tab === 'observation' && (
        <>
          {mode === 'explorer' && (
            <ExplorerBanner title="Skyline obstruction comparison">
              Compare an open horizon (Point A) against a roof/building-blocked skyline (Point B) during the
              same Bengaluru pass. Enabling optical lighting requires the ISS to be sunlit while the observer
              Sun is at or below −6° (civil twilight).
            </ExplorerBanner>
          )}
          <div className="glass-panel rounded-2xl p-4 flex flex-wrap items-center gap-5">
            {obsRes && obsRes.available_passes.length > 0 && (
              <label className="flex items-center gap-2 text-xs font-mono text-[#94A3B8]">
                Pass (48 h)
                <select
                  value={obsPassIdx}
                  onChange={(e) => setObsPassIdx(Number(e.target.value))}
                  className="rounded-lg bg-[#0B111C] border border-[#1F2D40] px-2.5 py-1 text-xs text-[#E6EDF7] font-mono"
                >
                  {obsRes.available_passes.map((p) => (
                    <option key={p.pass_idx} value={p.pass_idx}>
                      {(p.peak_utc_display ?? p.peak_utc).replace(' · ', ' ')} · {p.elevation_deg.toFixed(1)}°
                      {p.twilight_eligible ? ' ★ Twilight' : ''}
                    </option>
                  ))}
                </select>
              </label>
            )}
            <label className="flex items-center gap-3 text-xs font-mono text-[#94A3B8]">
              Point B Mask Peak: {maskB}°
              <input
                type="range"
                min={0}
                max={65}
                step={5}
                value={maskB}
                onChange={(e) => setMaskB(Number(e.target.value))}
                className="ow-range w-32"
              />
            </label>
            <label className="inline-flex items-center gap-2 text-xs text-[#E6EDF7] cursor-pointer">
              <input
                type="checkbox"
                checked={optical}
                onChange={(e) => setOptical(e.target.checked)}
                className="rounded border-[#1F2D40] bg-[#0B111C]"
              />
              Require sunlit ISS + observer twilight (Sun ≤ −6°)
            </label>
          </div>
          {obsRes &&
            optical &&
            obsRes.ranking.every((r) => r.total_s === 0) && (
              <div className="rounded-xl bg-[#3B2404]/70 border border-[#F59E0B]/50 px-4 py-3 text-xs text-[#FDE68A] leading-relaxed">
                <strong>Daylight pass — 0 optical seconds:</strong> This pass occurs when the observer Sun is
                above the −6° twilight limit
                {typeof obsRes.selected_pass.observer_sun_deg === 'number'
                  ? ` (Sun elevation ${obsRes.selected_pass.observer_sun_deg.toFixed(1)}° at peak${
                      obsRes.selected_pass.iss_sunlit === false ? '; ISS also in shadow' : ''
                    })`
                  : ''}
                . Choose a pass tagged <strong>★ Twilight</strong> in the selector above to inspect optical
                visibility.
              </div>
            )}
          {!obsRes ? (
            <LoadingState label="Ranking observer viewpoints…" />
          ) : (
            <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
              <div className="lg:col-span-5 glass-panel rounded-2xl p-4 flex flex-col gap-3">
                <div className="flex items-center justify-between gap-2">
                  <h2 className="text-sm font-semibold font-display text-[#E6EDF7]">Viewpoint Ranking</h2>
                  {obsRes.selected_pass.twilight_eligible ? (
                    <StatusPill tone="emerald">Twilight Eligible</StatusPill>
                  ) : (
                    <StatusPill tone="amber">Daylight / Shadow</StatusPill>
                  )}
                </div>
                <div className="text-[11px] font-mono text-[#94A3B8]">
                  Pass peak: {obsRes.selected_pass.peak_utc_display} ({obsRes.selected_pass.elevation_deg.toFixed(1)}°)
                </div>
                <table className="w-full text-xs font-mono tabular-nums">
                  <thead className="text-[#94A3B8] border-b border-[#1F2D40]">
                    <tr>
                      <th className="text-left py-1.5">Site</th>
                      <th className="text-right py-1.5">Total (s)</th>
                      <th className="text-right py-1.5">Longest (s)</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[#1F2D40]/60 text-[#CBD5E1]">
                    {obsRes.ranking.map((r) => (
                      <tr key={r.site}>
                        <td className="py-2">{r.site}</td>
                        <td className="text-right py-2 text-[#38BDF8]">{r.total_s}</td>
                        <td className="text-right py-2 text-[#10B981]">{r.longest_s}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <div className="lg:col-span-7 glass-panel rounded-2xl p-4">
                <div className="flex flex-wrap items-center justify-between gap-2 mb-2">
                  <h2 className="text-sm font-semibold font-display text-[#E6EDF7]">
                    Elevation vs. Local Skyline Mask
                  </h2>
                  <span className="text-[11px] font-mono text-[#94A3B8]">
                    {obsRes.selected_pass.peak_utc_display.split(' · ')[0]} · UTC
                  </span>
                </div>
                {Object.entries(obsRes.curves)[0] && (
                  <SvgSeriesChart
                    labels={Object.entries(obsRes.curves)[0][1].times_utc.filter((_, i) => i % 10 === 0)}
                    xTickFormatter={(lbl) => `${lbl.replace('T', ' ').slice(11, 19)}`}
                    series={[
                      {
                        label: 'Point A elevation',
                        color: '#38BDF8',
                        values: (obsRes.curves['Point A (Open)']?.elevation_deg ?? []).filter((_, i) => i % 10 === 0),
                      },
                      {
                        label: 'Point B mask',
                        color: '#F59E0B',
                        dashed: true,
                        values: (obsRes.curves['Point B (Obstructed)']?.obstruction_deg ?? []).filter((_, i) => i % 10 === 0),
                      },
                    ]}
                    minY={0}
                    maxY={90}
                    yUnit="°"
                    height={210}
                  />
                )}
              </div>
            </div>
          )}
        </>
      )}

      {tab === 'camera' && (
        <>
          <div className="glass-panel rounded-2xl p-4 grid grid-cols-1 md:grid-cols-3 gap-4">
            <label className="flex flex-col gap-1 text-xs font-mono text-[#94A3B8]">
              Angular Noise σ: {sigmaDeg.toFixed(2)}°
              <input
                type="range"
                min={0}
                max={2}
                step={0.05}
                value={sigmaDeg}
                onChange={(e) => setSigmaDeg(Number(e.target.value))}
                className="ow-range"
              />
            </label>
            <label className="flex flex-col gap-1 text-xs font-mono text-[#94A3B8]">
              Camera B Clock Skew: {skewS >= 0 ? '+' : ''}
              {skewS.toFixed(1)} s
              <input
                type="range"
                min={-5}
                max={5}
                step={0.1}
                value={skewS}
                onChange={(e) => setSkewS(Number(e.target.value))}
                className="ow-range"
              />
            </label>
            <label className="flex flex-col gap-1 text-xs font-mono text-[#94A3B8]">
              Monte Carlo Draws: {trials}
              <input
                type="range"
                min={50}
                max={600}
                step={50}
                value={trials}
                onChange={(e) => setTrials(Number(e.target.value))}
                className="ow-range"
              />
            </label>
          </div>
          {!camRes ? (
            <LoadingState label="Intersecting Earth-fixed sightlines…" />
          ) : (
            <>
              <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
                <KpiCard
                  label="Central Height (Unperturbed)"
                  value={`${camRes.unperturbed_central_height_km.toFixed(2)} km`}
                  sub="Unperturbed sightlines at observer B clock skew"
                  tone="cyan"
                />
                <KpiCard
                  label="Ray Miss Distance"
                  value={`${camRes.ray_miss_distance_km.toFixed(2)} km`}
                  sub="Lower is tighter intersection"
                  tone={camRes.ray_miss_distance_km > 5 ? 'amber' : 'emerald'}
                />
                <KpiCard
                  label="Crossing Angle"
                  value={`${camRes.crossing_angle_deg.toFixed(2)}°`}
                  sub="Rays below 1° rejected"
                  tone="gold"
                />
                <KpiCard
                  label="90% Noisy Interval"
                  value={
                    camRes.monte_carlo
                      ? `${camRes.monte_carlo.p05_height_km.toFixed(1)}–${camRes.monte_carlo.p95_height_km.toFixed(1)} km`
                      : '—'
                  }
                  sub={
                    camRes.monte_carlo
                      ? `${camRes.monte_carlo.retained_draws}/${camRes.monte_carlo.requested_draws} valid draws`
                      : undefined
                  }
                  tone="default"
                />
              </div>
              <div className="glass-panel rounded-2xl p-4">
                <div className="flex flex-wrap items-center justify-between gap-2 mb-2">
                  <h2 className="text-sm font-semibold font-display text-[#E6EDF7]">
                    Noisy Monte Carlo Distribution (includes angular noise)
                  </h2>
                  <StatusPill tone="neutral">Seed 42 · σ={sigmaDeg.toFixed(2)}°</StatusPill>
                </div>
                <SvgSeriesChart
                  labels={histogram.labels}
                  series={[{ label: 'Draws', color: '#38BDF8', kind: 'bar', values: histogram.counts }]}
                  minY={0}
                  height={210}
                />
              </div>
            </>
          )}
        </>
      )}

      {tab === 'stress' && (
        <>
          {mode === 'explorer' && (
            <ExplorerBanner title="Stability controls">
              Each perturbation modifies a copy of 2026 records across 5 fixed seeds while keeping the 2024
              model and medians frozen. The <strong>0% control row</strong> verifies zero spurious decision
              flips when inputs are untouched.
            </ExplorerBanner>
          )}
          {!stressRes ? (
            <LoadingState label="Loading perturbation stress matrix…" />
          ) : (() => {
            const scenarios = Array.from(new Set(stressRes.summary.map((r) => r.scenario)));
            const highRows = stressRes.summary.filter((r) => r.fraction === 0.5);
            const filteredRows =
              stressScenario === 'All'
                ? stressRes.summary
                : stressRes.summary.filter((r) => r.scenario === stressScenario);
            const shortLabel = (s: string) => s.split(' ')[0];
            return (
              <div className="flex flex-col gap-4">
                {/* 50% Perturbation Scenario Bar Chart */}
                <div className="glass-panel rounded-2xl p-4 flex flex-col gap-3">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <h2 className="text-sm font-semibold font-display text-[#E6EDF7]">
                      Scenario Comparison at 50% Perturbation Share (5 seeds each)
                    </h2>
                    <div className="inline-flex p-0.5 rounded-full bg-[#0B111C] border border-[#1F2D40]">
                      <button
                        type="button"
                        onClick={() => setStressMetric('flip')}
                        className={`px-2.5 py-1 rounded-full text-[11px] font-mono snap-control ${
                          stressMetric === 'flip' ? 'bg-[#0C364F] text-[#BAE6FD]' : 'text-[#94A3B8]'
                        }`}
                      >
                        Flip Rate (%)
                      </button>
                      <button
                        type="button"
                        onClick={() => setStressMetric('drop')}
                        className={`px-2.5 py-1 rounded-full text-[11px] font-mono snap-control ${
                          stressMetric === 'drop' ? 'bg-[#0C364F] text-[#BAE6FD]' : 'text-[#94A3B8]'
                        }`}
                      >
                        Dropped Rows
                      </button>
                    </div>
                  </div>
                  <SvgSeriesChart
                    labels={highRows.map((r) => shortLabel(r.scenario))}
                    series={
                      stressMetric === 'flip'
                        ? [
                            { label: 'Mean Flip %', color: '#38BDF8', kind: 'bar', values: highRows.map((r) => r.mean_flip_pct) },
                            { label: 'Max Flip %', color: '#F59E0B', kind: 'bar', values: highRows.map((r) => r.max_flip_pct) },
                          ]
                        : [{ label: 'Mean Dropped', color: '#F59E0B', kind: 'bar', values: highRows.map((r) => r.mean_dropped) }]
                    }
                    minY={0}
                    yUnit={stressMetric === 'flip' ? '%' : ''}
                    height={190}
                  />
                </div>

                {/* Filterable Stress Table */}
                <div className="glass-panel rounded-2xl p-4 overflow-x-auto flex flex-col gap-3">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <h2 className="text-sm font-semibold font-display text-[#E6EDF7]">
                      Perturbation Stress Results ({stressRes.row_count} runs · 6 scenarios × 4 shares × 5 seeds)
                    </h2>
                    <StatusPill tone="emerald">Run {stressRes.run_id}</StatusPill>
                  </div>
                  <div className="flex flex-wrap items-center gap-1.5">
                    {['All', ...scenarios].map((sc) => (
                      <button
                        key={sc}
                        type="button"
                        onClick={() => setStressScenario(sc)}
                        className={`px-2.5 py-1 rounded-full text-[11px] font-mono border snap-control ${
                          stressScenario === sc
                            ? 'bg-[#0C364F] text-[#BAE6FD] border-[#38BDF8]/50'
                            : 'bg-[#0B111C] text-[#94A3B8] border-[#1F2D40] hover:text-[#E6EDF7]'
                        }`}
                      >
                        {sc}
                      </button>
                    ))}
                  </div>
                  <table className="w-full text-xs font-mono tabular-nums">
                    <thead className="text-[#94A3B8] border-b border-[#1F2D40]">
                      <tr>
                        <th className="text-left py-2 pr-3">Scenario</th>
                        <th className="text-right py-2 px-2">Share</th>
                        <th className="text-right py-2 px-2">Seeds</th>
                        <th className="text-right py-2 px-2">Mean Dropped</th>
                        <th className="text-right py-2 px-2">Mean Flip %</th>
                        <th className="text-right py-2 pl-2">Max Flip %</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-[#1F2D40]/60 text-[#CBD5E1]">
                      {filteredRows.map((r) => (
                        <tr key={`${r.scenario}-${r.fraction}`} className="hover:bg-[#152033]/50">
                          <td className="py-1.5 pr-3">{r.scenario}</td>
                          <td className="text-right py-1.5 px-2">{Math.round(r.fraction * 100)}%</td>
                          <td className="text-right py-1.5 px-2 text-[#94A3B8]">{r.seeds}</td>
                          <td className="text-right py-1.5 px-2">{r.mean_dropped.toFixed(1)}</td>
                          <td className={`text-right py-1.5 px-2 ${r.fraction === 0 ? 'text-[#10B981]' : 'text-[#F59E0B]'}`}>
                            {r.mean_flip_pct.toFixed(3)}%
                          </td>
                          <td className="text-right py-1.5 pl-2">{r.max_flip_pct.toFixed(3)}%</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            );
          })()}
        </>
      )}
    </div>
  );
}
