"""
Orbit Engine Module
===================
Handles all orbital mechanics using Skyfield + SGP4:
- Fetching current ISS TLE from CelesTrak
- Propagating ISS position (current and historical)
- Computing ground-station visibility passes
- Loading historical TLE file and building orbital datasets
"""

import os
from src.geometry import parse, look, passes, utc
from functools import lru_cache
import time
import json
import math
import requests
import numpy as np
import pandas as pd
from pathlib import Path
from datetime import datetime, timezone, timedelta
from typing import Optional, List, Dict, Tuple

# Skyfield imports
from skyfield.api import load, EarthSatellite, wgs84

# ---------------------------------------------------------------------------
# Constants & Robust Absolute Path Resolution
# ---------------------------------------------------------------------------
BASE_DIR = Path(__file__).resolve().parent.parent

CELESTRAK_GP_URL = "https://celestrak.org/NORAD/elements/gp.php?CATNR=25544&FORMAT=TLE"
CELESTRAK_STATIONS_URL = (
    "https://celestrak.org/NORAD/elements/gp.php?GROUP=stations&FORMAT=tle"
)
WHERETHEISS_TLE_URL = "https://api.wheretheiss.at/v1/satellites/25544/tles"
ISS_NORAD_ID = 25544

CURRENT_TLE_PATH = str(
    BASE_DIR / "data" / "raw" / "historical_tle" / "current_tle" / "iss_current.tle"
)
FALLBACK_TLE_PATH = str(BASE_DIR / "data" / "iss_tle.txt")
HISTORICAL_TLE_PATH = str(
    BASE_DIR / "data" / "raw" / "historical_tle" / "iss_historical_tle.txt"
)
HISTORICAL_ORBIT_PATH = str(
    BASE_DIR / "data" / "processed" / "iss_historical_orbit.csv"
)
HISTORICAL_FEATURES_PATH = str(
    BASE_DIR / "data" / "processed" / "iss_historical_features.csv"
)


# ---------------------------------------------------------------------------
# TLE Fetching
# ---------------------------------------------------------------------------


def fetch_current_tle(
    save_path: str = CURRENT_TLE_PATH, timeout: int = 6
) -> Optional[Tuple[str, str, str]]:
    """
    Fetch the current ISS TLE from authoritative sources:
    1. CelesTrak GP API (NORAD 25544)
    2. CelesTrak Space Stations list
    3. WhereTheISS.at REST API
    Saves the TLE to disk with a retrieval timestamp.
    """
    headers = {"User-Agent": "ISSOrientationIntel/1.0 (Aerospace Dashboard)"}

    # 1. Primary: CelesTrak Direct GP
    try:
        resp = requests.get(CELESTRAK_GP_URL, headers=headers, timeout=timeout)
        if resp.status_code == 200 and "1 25544" in resp.text:
            lines = [l.strip() for l in resp.text.strip().splitlines() if l.strip()]
            name, line1, line2 = None, None, None
            for i, line in enumerate(lines):
                if line.startswith("1 25544"):
                    line1 = line
                    if i + 1 < len(lines) and lines[i + 1].startswith("2 25544"):
                        line2 = lines[i + 1]
                    if i > 0:
                        name = lines[i - 1]
                    break
            if line1 and line2:
                name = name or "ISS (ZARYA)"
                _save_tle(save_path, name, line1, line2, CELESTRAK_GP_URL)
                return name, line1, line2
    except Exception:
        pass

    # 2. Secondary: WhereTheISS.at TLE
    try:
        resp = requests.get(WHERETHEISS_TLE_URL, headers=headers, timeout=timeout)
        if resp.status_code == 200:
            data = resp.json()
            line1 = data.get("line1", "").strip()
            line2 = data.get("line2", "").strip()
            name = data.get("header", "ISS (ZARYA)").strip()
            if line1.startswith("1 25544") and line2.startswith("2 25544"):
                _save_tle(save_path, name, line1, line2, WHERETHEISS_TLE_URL)
                return name, line1, line2
    except Exception:
        pass

    # 3. Tertiary: CelesTrak Space Stations group
    try:
        resp = requests.get(CELESTRAK_STATIONS_URL, headers=headers, timeout=timeout)
        if resp.status_code == 200 and "1 25544" in resp.text:
            lines = [l.strip() for l in resp.text.strip().splitlines() if l.strip()]
            for i, line in enumerate(lines):
                if (
                    line.startswith("1 25544")
                    and i + 1 < len(lines)
                    and lines[i + 1].startswith("2 25544")
                ):
                    name = lines[i - 1] if i > 0 else "ISS (ZARYA)"
                    _save_tle(
                        save_path, name, line, lines[i + 1], CELESTRAK_STATIONS_URL
                    )
                    return name, line, lines[i + 1]
    except Exception:
        pass

    return None


