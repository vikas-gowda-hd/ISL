"""Live ephemeris snapshot, antimeridian-split 3D track, and topocentric pass endpoints."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import APIRouter, HTTPException, Query

from api.schemas import json_safe_response
from api.state import (
    build_telemetry_packet,
    get_run_id,
    get_tle_info,
    parse_optional_utc,
)
from src.ephemeris_helpers import (
    ecef_point_km,
    format_ist_display,
    format_ist_iso,
    format_utc_display,
    format_utc_iso,
    split_track_point_segments,
)
from src.geometry import epoch, utc
from src.orbit_engine import (
    build_satellite,
    calculate_visibility_passes,
    compute_elevation_profile,
    compute_orbit_track,
)

router = APIRouter(prefix="/api/ephemeris", tags=["ephemeris"])


def _resolve_target_dt(at_utc: Optional[str], sat) -> datetime:
    if at_utc:
        try:
            return parse_optional_utc(at_utc)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
    now = datetime.now(timezone.utc)
    ep = sat.epoch.utc_datetime()
    # Freeze at epoch when stale (>72h) if caller did not explicitly request a timestamp (F13).
    if abs((now - ep).total_seconds()) > 72.0 * 3600.0:
        return ep
    return now


@router.get("/snapshot")
def get_ephemeris_snapshot(
    lat: float = Query(default=12.9716, ge=-90.0, le=90.0),
    lon: float = Query(default=77.5946, ge=-180.0, le=180.0),
    alt_m: float = Query(default=920.0, ge=-500.0, le=10000.0),
    at_utc: Optional[str] = Query(default=None),
    refresh: bool = Query(default=False),
):
    tle, src_label, src_kind = get_tle_info(refresh=refresh)
    if tle is None:
        raise HTTPException(status_code=503, detail="No valid ISS TLE is available.")
    sat = build_satellite(*tle)
    target_dt = _resolve_target_dt(at_utc, sat)
    pkt = build_telemetry_packet(
        tle, src_label, src_kind, target_dt, lat, lon, alt_m, include_elements=True
    )
    pkt["run_id"] = get_run_id()
    pkt["mode"] = "explicit_timestamp" if at_utc else ("archived_epoch_frozen" if pkt["stale_policy_exceeded"] else "live_propagated")
    return json_safe_response(pkt)


@router.get("/track")
def get_ephemeris_track(
    minutes: int = Query(default=95, ge=5, le=1440),
    step_s: int = Query(default=30, ge=5, le=300),
    at_utc: Optional[str] = Query(default=None),
    refresh: bool = Query(default=False),
):
    tle, src_label, src_kind = get_tle_info(refresh=refresh)
    if tle is None:
        raise HTTPException(status_code=503, detail="No valid ISS TLE is available.")
    sat = build_satellite(*tle)
    start_dt = _resolve_target_dt(at_utc, sat)
    df = compute_orbit_track(sat, start_dt, duration_minutes=minutes, step_seconds=step_s)
    points = []
    for row in df.itertuples(index=False):
        t_dt = row.timestamp.to_pydatetime()
        t_unix = t_dt.timestamp()
        points.append(
            {
                "t_utc": format_utc_iso(t_dt),
                "t_ist": format_ist_iso(t_dt),
                "lat": float(row.latitude),
                "lon": float(row.longitude),
                "alt_km": float(row.altitude_km),
                "velocity_kms": float(row.velocity_kmh / 3600.0),
                "ecef_km": ecef_point_km(sat.model, t_unix),
            }
        )
    segments = split_track_point_segments(points)
    epoch_dt = utc(epoch(sat.model))
    computed = datetime.now(timezone.utc)
    return json_safe_response(
        {
            "run_id": get_run_id(),
            "mode": "sgp4_ground_track",
            "computed_at_utc": format_utc_iso(computed),
            "start_utc": format_utc_iso(start_dt),
            "end_utc": format_utc_iso(start_dt + timedelta(minutes=minutes)),
            "minutes": minutes,
            "step_s": step_s,
            "tle_epoch_utc": format_utc_iso(epoch_dt),
            "tle_age_hours": (start_dt - epoch_dt).total_seconds() / 3600.0,
            "tle_source": src_label,
            "tle_source_kind": src_kind,
            "point_count": len(points),
            "segment_count": len(segments),
            "segments": segments,
        }
    )


@router.get("/passes")
def get_ephemeris_passes(
    lat: float = Query(default=12.9716, ge=-90.0, le=90.0),
    lon: float = Query(default=77.5946, ge=-180.0, le=180.0),
    alt_m: float = Query(default=920.0, ge=-500.0, le=10000.0),
    hours: int = Query(default=48, ge=1, le=72),
    min_elev_deg: float = Query(default=10.0, ge=0.0, lt=90.0),
    at_utc: Optional[str] = Query(default=None),
    include_profiles: bool = Query(default=False),
    refresh: bool = Query(default=False),
):
    tle, src_label, src_kind = get_tle_info(refresh=refresh)
    if tle is None:
        raise HTTPException(status_code=503, detail="No valid ISS TLE is available.")
    sat = build_satellite(*tle)
    start_dt = _resolve_target_dt(at_utc, sat)
    station = {"name": "Custom", "lat": lat, "lon": lon, "elevation_m": alt_m}
    df = calculate_visibility_passes(
        sat,
        station=station,
        start_dt=start_dt,
        duration_hours=hours,
        min_elevation_deg=min_elev_deg,
        time_step_seconds=10,
    )
    items = []
    for i, row in df.iterrows():
        rise_dt = row["rise_time_utc"]
        peak_dt = row["max_time_utc"]
        set_dt = row["set_time_utc"]
        item = {
            "index": int(i),
            "rise_utc": format_utc_iso(rise_dt),
            "rise_utc_display": format_utc_display(rise_dt),
            "rise_ist": format_ist_iso(rise_dt),
            "rise_ist_display": format_ist_display(rise_dt),
            "peak_utc": format_utc_iso(peak_dt),
            "peak_utc_display": format_utc_display(peak_dt),
            "peak_ist": format_ist_iso(peak_dt),
            "peak_ist_display": format_ist_display(peak_dt),
            "set_utc": format_utc_iso(set_dt),
            "set_utc_display": format_utc_display(set_dt),
            "set_ist": format_ist_iso(set_dt),
            "set_ist_display": format_ist_display(set_dt),
            "duration_min": float(row["duration_min"]),
            "max_elevation_deg": float(row["max_elevation_deg"]),
            "az_at_rise_deg": float(row["az_at_rise_deg"]),
            "az_at_max_deg": float(row["az_at_max_deg"]),
            "az_at_set_deg": float(row["az_at_set_deg"]),
            "rise_clipped": bool(row.get("rise_clipped", False)),
            "set_clipped": bool(row.get("set_clipped", False)),
            "window_clipped": bool(row.get("window_clipped", False)),
        }
        if include_profiles:
            prof = compute_elevation_profile(sat, station, rise_dt, set_dt, step_seconds=20)
            item["profile"] = [
                {
                    "t_utc": format_utc_iso(r.time_utc),
                    "elevation_deg": float(r.elevation_deg),
                    "azimuth_deg": float(r.azimuth_deg),
                    "range_km": float(r.range_km),
                }
                for r in prof.itertuples(index=False)
            ]
        items.append(item)

    epoch_dt = utc(epoch(sat.model))
    computed = datetime.now(timezone.utc)
    return json_safe_response(
        {
            "run_id": get_run_id(),
            "mode": "topocentric_wgs84_passes",
            "computed_at_utc": format_utc_iso(computed),
            "window_start_utc": format_utc_iso(start_dt),
            "window_hours": hours,
            "min_elev_deg": min_elev_deg,
            "station": {"lat": lat, "lon": lon, "alt_m": alt_m, "datum": "WGS-84 ellipsoidal"},
            "tle_epoch_utc": format_utc_iso(epoch_dt),
            "tle_age_hours": (start_dt - epoch_dt).total_seconds() / 3600.0,
            "tle_source": src_label,
            "tle_source_kind": src_kind,
            "count": len(items),
            "clipped_count": sum(1 for x in items if x["window_clipped"]),
            "passes": items,
        }
    )
