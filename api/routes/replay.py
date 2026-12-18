"""Counterfactual pass replay, eligible updates, CSV export, and timing reliability routes."""

from __future__ import annotations

import io
from datetime import datetime, timezone
from typing import Literal, Optional

import numpy as np
import pandas as pd
from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import StreamingResponse

from api.schemas import ReplayRequest, json_safe_response
from api.state import (
    get_csv,
    get_operational_disagreement,
    get_results,
    get_run_id,
    get_study,
)
from src.ephemeris_helpers import (
    format_ist_display,
    format_ist_iso,
    format_utc_display,
    format_utc_iso,
)
from src.geometry import overlap, utc
from src.replay import (
    distinguish,
    eligible_updates,
    overlap_outcomes,
    profiles,
    replay_update,
    slot_sensitivity,
)
from src.witness import physics

router = APIRouter(prefix="/api/replay", tags=["replay"])

FEATURED_SPECS = {
    "assembly": [
        ("1998-11-24 11:34:10+00:00", "24 Nov 1998 · Historical illustration (+216.2 s shift)"),
        ("1998-11-23 08:22:14+00:00", "23 Nov 1998 · Historical illustration"),
        ("1999-06-03 14:38:42+00:00", "03 Jun 1999 · Historical illustration"),
    ],
    "modern": [
        ("2026-06-22 17:40:44.812992+00:00", "22 Jun 2026 · Equal 30 s overlap example"),
        ("2026-02-20 05:11:11.637888+00:00", "21 Feb 2026 · Improved 30 s slot (25.2→30.0 s)"),
        ("2026-04-16 20:16:06.008736+00:00", "16 Apr 2026 · Modern silent change"),
        ("2025-09-04 02:26:37.946976+00:00", "04 Sep 2025 · Modern replay case"),
    ],
}


def _archive_study(archive: str):
    if archive not in ("assembly", "modern"):
        raise HTTPException(status_code=400, detail="archive must be 'assembly' or 'modern'.")
    return get_study(archive == "assembly")


def _lookup_epoch_idx(df: pd.DataFrame, epoch_iso: str) -> int:
    matches = df.index[df["stamp"].astype(str) == epoch_iso]
    if len(matches):
        return int(matches[0])
    target = pd.Timestamp(epoch_iso)
    if target.tzinfo is None:
        target = target.tz_localize("UTC")
    return int((df["t"] - target.timestamp()).abs().idxmin())


def _branch_meta(branch, slot_seconds: float, ref_branch) -> Optional[dict]:
    if branch is None:
        return None
    half = slot_seconds / 2.0
    ov = overlap(branch, ref_branch, slot_seconds) if ref_branch is not None else None
    return {
        "rise_utc": format_utc_iso(branch.rise),
        "rise_utc_display": format_utc_display(branch.rise),
        "rise_ist": format_ist_iso(branch.rise),
        "rise_ist_display": format_ist_display(branch.rise),
        "peak_utc": format_utc_iso(branch.peak),
        "peak_utc_display": format_utc_display(branch.peak),
        "peak_ist": format_ist_iso(branch.peak),
        "peak_ist_display": format_ist_display(branch.peak),
        "end_utc": format_utc_iso(branch.end),
        "end_utc_display": format_utc_display(branch.end),
        "end_ist": format_ist_iso(branch.end),
        "end_ist_display": format_ist_display(branch.end),
        "elevation_deg": float(branch.elevation),
        "slot_start_utc": format_utc_iso(branch.peak - half),
        "slot_start_utc_display": format_utc_display(branch.peak - half),
        "slot_start_ist": format_ist_iso(branch.peak - half),
        "slot_start_ist_display": format_ist_display(branch.peak - half),
        "slot_end_utc": format_utc_iso(branch.peak + half),
        "slot_end_utc_display": format_utc_display(branch.peak + half),
        "slot_end_ist": format_ist_iso(branch.peak + half),
        "slot_end_ist_display": format_ist_display(branch.peak + half),
        "overlap_s": float(ov) if ov is not None else None,
    }


