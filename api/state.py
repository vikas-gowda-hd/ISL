"""Run-ID keyed caches (F12), per-module health (F11), and offline-safe TLE/telemetry services."""

from __future__ import annotations

import json
import os
import threading
import time
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path
from typing import Optional

import numpy as np
import pandas as pd

from src.ephemeris_helpers import (
    compute_dynamic_elements,
    ecef_point_km,
    footprint_radius_km,
    format_ist_display,
    format_ist_iso,
    format_utc_display,
    format_utc_iso,
)
from src.geometry import DAY, epoch, lighting, look, parse, passes, utc
from src.orbit_engine import (
    CURRENT_TLE_PATH,
    FALLBACK_TLE_PATH,
    HISTORICAL_TLE_PATH,
    build_satellite,
    clear_tle_cache,
    fetch_current_tle,
    load_tle_from_file,
    propagate_position,
)
from src.witness import (
    DATA,
    LEGACY,
    RAW,
    ROOT,
    file_hash,
    forecast_check_operational,
    study,
    verify_sources,
)

DEFAULT_EV = ROOT / "evidence"
_LOCK = threading.RLock()
_STUDY_CACHE: dict[tuple[bool, str], object] = {}
_CSV_CACHE: dict[tuple[str, str], pd.DataFrame] = {}
_OP_DISAGREEMENT_CACHE: dict[str, pd.DataFrame] = {}


def active_run_dir() -> Path:
    """Resolve active evidence/run directory, honoring ORBIT_WITNESS_RUN_DIR."""
    override = os.environ.get("ORBIT_WITNESS_RUN_DIR", "").strip()
    if override:
        p = Path(override)
        return p if p.is_absolute() else (ROOT / p).resolve()
    return DEFAULT_EV


def source_digest() -> str:
    """Combined SHA-256 digest of source inputs for cache invalidation (F12)."""
    paths = (
        RAW,
        LEGACY / "iss_combined_dataset.csv",
        LEGACY / "iss_orbital_candidates.csv",
        ROOT / "models" / "model_metadata.json",
        DATA / "orbits.csv",
        DATA / "weather.csv",
        DATA / "events.csv",
    )
    parts = [f"{p.name}:{file_hash(p)}" if p.is_file() else f"{p.name}:missing" for p in paths]
    return "|".join(parts)


def get_results() -> dict:
    """Load results.json from the active run directory."""
    path = active_run_dir() / "results.json"
    if not path.is_file():
        raise FileNotFoundError(f"Missing manifest: {path}")
    return json.loads(path.read_text(encoding="utf-8"))


def get_run_id() -> str:
    """Return active run_id from results.json or directory name."""
    try:
        return str(get_results().get("run_id", active_run_dir().name))
    except OSError:
        return active_run_dir().name


def get_study(historical: bool):
    """Return cached Study object keyed by (historical, source_digest)."""
    key = (bool(historical), source_digest())
    with _LOCK:
        if key not in _STUDY_CACHE:
            _STUDY_CACHE[key] = study(bool(historical))
        return _STUDY_CACHE[key]


def get_csv(name: str) -> pd.DataFrame:
    """Load a CSV artifact from active_run_dir(), invalidated on file SHA-256 change."""
    path = active_run_dir() / f"{name}.csv"
    if not path.is_file():
        raise FileNotFoundError(f"Missing artifact '{name}.csv' in {active_run_dir()}")
    key = (str(path), file_hash(path))
    with _LOCK:
        if key not in _CSV_CACHE:
            _CSV_CACHE[key] = pd.read_csv(path)
        return _CSV_CACHE[key].copy()


def get_operational_disagreement() -> pd.DataFrame:
    """Return operational collection-time position disagreement table."""
    op_path = active_run_dir() / "sgp4_disagreement_operational.csv"
    if op_path.is_file():
        return get_csv("sgp4_disagreement_operational")
    digest = source_digest()
    with _LOCK:
        if digest not in _OP_DISAGREEMENT_CACHE:
            df = get_study(False).df
            _OP_DISAGREEMENT_CACHE[digest] = pd.concat(
                [forecast_check_operational(df, h) for h in (6, 12, 24, 48, 72)]
            )
        return _OP_DISAGREEMENT_CACHE[digest].copy()