def _save_tle(save_path: str, name: str, line1: str, line2: str, source_url: str):
    """Helper to persist fetched TLE and metadata to disk."""
    parse(line1, line2)
    try:
        os.makedirs(os.path.dirname(save_path), exist_ok=True)
        with open(save_path, "w", encoding="utf-8") as f:
            f.write(f"{name}\n{line1}\n{line2}\n")
        meta_path = save_path.replace(".tle", "_meta.json")
        with open(meta_path, "w", encoding="utf-8") as f:
            json.dump(
                {
                    "retrieved_utc": datetime.now(timezone.utc).isoformat(),
                    "source_url": source_url,
                    "name": name,
                },
                f,
                indent=2,
            )
    except Exception:
        pass


def load_tle_from_file(path: str) -> Optional[Tuple[str, str, str]]:
    """Load TLE from a saved file. Returns (name, line1, line2) or None."""
    try:
        if not os.path.exists(path):
            return None
        with open(path, "r", encoding="utf-8") as f:
            lines = [l.strip() for l in f if l.strip()]
        if len(lines) >= 2:
            name, line1, line2 = None, None, None
            for i, line in enumerate(lines):
                if line.startswith("1 ") and len(line) >= 69:
                    line1 = line
                    if i + 1 < len(lines) and lines[i + 1].startswith("2 "):
                        line2 = lines[i + 1]
                    name = lines[i - 1] if i > 0 else "ISS (ZARYA)"
                    break
            if line1 and line2:
                parse(line1, line2)
                return name, line1, line2
    except Exception:
        pass
    return None


def clear_tle_cache() -> None:
    """Clear the cached TLE lookup so subsequent requests retry live retrieval."""
    _network_tle.cache_clear()


