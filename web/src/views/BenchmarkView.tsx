import { useEffect, useState } from 'react';
import { Search, ShieldCheck } from 'lucide-react';
import {
  ErrorBanner,
  KpiCard,
  LoadingState,
  StatusPill,
} from '../components/ui/Primitives';
import { api } from '../lib/api';
import type { BenchmarkResponse, ExperienceMode, TleExplorerResponse } from '../lib/types';

export function BenchmarkView({ mode }: { mode: ExperienceMode }) {
  const [bench, setBench] = useState<BenchmarkResponse | null>(null);
  const [tleArchive, setTleArchive] = useState<'modern' | 'legacy'>('modern');
  const [search, setSearch] = useState('');
  const [offset, setOffset] = useState(0);
  const [tles, setTles] = useState<TleExplorerResponse | null>(null);
  const [err, setErr] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    api
      .benchmark()
      .then((res) => {
        if (active) setBench(res);
      })
      .catch((e) => {
        if (active) setErr(String(e));
      });
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    let active = true;
    api
      .tles({ archive: tleArchive, search, limit: 20, offset })
      .then((res) => {
        if (active) setTles(res);
      })
      .catch((e) => {
        if (active) setErr(String(e));
      });
    return () => {
      active = false;
    };
  }, [tleArchive, search, offset]);

  if (err && !bench) return <div className="p-6"><ErrorBanner message={err} /></div>;
  if (!bench) return <div className="p-6"><LoadingState label="Loading verified benchmark manifest…" /></div>;

  const pt = bench.results.pass_test;
  const legacy = bench.architecture.track_a_legacy;

  return (
    <div className="max-w-[1440px] mx-auto px-4 md:px-6 py-5 flex flex-col gap-4 panel-enter">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <div className="text-[11px] font-mono uppercase tracking-[0.14em] text-[#38BDF8]">
            06 / Benchmark Report, TLE Explorer & Architecture
          </div>
          <h1 className="text-2xl font-bold font-display text-[#E6EDF7]">
            Verified Evidence Manifest
          </h1>
        </div>
        <StatusPill tone="emerald">
          <ShieldCheck className="w-3.5 h-3.5" />
          run_id: {bench.run_id}
        </StatusPill>
      </div>

      {/* Manifest KPIs */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
        <KpiCard
          label="Closer Peak Timing (2026)"
          value={pt ? `${pt.new_closer} / ${pt.both_branches}` : '—'}
          sub={pt ? `Prior closer: ${pt.prior_closer} · Tied (±1 ms): ${pt.peak_ties}` : undefined}
          tone="cyan"
          badge="F4"
        />
        <KpiCard
          label="30 s Camera Slot Overlap"
          value={pt?.slot_overlap_30s ? `${pt.slot_overlap_30s.equal} equal` : '—'}
          sub={
            pt?.slot_overlap_30s
              ? `${pt.slot_overlap_30s.improved} improved · ${pt.slot_overlap_30s.worsened} worsened`
              : undefined
          }
          tone="emerald"
        />
        <KpiCard
          label="2025 Calibration Band"
          value={pt ? `±${pt.calibration_band_s.toFixed(3)} s` : '—'}
          sub={pt ? `${pt.inside}/${pt.pairs} inside (${pt.coverage_pct.toFixed(1)}%)` : undefined}
          tone="gold"
        />
        <KpiCard
          label="Locked Legacy Baseline"
          value={`${String(legacy.baseline_flags ?? '—')} / ${String(legacy.n_total_scored ?? '—')}`}
          sub={`${String(legacy.feature_count ?? '—')} pinned features · ${String(legacy.raw_tle_count ?? '—')} raw TLEs`}
          tone="amber"
          badge="F2"
        />
      </div>

      {/* Slot overlap breakdown across windows */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <div className="glass-panel rounded-2xl p-4 overflow-x-auto">
          <h2 className="text-sm font-semibold font-display text-[#E6EDF7] mb-2">
            Camera Slot Overlap Outcomes (2026 Bengaluru, F4)
          </h2>
          <table className="w-full text-xs font-mono tabular-nums">
            <thead className="text-[#94A3B8] border-b border-[#1F2D40]">
              <tr>
                <th className="text-left py-1.5 pr-2">Window</th>
                <th className="text-right py-1.5 px-2">n</th>
                <th className="text-right py-1.5 px-2">Equal</th>
                <th className="text-right py-1.5 px-2">Improved</th>
                <th className="text-right py-1.5 px-2">Worsened</th>
                <th className="text-right py-1.5 pl-2">Both Zero</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#1F2D40]/60 text-[#CBD5E1]">
              {bench.slot_overlaps.map((r) => (
                <tr key={r.window_s} className={r.window_s === 30 ? 'bg-[#0C364F]/40' : ''}>
                  <td className="py-1.5 pr-2">{r.window_s} s</td>
                  <td className="text-right py-1.5 px-2">{r.n}</td>
                  <td className="text-right py-1.5 px-2">{r.equal}</td>
                  <td className="text-right py-1.5 px-2 text-[#10B981]">{r.improved}</td>
                  <td className="text-right py-1.5 px-2 text-[#F59E0B]">{r.worsened}</td>
                  <td className="text-right py-1.5 pl-2 text-[#94A3B8]">{r.both_zero}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        <div className="glass-panel rounded-2xl p-4 overflow-x-auto">
          <h2 className="text-sm font-semibold font-display text-[#E6EDF7] mb-2">
            Modern Model Behaviour Across Years
          </h2>
          <table className="w-full text-xs font-mono tabular-nums">
            <thead className="text-[#94A3B8] border-b border-[#1F2D40]">
              <tr>
                <th className="text-left py-1.5 pr-2">Split</th>
                <th className="text-right py-1.5 px-2">Rows</th>
                <th className="text-right py-1.5 px-2">Change IF</th>
                <th className="text-right py-1.5 px-2">Level IF</th>
                <th className="text-right py-1.5 pl-2">Imputed</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#1F2D40]/60 text-[#CBD5E1]">
              {bench.model_behaviour_by_year.map((r) => (
                <tr key={r.split}>
                  <td className="py-1.5 pr-2">{r.split}</td>
                  <td className="text-right py-1.5 px-2">{r.rows}</td>
                  <td className="text-right py-1.5 px-2 text-[#38BDF8]">{r.change_model_flags}</td>
                  <td className="text-right py-1.5 px-2 text-[#F59E0B]">{r.level_model_flags}</td>
                  <td className="text-right py-1.5 pl-2 text-[#94A3B8]">{r.imputed_rows}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {/* Dual-track Architecture Visual */}
      <div className="glass-panel rounded-2xl p-4 flex flex-col gap-3">
        <h2 className="text-sm font-semibold font-display text-[#E6EDF7]">
          Dual-Track System Architecture (F16)
        </h2>
        <div className="grid grid-cols-1 md:grid-cols-3 gap-3 text-xs">
          <div className="rounded-xl bg-[#0B111C] border border-[#F59E0B]/35 p-3.5 flex flex-col gap-1.5">
            <span className="font-mono text-[10px] uppercase tracking-wider text-[#F59E0B]">
              Track A · Legacy 1998–99
            </span>
            <p className="text-[#CBD5E1] leading-relaxed">
              Space-Track TLEs ({String(legacy.raw_tle_count ?? '—')}) + OMNI2 daily → 12 pinned features →
              Isolation Forest (200 trees, 5%) → {String(legacy.baseline_flags ?? '—')} flags across{' '}
              {String(legacy.n_total_scored ?? '—')} scored rows.
            </p>
          </div>
          <div className="rounded-xl bg-[#0B111C] border border-[#38BDF8]/40 p-3.5 flex flex-col gap-1.5">
            <span className="font-mono text-[10px] uppercase tracking-wider text-[#38BDF8]">
              Track B · Modern Orbit Witness
            </span>
            <p className="text-[#CBD5E1] leading-relaxed">
              SatChecker 2024–26 (collection times) + OMNI2 hourly→daily → SGP4 step=10 s + Brent peak
              refinement → Change Review + Pass Replay + Causal As-Of Height Backtest →{' '}
              <span className="font-mono text-[#10B981]">{bench.run_id}</span>.
            </p>
          </div>
          <div className="rounded-xl bg-[#0B111C] border border-[#10B981]/40 p-3.5 flex flex-col gap-1.5">
            <span className="font-mono text-[10px] uppercase tracking-wider text-[#10B981]">
              Serving · FastAPI + 3D Web
            </span>
            <p className="text-[#CBD5E1] leading-relaxed">
              Pure <span className="font-mono">src/</span> modules → FastAPI REST + 1 Hz WebSocket (zero
              Streamlit imports, strict JSON safety) → Vite + React + Three.js offline TopoJSON globe.
            </p>
          </div>
        </div>
      </div>

      {/* Research Mode Checksums */}
      {mode === 'research' && (
        <div className="glass-panel rounded-2xl p-4 grid grid-cols-1 lg:grid-cols-2 gap-4">
          <div>
            <h3 className="text-xs font-mono uppercase text-[#94A3B8] mb-2">Code SHA-256</h3>
            <div className="rounded-xl bg-[#0B111C] border border-[#1F2D40] p-3 font-mono text-[10px] text-[#CBD5E1] space-y-1 overflow-x-auto">
              {Object.entries(bench.results.code_sha256 ?? {}).map(([k, v]) => (
                <div key={k} className="flex justify-between gap-3">
                  <span className="text-[#38BDF8] shrink-0">{k}</span>
                  <span className="text-[#94A3B8] truncate">{v}</span>
                </div>
              ))}
            </div>
          </div>
          <div>
            <h3 className="text-xs font-mono uppercase text-[#94A3B8] mb-2">Input Manifest SHA-256</h3>
            <div className="rounded-xl bg-[#0B111C] border border-[#1F2D40] p-3 font-mono text-[10px] text-[#CBD5E1] space-y-1 overflow-x-auto">
              {Object.entries(bench.results.inputs ?? {}).map(([k, v]) => (
                <div key={k} className="flex justify-between gap-3">
                  <span className="text-[#D4AF37] shrink-0">{k}</span>
                  <span className="text-[#94A3B8] truncate">{v}</span>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}

      {/* Searchable Paginated Historical TLE Explorer */}
      <div className="glass-panel rounded-2xl p-4 flex flex-col gap-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-sm font-semibold font-display text-[#E6EDF7]">
            Historical TLE & Orbital Data Explorer ({tles?.total ?? '…'} rows)
          </h2>
          <div className="flex items-center gap-2">
            <select
              value={tleArchive}
              onChange={(e) => {
                setTleArchive(e.target.value as 'modern' | 'legacy');
                setOffset(0);
              }}
              className="rounded-lg bg-[#0B111C] border border-[#1F2D40] px-2.5 py-1 text-xs text-[#E6EDF7]"
            >
              <option value="modern">Modern · 2024–26</option>
              <option value="legacy">Assembly · 1998–99</option>
            </select>
            <div className="relative">
              <Search className="w-3.5 h-3.5 text-[#64748B] absolute left-2.5 top-1/2 -translate-y-1/2" />
              <input
                value={search}
                onChange={(e) => {
                  setSearch(e.target.value);
                  setOffset(0);
                }}
                placeholder="Search epoch, source…"
                className="rounded-lg bg-[#0B111C] border border-[#1F2D40] pl-8 pr-3 py-1 text-xs text-[#E6EDF7]"
              />
            </div>
          </div>
        </div>
        {tles && (
          <>
            <div className="overflow-x-auto max-h-72">
              <table className="w-full text-[11px] font-mono tabular-nums whitespace-nowrap">
                <thead className="sticky top-0 bg-[#0E1624] text-[#94A3B8] border-b border-[#1F2D40]">
                  <tr>
                    {tles.columns.slice(0, 8).map((c) => (
                      <th key={c} className="text-left py-1.5 pr-4">
                        {c}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#1F2D40]/60 text-[#CBD5E1]">
                  {tles.rows.map((r, i) => (
                    <tr key={i} className="hover:bg-[#152033]/40">
                      {tles.columns.slice(0, 8).map((c) => (
                        <td key={c} className="py-1.5 pr-4">
                          {r[c] === null || r[c] === undefined
                            ? '—'
                            : typeof r[c] === 'number'
                              ? (r[c] as number).toFixed(4)
                              : String(r[c]).slice(0, 26)}
                        </td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <div className="flex items-center justify-between text-xs font-mono text-[#94A3B8]">
              <span>
                Showing {offset + 1}–{Math.min(offset + tles.limit, tles.total)} of {tles.total}
              </span>
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  disabled={offset === 0}
                  onClick={() => setOffset((o) => Math.max(0, o - 20))}
                  className="px-2.5 py-1 rounded-md border border-[#1F2D40] disabled:opacity-40 hover:bg-[#152033]"
                >
                  Prev
                </button>
                <button
                  type="button"
                  disabled={offset + 20 >= tles.total}
                  onClick={() => setOffset((o) => o + 20)}
                  className="px-2.5 py-1 rounded-md border border-[#1F2D40] disabled:opacity-40 hover:bg-[#152033]"
                >
                  Next
                </button>
              </div>
            </div>
          </>
        )}
      </div>
    </div>
  );
}
