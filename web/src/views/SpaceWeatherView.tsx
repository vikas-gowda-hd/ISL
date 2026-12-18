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
import type { AltitudeStudyResponse, ExperienceMode, SpaceEnvironmentResponse } from '../lib/types';

export function SpaceWeatherView({ mode }: { mode: ExperienceMode }) {
  const [source, setSource] = useState<'legacy' | 'modern'>('modern');
  const [lead, setLead] = useState(7);
  const [boostAlt, setBoostAlt] = useState(410);
  const [boostDv, setBoostDv] = useState(1.0);
  const [env, setEnv] = useState<SpaceEnvironmentResponse | null>(null);
  const [study, setStudy] = useState<AltitudeStudyResponse | null>(null);
  const [err, setErr] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    api
      .spaceEnvironment(source)
      .then((res) => {
        if (active) setEnv(res);
      })
      .catch((e) => {
        if (active) setErr(String(e));
      });
    return () => {
      active = false;
    };
  }, [source]);

  useEffect(() => {
    let active = true;
    api
      .altitudeStudy({ lead, boost_alt_km: boostAlt, boost_dv_m_s: boostDv })
      .then((res) => {
        if (active) setStudy(res);
      })
      .catch((e) => {
        if (active) setErr(String(e));
      });
    return () => {
      active = false;
    };
  }, [lead, boostAlt, boostDv]);

  if (err && !env && !study) return <div className="p-6"><ErrorBanner message={err} /></div>;
  if (!env || !study) return <div className="p-6"><LoadingState label="Loading space weather and height backtests…" /></div>;

  const dateCol = source === 'legacy' ? 'date' : 'day';
  const f107Col = source === 'legacy' ? 'F10_7_sfu' : 'f107';
  const kpCol = source === 'legacy' ? 'Kp' : 'kp';
  const dstCol = source === 'legacy' ? 'Dst_nT' : 'dst';
  const windCol = source === 'legacy' ? 'solar_wind_speed_km_s' : 'wind';

  const labels = env.rows.map((r) => String(r[dateCol] ?? ''));
  const numSeries = (col: string) =>
    env.rows.map((r) => (typeof r[col] === 'number' ? (r[col] as number) : null));

  const lagLabels = [0, 1, 2, 3, 4, 5].map((d) => `Lag ${d}d`);
  const lagSeries = (v: string, color: string) => ({
    label: v.toUpperCase(),
    color,
    kind: 'bar' as const,
    values: [0, 1, 2, 3, 4, 5].map(
      (d) => study.weather_lags.find((r) => r.variable === v && r.lag_days === d)?.spearman ?? null,
    ),
  });

  const leadRow = study.height_metrics.find((m) => m.days === lead) ?? study.height_metrics[0];
  const retroLead = study.height_backtest_comparison?.retrospective.find(
    (m) => Number(m.days) === lead,
  );

  return (
    <div className="max-w-[1440px] mx-auto px-4 md:px-6 py-5 flex flex-col gap-4 panel-enter">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <div className="text-[11px] font-mono uppercase tracking-[0.14em] text-[#38BDF8]">
            04 / Space Weather & Altitude Forecast Lab
          </div>
          <h1 className="text-2xl font-bold font-display text-[#E6EDF7]">
            Can Weather Improve the Forecast?
          </h1>
        </div>
        <div className="inline-flex p-0.5 rounded-full bg-[#0E1624] border border-[#1F2D40]">
          {(['legacy', 'modern'] as const).map((s) => (
            <button
              key={s}
              type="button"
              onClick={() => setSource(s)}
              className={`px-3 py-1 rounded-full text-xs font-mono snap-control ${
                source === s ? 'bg-[#0C364F] text-[#BAE6FD]' : 'text-[#94A3B8] hover:text-[#E6EDF7]'
              }`}
            >
              {s === 'legacy' ? 'OMNI2 1998–99' : 'OMNI2 2024–26'}
            </button>
          ))}
        </div>
      </div>

      {mode === 'explorer' && (
        <ExplorerBanner title="Causal as-of vs. retrospective backtest">
          Solar heating and geomagnetic storms expand the upper atmosphere, increasing drag on the ISS. Our
          <strong> causal as-of backtest (F1)</strong> only uses data collected before midnight UTC each origin
          day (weather lagged by {study.weather_lag_buffer_days} day). Across all 7 horizons, the simple 7-day
          median trend beats the Random Forest correction.
        </ExplorerBanner>
      )}

      {env.missing_columns.length > 0 && (
        <ErrorBanner message={`Missing space-weather column(s): ${env.missing_columns.join(', ')}`} />
      )}

      {/* KPI Strip */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
        <KpiCard
          label="Mean F10.7 Flux"
          value={env.summary[f107Col]?.mean !== null && env.summary[f107Col]?.mean !== undefined ? `${env.summary[f107Col]!.mean!.toFixed(1)} sfu` : 'Missing'}
          sub={`${env.summary[f107Col]?.valid_days ?? 0} valid days`}
          tone="gold"
        />
        <KpiCard
          label="Planetary Kp Mean"
          value={env.summary[kpCol]?.mean !== null && env.summary[kpCol]?.mean !== undefined ? env.summary[kpCol]!.mean!.toFixed(2) : 'Missing'}
          sub={`${env.summary[kpCol]?.valid_days ?? 0} valid days`}
          tone="cyan"
        />
        <KpiCard
          label="Mean Dst Index"
          value={env.summary[dstCol]?.mean !== null && env.summary[dstCol]?.mean !== undefined ? `${env.summary[dstCol]!.mean!.toFixed(1)} nT` : 'Missing'}
          sub="Storm threshold: ≤ −50 nT"
          tone="amber"
        />
        <KpiCard
          label="Causal Day-Lead MAE"
          value={`${(leadRow.trend_mae_km * 1000).toFixed(0)} m`}
          sub={`Trend beats Forest (${(leadRow.forecast_mae_km * 1000).toFixed(0)} m) · n=${leadRow.n}`}
          tone="emerald"
          badge="F1"
        />
      </div>

      {/* Space Weather Charts */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <div className="glass-panel rounded-2xl p-4">
          <h2 className="text-sm font-semibold font-display text-[#E6EDF7] mb-2">
            Solar Radio Flux (F10.7) & Solar Wind Speed
          </h2>
          <SvgSeriesChart
            labels={labels}
            series={[
              { label: 'F10.7 (sfu)', color: '#D4AF37', values: numSeries(f107Col) },
              { label: 'SW Speed (km/s)', color: '#38BDF8', values: numSeries(windCol) },
            ]}
            height={210}
          />
        </div>
        <div className="glass-panel rounded-2xl p-4">
          <h2 className="text-sm font-semibold font-display text-[#E6EDF7] mb-2">
            Geomagnetic Indices (Kp & Dst)
          </h2>
          <SvgSeriesChart
            labels={labels}
            series={[
              { label: 'Dst (nT)', color: '#F59E0B', values: numSeries(dstCol) },
              { label: 'Kp', color: '#10B981', values: numSeries(kpCol) },
            ]}
            referenceLine={{ value: -50, color: '#F87171', label: 'Storm −50 nT' }}
            height={210}
          />
        </div>
      </div>

      {/* Height Forecast Comparison & Predictions */}
      <div className="glass-panel rounded-2xl p-4 flex flex-col gap-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="text-sm font-semibold font-display text-[#E6EDF7]">
              2026 Height Proxy Forecast (Horizon: {lead} day{lead > 1 ? 's' : ''})
            </h2>
            <div className="text-[11px] font-mono text-[#94A3B8]">
              Active mode: <span className="text-[#10B981]">{study.mode}</span> · Coverage{' '}
              {leadRow.coverage_pct.toFixed(1)}% · Band ±{leadRow.band_km.toFixed(3)} km
              {retroLead && (
                <span className="ml-2 text-[#F59E0B]">
                  (Retrospective forest MAE: {(Number(retroLead.forecast_mae_km) * 1000).toFixed(0)} m, n=
                  {retroLead.n})
                </span>
              )}
            </div>
          </div>
          <label className="flex items-center gap-2 text-xs font-mono text-[#94A3B8]">
            Lead {lead}d
            <input
              type="range"
              min={1}
              max={7}
              value={lead}
              onChange={(e) => setLead(Number(e.target.value))}
              className="ow-range w-28"
            />
          </label>
        </div>

        <SvgSeriesChart
          labels={study.predictions_2026.map((p) => p.origin)}
          series={[
            { label: 'Later estimate', color: '#E6EDF7', values: study.predictions_2026.map((p) => p.reference_km), dashed: true },
            { label: '7d Median trend', color: '#10B981', values: study.predictions_2026.map((p) => p.trend_km) },
            { label: 'Trend + Forest', color: '#F59E0B', values: study.predictions_2026.map((p) => p.forecast_km) },
          ]}
          yUnit=" km"
          height={220}
        />

        <div className="overflow-x-auto">
          <table className="w-full text-xs font-mono tabular-nums">
            <thead className="text-[#94A3B8] border-b border-[#1F2D40]">
              <tr>
                <th className="text-left py-1.5 pr-2">Horizon</th>
                <th className="text-right py-1.5 px-2">n (as_of)</th>
                <th className="text-right py-1.5 px-2">90% Cov.</th>
                <th className="text-right py-1.5 px-2">Trend MAE (m)</th>
                <th className="text-right py-1.5 px-2">Forest MAE (m)</th>
                <th className="text-right py-1.5 pl-2">Unchanged (m)</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#1F2D40]/60 text-[#CBD5E1]">
              {study.height_metrics.map((m) => (
                <tr key={m.days} className={m.days === lead ? 'bg-[#0C364F]/40' : ''}>
                  <td className="py-1.5 pr-2">{m.days} d</td>
                  <td className="text-right py-1.5 px-2">{m.n}</td>
                  <td className="text-right py-1.5 px-2">{m.coverage_pct.toFixed(1)}%</td>
                  <td className="text-right py-1.5 px-2 text-[#10B981] font-semibold">
                    {(m.trend_mae_km * 1000).toFixed(0)}
                  </td>
                  <td className="text-right py-1.5 px-2 text-[#F59E0B]">
                    {(m.forecast_mae_km * 1000).toFixed(0)}
                  </td>
                  <td className="text-right py-1.5 pl-2">{(m.persistence_mae_km * 1000).toFixed(0)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {/* Lag Correlation + Reboost Simulator */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
        <div className="lg:col-span-7 glass-panel rounded-2xl p-4">
          <h2 className="text-sm font-semibold font-display text-[#E6EDF7] mb-2">
            Spearman Weather-Loss Lag Correlations (0–5 days)
          </h2>
          <SvgSeriesChart
            labels={lagLabels}
            series={[
              lagSeries('kp', '#38BDF8'),
              lagSeries('ap', '#10B981'),
              lagSeries('f107', '#D4AF37'),
            ]}
            referenceLine={{ value: 0, color: '#64748B' }}
            height={190}
          />
        </div>

        <div className="lg:col-span-5 glass-panel rounded-2xl p-4 flex flex-col gap-3">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-semibold font-display text-[#E6EDF7]">
              Circular-Orbit Reboost Proxy
            </h2>
            <StatusPill tone="gold">2-Body Illustration</StatusPill>
          </div>
          <label className="flex flex-col gap-1 text-xs font-mono text-[#94A3B8]">
            Starting Altitude: {boostAlt} km
            <input
              type="range"
              min={150}
              max={500}
              value={boostAlt}
              onChange={(e) => setBoostAlt(Number(e.target.value))}
              className="ow-range"
            />
          </label>
          <label className="flex flex-col gap-1 text-xs font-mono text-[#94A3B8]">
            Prograde Impulse Δv: {boostDv.toFixed(1)} m/s
            <input
              type="range"
              min={0}
              max={10}
              step={0.1}
              value={boostDv}
              onChange={(e) => setBoostDv(Number(e.target.value))}
              className="ow-range"
            />
          </label>
          <div className="grid grid-cols-2 gap-2.5 pt-1">
            <div className="rounded-xl bg-[#0B111C] border border-[#1F2D40] p-3">
              <div className="text-[10px] uppercase text-[#94A3B8]">Δ Semi-Major Axis</div>
              <div className="font-mono text-lg font-semibold text-[#38BDF8] tabular-nums">
                +{study.boost_proxy.delta_sma_km.toFixed(3)} km
              </div>
            </div>
            <div className="rounded-xl bg-[#0B111C] border border-[#1F2D40] p-3">
              <div className="text-[10px] uppercase text-[#94A3B8]">Opposite Apsis Rise</div>
              <div className="font-mono text-lg font-semibold text-[#10B981] tabular-nums">
                +{study.boost_proxy.opposite_apsis_rise_km.toFixed(3)} km
              </div>
            </div>
          </div>
          <p className="text-[11px] text-[#94A3B8]">{study.boost_proxy.note}</p>
        </div>
      </div>
    </div>
  );
}