def load_legacy_csv(filename: str) -> Optional[pd.DataFrame]:
    """Load a CSV under data/processed/ or return None if absent."""
    path = LEGACY / filename
    if not path.is_file():
        return None
    key = (str(path), file_hash(path))
    with _LOCK:
        if key not in _CSV_CACHE:
            _CSV_CACHE[key] = pd.read_csv(path)
        return _CSV_CACHE[key].copy()


def load_model_metadata() -> Optional[dict]:
    """Load models/model_metadata.json or return None if absent."""
    path = ROOT / "models" / "model_metadata.json"
    if not path.is_file():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def _classify_tle_age(tle_tuple: tuple[str, str, str], base_label: str, from_network: bool) -> tuple[str, str]:
    satrec = parse(tle_tuple[1], tle_tuple[2])
    age_h = abs((datetime.now(timezone.utc) - utc(epoch(satrec))).total_seconds()) / 3600.0
    if from_network and age_h <= 72.0:
        return f"{base_label} (Live)", "live"
    if age_h <= 72.0:
        return base_label, "cached_offline"
    return f"{base_label} (archived snapshot — outside 72h policy)", "fallback_stale"


def get_tle_info(refresh: bool = False) -> tuple[Optional[tuple[str, str, str]], str, str]:
    """Return (tle_tuple, description, source_kind) safely without stalling offline callers.

    source_kind is one of: 'live', 'cached_offline', 'fallback_stale', 'unavailable'.
    Live network fetch runs only when refresh=True (or ORBIT_API_ALLOW_LIVE=1) and ORBIT_OFFLINE != '1'.
    """
    offline = os.environ.get("ORBIT_OFFLINE", "0") == "1"
    allow_live = (refresh or os.environ.get("ORBIT_API_ALLOW_LIVE", "0") == "1") and not offline

    if allow_live:
        if refresh:
            clear_tle_cache()
        fetched = fetch_current_tle(timeout=3)
        if fetched:
            label, kind = _classify_tle_age(fetched, "Network TLE", from_network=True)
            return fetched, label, kind

    if os.path.exists(CURRENT_TLE_PATH):
        cached = load_tle_from_file(CURRENT_TLE_PATH)
        if cached:
            meta_path = CURRENT_TLE_PATH.replace(".tle", "_meta.json")
            age_note = ""
            if os.path.exists(meta_path):
                try:
                    meta = json.loads(Path(meta_path).read_text(encoding="utf-8"))
                    retrieved = datetime.fromisoformat(meta["retrieved_utc"])
                    if retrieved.tzinfo is None:
                        retrieved = retrieved.replace(tzinfo=timezone.utc)
                    hrs = (datetime.now(timezone.utc) - retrieved).total_seconds() / 3600.0
                    age_note = f" [{hrs:.1f}h since retrieval]"
                except (OSError, KeyError, ValueError):
                    pass
            label, kind = _classify_tle_age(cached, f"Local cache{age_note}", from_network=False)
            return cached, label, kind

    if os.path.exists(FALLBACK_TLE_PATH):
        fallback = load_tle_from_file(FALLBACK_TLE_PATH)
        if fallback:
            label, kind = _classify_tle_age(fallback, "Local reference archive", from_network=False)
            return fallback, label, kind

    if os.path.exists(HISTORICAL_TLE_PATH):
        raw_lines = [ln.strip() for ln in Path(HISTORICAL_TLE_PATH).read_text(encoding="utf-8").splitlines() if ln.strip()]
        for idx in range(len(raw_lines) - 1, 0, -1):
            if raw_lines[idx].startswith("2 25544") and raw_lines[idx - 1].startswith("1 25544"):
                try:
                    parse(raw_lines[idx - 1], raw_lines[idx])
                except ValueError:
                    continue
                tle_tuple = ("ISS (ZARYA)", raw_lines[idx - 1], raw_lines[idx])
                return tle_tuple, "Historical Archive Epoch (archived snapshot — outside 72h policy)", "fallback_stale"

    return None, "Unavailable", "unavailable"