def get_current_tle():
    # Use a 60-second bucket so transient network failures recover promptly
    return _network_tle(int(time.time() // 60), os.environ.get("ORBIT_OFFLINE", "0"))


@lru_cache(maxsize=2)
def _network_tle(bucket, offline):
    """
    Get current ISS TLE with explicit freshness labels and graceful fallback:
    1. Fresh network fetch (CelesTrak / WhereTheISS)
    2. Primary cached TLE (data/raw/historical_tle/current_tle/iss_current.tle)
    3. Secondary local reference TLE (data/iss_tle.txt)
    4. Latest available epoch from historical archive (data/raw/historical_tle/iss_historical_tle.txt)
    Returns (tle_tuple, source_description). Never presents an expired archive as live.
    """
    # 1. Try network
    result = None if offline == "1" else fetch_current_tle(timeout=3)
    if result:
        age = (
            datetime.now(timezone.utc) - build_satellite(*result).epoch.utc_datetime()
        ).total_seconds()
        return result, "Network TLE (Live)" if abs(
            age
        ) <= 259200 else "Network TLE (stale — outside 72h policy)"

    # 2. Try primary cached file
    if os.path.exists(CURRENT_TLE_PATH):
        result = load_tle_from_file(CURRENT_TLE_PATH)
        if result:
            meta_path = CURRENT_TLE_PATH.replace(".tle", "_meta.json")
            age_str = ""
            if os.path.exists(meta_path):
                try:
                    with open(meta_path, "r", encoding="utf-8") as f:
                        meta = json.load(f)
                    retrieved = datetime.fromisoformat(meta["retrieved_utc"])
                    if retrieved.tzinfo is None:
                        retrieved = retrieved.replace(tzinfo=timezone.utc)
                    age_hours = (
                        datetime.now(timezone.utc) - retrieved
                    ).total_seconds() / 3600
                    age_str = f" [{age_hours:.1f}h since retrieval]"
                except Exception:
                    pass
            epoch_age_s = abs(
                (datetime.now(timezone.utc) - build_satellite(*result).epoch.utc_datetime()).total_seconds()
            )
            stale_note = " — outside 72h policy" if epoch_age_s > 259200 else ""
            return result, f"Local cache{age_str}{stale_note}"

    # 3. Try fallback local reference
    if os.path.exists(FALLBACK_TLE_PATH):
        result = load_tle_from_file(FALLBACK_TLE_PATH)
        if result:
            return result, "Local reference archive (archived snapshot — outside 72h policy)"

    # 4. Ultimate fallback: last valid epoch from historical TLE archive
    if os.path.exists(HISTORICAL_TLE_PATH):
        try:
            with open(HISTORICAL_TLE_PATH, "r", encoding="utf-8") as f:
                lines = [ln.strip() for ln in f if ln.strip()]
            if len(lines) >= 2:
                for idx in range(len(lines) - 1, 0, -1):
                    if lines[idx].startswith("2 25544") and lines[idx - 1].startswith(
                        "1 25544"
                    ):
                        try:
                            parse(lines[idx - 1], lines[idx])
                        except ValueError:
                            continue
                        return (
                            "ISS (ZARYA)",
                            lines[idx - 1],
                            lines[idx],
                        ), "Historical Archive Epoch (archived snapshot — outside 72h policy)"
        except Exception:
            pass

    return None, "Unavailable"


# ---------------------------------------------------------------------------
# Orbit Propagation
# ---------------------------------------------------------------------------


def build_satellite(name: str, line1: str, line2: str) -> EarthSatellite:
    """Create a Skyfield EarthSatellite from TLE lines."""
    ts = load.timescale()
    return EarthSatellite(line1, line2, name, ts)


def get_tle_epoch(sat: EarthSatellite) -> datetime:
    """Return TLE epoch as a UTC datetime."""
    t = sat.epoch.utc_datetime()
    return t


def propagate_position(sat: EarthSatellite, dt: datetime) -> Dict:
    """
    Propagate the satellite to a given UTC datetime.
    Returns dict with lat, lon, alt_km, speed_kmh.
    """
    ts = load.timescale()
    t = ts.from_datetime(dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt)
    geocentric = sat.at(t)
    subpoint = wgs84.subpoint(geocentric)
    velocity = geocentric.velocity.km_per_s
    speed_kmh = float(np.linalg.norm(velocity)) * 3600.0

    return {
        "timestamp": dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt,
        "latitude": float(subpoint.latitude.degrees),
        "longitude": float(subpoint.longitude.degrees),
        "altitude_km": float(subpoint.elevation.km),
        "velocity_kmh": speed_kmh,
    }


def compute_orbit_track(
    sat: EarthSatellite,
    start_dt: datetime,
    duration_minutes: int = 95,
    step_seconds: int = 60,
) -> pd.DataFrame:
    """
    Compute ground track for the orbit.
    Returns DataFrame with timestamp, lat, lon, alt_km, speed_kmh.
    """
    if step_seconds < 0.5 or not 0 <= duration_minutes <= 4320:
        raise ValueError("Invalid track step or duration")
    ts = load.timescale()
    records = []
    if start_dt.tzinfo is None:
        start_dt = start_dt.replace(tzinfo=timezone.utc)
    current = start_dt
    end = start_dt + timedelta(minutes=duration_minutes)

    while current <= end:
        t = ts.from_datetime(current)
        geocentric = sat.at(t)
        subpoint = wgs84.subpoint(geocentric)
        velocity = geocentric.velocity.km_per_s
        speed_kmh = float(np.linalg.norm(velocity)) * 3600.0
        records.append(
            {
                "timestamp": current,
                "latitude": float(subpoint.latitude.degrees),
                "longitude": float(subpoint.longitude.degrees),
                "altitude_km": float(subpoint.elevation.km),
                "velocity_kmh": speed_kmh,
            }
        )
        current += timedelta(seconds=step_seconds)

    return pd.DataFrame(records)


# ---------------------------------------------------------------------------
# Historical TLE Processing
# ---------------------------------------------------------------------------


def parse_historical_tle_file(
    path: str = HISTORICAL_TLE_PATH,
    strict: bool = False,
) -> List[Dict]:
    """
    Parse a multi-TLE file into a list of validated ISS records.
    Enforces strict checksum, line-length, NORAD ID, and epoch calendar bounds
    via src.geometry.parse(). Logs rejected/truncated entries clearly and raises
    ValueError if strict=True and any entry is invalid, or if the file yields no
    valid ISS TLE pairs.
    """
    if not os.path.exists(path):
        raise FileNotFoundError(f"Historical TLE file not found: {path}")

    ts = load.timescale()
    with open(path, encoding="utf-8") as f:
        raw_lines = [ln.strip() for ln in f if ln.strip()]

    satellites = []
    rejected = 0
    truncated_tail = 0
    i = 0
    while i < len(raw_lines):
        line = raw_lines[i]
        if line.startswith("1 "):
            if i + 1 >= len(raw_lines) or not raw_lines[i + 1].startswith("2 "):
                truncated_tail += 1
                if strict:
                    raise ValueError(f"Truncated or unpaired TLE line at index {i} in {path}")
                i += 1
                continue
            line1, line2 = line, raw_lines[i + 1]
            name = (
                raw_lines[i - 1]
                if i > 0 and not raw_lines[i - 1].startswith(("1 ", "2 "))
                else "ISS (ZARYA)"
            )
            try:
                parse(line1, line2)
                sat = EarthSatellite(line1, line2, name, ts)
                satellites.append(
                    {
                        "sat": sat,
                        "line1": line1,
                        "line2": line2,
                        "name": name,
                    }
                )
            except ValueError as exc:
                rejected += 1
                if strict:
                    raise ValueError(f"Invalid TLE pair at index {i} in {path}: {exc}") from exc
            i += 2
            continue
        i += 1

    if rejected or truncated_tail:
        print(
            f"[orbit_engine] Rejected {rejected} invalid/non-ISS TLE pairs"
            + (f" and {truncated_tail} truncated lines" if truncated_tail else "")
            + f" in {path}"
        )
    if not satellites:
        raise ValueError(f"No valid ISS TLE pairs found in {path}")
    print(f"[orbit_engine] Parsed {len(satellites)} valid TLE records from {path}")

    records = []
    for entry in satellites:
        sat = entry["sat"]
        if int(sat.model.satnum) != ISS_NORAD_ID:
            continue
        epoch_dt = sat.epoch.utc_datetime()
        geocentric = sat.at(sat.epoch)
        subpoint = wgs84.subpoint(geocentric)
        velocity = geocentric.velocity.km_per_s
        speed_kmh = float(np.linalg.norm(velocity)) * 3600.0

        model = sat.model
        inclination = math.degrees(model.inclo)
        eccentricity = model.ecco
        mean_motion = model.no_kozai * 1440.0 / (2.0 * math.pi)
        bstar = model.bstar

        records.append(
            {
                "timestamp": epoch_dt,
                "latitude": float(subpoint.latitude.degrees),
                "longitude": float(subpoint.longitude.degrees),
                "altitude_km": float(subpoint.elevation.km),
                "velocity_kmh": speed_kmh,
                "inclination_deg": inclination,
                "eccentricity": eccentricity,
                "mean_motion_rev_day": mean_motion,
                "bstar": bstar,
                "tle_line1": entry["line1"],
                "tle_line2": entry["line2"],
            }
        )

    print(f"[orbit_engine] Built {len(records)} ISS orbital records")
    return records


def build_historical_orbit_csv(
    tle_path: str = HISTORICAL_TLE_PATH,
    output_path: str = HISTORICAL_ORBIT_PATH,
) -> pd.DataFrame:
    """
    Parse historical TLE file and produce one row per TLE epoch.
    Deduplicates by timestamp, sorts chronologically, saves CSV.
    """
    records = parse_historical_tle_file(tle_path)
    df = pd.DataFrame(records)

    df["timestamp"] = pd.to_datetime(df["timestamp"], utc=True)
    df["timestamp"] = df["timestamp"].dt.round(
        "s"
    )  # Original whole-second baseline only
    df = df.drop_duplicates(subset=["timestamp"])
    df = df.sort_values("timestamp").reset_index(drop=True)

    # Validate altitude range: ISS was between ~150-450 km in this era
    n_before = len(df)
    # Keep rows with physically plausible altitudes (100-500 km)
    df = df[(df["altitude_km"] > 100) & (df["altitude_km"] < 500)]
    n_after = len(df)
    if n_before != n_after:
        print(
            f"[orbit_engine] Removed {n_before - n_after} records with implausible altitudes"
        )

    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    df.to_csv(output_path, index=False)
    print(f"[orbit_engine] Saved {len(df)} records to {output_path}")
    print(
        f"[orbit_engine] Date range: {df['timestamp'].min()} to {df['timestamp'].max()}"
    )

    return df


def build_historical_features(
    orbit_path: str = HISTORICAL_ORBIT_PATH,
    output_path: str = HISTORICAL_FEATURES_PATH,
) -> pd.DataFrame:
    """
    Compute inter-TLE change features.
    Changes are normalized by elapsed time to handle irregular intervals.
    """
    df = pd.read_csv(orbit_path, parse_dates=["timestamp"])
    df["timestamp"] = pd.to_datetime(df["timestamp"], utc=True)
    df = df.sort_values("timestamp").reset_index(drop=True)

    # Compute time gap in days
    df["time_gap_days"] = df["timestamp"].diff().dt.total_seconds() / 86400.0

    # Absolute changes
    for col in [
        "altitude_km",
        "velocity_kmh",
        "inclination_deg",
        "eccentricity",
        "mean_motion_rev_day",
        "bstar",
    ]:
        df[f"{col.split('_')[0]}_change"] = df[col].diff()

    # Rename for clarity
    rename_map = {
        "altitude_change": "altitude_change_km",
        "velocity_change": "speed_change_kmh",
        "inclination_change": "inclination_change_deg",
        "eccentricity_change": "eccentricity_change",
        "mean_change": "mean_motion_change",
        "bstar_change": "bstar_change",
    }
    df = df.rename(columns={k: v for k, v in rename_map.items() if k in df.columns})

    # Rate-normalized features (change per day)
    # Guard against division by zero (identical timestamps)
    with np.errstate(divide="ignore", invalid="ignore"):
        gap = df["time_gap_days"].replace(0, np.nan)
        df["altitude_rate_km_day"] = df["altitude_change_km"] / gap
        df["speed_rate_kmh_day"] = df["speed_change_kmh"] / gap
        df["inclination_rate_deg_day"] = df["inclination_change_deg"] / gap

    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    df.to_csv(output_path, index=False)
    print(f"[orbit_engine] Features saved to {output_path}")
    return df


# ---------------------------------------------------------------------------
# Ground-Station Visibility
# ---------------------------------------------------------------------------

GROUND_STATIONS = {
    "Bengaluru": {
        "lat": 12.9716,
        "lon": 77.5946,
        "elevation_m": 920,
        "description": "Bengaluru (Bangalore), India",
    },
    "Houston (JSC)": {
        "lat": 29.5597,
        "lon": -95.0890,
        "elevation_m": 19,
        "description": "NASA Johnson Space Center, Houston TX",
    },
    "Moscow (TsUP)": {
        "lat": 55.7522,
        "lon": 37.6156,
        "elevation_m": 156,
        "description": "Mission Control Center, Korolyov, Russia",
    },
}


def calculate_visibility_passes(
    sat: EarthSatellite,
    station: object = "Bengaluru",
    start_dt: Optional[datetime] = None,
    duration_hours: int = 24,
    min_elevation_deg: float = 10.0,
    time_step_seconds: int = 10,
) -> pd.DataFrame:
    """
    Calculate ISS geometric visibility windows above a ground station.
    Accepts station name (string in GROUND_STATIONS) or a station dictionary with
    keys: lat, lon, elevation_m, and optional name/description.

    Returns DataFrame with columns:
    rise_time, set_time, duration_min, max_elevation_deg,
    az_at_rise_deg, az_at_max_deg, az_at_set_deg.
    """
    if isinstance(station, dict):
        station_info = station
        station_name = station.get("name", "Custom Station")
    elif isinstance(station, str) and station in GROUND_STATIONS:
        station_info = GROUND_STATIONS[station]
        station_name = station
    else:
        raise ValueError(
            f"Unknown station: {station}. Available presets: {list(GROUND_STATIONS.keys())}"
        )

    if start_dt is None:
        start_dt = datetime.now(timezone.utc)

    if start_dt.tzinfo is None:
        start_dt = start_dt.replace(tzinfo=timezone.utc)
    site = (
        float(station_info["lat"]),
        float(station_info["lon"]),
        float(station_info.get("elevation_m", 0)),
    )
    begin = start_dt.timestamp()
    end = begin + duration_hours * 3600
    rows = []
    if not 0 < duration_hours <= 72 or not 0 < time_step_seconds <= 60:
        raise ValueError("Request 1–72 hours and a step up to 60 seconds")
    for p in passes(
        sat.model, begin - 1000, end + 1000, site, min_elevation_deg, time_step_seconds
    ):
        if p.end <= begin or p.rise >= end:
            continue
        rise_clipped = p.rise < begin
        set_clipped = p.end > end
        rise, finish = max(begin, p.rise), min(end, p.end)
        peak = np.clip(p.peak, rise, finish)
        alts, az, _ = look(sat.model, [rise, peak, finish], site)
        rows.append(
            dict(
                station=station_name,
                rise_time_utc=utc(rise),
                max_time_utc=utc(peak),
                set_time_utc=utc(finish),
                duration_min=(finish - rise) / 60,
                max_elevation_deg=max(float(alts[1]), min_elevation_deg),
                az_at_rise_deg=az[0],
                az_at_max_deg=az[1],
                az_at_set_deg=az[2],
                rise_clipped=bool(rise_clipped),
                set_clipped=bool(set_clipped),
                window_clipped=bool(rise_clipped or set_clipped),
            )
        )
    return pd.DataFrame(rows)


def format_visibility_passes_display(passes_df: pd.DataFrame) -> pd.DataFrame:
    """Format visibility pass table for UI display with explicit clipped-window labels."""
    df_table = passes_df.copy()
    rise_col = "Window Start / AOS (UTC)"
    set_col = "Window End / LOS (UTC)"
    rise_clipped = (
        df_table["rise_clipped"].astype(bool)
        if "rise_clipped" in df_table.columns
        else pd.Series(False, index=df_table.index)
    )
    set_clipped = (
        df_table["set_clipped"].astype(bool)
        if "set_clipped" in df_table.columns
        else pd.Series(False, index=df_table.index)
    )
    df_table[rise_col] = [
        ts.strftime("%Y-%m-%d %H:%M:%SZ") + (" (clipped)" if clip else "")
        for ts, clip in zip(df_table["rise_time_utc"], rise_clipped)
    ]
    df_table[set_col] = [
        ts.strftime("%Y-%m-%d %H:%M:%SZ") + (" (clipped)" if clip else "")
        for ts, clip in zip(df_table["set_time_utc"], set_clipped)
    ]
    table_cols = [
        rise_col,
        set_col,
        "DURATION (MIN)",
        "MAX ELEV (DEG)",
        "AOS AZIMUTH",
        "PEAK AZIMUTH",
        "LOS AZIMUTH",
    ]
    if "window_clipped" in df_table.columns:
        df_table["WINDOW STATUS"] = df_table["window_clipped"].map(
            lambda c: "CLIPPED" if bool(c) else "COMPLETE"
        )
        table_cols.append("WINDOW STATUS")
    df_table = df_table.rename(
        columns={
            "duration_min": "DURATION (MIN)",
            "max_elevation_deg": "MAX ELEV (DEG)",
            "az_at_rise_deg": "AOS AZIMUTH",
            "az_at_max_deg": "PEAK AZIMUTH",
            "az_at_set_deg": "LOS AZIMUTH",
        }
    )
    return df_table[table_cols]


def compute_elevation_profile(
    sat: EarthSatellite,
    station: object,
    rise_time: datetime,
    set_time: datetime,
    step_seconds: int = 20,
) -> pd.DataFrame:
    """
    Compute detailed elevation/azimuth profile for a single pass.
    Accepts station name (string in GROUND_STATIONS) or a station dictionary.
    """
    if isinstance(station, dict):
        station_info = station
    elif isinstance(station, str) and station in GROUND_STATIONS:
        station_info = GROUND_STATIONS[station]
    else:
        raise ValueError(f"Unknown station: {station}")

    site = (
        float(station_info["lat"]),
        float(station_info["lon"]),
        float(station_info.get("elevation_m", 0)),
    )
    if rise_time.tzinfo is None:
        rise_time = rise_time.replace(tzinfo=timezone.utc)
    if set_time.tzinfo is None:
        set_time = set_time.replace(tzinfo=timezone.utc)
    if step_seconds < 0.5 or not 0 < (set_time - rise_time).total_seconds() <= 86400:
        raise ValueError("Invalid time or sample interval.")
    times = np.arange(
        rise_time.timestamp() - 60, set_time.timestamp() + 60.01, step_seconds
    )
    alt, az, dist = look(sat.model, times, site)
    return pd.DataFrame(
        dict(
            time_utc=pd.to_datetime(times, unit="s", utc=True),
            elevation_deg=alt,
            azimuth_deg=az,
            range_km=dist,
        )
    )
