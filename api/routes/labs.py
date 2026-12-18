"""Observation planner, two-camera triangulation, stress lab, and benchmark report routes."""

from __future__ import annotations

import json
import time
from datetime import datetime, timezone

import numpy as np
import pandas as pd
from fastapi import APIRouter, HTTPException

from api.schemas import ObservationRequest, TwoCameraRequest, json_safe_response
from api.state import (
    active_run_dir,
    get_csv,
    get_results,
    get_run_id,
    get_study,
    get_tle_info,
    load_model_metadata,
)
from src.ephemeris_helpers import (
    count_historical_raw_tles,
    format_ist_display,
    format_utc_display,
    format_utc_iso,
)
from src.geometry import DAY, ecef, epoch, lighting, parse, passes, triangulate
from src.observation import rank, triangulation_trial
from src.witness import DATA, sat_at

router = APIRouter(prefix="/api", tags=["labs"])


def _select_pass_and_sat(site: tuple[float, float, float], source: str, epoch_idx, pass_idx: int, min_elev_deg: float):
    if source == "latest":
        tle, reason, _ = get_tle_info(refresh=False)
        if not tle:
            raise HTTPException(status_code=503, detail="No TLE available; use archive source.")
        sat = parse(tle[1], tle[2])
        now = time.time()
        if abs(now - epoch(sat)) > 3 * DAY:
            raise HTTPException(
                status_code=400,
                detail="Latest available TLE exceeds the 72-hour freshness policy. Use source='archive'.",
            )
        start = now
        src_note = reason
    else:
        d = get_study(False).df
        options = d.index[d["stamp"].dt.year == 2026].to_list()[::-1]
        if not options:
            raise HTTPException(status_code=503, detail="No 2026 archive epochs available.")
        chosen = int(epoch_idx) if epoch_idx is not None else int(options[0])
        if not 0 <= chosen < len(d):
            raise HTTPException(status_code=400, detail=f"epoch_idx {chosen} out of range.")
        sat = sat_at(d, chosen)
        start = float(d["t"].iat[chosen])
        src_note = f"Modern archive epoch {d['stamp'].iat[chosen]}"

    seq = passes(sat, start, start + 2 * DAY, site, min_elev_deg, step=10.0)
    if not seq:
        raise HTTPException(
            status_code=404,
            detail=f"No complete pass above {min_elev_deg}° in 48 hours at this site.",
        )
    seq.sort(key=lambda p: -p.elevation)
    if pass_idx >= len(seq):
        raise HTTPException(status_code=400, detail=f"pass_idx {pass_idx} out of range ({len(seq)} passes).")
    return sat, seq[pass_idx], seq, src_note


