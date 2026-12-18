"""Rebuild evaluation artifacts into an isolated run directory. Runtime is machine-specific."""

import argparse
import json
import os
import platform
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from importlib.metadata import version
from pathlib import Path

import numpy as np
import pandas as pd
import psutil
from threadpoolctl import threadpool_limits

from src.geometry import BENGALURU, DAY, overlap, passes, teme, utc
from src.replay import calendar, intervals, overlap_outcomes, replay_update
from src.weather_model import WEATHER_LAG_BUFFER_DAYS, backtest, stats
from src.witness import (
    DATA,
    LEGACY,
    RAW,
    ROOT,
    SCENARIOS,
    dedup,
    elements,
    events,
    file_hash,
    forecast_check,
    forecast_check_operational,
    lags,
    sat_at,
    source,
    stress,
    study,
)

PEAK_TIE_TOLERANCE_S = 1e-3


def latency(call, n):
    call()
    samples = []
    for _ in range(n):
        t = time.perf_counter()
        call()
        samples.append(1000 * (time.perf_counter() - t))
    return dict(
        n=n,
        median_ms=float(np.median(samples)),
        p95_ms=float(np.percentile(samples, 95)),
        max_ms=float(max(samples)),
    )


def workloads(st, n):
    d = st.df
    sat = sat_at(d, len(d) - 1)
    t = d.t.iloc[-1]
    x = d[st.names].fillna(st.centres).to_numpy()
    result = {
        "pass_search_24h": latency(lambda: passes(sat, t, t + DAY), n),
        "score_all": latency(lambda: st.model.decision_function(x), n),
        "replay_36h": latency(lambda: replay_update(d, len(d) - 1, BENGALURU, 10), n),
    }

    # Separate Satrec objects per task. Repeated requests exercise deterministic concurrent use.
    def search(i):
        k = len(d) - 1 - i % 20
        start = d.t.iloc[k]
        seq = passes(sat_at(d, k), start, start + DAY)
        return tuple(round(p.peak, 4) for p in seq)

    expected = [search(i) for i in range(20)]
    start = time.perf_counter()
    with ThreadPoolExecutor(max_workers=4) as pool:
        runs = list(pool.map(search, range(n * 4)))
    elapsed = time.perf_counter() - start
    result["concurrent"] = dict(
        threads=4,
        queries=len(runs),
        elapsed_s=elapsed,
        mismatches=sum(v != expected[i % 20] for i, v in enumerate(runs)),
    )
    size = 1000000
    start = time.perf_counter()
    radii = np.linalg.norm(teme(sat, np.linspace(t, t + DAY, size)), axis=1)
    result["batch"] = dict(
        states=size,
        elapsed_s=time.perf_counter() - start,
        finite=int(np.isfinite(radii).sum()),
        min_radius_km=float(min(radii)),
        max_radius_km=float(max(radii)),
    )
    if result["concurrent"]["mismatches"] or not np.isfinite(radii).all():
        raise RuntimeError("Load test failed.")
    return result


def _git_commit() -> str:
    try:
        out = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
        return out.stdout.strip() if out.returncode == 0 else "unavailable"
    except OSError:
        return "unavailable"