@lru_cache(maxsize=8)
def _cached_pass_list(line1: str, line2: str, lat_r: float, lon_r: float, alt_r: float, bucket_10m: int):
    satrec = parse(line1, line2)
    start = bucket_10m * 600.0
    return passes(satrec, start, start + 2 * DAY, (lat_r, lon_r, alt_r), mask=10.0, step=10.0)


def module_availability() -> dict[str, dict]:
    """Check per-module artifact availability without raising (F11)."""
    run_dir = active_run_dir()
    try:
        verify_sources()
        witness_ok, witness_note = True, "SHA-256 verified"
    except (OSError, ValueError) as exc:
        witness_ok, witness_note = False, str(exc)

    def _check_files(base: Path, names: tuple[str, ...]) -> dict:
        missing = [n for n in names if not (base / n).is_file()]
        return {"available": len(missing) == 0, "missing": missing}

    tle, _, tle_kind = get_tle_info(refresh=False)
    return {
        "ephemeris": {"available": tle is not None, "tle_source_kind": tle_kind},
        "witness_snapshot": {"available": witness_ok, "detail": witness_note},
        "replay": _check_files(run_dir, ("passes.csv", "timing_bands.csv", "slot_overlaps.csv")),
        "reviews": {
            "available": witness_ok and (LEGACY / "iss_combined_dataset.csv").is_file() and (ROOT / "models" / "model_metadata.json").is_file(),
            "missing": [
                p for p in ("data/processed/iss_combined_dataset.csv", "models/model_metadata.json")
                if not (ROOT / p).is_file()
            ],
        },
        "legacy_weather": _check_files(LEGACY, ("space_weather_daily.csv",)),
        "altitude_study": _check_files(run_dir, ("height_metrics.csv", "height_predictions.csv", "weather_lags.csv")),
        "position_disagreement": _check_files(run_dir, ("sgp4_disagreement.csv", "sgp4_disagreement_operational.csv")),
        "stress": _check_files(run_dir, ("stress.csv",)),
        "benchmark": _check_files(run_dir, ("results.json", "coverage.csv", "slot_overlaps.csv")),
    }


def parse_optional_utc(value: Optional[str]) -> Optional[datetime]:
    """Parse an optional ISO-8601 UTC timestamp string."""
    if not value:
        return None
    ts = pd.Timestamp(value)
    if pd.isna(ts):
        raise ValueError(f"Invalid timestamp: {value!r}")
    dt = ts.to_pydatetime()
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)