@router.post("/labs/observation")
def run_observation_planner(req: ObservationRequest):
    first_loc = req.locations[0]
    first_site = (first_loc.lat, first_loc.lon, first_loc.alt_m)
    sat, chosen, seq, src_note = _select_pass_and_sat(
        first_site, req.source, req.epoch_idx, req.pass_idx, req.min_elev_deg
    )
    locations = [
        (loc.name, (loc.lat, loc.lon, loc.alt_m), loc.horizon_mask_deg, loc.cloud_pct)
        for loc in req.locations
    ]
    try:
        ranking_df, lines = rank(
            sat,
            chosen.peak,
            locations,
            mask=req.min_elev_deg,
            optical=req.optical,
            cloud_limit=req.cloud_limit_pct,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    curves = {}
    for name, (times, alt, obstruction, ok) in lines.items():
        curves[name] = {
            "times_utc": [format_utc_iso(float(t)) for t in times],
            "elevation_deg": alt.tolist(),
            "obstruction_deg": obstruction.tolist(),
            "clear": [bool(v) for v in ok.tolist()],
        }

    # Annotate upcoming passes with peak solar lighting so twilight-eligible passes stand out.
    peak_times = [p.peak for p in seq]
    try:
        sun_alts, sunlit_flags = lighting(sat, peak_times, first_site)
        sun_alts_list = [float(v) for v in sun_alts]
        sunlit_list = [bool(v) for v in sunlit_flags]
    except (OSError, ValueError):
        sun_alts_list = [None] * len(seq)
        sunlit_list = [None] * len(seq)

    available_passes = []
    for i, p in enumerate(seq):
        s_alt = sun_alts_list[i]
        lit = sunlit_list[i]
        twilight_ok = bool(s_alt is not None and lit is not None and s_alt <= -6.0 and lit)
        available_passes.append(
            {
                "pass_idx": int(i),
                "rise_utc": format_utc_iso(p.rise),
                "peak_utc": format_utc_iso(p.peak),
                "peak_utc_display": format_utc_display(p.peak),
                "peak_ist_display": format_ist_display(p.peak),
                "end_utc": format_utc_iso(p.end),
                "elevation_deg": float(p.elevation),
                "observer_sun_deg": s_alt,
                "iss_sunlit": lit,
                "twilight_eligible": twilight_ok,
            }
        )

    return json_safe_response(
        {
            "run_id": get_run_id(),
            "mode": "observation_planner",
            "source_note": src_note,
            "computed_at_utc": format_utc_iso(datetime.now(timezone.utc)),
            "selected_pass_idx": int(req.pass_idx),
            "selected_pass": {
                "rise_utc": format_utc_iso(chosen.rise),
                "rise_utc_display": format_utc_display(chosen.rise),
                "peak_utc": format_utc_iso(chosen.peak),
                "peak_utc_display": format_utc_display(chosen.peak),
                "peak_ist_display": format_ist_display(chosen.peak),
                "end_utc": format_utc_iso(chosen.end),
                "end_utc_display": format_utc_display(chosen.end),
                "elevation_deg": float(chosen.elevation),
                "observer_sun_deg": available_passes[req.pass_idx]["observer_sun_deg"],
                "iss_sunlit": available_passes[req.pass_idx]["iss_sunlit"],
                "twilight_eligible": available_passes[req.pass_idx]["twilight_eligible"],
            },
            "available_passes": available_passes,
            "optical": req.optical,
            "cloud_limit_pct": req.cloud_limit_pct,
            "ranking": ranking_df.to_dict(orient="records"),
            "curves": curves,
        }
    )


@router.post("/labs/two-camera")
def run_two_camera_lab(req: TwoCameraRequest):
    site_a = (req.camera_a.lat, req.camera_a.lon, req.camera_a.alt_m)
    site_b = (req.camera_b.lat, req.camera_b.lon, req.camera_b.alt_m)

    if req.mode == "measured":
        if req.measured_a is None or req.measured_b is None:
            raise HTTPException(
                status_code=400,
                detail="Both measured_a and measured_b are required when mode='measured'.",
            )
        try:
            t1 = pd.Timestamp(req.measured_a.timestamp_utc)
            t2 = pd.Timestamp(req.measured_b.timestamp_utc)
        except (TypeError, ValueError, OverflowError) as exc:
            raise HTTPException(
                status_code=400, detail="Enter valid ISO-8601 timestamps with timezone."
            ) from exc
        if pd.isna(t1) or pd.isna(t2) or t1.tzinfo is None or t2.tzinfo is None:
            raise HTTPException(
                status_code=400, detail="Timestamps must include an explicit timezone."
            )
        if abs((t1 - t2).total_seconds()) > 0.1:
            raise HTTPException(
                status_code=400, detail="Observations must be within 0.1 seconds of one another."
            )
        try:
            xyz, h, gap, angle = triangulate(
                site_a,
                site_b,
                (req.measured_a.azimuth_deg, req.measured_a.elevation_deg),
                (req.measured_b.azimuth_deg, req.measured_b.elevation_deg),
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

        d = get_study(False).df
        nearest_i = int((d["t"] - t1.timestamp()).abs().idxmin())
        sep_km = None
        if abs(float(d["t"].iloc[nearest_i]) - t1.timestamp()) <= DAY:
            sep_km = float(np.linalg.norm(ecef(sat_at(d, nearest_i), t1.timestamp())[0] - xyz))

        return json_safe_response(
            {
                "run_id": get_run_id(),
                "mode": "measured",
                "computed_at_utc": format_utc_iso(datetime.now(timezone.utc)),
                "unperturbed_central_height_km": float(h),
                "height_label": "Closest-ray midpoint geodetic height (WGS-84) from supplied bearings",
                "ray_miss_distance_km": float(gap),
                "crossing_angle_deg": float(angle),
                "midpoint_ecef_km": [float(v) for v in xyz],
                "nearest_tle_separation_km": sep_km,
            }
        )

    sat, chosen, seq, src_note = _select_pass_and_sat(
        site_a, "archive", req.epoch_idx, req.pass_idx, 10.0
    )
    try:
        h, gap, angle, heights, ra, rb = triangulation_trial(
            sat, chosen.peak, site_a, site_b, req.sigma_deg, req.clock_skew_s, n=req.n_trials
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    lo, med, hi = np.quantile(heights, [0.05, 0.50, 0.95])
    return json_safe_response(
        {
            "run_id": get_run_id(),
            "mode": "simulated",
            "source_note": src_note,
            "computed_at_utc": format_utc_iso(datetime.now(timezone.utc)),
            "peak_utc": format_utc_iso(chosen.peak),
            "peak_utc_display": format_utc_display(chosen.peak),
            "peak_ist_display": format_ist_display(chosen.peak),
            "sigma_deg": req.sigma_deg,
            "clock_skew_s": req.clock_skew_s,
            "camera_a_ray": {"azimuth_deg": float(ra[0]), "elevation_deg": float(ra[1])},
            "camera_b_ray": {"azimuth_deg": float(rb[0]), "elevation_deg": float(rb[1])},
            "unperturbed_central_height_km": float(h),
            "height_label": "Unperturbed sightlines at observer B clock skew (does not include angular noise)",
            "ray_miss_distance_km": float(gap),
            "crossing_angle_deg": float(angle),
            "monte_carlo": {
                "seed": 42,
                "requested_draws": int(req.n_trials),
                "retained_draws": int(len(heights)),
                "median_height_km": float(med),
                "p05_height_km": float(lo),
                "p95_height_km": float(hi),
                "heights_km": heights.tolist(),
            },
            "available_passes": [
                {"pass_idx": int(i), "peak_utc": format_utc_iso(p.peak), "elevation_deg": float(p.elevation)}
                for i, p in enumerate(seq)
            ],
        }
    )


@router.get("/labs/stress")
def get_stress_lab():
    runs_df = get_csv("stress")
    grouped = (
        runs_df.groupby(["scenario", "fraction"])
        .agg(
            seeds=("seed", "size"),
            mean_flips=("flips", "mean"),
            mean_dropped=("dropped", "mean"),
            mean_flip_pct=("flip_percent", "mean"),
            max_flip_pct=("flip_percent", "max"),
        )
        .reset_index()
    )
    return json_safe_response(
        {
            "run_id": get_run_id(),
            "mode": "stress_perturbation_report",
            "computed_at_utc": format_utc_iso(datetime.now(timezone.utc)),
            "row_count": int(len(runs_df)),
            "summary": grouped.to_dict(orient="records"),
            "rows": runs_df.to_dict(orient="records"),
        }
    )


@router.get("/benchmark")
def get_benchmark_report():
    report = get_results()
    cov_df = get_csv("coverage")
    slots_df = get_csv("slot_overlaps")
    mod_df = get_csv("modern_reviews")
    by_year = (
        mod_df.groupby("split", sort=False)
        .agg(
            rows=("flag", "size"),
            change_model_flags=("flag", "sum"),
            level_model_flags=("level_flag", "sum"),
            imputed_rows=("imputed", lambda col: (col > 0).sum()),
        )
        .reset_index()
    )
    prov_path = DATA / "provenance.json"
    provenance = json.loads(prov_path.read_text(encoding="utf-8")) if prov_path.is_file() else None
    meta = load_model_metadata() or {}
    return json_safe_response(
        {
            "run_id": report.get("run_id", active_run_dir().name),
            "mode": "benchmark_and_provenance",
            "computed_at_utc": format_utc_iso(datetime.now(timezone.utc)),
            "results": report,
            "model_behaviour_by_year": by_year.to_dict(orient="records"),
            "coverage": cov_df.to_dict(orient="records"),
            "slot_overlaps": slots_df.to_dict(orient="records"),
            "provenance": provenance,
            "architecture": {
                "track_a_legacy": {
                    "label": "Legacy 1998–99 Historical Pipeline",
                    "raw_tle_count": count_historical_raw_tles(),
                    "n_training_records": meta.get("n_training_records"),
                    "n_holdout_records": meta.get("n_holdout_records"),
                    "n_total_scored": meta.get("n_total_scored"),
                    "feature_count": len(meta.get("feature_names", [])),
                    "baseline_flags": (
                        int(meta.get("n_train_anomalies", 0)) + int(meta.get("n_hold_anomalies", 0))
                        if meta
                        else None
                    ),
                },
                "track_b_modern": {
                    "label": "Modern Orbit Witness Research Pipeline (2024–26)",
                    "run_id": report.get("run_id", active_run_dir().name),
                    "models": report.get("models", {}).get("modern", {}),
                    "pass_test": report.get("pass_test", {}),
                    "height_backtest_mode": report.get("parameters", {}).get("height_backtest_mode", "as_of"),
                    "position_operational_summary": report.get("position_operational_summary", {}),
                },
            },
        }
    )