def _execute_replay(req: ReplayRequest):
    st_data = _archive_study(req.archive)
    d = st_data.df
    if req.update_idx is not None:
        idx = int(req.update_idx)
        if not 0 <= idx < len(d):
            raise HTTPException(status_code=400, detail=f"update_idx {idx} out of range [0, {len(d)-1}].")
    elif req.epoch_iso:
        idx = _lookup_epoch_idx(d, req.epoch_iso)
    else:
        idx = _lookup_epoch_idx(d, FEATURED_SPECS[req.archive][0][0])

    site = (float(req.lat), float(req.lon), float(req.alt_m))
    try:
        prev, cases = replay_update(d, idx, site, float(req.min_elev_deg))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if not cases:
        raise HTTPException(
            status_code=404,
            detail="No pass peaks above the selected elevation within 36 hours for this update.",
        )
    if req.pass_idx >= len(cases):
        raise HTTPException(
            status_code=400,
            detail=f"pass_idx {req.pass_idx} out of range ({len(cases)} available pass(es)).",
        )
    case = cases[req.pass_idx]
    prior_b, updated_b, ref_b, ref_idx = case
    grid, curves = profiles(d, prev, idx, case, site, step=1)
    sep = distinguish(curves, float(req.min_elev_deg)) if "Keep prior" in curves and "Accept update" in curves else np.array([])
    best_sep_idx = int(np.nanargmax(sep)) if sep.size and np.isfinite(sep).any() else None

    default_review = str(d["review"].iat[idx])
    custom_df = physics(d, float(req.min_step_s)) if abs(req.min_step_s - 0.25) > 1e-12 else d
    custom_review = str(custom_df["review"].iat[idx])
    custom_limit = float(custom_df["limit_s"].iat[idx])

    return st_data, d, prev, idx, ref_idx, cases, case, grid, curves, sep, best_sep_idx, default_review, custom_review, custom_limit


@router.get("/updates")
def get_replay_updates(archive: Literal["assembly", "modern"] = Query(default="assembly")):
    st_data = _archive_study(archive)
    d = st_data.df
    elig = eligible_updates(d)
    eligible_idx = d.index[elig].to_list()
    # Match Streamlit ordering: Silent changes first, largest |delta_s| first.
    ordered = sorted(
        eligible_idx,
        key=lambda i: (d["review"].iat[i] != "Silent change", -abs(float(d["delta_s"].iat[i]))),
    )
    known_arr = d["known"].to_numpy()
    reversed_set = {i for i in range(1, len(d)) if known_arr[i] < known_arr[i - 1]}
    updates = [
        {
            "update_idx": int(i),
            "epoch_utc": format_utc_iso(float(d["t"].iat[i])),
            "epoch_utc_display": format_utc_display(float(d["t"].iat[i])),
            "epoch_ist_display": format_ist_display(float(d["t"].iat[i])),
            "stamp": str(d["stamp"].iat[i]),
            "delta_s": float(d["delta_s"].iat[i]),
            "gap_h": float(d["gap_h"].iat[i]),
            "score": float(d["score"].iat[i]),
            "flag": bool(d["flag"].iat[i]),
            "review": str(d["review"].iat[i]),
            "split": str(d["split"].iat[i]),
            "reversed_arrival": bool(i in reversed_set),
        }
        for i in ordered
    ]
    featured = []
    for iso_str, desc in FEATURED_SPECS[archive]:
        fi = _lookup_epoch_idx(d, iso_str)
        featured.append(
            {
                "update_idx": int(fi),
                "epoch_utc": format_utc_iso(float(d["t"].iat[fi])),
                "label": desc,
                "review": str(d["review"].iat[fi]),
                "eligible": bool(elig.iat[fi]),
                "delta_s": float(d["delta_s"].iat[fi]),
            }
        )
    return json_safe_response(
        {
            "run_id": get_run_id(),
            "archive": archive,
            "mode": "hypothetical_epoch" if st_data.historical else "collection_time",
            "computed_at_utc": format_utc_iso(datetime.now(timezone.utc)),
            "eligible_count": len(updates),
            "reversed_arrivals_eligible": sum(1 for u in updates if u["reversed_arrival"]),
            "featured": featured,
            "updates": updates,
        }
    )


