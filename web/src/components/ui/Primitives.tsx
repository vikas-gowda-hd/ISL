import { useState, type ReactNode } from 'react';
import { AlertTriangle, Info, Loader2 } from 'lucide-react';

export function KpiCard({
  label,
  value,
  sub,
  tone = 'default',
  badge,
}: {
  label: string;
  value: string;
  sub?: string;
  tone?: 'default' | 'cyan' | 'amber' | 'gold' | 'emerald' | 'danger';
  badge?: string;
}) {
  const toneColor: Record<string, string> = {
    default: 'text-[#E6EDF7]',
    cyan: 'text-[#38BDF8]',
    amber: 'text-[#F59E0B]',
    gold: 'text-[#D4AF37]',
    emerald: 'text-[#10B981]',
    danger: 'text-[#F87171]',
  };
  return (
    <div className="glass-panel rounded-xl px-4 py-3.5 flex flex-col gap-1 min-w-0">
      <div className="flex items-center justify-between gap-2">
        <span className="text-[11px] font-semibold uppercase tracking-[0.08em] text-[#94A3B8] truncate">
          {label}
        </span>
        {badge && (
          <span className="text-[10px] font-mono px-1.5 py-0.5 rounded-full bg-[#152033] border border-[#1F2D40] text-[#94A3B8] shrink-0">
            {badge}
          </span>
        )}
      </div>
      <div className={`font-mono text-xl font-semibold tabular-nums tracking-tight truncate ${toneColor[tone]}`}>
        {value}
      </div>
      {sub && <div className="text-[11px] text-[#94A3B8] truncate">{sub}</div>}
    </div>
  );
}

export function StatusPill({
  children,
  tone = 'neutral',
}: {
  children: ReactNode;
  tone?: 'cyan' | 'amber' | 'gold' | 'emerald' | 'danger' | 'neutral';
}) {
  const styles: Record<string, string> = {
    cyan: 'bg-[#0C364F] text-[#BAE6FD] border-[#38BDF8]/40',
    amber: 'bg-[#3B2404] text-[#FDE68A] border-[#F59E0B]/45',
    gold: 'bg-[#2F2608] text-[#F5E193] border-[#D4AF37]/45',
    emerald: 'bg-[#063626] text-[#A7F3D0] border-[#10B981]/45',
    danger: 'bg-[#3B0A0A] text-[#FCA5A5] border-[#F87171]/45',
    neutral: 'bg-[#152033] text-[#94A3B8] border-[#1F2D40]',
  };
  return (
    <span
      className={`inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full border text-[11px] font-mono font-medium whitespace-nowrap ${styles[tone]}`}
    >
      {children}
    </span>
  );
}

export function ExplorerBanner({
  title,
  children,
}: {
  title: string;
  children: ReactNode;
}) {
  return (
    <div className="rounded-xl bg-[#0B111C] border border-[#38BDF8]/30 px-4 py-3 flex items-start gap-3">
      <Info className="w-4 h-4 text-[#38BDF8] shrink-0 mt-0.5" />
      <div className="text-xs leading-relaxed text-[#CBD5E1]">
        <span className="font-semibold text-[#BAE6FD] mr-1.5">{title}:</span>
        {children}
      </div>
    </div>
  );
}

export function LoadingState({ label = 'Loading telemetry from backend…' }: { label?: string }) {
  return (
    <div className="glass-panel rounded-2xl p-8 flex items-center justify-center gap-3 text-sm text-[#94A3B8]">
      <Loader2 className="w-4 h-4 animate-spin text-[#38BDF8]" />
      <span>{label}</span>
    </div>
  );
}