def build_telemetry_packet(
    tle_tuple: tuple[str, str, str],
    tle_source: str,
    source_kind: str,
    target_dt: datetime,
    lat: float,
    lon: float,
    alt_m: float,
    include_elements: bool = False,
) -> dict:
    """Build a single real SGP4 telemetry frame for REST snapshot or 1 Hz WebSocket."""
    name, line1, line2 = tle_tuple
    sat = build_satellite(name, line1, line2)
    satrec = sat.model
    if target_dt.tzinfo is None:
        target_dt = target_dt.replace(tzinfo=timezone.utc)
    else:
        target_dt = target_dt.astimezone(timezone.utc)
    t_unix = target_dt.timestamp()
    pos = propagate_position(sat, target_dt)
    epoch_dt = utc(epoch(satrec))
    tle_age_h = (target_dt - epoch_dt).total_seconds() / 3600.0
    xyz = ecef_point_km(satrec, t_unix)
    el, az, rng = look(satrec, [t_unix], (lat, lon, alt_m))
    el_val, az_val, rng_val = float(el[0]), float(az[0]), float(rng[0])

    try:
        sun_alt, lit_arr = lighting(satrec, [t_unix], (lat, lon, alt_m))
        sunlit = bool(lit_arr[0])
        observer_sun_deg = float(sun_alt[0])
    except (OSError, ValueError):
        sunlit = None
        observer_sun_deg = None

    next_pass_info = None
    try:
        seq = _cached_pass_list(
            line1,
            line2,
            round(float(lat), 4),
            round(float(lon), 4),
            round(float(alt_m), 1),
            int(t_unix // 600),
        )
        upcoming = [p for p in seq if p.end >= t_unix]
        if upcoming:
            nxt = upcoming[0]
            countdown_s = max(0.0, nxt.rise - t_unix)
            next_pass_info = {
                "active_now": bool(nxt.rise <= t_unix <= nxt.end),
                "countdown_s": float(countdown_s),
                "peak_elevation_deg": float(nxt.elevation),
                "rise_utc": format_utc_iso(nxt.rise),
                "rise_ist": format_ist_iso(nxt.rise),
                "peak_utc": format_utc_iso(nxt.peak),
                "peak_ist": format_ist_iso(nxt.peak),
                "end_utc": format_utc_iso(nxt.end),
                "end_ist": format_ist_iso(nxt.end),
                "duration_s": float(nxt.end - nxt.rise),
            }
    except (ValueError, OSError):
        next_pass_info = None

    in_los = el_val >= 0.0
    if in_los:
        status_sentence = (
            f"ISS is above the station horizon at {el_val:.1f}° elevation "
            f"({rng_val:,.0f} km away, {'sunlit' if sunlit else 'in shadow' if sunlit is False else 'lighting unavailable'})."
        )
    elif next_pass_info is not None:
        mins = next_pass_info["countdown_s"] / 60.0
        status_sentence = (
            f"ISS is flying at {pos['altitude_km']:.1f} km altitude ({pos['velocity_kmh'] / 3600.0:.2f} km/s). "
            f"Next 10°+ pass starts in {mins:.1f} min (peak {next_pass_info['peak_elevation_deg']:.1f}°)."
        )
    else:
        status_sentence = (
            f"ISS is flying at {pos['altitude_km']:.1f} km altitude ({pos['velocity_kmh'] / 3600.0:.2f} km/s); "
            "no 10°+ pass found in the next 48 hours."
        )

    packet = {
        "computed_at_utc": format_utc_iso(datetime.now(timezone.utc)),
        "timestamp_utc": format_utc_iso(target_dt),
        "timestamp_utc_display": format_utc_display(target_dt),
        "timestamp_ist": format_ist_iso(target_dt),
        "timestamp_ist_display": format_ist_display(target_dt),
        "lat": float(pos["latitude"]),
        "lon": float(pos["longitude"]),
        "alt_km": float(pos["altitude_km"]),
        "velocity_kms": float(pos["velocity_kmh"] / 3600.0),
        "velocity_kmh": float(pos["velocity_kmh"]),
        "ecef_km": xyz,
        "footprint_radius_km": footprint_radius_km(pos["altitude_km"], 0.0),
        "sunlit": sunlit,
        "observer_sun_elevation_deg": observer_sun_deg,
        "station_look": {
            "lat": float(lat),
            "lon": float(lon),
            "alt_m": float(alt_m),
            "elevation_deg": el_val,
            "azimuth_deg": az_val,
            "range_km": rng_val,
            "in_line_of_sight": in_los,
        },
        "tle_epoch_utc": format_utc_iso(epoch_dt),
        "tle_age_hours": float(tle_age_h),
        "tle_source": tle_source,
        "tle_source_kind": source_kind,
        "stale_policy_exceeded": bool(abs(tle_age_h) > 72.0),
        "next_pass": next_pass_info,
        "status_sentence": status_sentence,
    }
    if include_elements:
        packet["elements"] = compute_dynamic_elements(sat)
        packet["line1"] = line1
        packet["line2"] = line2
    return packet


def check_runtime_ms(fn) -> tuple[object, float]:
    t0 = time.perf_counter()
    res = fn()
    return res, (time.perf_counter() - t0) * 1000.0


def safe_float_or_none(v) -> Optional[float]:
    if v is None:
        return None
    f = float(v)
    return f if np.isfinite(f) else None