@router.post("/run")
def run_replay(req: ReplayRequest):
    (
        st_data,
        d,
        prev,
        idx,
        ref_idx,
        cases,
        case,
        grid,
        curves,
        sep,
        best_sep_idx,
        default_review,
        custom_review,
        custom_limit,
    ) = _execute_replay(req)
    prior_b, updated_b, ref_b, _ = case
    pass_list = [
        {
            "pass_idx": int(k),
            "peak_utc": format_utc_iso((c[1] or c[0]).peak),
            "peak_utc_display": format_utc_display((c[1] or c[0]).peak),
            "peak_ist_display": format_ist_display((c[1] or c[0]).peak),
            "has_prior": c[0] is not None,
            "has_updated": c[1] is not None,
            "has_reference": c[2] is not None,
        }
        for k, c in enumerate(cases)
    ]

    key_map = {"Keep prior": "prior", "Accept update": "updated", "Later estimate": "later"}
    series = {}
    for label, (el, az, rng) in curves.items():
        series[key_map[label]] = {
            "elevation_deg": el.tolist(),
            "azimuth_deg": az.tolist(),
            "range_km": rng.tolist(),
        }

    peak_shift_s = float(updated_b.peak - prior_b.peak) if prior_b and updated_b else None
    prior_ov = overlap(prior_b, ref_b, req.slot_seconds) if prior_b and ref_b else None
    updated_ov = overlap(updated_b, ref_b, req.slot_seconds) if updated_b and ref_b else None

    sens = None
    if ref_b is not None and (prior_b is not None or updated_b is not None):
        raw_sens = slot_sensitivity(prior_b, updated_b, ref_b)
        sens = {
            "prior_first_touch_s": raw_sens["prior_first_touch_s"],
            "update_first_touch_s": raw_sens["update_first_touch_s"],
            "curve": raw_sens["curve"].to_dict(orient="records"),
        }

    report = get_results()
    pt = report.get("pass_test", {})
    benchmark_context = {
        "run_id": report.get("run_id", get_run_id()),
        "pairs_2026": pt.get("both_branches"),
        "peak_tie_tolerance_s": pt.get("peak_tie_tolerance_s"),
        "new_closer": pt.get("new_closer"),
        "prior_closer": pt.get("prior_closer"),
        "peak_ties": pt.get("peak_ties"),
        "raw_new_closer": pt.get("raw_new_closer"),
        "slot_overlap_30s": pt.get("slot_overlap_30s"),
    }

    return json_safe_response(
        {
            "run_id": get_run_id(),
            "archive": req.archive,
            "mode": "hypothetical_epoch" if st_data.historical else "collection_time",
            "computed_at_utc": format_utc_iso(datetime.now(timezone.utc)),
            "update_idx": int(idx),
            "prior_idx": int(prev),
            "reference_idx": int(ref_idx) if ref_idx is not None else None,
            "tle_epoch_utc": format_utc_iso(float(d["t"].iat[idx])),
            "tle_age_hours": float((updated_b.peak - float(d["t"].iat[idx])) / 3600.0) if updated_b else None,
            "prior_epoch_utc": format_utc_iso(float(d["t"].iat[prev])),
            "reference_epoch_utc": format_utc_iso(float(d["t"].iat[ref_idx])) if ref_idx is not None else None,
            "period_step_s": float(d["delta_s"].iat[idx]),
            "review_classification": {
                "custom_min_step_s": float(req.min_step_s),
                "custom_review": custom_review,
                "custom_limit_s": custom_limit,
                "default_min_step_s": 0.25,
                "default_review": default_review,
            },
            "slot_seconds": float(req.slot_seconds),
            "min_elev_deg": float(req.min_elev_deg),
            "peak_shift_s": peak_shift_s,
            "prior_overlap_s": float(prior_ov) if prior_ov is not None else None,
            "updated_overlap_s": float(updated_ov) if updated_ov is not None else None,
            "branches": {
                "prior": _branch_meta(prior_b, req.slot_seconds, ref_b),
                "updated": _branch_meta(updated_b, req.slot_seconds, ref_b),
                "later": _branch_meta(ref_b, req.slot_seconds, ref_b),
            },
            "times_unix": grid.tolist(),
            "times_utc": [format_utc_iso(float(t)) for t in grid],
            "times_ist": [format_ist_iso(float(t)) for t in grid],
            "series": series,
            "angular_separation_deg": sep.tolist() if sep.size else [],
            "max_angular_separation": (
                {
                    "deg": float(sep[best_sep_idx]),
                    "t_utc": format_utc_iso(float(grid[best_sep_idx])),
                    "t_utc_display": format_utc_display(float(grid[best_sep_idx])),
                    "t_ist_display": format_ist_display(float(grid[best_sep_idx])),
                    "prior_az_deg": float(curves["Keep prior"][1][best_sep_idx]),
                    "prior_el_deg": float(curves["Keep prior"][0][best_sep_idx]),
                    "updated_az_deg": float(curves["Accept update"][1][best_sep_idx]),
                    "updated_el_deg": float(curves["Accept update"][0][best_sep_idx]),
                }
                if best_sep_idx is not None
                else None
            ),
            "slot_sensitivity": sens,
            "available_passes": pass_list,
            "selected_pass_idx": int(req.pass_idx),
            "benchmark_context": benchmark_context,
        }
    )