def main(out: Path, n: int):
    start = time.perf_counter()
    out.mkdir(parents=True, exist_ok=False)

    def save(data, name):
        data.to_csv(out / (name + ".csv"), index=False, float_format="%.10g")

    # Keep high precision epoch fields for audit exports.
    h, s = study(True), study()
    for study_data, key in [(h, "original"), (s, "modern")]:
        d = study_data.df
        d.to_csv(out / (key + "_reviews.csv"), index=False)
        save(events(d), key + "_events")
    base = dedup(elements(source())).reset_index(drop=True)
    code_files = [
        ROOT / "benchmark.py",
        ROOT / "src" / "geometry.py",
        ROOT / "src" / "replay.py",
        ROOT / "src" / "witness.py",
        ROOT / "src" / "weather_model.py",
    ]
    report = dict(
        run_id=out.name,
        started_utc=datetime.now(timezone.utc).isoformat(),
        git_commit=_git_commit(),
        parameters=dict(
            repeat=int(n),
            peak_step_s=10.0,
            peak_tie_tolerance_s=PEAK_TIE_TOLERANCE_S,
            height_backtest_mode="as_of",
            weather_lag_buffer_days=WEATHER_LAG_BUFFER_DAYS,
            stress_fractions=[0, 0.1, 0.25, 0.5],
            stress_seeds=[11, 42, 101, 330, 909],
        ),
        system=platform.system(),
        platform=platform.machine(),
        cores_visible=os.cpu_count(),
        python=sys.version.split()[0],
        versions={
            k: version(k)
            for k in (
                "sgp4",
                "skyfield",
                "scikit-learn",
                "numpy",
                "scipy",
                "pandas",
                "streamlit",
                "plotly",
                "skyfield-data",
            )
        },
        code_sha256={str(p.relative_to(ROOT)): file_hash(p) for p in code_files},
    )
    report["inputs"] = {
        str(p.relative_to(ROOT)): file_hash(p)
        for p in [
            RAW,
            LEGACY / "iss_combined_dataset.csv",
            LEGACY / "iss_orbital_candidates.csv",
            ROOT / "models" / "model_metadata.json",
            DATA / "weather.csv",
            DATA / "events.csv",
            DATA / "orbits.csv",
        ]
    }
    report["models"] = {}
    for name, model in [("original", h), ("modern", s)]:
        report["models"][name] = {
            split: dict(
                rows=len(g),
                flags=int(g.flag.sum()),
                silent=int((g.review == "Silent change").sum()),
                step=int(g.step.sum()),
                imputed_rows=int((g.imputed > 0).sum()),
            )
            for split, g in model.df.groupby("split")
        }
    print("Models", report["models"], flush=True)
    report["timing"] = workloads(s, n)
    print("Load tests complete", flush=True)
    stress_rows = []
    for k in SCENARIOS:
        for f in (0, 0.1, 0.25, 0.5):
            for seed in (11, 42, 101, 330, 909):
                record, _ = stress(s, k, f, seed, base)
                stress_rows.append(record)
    stress_df = pd.DataFrame(stress_rows)
    save(stress_df, "stress")
    if stress_df[stress_df.fraction == 0].flips.sum() != 0:
        raise RuntimeError("Zero-perturbation control failed.")
    save(lags(s), "weather_lags")

    # F1: Causal as-of height backtest (default) alongside retrospective comparison metrics
    forecasts_as_of = backtest(s, mode="as_of")
    metrics_as_of = stats(forecasts_as_of)
    save(forecasts_as_of, "height_predictions")
    save(metrics_as_of, "height_metrics")
    forecasts_retro = backtest(s, mode="retrospective")
    metrics_retro = stats(forecasts_retro)
    report["height_backtest_comparison"] = dict(
        as_of=metrics_as_of.to_dict(orient="records"),
        retrospective=metrics_retro.to_dict(orient="records"),
    )

    # F9: Export retrospective epoch-separation and operational collection-time checks
    pos = pd.concat([forecast_check(s.df, hours) for hours in (6, 12, 24, 48, 72)])
    save(pos, "sgp4_disagreement")
    op_frames = [forecast_check_operational(s.df, hours) for hours in (6, 12, 24, 48, 72)]
    pos_op = pd.concat(op_frames)
    save(pos_op, "sgp4_disagreement_operational")
    report["position_operational_summary"] = {
        str(h_val): frame.attrs.get("summary", {})
        for h_val, frame in zip((6, 12, 24, 48, 72), op_frames)
    }

    print("Stress controls, weather and positional checks complete", flush=True)
    replay, coverage = calendar(s.df)
    save(replay, "passes")
    save(coverage, "coverage")
    bands = intervals(replay)
    save(bands, "timing_bands")
    slot_summary = overlap_outcomes(replay, windows=(10, 30, 60, 120), year=2026)
    save(slot_summary, "slot_overlaps")

    test = replay[(replay.year == 2026) & (replay.status == "Paired")]
    paired = test.dropna(subset=["old_peak_s"])
    mid = bands[(bands.age == "All") & (bands.measure == "peak")].iloc[0]

    abs_new = paired.peak_s.abs()
    abs_old = paired.old_peak_s.abs()
    delta_abs = abs_new - abs_old
    ties = int((delta_abs.abs() <= PEAK_TIE_TOLERANCE_S).sum())
    new_closer = int((delta_abs < -PEAK_TIE_TOLERANCE_S).sum())
    prior_closer = int((delta_abs > PEAK_TIE_TOLERANCE_S).sum())

    slot_30_row = slot_summary[slot_summary.window_s == 30].iloc[0].to_dict() if len(slot_summary) else {}
    report["pass_test"] = dict(
        pairs=len(test),
        both_branches=len(paired),
        new_median_abs_s=float(abs_new.median()),
        old_median_abs_s=float(abs_old.median()),
        new_p95_abs_s=float(abs_new.quantile(0.95)),
        new_max_abs_s=float(abs_new.max()),
        peak_tie_tolerance_s=PEAK_TIE_TOLERANCE_S,
        new_closer=new_closer,
        prior_closer=prior_closer,
        peak_ties=ties,
        raw_new_closer=int((abs_new < abs_old).sum()),
        calibration_n=int(mid.cal_n),
        calibration_band_s=float(mid.band_s),
        inside=int((test.peak_s.abs() <= mid.band_s).sum()),
        coverage_pct=float(mid.coverage_pct),
        slot_overlap_30s=slot_30_row,
        slot_overlap_by_window=slot_summary.to_dict(orient="records"),
        exclusions=replay[replay.year == 2026]
        .status.value_counts()
        .drop("Paired")
        .to_dict(),
    )
    i = int(h.df[h.df.review == "Silent change"].delta_s.abs().idxmax())
    j, cases = replay_update(h.df, i, BENGALURU, 10)
    old, new, ref, k = cases[0]
    report["demonstration"] = dict(
        epoch=h.df.stamp.iloc[i].isoformat(),
        previous=h.df.stamp.iloc[j].isoformat(),
        reference=h.df.stamp.iloc[k].isoformat(),
        prior_peak=utc(old.peak).isoformat(),
        new_peak=utc(new.peak).isoformat(),
        later_peak=utc(ref.peak).isoformat(),
        change_s=new.peak - old.peak,
        earlier_overlap=overlap(old, ref, 30),
        updated_overlap=overlap(new, ref, 30),
    )
    report["elapsed_s"] = time.perf_counter() - start
    report["end_rss_mib"] = psutil.Process().memory_info().rss / (1024**2)
    report["csv_sha256"] = {p.name: file_hash(p) for p in sorted(out.glob("*.csv"))}
    (out / "results.json").write_text(
        json.dumps(report, indent=2, allow_nan=False) + "\n"
    )
    print(json.dumps(report["pass_test"], indent=2))
    print(f"Completed in {report['elapsed_s']:.1f} seconds")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument(
        "--out",
        type=Path,
        default=ROOT / "runs" / datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ"),
    )
    ap.add_argument("--repeat", type=int, default=50)
    args = ap.parse_args()
    if not 5 <= args.repeat <= 10000:
        ap.error("Choose 5 to 10,000 repetitions.")
    resolved = args.out.resolve()
    forbidden = (
        resolved == ROOT.resolve()
        or resolved.is_relative_to((ROOT / "data").resolve())
        or resolved.is_relative_to((ROOT / "evidence").resolve())
        or resolved.is_relative_to((ROOT / "models").resolve())
    )
    if forbidden:
        ap.error("Refusing to write over immutable evidence/, data/, or models/ directories. Choose a new directory under runs/.")
    if resolved.exists() and any(resolved.iterdir()):
        ap.error("Target output directory is not empty. Choose a new empty directory.")
    with threadpool_limits(limits=1):
        main(args.out, args.repeat)
