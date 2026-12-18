"""Change review, ML anomaly screening (F5), orbital dynamics (F6), and TLE explorer routes."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Literal, Optional

import pandas as pd
from fastapi import APIRouter, HTTPException, Query

from api.schemas import json_safe_response
from api.state import (
    get_run_id,
    get_study,
    load_legacy_csv,
    load_model_metadata,
)
from src.ephemeris_helpers import count_historical_raw_tles, format_utc_iso
from src.witness import events, explain, physics

router = APIRouter(prefix="/api", tags=["reviews"])


@router.get("/reviews")
def get_reviews(
    archive: Literal["assembly", "modern"] = Query(default="assembly"),
    min_step_s: float = Query(default=0.25, ge=0.01, le=60.0),
    cutoff: float = Query(default=0.0, ge=-0.5, le=0.5),
    split: str = Query(default="All"),
    category: str = Query(default="All"),
    explain_idx: Optional[int] = Query(default=None),
    limit: int = Query(default=500, ge=1, le=5000),
    offset: int = Query(default=0, ge=0),
):
    st_data = get_study(archive == "assembly")
    d = physics(st_data.df, float(min_step_s)) if abs(min_step_s - 0.25) > 1e-12 else st_data.df.copy()

    # Dynamic anomaly screening counts at the requested score cutoff (F5).
    scores = d["score"]
    dynamic_flagged = scores < float(cutoff)
    total_scored = int(len(d))
    baseline_flags = int(d["flag"].sum())
    filtered_flags = int(dynamic_flagged.sum())
    filtered_by_split = {
        str(k): int(v) for k, v in d.loc[dynamic_flagged, "split"].value_counts().to_dict().items()
    }
    total_by_split = {
        str(k): int(v) for k, v in d["split"].value_counts().to_dict().items()
    }

    part = d if split == "All" else d[d["split"] == split]
    if category != "All":
        part = part[part["review"] == category]

    part_sorted = part.reindex(part["delta_s"].abs().sort_values(ascending=False).index)
    window_df = part_sorted.iloc[offset : offset + limit]

    rows = [
        {
            "update_idx": int(i),
            "stamp": str(r["stamp"]),
            "split": str(r["split"]),
            "period_s": float(r["period_s"]),
            "delta_s": float(r["delta_s"]),
            "gap_h": float(r["gap_h"]),
            "limit_s": float(r["limit_s"]),
            "score": float(r["score"]),
            "flag_baseline": bool(r["flag"]),
            "flag_at_cutoff": bool(r["score"] < float(cutoff)),
            "step": bool(r["step"]),
            "review": str(r["review"]),
            "evidence": str(r["evidence"]),
            "followup": str(r["followup"]),
            "imputed": int(r["imputed"]),
        }
        for i, r in window_df.iterrows()
    ]

    explanation = None
    if explain_idx is not None:
        if not 0 <= explain_idx < len(d):
            raise HTTPException(status_code=400, detail=f"explain_idx {explain_idx} out of range.")
        explanation = explain(st_data, explain_idx).to_dict(orient="records")

    meta = load_model_metadata() if archive == "assembly" else None
    event_rows = events(d).to_dict(orient="records")
    return json_safe_response(
        {
            "run_id": get_run_id(),
            "archive": archive,
            "mode": "hypothetical_epoch" if st_data.historical else "collection_time",
            "computed_at_utc": format_utc_iso(datetime.now(timezone.utc)),
            "min_step_s": float(min_step_s),
            "cutoff": float(cutoff),
            "split": split,
            "category": category,
            "summary": {
                "reviewed": int(len(part)),
                "model_alerts_baseline": int(part["flag"].sum()),
                "independent_steps": int(part["step"].sum()),
                "silent_changes": int((part["review"] == "Silent change").sum()),
                "categories": {
                    str(k): int(v) for k, v in (d if split == "All" else d[d["split"] == split])["review"].value_counts().to_dict().items()
                },
            },
            "anomaly_screening": {
                "cutoff": float(cutoff),
                "total_scored": total_scored,
                "filtered_flags": filtered_flags,
                "filtered_pct": (filtered_flags / total_scored) if total_scored else 0.0,
                "filtered_by_split": filtered_by_split,
                "total_by_split": total_by_split,
                "baseline_cutoff": 0.0,
                "baseline_flags": baseline_flags,
                "baseline_reference_label": f"{baseline_flags} / {total_scored}",
                "model_metadata": meta,
            },
            "events": event_rows,
            "explanation": explanation,
            "total_matching_rows": int(len(part_sorted)),
            "offset": offset,
            "limit": limit,
            "rows": rows,
        }
    )


@router.get("/analytics/dynamics")
def get_orbital_dynamics(
    archive: Literal["modern", "assembly"] = Query(default="modern"),
    start_date: Optional[str] = Query(default=None),
    end_date: Optional[str] = Query(default=None),
):
    import numpy as np

    if archive == "modern":
        d = get_study(False).df.copy()
        d["timestamp"] = pd.to_datetime(d["stamp"], utc=True)
        d = d.sort_values("timestamp").reset_index(drop=True)
        mu = 398600.4418
        r_e = 6378.137
        sma_km = (mu * (d["period_s"] / (2.0 * np.pi)) ** 2) ** (1.0 / 3.0)
        d["altitude_km"] = sma_km - r_e
        d["velocity_kmh"] = np.sqrt(mu / sma_km) * 3600.0
        d["inclination_deg"] = d["inclination"]
        d["eccentricity"] = d["ecc"]
        d["mean_motion_rev_day"] = 86400.0 / d["period_s"]
        d["time_gap_days"] = d["gap_h"] / 24.0
        dt_pos = d["time_gap_days"].where(d["time_gap_days"] > 0)
        d["altitude_rate_km_day"] = d["altitude_km"].diff() / dt_pos
        d["speed_rate_kmh_day"] = d["velocity_kmh"].diff() / dt_pos
        d["inclination_rate_deg_day"] = d["inclination_deg"].diff() / dt_pos
        df_orbit = d
        df_feat = d
        raw_tle_count = None
        try:
            from src.witness import DATA
            orbits_path = DATA / "orbits.csv"
            if orbits_path.is_file():
                with orbits_path.open("r", encoding="utf-8") as f:
                    raw_tle_count = max(0, sum(1 for _ in f) - 1)
        except OSError:
            raw_tle_count = None
    else:
        df_orbit = load_legacy_csv("iss_historical_orbit.csv")
        df_feat = load_legacy_csv("iss_historical_features.csv")
        if df_orbit is None or df_feat is None:
            raise HTTPException(
                status_code=503,
                detail="Historical orbit/features CSV missing in data/processed/.",
            )
        df_orbit["timestamp"] = pd.to_datetime(df_orbit["timestamp"], utc=True)
        df_feat["timestamp"] = pd.to_datetime(df_feat["timestamp"], utc=True)
        df_feat = df_feat.sort_values("timestamp").copy()
        if "time_gap_days" in df_feat.columns:
            dt_pos = df_feat["time_gap_days"].where(df_feat["time_gap_days"] > 0)
            if "speed_rate_kmh_day" not in df_feat.columns and "velocity_kmh" in df_feat.columns:
                df_feat["speed_rate_kmh_day"] = df_feat["velocity_kmh"].diff() / dt_pos
            if "inclination_rate_deg_day" not in df_feat.columns and "inclination_deg" in df_feat.columns:
                df_feat["inclination_rate_deg_day"] = df_feat["inclination_deg"].diff() / dt_pos
        raw_tle_count = count_historical_raw_tles()

    sub_orbit = df_orbit
    sub_feat = df_feat
    try:
        if start_date:
            d0 = pd.Timestamp(start_date)
            d0 = d0.tz_localize("UTC") if d0.tzinfo is None else d0.tz_convert("UTC")
            sub_orbit = sub_orbit[sub_orbit["timestamp"] >= d0]
            sub_feat = sub_feat[sub_feat["timestamp"] >= d0]
        if end_date:
            d1 = pd.Timestamp(end_date)
            d1 = d1.tz_localize("UTC") if d1.tzinfo is None else d1.tz_convert("UTC")
            d1_excl = d1 + pd.Timedelta(days=1)
            sub_orbit = sub_orbit[sub_orbit["timestamp"] < d1_excl]
            sub_feat = sub_feat[sub_feat["timestamp"] < d1_excl]
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=f"Invalid date filter: {exc}") from exc

    base_payload = {
        "run_id": get_run_id(),
        "archive": archive,
        "mode": "modern_orbital_dynamics" if archive == "modern" else "historical_orbital_dynamics",
        "computed_at_utc": format_utc_iso(datetime.now(timezone.utc)),
        "start_date": start_date,
        "end_date": end_date,
        "total_epochs": int(len(df_orbit)),
        "raw_tle_count": raw_tle_count,
        "date_bounds": {
            "min": df_orbit["timestamp"].min().date().isoformat(),
            "max": df_orbit["timestamp"].max().date().isoformat(),
        },
    }

    if sub_orbit.empty:
        return json_safe_response(
            {
                **base_payload,
                "empty": True,
                "message": "No historical orbital epochs fall within the selected date window.",
                "summary": {
                    "epochs": 0,
                    "mean_altitude_km": None,
                    "min_altitude_km": None,
                    "max_altitude_km": None,
                    "mean_velocity_kmh": None,
                    "mean_inclination_deg": None,
                    "mean_eccentricity": None,
                },
                "orbit_series": [],
                "rate_series": [],
            }
        )

    sub_feat_clean = sub_feat.dropna(subset=["altitude_rate_km_day"]).copy()
    return json_safe_response(
        {
            **base_payload,
            "empty": False,
            "summary": {
                "epochs": int(len(sub_orbit)),
                "mean_altitude_km": sub_orbit["altitude_km"].mean(),
                "min_altitude_km": sub_orbit["altitude_km"].min(),
                "max_altitude_km": sub_orbit["altitude_km"].max(),
                "mean_velocity_kmh": sub_orbit["velocity_kmh"].mean(),
                "mean_inclination_deg": sub_orbit["inclination_deg"].mean(),
                "mean_eccentricity": sub_orbit["eccentricity"].mean(),
            },
            "orbit_series": sub_orbit[
                [
                    "timestamp",
                    "altitude_km",
                    "velocity_kmh",
                    "inclination_deg",
                    "eccentricity",
                    "mean_motion_rev_day",
                    "bstar",
                ]
            ].to_dict(orient="records"),
            "rate_series": sub_feat_clean[
                [
                    c
                    for c in (
                        "timestamp",
                        "altitude_rate_km_day",
                        "speed_rate_kmh_day",
                        "inclination_rate_deg_day",
                        "time_gap_days",
                    )
                    if c in sub_feat_clean.columns
                ]
            ].to_dict(orient="records"),
        }
    )


@router.get("/analytics/tles")
def get_tle_explorer(
    archive: Literal["legacy", "modern"] = Query(default="modern"),
    search: Optional[str] = Query(default=None),
    sort: Literal["desc", "asc"] = Query(default="desc"),
    limit: int = Query(default=100, ge=1, le=2000),
    offset: int = Query(default=0, ge=0),
):
    if archive == "legacy":
        df = load_legacy_csv("iss_combined_dataset.csv")
        if df is None:
            raise HTTPException(status_code=503, detail="iss_combined_dataset.csv missing.")
        time_col = "timestamp"
    else:
        d = get_study(False).df
        df = d[
            [
                "stamp",
                "split",
                "source",
                "collected",
                "period_s",
                "delta_s",
                "ecc",
                "inclination",
                "bstar",
                "gap_h",
                "score",
                "flag",
                "review",
                "line1",
                "line2",
            ]
        ].copy()
        time_col = "stamp"

    df = df.assign(_sort_ts=pd.to_datetime(df[time_col], utc=True, errors="coerce")).sort_values(
        "_sort_ts", ascending=(sort == "asc"), kind="stable"
    ).drop(columns=["_sort_ts"]).reset_index(drop=True)

    if search:
        needle = search.strip().lower()
        mask = df.astype(str).apply(lambda col: col.str.lower().str.contains(needle, regex=False)).any(axis=1)
        df = df[mask]

    total = int(len(df))
    page = df.iloc[offset : offset + limit]
    return json_safe_response(
        {
            "run_id": get_run_id(),
            "archive": archive,
            "sort": sort,
            "mode": "tle_explorer",
            "computed_at_utc": format_utc_iso(datetime.now(timezone.utc)),
            "time_column": time_col,
            "columns": list(df.columns),
            "total": total,
            "offset": offset,
            "limit": limit,
            "rows": page.to_dict(orient="records"),
        }
    )