@router.get("/export.csv")
def export_replay_csv(
    archive: Literal["assembly", "modern"] = Query(default="assembly"),
    update_idx: Optional[int] = Query(default=None),
    epoch_iso: Optional[str] = Query(default=None),
    lat: float = Query(default=12.9716, ge=-90.0, le=90.0),
    lon: float = Query(default=77.5946, ge=-180.0, le=180.0),
    alt_m: float = Query(default=920.0, ge=-500.0, le=10000.0),
    min_elev_deg: float = Query(default=10.0, ge=0.0, lt=90.0),
    slot_seconds: float = Query(default=30.0, gt=0.0, le=600.0),
    pass_idx: int = Query(default=0, ge=0),
):
    req = ReplayRequest(
        archive=archive,
        update_idx=update_idx,
        epoch_iso=epoch_iso,
        lat=lat,
        lon=lon,
        alt_m=alt_m,
        min_elev_deg=min_elev_deg,
        slot_seconds=slot_seconds,
        pass_idx=pass_idx,
    )
    _, _, _, idx, _, _, _, grid, curves, sep, *_ = _execute_replay(req)
    export = pd.DataFrame({"utc": [utc(float(t)).isoformat() for t in grid]})
    for name, (el, az, rng) in curves.items():
        export[f"{name} elevation_deg"] = el
        export[f"{name} azimuth_deg"] = az
        export[f"{name} range_km"] = rng
    if sep.size:
        export["angular_separation_deg"] = sep
    buf = io.StringIO()
    export.to_csv(buf, index=False)
    buf.seek(0)
    filename = f"sky_track_{archive}_{idx}_pass{pass_idx}.csv"
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/timing-reliability")
def get_timing_reliability(
    mode: Literal["operational", "retrospective"] = Query(default="operational"),
):
    report = get_results()
    passes_df = get_csv("passes")
    bands_df = get_csv("timing_bands")
    try:
        slots_df = get_csv("slot_overlaps")
    except FileNotFoundError:
        slots_df = overlap_outcomes(passes_df, year=2026)

    if mode == "operational":
        pos_df = get_operational_disagreement()
        pos_summary_meta = report.get("position_operational_summary", {})
    else:
        pos_df = get_csv("sgp4_disagreement")
        pos_summary_meta = None

    pos_2026 = (
        pos_df[pos_df["year"] == 2026]
        .groupby("horizon_h")["km"]
        .agg(
            n="size",
            median_km="median",
            p90_km=lambda v: v.quantile(0.90),
            p99_km=lambda v: v.quantile(0.99),
        )
        .reset_index()
    )

    exclusions_crosstab = pd.crosstab(passes_df["year"], passes_df["status"]).reset_index()
    scatter_2026 = passes_df[(passes_df["year"] == 2026) & (passes_df["status"] == "Paired")][
        ["day", "rise_s", "peak_s", "end_s", "old_peak_s", "age_h"]
    ]
    return json_safe_response(
        {
            "run_id": report.get("run_id", get_run_id()),
            "mode": mode,
            "computed_at_utc": format_utc_iso(datetime.now(timezone.utc)),
            "pass_test": report.get("pass_test", {}),
            "timing_bands": bands_df.to_dict(orient="records"),
            "slot_overlaps": slots_df.to_dict(orient="records"),
            "exclusions_by_year": exclusions_crosstab.to_dict(orient="records"),
            "position_disagreement_2026": pos_2026.to_dict(orient="records"),
            "position_operational_summary": pos_summary_meta,
            "paired_2026_points": scatter_2026.to_dict(orient="records"),
        }
    )