export function ErrorBanner({ message }: { message: string }) {
  return (
    <div className="rounded-xl bg-[#3B0A0A]/70 border border-[#F87171]/50 px-4 py-3 flex items-start gap-2.5 text-xs text-[#FCA5A5]">
      <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5 text-[#F87171]" />
      <span className="break-words">{message}</span>
    </div>
  );
}

export function EmptyState({ message }: { message: string }) {
  return (
    <div className="rounded-xl bg-[#0B111C] border border-[#1F2D40] px-4 py-8 text-center text-xs text-[#94A3B8]">
      {message}
    </div>
  );
}

export interface SeriesConfig {
  label: string;
  color: string;
  values: Array<number | null | undefined>;
  dashed?: boolean;
  kind?: 'line' | 'bar';
}

/** Lightweight responsive SVG multi-series chart with hover crosshair (zero external chart libs). */
export function SvgSeriesChart({
  labels,
  series,
  height = 220,
  yUnit = '',
  referenceLine,
  xTickCount = 5,
  xTickFormatter,
  minY,
  maxY,
}: {
  labels: string[];
  series: SeriesConfig[];
  height?: number;
  yUnit?: string;
  referenceLine?: { value: number; color: string; label?: string };
  xTickCount?: number;
  xTickFormatter?: (label: string) => string;
  minY?: number;
  maxY?: number;
}) {
  const [hoverIdx, setHoverIdx] = useState<number | null>(null);
  const W = 720;
  const H = height;
  const padL = 56;
  const padR = 24;
  const padT = 18;
  const padB = 28;
  const cw = W - padL - padR;
  const ch = H - padT - padB;

  const allVals: number[] = [];
  for (const s of series) {
    for (const v of s.values) {
      if (typeof v === 'number' && Number.isFinite(v)) allVals.push(v);
    }
  }
  if (referenceLine && Number.isFinite(referenceLine.value)) allVals.push(referenceLine.value);

  if (!labels.length || !allVals.length) {
    return <EmptyState message="No finite observations in this window." />;
  }

  let yMin = Math.min(...allVals);
  let yMax = Math.max(...allVals);
  if (yMin === yMax) {
    yMin -= 1;
    yMax += 1;
  } else {
    const pad = (yMax - yMin) * 0.1;
    yMin -= pad;
    yMax += pad;
  }
  if (series.every((s) => s.kind === 'bar') && yMin > 0) yMin = 0;
  if (minY !== undefined) yMin = minY;
  if (maxY !== undefined) yMax = maxY;
  if (yMax <= yMin) yMax = yMin + 1;

  const xOf = (i: number) => (labels.length <= 1 ? padL + cw / 2 : padL + (i / (labels.length - 1)) * cw);
  const yOf = (v: number) => padT + ch - ((v - yMin) / (yMax - yMin)) * ch;

  const yTicks = 4;
  const zeroY = Math.min(padT + ch, Math.max(padT, yOf(0)));

  // Detect single-day ISO timestamps so ticks automatically show HH:MM:SS instead of repeating the date.
  const isoDaySet = new Set(
    labels
      .filter((lbl) => /^\d{4}-\d{2}-\d{2}/.test(lbl))
      .map((lbl) => lbl.slice(0, 10)),
  );
  const singleDayIso = isoDaySet.size === 1 && labels.every((lbl) => /^\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}/.test(lbl));

  const formatTick = (lbl: string) => {
    if (xTickFormatter) return xTickFormatter(lbl);
    if (singleDayIso) return `${lbl.replace('T', ' ').slice(11, 16)} UTC`;
    if (/^\d{4}-\d{2}-\d{2}/.test(lbl)) return lbl.slice(0, 10);
    return lbl;
  };

  // Show all ticks on short discrete bar/lag charts (e.g., Lag 0d..Lag 5d);
  // otherwise space evenly with 78px minimum clearance (always keeping first and last).
  const isShortDiscreteBar =
    series.some((s) => s.kind === 'bar') &&
    labels.length <= 8 &&
    labels.every((l) => formatTick(l).length <= 12);

  const tickIndices: number[] = [];
  if (labels.length === 1) {
    tickIndices.push(0);
  } else if (isShortDiscreteBar) {
    for (let k = 0; k < labels.length; k++) tickIndices.push(k);
  } else {
    const target = Math.max(2, Math.min(xTickCount, labels.length));
    const candidates: number[] = [];
    for (let k = 0; k < target; k++) {
      const idx = Math.round((k * (labels.length - 1)) / (target - 1));
      if (!candidates.includes(idx)) candidates.push(idx);
    }
    const lastIdx = labels.length - 1;
    const minGapPx = 78;
    for (let c = 0; c < candidates.length; c++) {
      const idx = candidates[c];
      if (idx === 0 || idx === lastIdx) {
        tickIndices.push(idx);
        continue;
      }
      const prevX = xOf(tickIndices[tickIndices.length - 1]);
      const curX = xOf(idx);
      const lastX = xOf(lastIdx);
      if (curX - prevX >= minGapPx && lastX - curX >= minGapPx) {
        tickIndices.push(idx);
      }
    }
  }

  return (
    <div className="relative w-full">
      <svg
        viewBox={`0 0 ${W} ${H}`}
        className="w-full h-auto block select-none"
        onMouseLeave={() => setHoverIdx(null)}
        onMouseMove={(e) => {
          const rect = e.currentTarget.getBoundingClientRect();
          const mx = ((e.clientX - rect.left) / rect.width) * W;
          const frac = Math.max(0, Math.min(1, (mx - padL) / cw));
          setHoverIdx(Math.round(frac * (labels.length - 1)));
        }}
      >
        {/* Horizontal grid */}
        {Array.from({ length: yTicks + 1 }, (_, i) => {
          const v = yMin + ((yMax - yMin) * i) / yTicks;
          const y = yOf(v);
          return (
            <g key={i}>
              <line x1={padL} y1={y} x2={W - padR} y2={y} stroke="#1F2D40" strokeWidth={1} />
              <text
                x={padL - 8}
                y={y + 4}
                textAnchor="end"
                fill="#94A3B8"
                fontSize={10}
                fontFamily="JetBrains Mono, monospace"
              >
                {Math.abs(v) >= 100 ? v.toFixed(0) : Math.abs(v) >= 10 ? v.toFixed(1) : v.toFixed(2)}
              </text>
            </g>
          );
        })}

        {/* Non-overlapping X axis ticks */}
        {tickIndices.map((i) => {
          const lbl = labels[i];
          const isFirst = i === 0;
          const isLast = i === labels.length - 1;
          return (
            <text
              key={`${lbl}-${i}`}
              x={xOf(i)}
              y={H - 8}
              textAnchor={isFirst ? 'start' : isLast ? 'end' : 'middle'}
              fill="#64748B"
              fontSize={10}
              fontFamily="JetBrains Mono, monospace"
            >
              {formatTick(lbl)}
            </text>
          );
        })}

        {/* Reference line with dark pill backdrop so label stays legible over spikes */}
        {referenceLine && (() => {
          const ry = Math.max(padT + 8, Math.min(padT + ch - 4, yOf(referenceLine.value)));
          const pillText = referenceLine.label ?? '';
          const pillW = Math.max(46, pillText.length * 6.3 + 12);
          const pillX = W - padR - pillW;
          const pillY = ry >= padT + 20 ? ry - 18 : ry + 4;
          return (
            <g>
              <line
                x1={padL}
                y1={yOf(referenceLine.value)}
                x2={W - padR}
                y2={yOf(referenceLine.value)}
                stroke={referenceLine.color}
                strokeWidth={1.25}
                strokeDasharray="5 4"
              />
              {pillText && (
                <g>
                  <rect
                    x={pillX}
                    y={pillY}
                    width={pillW}
                    height={15}
                    rx={4}
                    fill="#070B12"
                    fillOpacity={0.88}
                    stroke={referenceLine.color}
                    strokeOpacity={0.65}
                    strokeWidth={0.9}
                  />
                  <text
                    x={pillX + pillW / 2}
                    y={pillY + 11}
                    textAnchor="middle"
                    fill={referenceLine.color}
                    fontSize={9.5}
                    fontFamily="JetBrains Mono, monospace"
                  >
                    {pillText}
                  </text>
                </g>
              )}
            </g>
          );
        })()}

        {/* Series (grouped side-by-side bars when multiple bar series share an axis) */}
        {(() => {
          const barSeries = series.filter((x) => x.kind === 'bar');
          const barCount = barSeries.length;
          let barIdx = -1;
          return series.map((s) => {
            if (s.kind === 'bar') {
              barIdx += 1;
              const groupW = Math.max(3, Math.min(44, (cw / Math.max(1, labels.length)) * 0.62));
              const gap = barCount > 1 ? 2 : 0;
              const bw = Math.max(1.5, Math.min(18, (groupW - gap * (barCount - 1)) / Math.max(1, barCount)));
              const totalGroupW = bw * barCount + gap * Math.max(0, barCount - 1);
              const offsetX = barIdx * (bw + gap) - totalGroupW / 2;
              return (
                <g key={s.label}>
                  {s.values.map((v, i) => {
                    if (typeof v !== 'number' || !Number.isFinite(v)) return null;
                    const yv = yOf(v);
                    const top = Math.min(yv, zeroY);
                    const bh = Math.max(1, Math.abs(zeroY - yv));
                    const cx = xOf(i) + offsetX;
                    return (
                      <rect
                        key={i}
                        x={Math.max(padL, Math.min(W - padR - bw, cx))}
                        y={top}
                        width={bw}
                        height={bh}
                        fill={s.color}
                        opacity={0.82}
                        rx={1.5}
                      />
                    );
                  })}
                </g>
              );
            }

          const paths: string[] = [];
          let cur = '';
          s.values.forEach((v, i) => {
            if (typeof v !== 'number' || !Number.isFinite(v)) {
              if (cur) {
                paths.push(cur);
                cur = '';
              }
              return;
            }
            cur += `${cur ? ' L ' : 'M '}${xOf(i).toFixed(1)} ${yOf(v).toFixed(1)}`;
          });
          if (cur) paths.push(cur);

          return (
            <g key={s.label}>
              {paths.map((d, k) => (
                <path
                  key={k}
                  d={d}
                  fill="none"
                  stroke={s.color}
                  strokeWidth={2}
                  strokeDasharray={s.dashed ? '5 4' : undefined}
                />
              ))}
            </g>
          );
          });
        })()}

        {/* Hover line */}
        {hoverIdx !== null && labels[hoverIdx] !== undefined && (
          <line
            x1={xOf(hoverIdx)}
            y1={padT}
            x2={xOf(hoverIdx)}
            y2={padT + ch}
            stroke="#64748B"
            strokeWidth={1}
            strokeDasharray="3 3"
          />
        )}
      </svg>

      {/* Legend + live hover readout */}
      <div className="flex flex-wrap items-center justify-between gap-2 mt-1.5 px-1 text-[11px] font-mono">
        <div className="flex flex-wrap items-center gap-3">
          {series.map((s) => (
            <span key={s.label} className="inline-flex items-center gap-1.5 text-[#CBD5E1]">
              <span
                className="inline-block w-2.5 h-0.5 rounded-full"
                style={{ backgroundColor: s.color }}
              />
              {s.label}
            </span>
          ))}
        </div>
        {hoverIdx !== null && labels[hoverIdx] !== undefined && (
          <div className="text-[#94A3B8] tabular-nums">
            <span className="text-[#E6EDF7] mr-2">{labels[hoverIdx].replace('T', ' ').slice(0, 19)}</span>
            {series.map((s) => {
              const v = s.values[hoverIdx];
              const fmt = typeof v === 'number' && Number.isFinite(v) ? `${v.toFixed(3)}${yUnit}` : '—';
              return (
                <span key={s.label} className="mr-2" style={{ color: s.color }}>
                  {fmt}
                </span>
              );
            })}
          </div>
        )}
      </div>
    </div>
  );
}
