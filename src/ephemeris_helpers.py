"""Pure non-Streamlit ephemeris helpers shared by app.py and the FastAPI backend."""

from __future__ import annotations

import math
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Iterable, Optional

import numpy as np

from src.geometry import ecef, utc
from src.orbit_engine import HISTORICAL_TLE_PATH

MU_EARTH_KM3_S2 = 398600.4418
R_EARTH_WGS84_KM = 6378.137
IST_TZ = timezone(timedelta(hours=5, minutes=30))


def format_utc_iso(dt: datetime | float | int) -> str:
    """Return ISO-8601 UTC timestamp string with trailing Z."""
    if isinstance(dt, (int, float, np.integer, np.floating)):
        dt = utc(float(dt))
    elif dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    else:
        dt = dt.astimezone(timezone.utc)
    return dt.isoformat().replace("+00:00", "Z")


def format_ist_iso(dt: datetime | float | int) -> str:
    """Return ISO-8601 IST (+05:30) timestamp string."""
    if isinstance(dt, (int, float, np.integer, np.floating)):
        dt = utc(float(dt))
    elif dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(IST_TZ).isoformat()


def format_utc_display(dt: datetime | float | int) -> str:
    """Return full calendar UTC string (e.g., '18 Dec 2026 · 16:28:23 UTC')."""
    if isinstance(dt, (int, float, np.integer, np.floating)):
        dt = utc(float(dt))
    elif dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    else:
        dt = dt.astimezone(timezone.utc)
    return dt.strftime("%d %b %Y · %H:%M:%S UTC")


def format_ist_display(dt: datetime | float | int) -> str:
    """Return full calendar IST string (e.g., '18 Dec 2026 · 21:58:23 IST')."""
    if isinstance(dt, (int, float, np.integer, np.floating)):
        dt = utc(float(dt))
    elif dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(IST_TZ).strftime("%d %b %Y · %H:%M:%S IST")


def compute_dynamic_elements(sat) -> dict:
    """Compute dynamic Keplerian/mean elements from a Skyfield EarthSatellite or Satrec."""
    model = sat.model if hasattr(sat, "model") else sat
    n_rad_s = float(model.no_kozai) / 60.0
    mean_motion_rev_day = float(model.no_kozai) * 1440.0 / (2.0 * math.pi)
    period_min = 1440.0 / mean_motion_rev_day if mean_motion_rev_day > 0 else 0.0

    if n_rad_s > 0:
        semi_major_axis_km = (MU_EARTH_KM3_S2 / (n_rad_s ** 2)) ** (1.0 / 3.0)
    else:
        semi_major_axis_km = 6790.0

    eccentricity = float(model.ecco)
    inclination_deg = math.degrees(float(model.inclo))
    raan_deg = math.degrees(float(model.nodeo))
    argp_deg = math.degrees(float(model.argpo))
    bstar = float(model.bstar)

    perigee_alt_km = semi_major_axis_km * (1.0 - eccentricity) - R_EARTH_WGS84_KM
    apogee_alt_km = semi_major_axis_km * (1.0 + eccentricity) - R_EARTH_WGS84_KM
    mean_alt_km = semi_major_axis_km - R_EARTH_WGS84_KM

    return {
        "mean_motion_rev_day": mean_motion_rev_day,
        "period_min": period_min,
        "semi_major_axis_km": semi_major_axis_km,
        "eccentricity": eccentricity,
        "inclination_deg": inclination_deg,
        "raan_deg": raan_deg,
        "argp_deg": argp_deg,
        "bstar": bstar,
        "perigee_alt_km": perigee_alt_km,
        "apogee_alt_km": apogee_alt_km,
        "mean_alt_km": mean_alt_km,
    }


def split_antimeridian_track(
    lats: Iterable[Optional[float]],
    lons: Iterable[Optional[float]],
    texts: Optional[Iterable[Optional[str]]] = None,
):
    """Insert None breaks wherever consecutive longitudes jump across the antimeridian (±180°)."""
    lats_list = list(lats)
    lons_list = list(lons)
    texts_list = list(texts) if texts is not None else None
    out_lat, out_lon = [], []
    out_txt = [] if texts_list is not None else None
    for i, (la, lo) in enumerate(zip(lats_list, lons_list)):
        if (
            i > 0
            and lo is not None
            and lons_list[i - 1] is not None
            and abs(float(lo) - float(lons_list[i - 1])) > 180.0
        ):
            out_lat.append(None)
            out_lon.append(None)
            if out_txt is not None:
                out_txt.append(None)
        out_lat.append(la)
        out_lon.append(lo)
        if out_txt is not None:
            out_txt.append(texts_list[i])
    return (out_lat, out_lon, out_txt) if out_txt is not None else (out_lat, out_lon)


def split_track_point_segments(points: list[dict]) -> list[list[dict]]:
    """Split a list of track point dicts (each containing 'lon') across ±180° jumps."""
    if not points:
        return []
    segments: list[list[dict]] = [[points[0]]]
    for pt in points[1:]:
        prev_lon = segments[-1][-1]["lon"]
        if abs(float(pt["lon"]) - float(prev_lon)) > 180.0:
            segments.append([pt])
        else:
            segments[-1].append(pt)
    return segments


def footprint_radius_km(alt_km: float, min_elev_deg: float = 0.0) -> float:
    """Geodesic Earth-surface horizon footprint radius (km) for spherical radius R_E."""
    h = max(0.0, float(alt_km))
    if min_elev_deg <= 0.0:
        rho = math.acos(min(1.0, R_EARTH_WGS84_KM / (R_EARTH_WGS84_KM + h)))
    else:
        el = math.radians(min(89.9, float(min_elev_deg)))
        arg = (R_EARTH_WGS84_KM / (R_EARTH_WGS84_KM + h)) * math.cos(el)
        rho = math.acos(min(1.0, arg)) - el
    return float(R_EARTH_WGS84_KM * max(0.0, rho))


def ecef_point_km(satrec, unix_s: float) -> list[float]:
    """Return [x, y, z] ECEF position in km for a single Unix timestamp."""
    xyz = ecef(satrec, [float(unix_s)])[0]
    return [float(xyz[0]), float(xyz[1]), float(xyz[2])]


def count_historical_raw_tles(path: str | Path = HISTORICAL_TLE_PATH) -> Optional[int]:
    """Count line-1 entries in the raw historical TLE archive, or None if missing."""
    p = Path(path)
    if not p.is_file():
        return None
    with p.open("r", encoding="utf-8") as f:
        return sum(1 for ln in f if ln.strip().startswith("1 "))
