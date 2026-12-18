import { useEffect, useMemo, useState } from 'react';
import { ArrowRight, Search } from 'lucide-react';
import {
  EmptyState,
  ErrorBanner,
  ExplorerBanner,
  KpiCard,
  LoadingState,
  StatusPill,
  SvgSeriesChart,
} from '../components/ui/Primitives';
import { api } from '../lib/api';
import type { DynamicsResponse, ExperienceMode, ReviewsResponse } from '../lib/types';

export function ChangeReviewView({
  mode,
  onJumpToReplay,
}: {
  mode: ExperienceMode;
  onJumpToReplay: (archive: 'assembly' | 'modern', updateIdx: number, minStepS: number) => void;
}) {
  const [archive, setArchive] = useState<'assembly' | 'modern'>('modern');
  const [minStepS, setMinStepS] = useState(0.25);
  const [cutoff, setCutoff] = useState(0.0);
  const [split, setSplit] = useState('All');
  const [category, setCategory] = useState('All');
  const [search, setSearch] = useState('');
  const [quickFilter, setQuickFilter] = useState<'all' | 'flagged' | 'silent'>('all');
  const [sortBy, setSortBy] = useState<'delta' | 'score' | 'stamp'>('delta');
  const [sortAsc, setSortAsc] = useState(false);

  const [reviews, setReviews] = useState<ReviewsResponse | null>(null);
  const [dynamics, setDynamics] = useState<DynamicsResponse | null>(null);
  const [startDate, setStartDate] = useState('');
  const [endDate, setEndDate] = useState('');
  const [err, setErr] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    api
      .reviews({ archive, min_step_s: minStepS, cutoff, split, category, limit: 3000 })
      .then((res) => {
        if (active) setReviews(res);
      })
      .catch((e) => {
        if (active) setErr(String(e));
      });
    return () => {
      active = false;
    };
  }, [archive, minStepS, cutoff, split, category]);

  useEffect(() => {
    let active = true;
    api
      .dynamics({ archive, start_date: startDate || undefined, end_date: endDate || undefined })
      .then((res) => {
        if (active) setDynamics(res);
      })
      .catch((e) => {
        if (active) setErr(String(e));
      });
    return () => {
      active = false;
    };
  }, [archive, startDate, endDate]);

  // Always sort timeline rows strictly ascending by epoch timestamp (independent of table sorting).
  const timelineRows = useMemo(() => {
    if (!reviews) return [];
    return reviews.rows.slice().sort((a, b) => a.stamp.localeCompare(b.stamp));
  }, [reviews]);

  const filteredRows = useMemo(() => {
    if (!reviews) return [];
    const q = search.trim().toLowerCase();
    let rows = reviews.rows;
    if (quickFilter === 'flagged') rows = rows.filter((r) => r.flag_at_cutoff);
    else if (quickFilter === 'silent') rows = rows.filter((r) => r.review === 'Silent change');
    if (q) {
      rows = rows.filter(
        (r) =>
          r.stamp.toLowerCase().includes(q) ||
          r.review.toLowerCase().includes(q) ||
          r.followup.toLowerCase().includes(q),
      );
    }
    return rows.slice().sort((a, b) => {
      let cmp = 0;
      if (sortBy === 'delta') cmp = Math.abs(a.delta_s) - Math.abs(b.delta_s);
      else if (sortBy === 'score') cmp = a.score - b.score;
      else cmp = a.stamp.localeCompare(b.stamp);
      return sortAsc ? cmp : -cmp;
    });
  }, [reviews, search, quickFilter, sortBy, sortAsc]);

  const toggleSort = (col: 'delta' | 'score' | 'stamp') => {
    if (sortBy === col) setSortAsc((a) => !a);
    else {
      setSortBy(col);
      setSortAsc(false);
    }
  };

  if (err && !reviews) return <div className="p-6"><ErrorBanner message={err} /></div>;
  if (!reviews) return <div className="p-6"><LoadingState label="Loading change reviews and anomaly scores…" /></div>;

  const anom = reviews.anomaly_screening;

  return (
    <div className="max-w-[1440px] mx-auto px-4 md:px-6 py-5 flex flex-col gap-4 panel-enter">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <div className="text-[11px] font-mono uppercase tracking-[0.14em] text-[#38BDF8]">
            03 / Change Review, Anomaly Screening & Orbital Dynamics
          </div>
          <h1 className="text-2xl font-bold font-display text-[#E6EDF7]">
            What Did the Model Overlook?
          </h1>
        </div>
        <StatusPill tone={reviews.mode === 'collection_time' ? 'emerald' : 'amber'}>
          {reviews.mode === 'collection_time' ? 'Collection-Time Verified' : 'Epoch-Based Historical'}
        </StatusPill>
      </div>

      {mode === 'explorer' && (
        <ExplorerBanner title="Dynamic screening vs. locked baseline">
          Slide the <strong>Anomaly Score Cutoff</strong> below to see how the real Isolation Forest flag count
          changes immediately (F5). A <strong>Silent change</strong> is a large period jump caught by the
          independent physics rule without an ML alert — click <strong>Replay →</strong> on any row to test it
          with your custom step floor.
        </ExplorerBanner>
      )}

      {/* Controls */}
      <div className="glass-panel rounded-2xl p-4 grid grid-cols-1 md:grid-cols-2 lg:grid-cols-5 gap-3 items-end">
        <label className="flex flex-col gap-1 text-[11px] font-mono uppercase text-[#94A3B8]">
          Archive
          <select
            value={archive}
            onChange={(e) => {
              setArchive(e.target.value as 'assembly' | 'modern');
              setSplit('All');
            }}
            className="rounded-lg bg-[#0B111C] border border-[#1F2D40] px-2.5 py-1.5 text-xs text-[#E6EDF7]"
          >
            <option value="assembly">Assembly · 1998–99</option>
            <option value="modern">Modern · 2024–26</option>
          </select>
        </label>

        <label className="flex flex-col gap-1 text-[11px] font-mono uppercase text-[#94A3B8]">
          Score Cutoff: {cutoff.toFixed(2)}
          <input
            type="range"
            min={-0.35}
            max={0.1}
            step={0.01}
            value={cutoff}
            onChange={(e) => setCutoff(Number(e.target.value))}
            className="ow-range mt-2"
          />
        </label>

        <label className="flex flex-col gap-1 text-[11px] font-mono uppercase text-[#94A3B8]">
          Min Step Floor (s)
          <input
            type="number"
            min={0.01}
            max={60}
            step={0.05}
            value={minStepS}
            onChange={(e) => setMinStepS(Math.max(0.01, Math.min(60, Number(e.target.value))))}
            className="rounded-lg bg-[#0B111C] border border-[#1F2D40] px-2.5 py-1.5 text-xs font-mono text-[#E6EDF7]"
          />
        </label>

        <label className="flex flex-col gap-1 text-[11px] font-mono uppercase text-[#94A3B8]">
          Partition
          <select
            value={split}
            onChange={(e) => setSplit(e.target.value)}
            className="rounded-lg bg-[#0B111C] border border-[#1F2D40] px-2.5 py-1.5 text-xs text-[#E6EDF7]"
          >
            <option value="All">All</option>
            <option value="Fit">Fit</option>
            {archive === 'modern' && <option value="Calibration">Calibration</option>}
            <option value="Test">Test</option>
          </select>
        </label>

        <label className="flex flex-col gap-1 text-[11px] font-mono uppercase text-[#94A3B8]">
          Category
          <select
            value={category}
            onChange={(e) => setCategory(e.target.value)}
            className="rounded-lg bg-[#0B111C] border border-[#1F2D40] px-2.5 py-1.5 text-xs text-[#E6EDF7]"
          >
            <option value="All">All</option>
            <option value="Silent change">Silent change</option>
            <option value="Both">Both</option>
            <option value="Model only">Model only</option>
            <option value="Check sampling">Check sampling</option>
            <option value="Neither">Neither</option>
          </select>
        </label>
      </div>

      {/* Reactive KPI Cards (F5) */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
        <KpiCard
          label="Filtered Flags (Live Cutoff)"
          value={`${anom.filtered_flags} / ${anom.total_scored}`}
          sub={`${(anom.filtered_pct * 100).toFixed(1)}% at score < ${cutoff.toFixed(2)}`}
          tone="amber"
          badge="F5"
        />
        <KpiCard
          label="Locked Baseline (0.00)"
          value={anom.baseline_reference_label}
          sub={Object.entries(anom.filtered_by_split)
            .map(([k, v]) => `${k}: ${v}`)
            .join(' · ') || 'No flags at active cutoff'}
          tone="cyan"
        />
        <KpiCard
          label="Independent Steps"
          value={String(reviews.summary.independent_steps)}
          sub={`Min floor ${minStepS.toFixed(2)} s (${reviews.summary.reviewed} reviewed)`}
          tone="emerald"
        />
        <KpiCard
          label="Silent Changes"
          value={String(reviews.summary.silent_changes)}
          sub="Step flagged without ML alert"
          tone="gold"
        />
      </div>

      {/* Multi-series Anomaly Score Timeline */}
      <div className="glass-panel rounded-2xl p-4 flex flex-col gap-2">
        <h2 className="text-sm font-semibold font-display text-[#E6EDF7]">
          Isolation Forest Residual Score Timeline
        </h2>
        <SvgSeriesChart
          labels={timelineRows.map((r) => r.stamp)}
          series={[
            {
              label: 'IF Residual Score',
              color: '#38BDF8',
              values: timelineRows.map((r) => r.score),
            },
          ]}
          referenceLine={{ value: cutoff, color: '#F59E0B', label: `Cutoff ${cutoff.toFixed(2)}` }}
          height={210}
        />
      </div>

      {/* Sortable Event Table */}
      <div className="glass-panel rounded-2xl p-4 flex flex-col gap-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex flex-wrap items-center gap-2">
            <h2 className="text-sm font-semibold font-display text-[#E6EDF7] mr-1">
              Orbital Change Event Log ({filteredRows.length} rows)
            </h2>
            <div className="inline-flex items-center gap-1">
              {[
                { id: 'all' as const, label: 'All' },
                { id: 'flagged' as const, label: `Flagged at Cutoff (${reviews.rows.filter((r) => r.flag_at_cutoff).length})` },
                { id: 'silent' as const, label: `Silent Changes (${reviews.rows.filter((r) => r.review === 'Silent change').length})` },
              ].map((pill) => (
                <button
                  key={pill.id}
                  type="button"
                  onClick={() => setQuickFilter(pill.id)}
                  className={`px-2.5 py-1 rounded-full text-[11px] font-mono border snap-control ${
                    quickFilter === pill.id
                      ? pill.id === 'flagged'
                        ? 'bg-[#3B2404] text-[#FDE68A] border-[#F59E0B]/55'
                        : pill.id === 'silent'
                          ? 'bg-[#0C364F] text-[#BAE6FD] border-[#38BDF8]/55'
                          : 'bg-[#152033] text-[#E6EDF7] border-[#38BDF8]/40'
                      : 'bg-[#0B111C] text-[#94A3B8] border-[#1F2D40] hover:text-[#E6EDF7]'
                  }`}
                >
                  {pill.label}
                </button>
              ))}
            </div>
          </div>
          <div className="relative">
            <Search className="w-3.5 h-3.5 text-[#64748B] absolute left-2.5 top-1/2 -translate-y-1/2" />
            <input
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Filter date, category…"
              className="rounded-lg bg-[#0B111C] border border-[#1F2D40] pl-8 pr-3 py-1.5 text-xs text-[#E6EDF7]"
            />
          </div>
        </div>
        <div className="max-h-80 overflow-auto">
          <table className="w-full text-xs font-mono tabular-nums">
            <thead className="sticky top-0 bg-[#0E1624] text-[#94A3B8] border-b border-[#1F2D40]">
              <tr>
                <th className="text-left py-2 pr-3 cursor-pointer" onClick={() => toggleSort('stamp')}>
                  Epoch UTC
                </th>
                <th className="text-left py-2 px-2">Split</th>
                <th className="text-right py-2 px-2 cursor-pointer" onClick={() => toggleSort('delta')}>
                  Δ Period (s)
                </th>
                <th className="text-right py-2 px-2 cursor-pointer" onClick={() => toggleSort('score')}>
                  Score
                </th>
                <th className="text-left py-2 px-2">Review</th>
                <th className="text-left py-2 px-2">Follow-up</th>
                <th className="text-right py-2 pl-2">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#1F2D40]/60 text-[#CBD5E1]">
              {filteredRows.slice(0, 100).map((r) => (
                <tr key={r.update_idx} className="hover:bg-[#152033]/50">
                  <td className="py-1.5 pr-3 whitespace-nowrap">{r.stamp.slice(0, 19)}</td>
                  <td className="py-1.5 px-2 text-[#94A3B8]">{r.split}</td>
                  <td className="text-right py-1.5 px-2">
                    {r.delta_s >= 0 ? '+' : ''}
                    {r.delta_s.toFixed(3)}
                  </td>
                  <td className={`text-right py-1.5 px-2 ${r.flag_at_cutoff ? 'text-[#F59E0B]' : ''}`}>
                    {r.score.toFixed(4)}
                  </td>
                  <td className="py-1.5 px-2">
                    <StatusPill
                      tone={
                        r.review === 'Silent change'
                          ? 'cyan'
                          : r.review === 'Both'
                            ? 'gold'
                            : r.review === 'Model only'
                              ? 'amber'
                              : 'neutral'
                      }
                    >
                      {r.review}
                    </StatusPill>
                  </td>
                  <td className="py-1.5 px-2 text-[#94A3B8]">{r.followup}</td>
                  <td className="text-right py-1.5 pl-2">
                    <button
                      type="button"
                      onClick={() => onJumpToReplay(archive, r.update_idx, minStepS)}
                      className="inline-flex items-center gap-1 px-2 py-0.5 rounded-md bg-[#0C364F] border border-[#38BDF8]/40 text-[#BAE6FD] hover:bg-[#38BDF8] hover:text-[#041D2B] snap-control"
                    >
                      Replay
                      <ArrowRight className="w-3 h-3" />
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {/* 4-Panel Orbital Dynamics Rates (F6) */}
      <div className="glass-panel rounded-2xl p-4 flex flex-col gap-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="text-sm font-semibold font-display text-[#E6EDF7]">
              {archive === 'modern'
                ? 'Modern 2024–26 Orbital Dynamics Rate Derivatives'
                : 'Legacy 1998–99 Orbital Dynamics Rate Derivatives (F6)'}
            </h2>
            {dynamics && (
              <div className="text-[11px] font-mono text-[#94A3B8]">
                {dynamics.total_epochs} retained epochs from {dynamics.raw_tle_count ?? '—'}{' '}
                {archive === 'modern' ? 'unique TLEs' : 'raw TLEs'} · Range{' '}
                {dynamics.date_bounds.min} to {dynamics.date_bounds.max}
              </div>
            )}
          </div>
          <div className="flex items-center gap-2 text-xs font-mono">
            <input
              type="date"
              value={startDate}
              onChange={(e) => setStartDate(e.target.value)}
              className="rounded-lg bg-[#0B111C] border border-[#1F2D40] px-2 py-1 text-[#E6EDF7]"
              aria-label="Dynamics start date"
            />
            <span className="text-[#64748B]">to</span>
            <input
              type="date"
              value={endDate}
              onChange={(e) => setEndDate(e.target.value)}
              className="rounded-lg bg-[#0B111C] border border-[#1F2D40] px-2 py-1 text-[#E6EDF7]"
              aria-label="Dynamics end date"
            />
            {(startDate || endDate) && (
              <button
                type="button"
                onClick={() => {
                  setStartDate('');
                  setEndDate('');
                }}
                className="text-[#38BDF8] hover:underline"
              >
                Reset
              </button>
            )}
          </div>
        </div>

        {!dynamics ? (
          <LoadingState label="Loading rate derivatives…" />
        ) : dynamics.empty ? (
          <EmptyState message={dynamics.message ?? 'No historical orbital epochs fall within this date window.'} />
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
            <div className="rounded-xl bg-[#0B111C] border border-[#1F2D40] p-3">
              <div className="text-[11px] font-mono uppercase text-[#94A3B8] mb-1">Altitude Rate (km/day)</div>
              <SvgSeriesChart
                labels={dynamics.rate_series.map((r) => r.timestamp)}
                series={[
                  { label: 'Alt rate', color: '#38BDF8', values: dynamics.rate_series.map((r) => r.altitude_rate_km_day) },
                ]}
                height={170}
              />
            </div>
            <div className="rounded-xl bg-[#0B111C] border border-[#1F2D40] p-3">
              <div className="text-[11px] font-mono uppercase text-[#94A3B8] mb-1">Speed Rate (km/h/day)</div>
              <SvgSeriesChart
                labels={dynamics.rate_series.map((r) => r.timestamp)}
                series={[
                  { label: 'Speed rate', color: '#10B981', values: dynamics.rate_series.map((r) => r.speed_rate_kmh_day) },
                ]}
                height={170}
              />
            </div>
            <div className="rounded-xl bg-[#0B111C] border border-[#1F2D40] p-3">
              <div className="text-[11px] font-mono uppercase text-[#94A3B8] mb-1">Inclination Rate (deg/day)</div>
              <SvgSeriesChart
                labels={dynamics.rate_series.map((r) => r.timestamp)}
                series={[
                  { label: 'Inc rate', color: '#D4AF37', values: dynamics.rate_series.map((r) => r.inclination_rate_deg_day) },
                ]}
                height={170}
              />
            </div>
            <div className="rounded-xl bg-[#0B111C] border border-[#1F2D40] p-3">
              <div className="text-[11px] font-mono uppercase text-[#94A3B8] mb-1">Update Interval (days)</div>
              <SvgSeriesChart
                labels={dynamics.rate_series.map((r) => r.timestamp)}
                series={[
                  { label: 'Gap days', color: '#F59E0B', values: dynamics.rate_series.map((r) => r.time_gap_days) },
                ]}
                minY={0}
                height={170}
              />
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
