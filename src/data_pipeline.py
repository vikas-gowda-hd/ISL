"""
Data Pipeline Module
====================
Orchestrates the full data pipeline:
1. Process NASA OMNI2 space weather
2. Validate historical TLE data
3. Merge orbital features with space weather
4. Prepare training dataset for ML
"""

import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

import pandas as pd

from src.orbit_engine import (
    HISTORICAL_TLE_PATH,
    build_historical_features,
    build_historical_orbit_csv,
)
from src.space_weather import load_processed_space_weather, process_space_weather

BASE_DIR = Path(__file__).resolve().parent.parent
COMBINED_PATH = str(BASE_DIR / "data" / "processed" / "iss_combined_dataset.csv")
FEATURES_PATH = str(BASE_DIR / "data" / "processed" / "iss_historical_features.csv")
ORBIT_PATH = str(BASE_DIR / "data" / "processed" / "iss_historical_orbit.csv")
WEATHER_PATH = str(BASE_DIR / "data" / "processed" / "space_weather_daily.csv")
RAW_WEATHER_PATH = str(BASE_DIR / "data" / "raw" / "space_weather" / "nasa_omni_data..txt")
CANDIDATES_PATH = str(BASE_DIR / "data" / "processed" / "iss_orbital_candidates.csv")
MODEL_PATH = str(BASE_DIR / "models" / "isolation_forest.joblib")


def run_full_pipeline(
    force_reprocess: bool = False,
    output_dir: Optional[str] = None,
) -> dict:
    """
    Run the complete data pipeline with downstream cache invalidation and strict
    error propagation. When force_reprocess=True and output_dir is not provided,
    outputs are isolated under runs/pipeline_<utc>/ so published baseline files
    under data/processed/ are never overwritten silently.
    """
    status = {}
    if output_dir is not None:
        out_root = Path(output_dir)
    elif force_reprocess:
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        out_root = BASE_DIR / "runs" / f"pipeline_{stamp}"
    else:
        out_root = BASE_DIR / "data" / "processed"
    out_root.mkdir(parents=True, exist_ok=True)

    weather_out = str(out_root / "space_weather_daily.csv")
    orbit_out = str(out_root / "iss_historical_orbit.csv")
    features_out = str(out_root / "iss_historical_features.csv")
    combined_out = str(out_root / "iss_combined_dataset.csv")

    upstream_rebuilt = force_reprocess

    # Step 1: Process space weather
    if force_reprocess or not os.path.exists(weather_out):
        df_weather = process_space_weather(
            raw_path=RAW_WEATHER_PATH,
            output_path=weather_out,
        )
        status["space_weather"] = f"OK — {len(df_weather)} records"
        upstream_rebuilt = True
    else:
        df_weather = load_processed_space_weather(weather_out)
        status["space_weather"] = f"Loaded from cache — {len(df_weather)} records"

    # Step 2: Build historical orbit dataset
    orbit_rebuilt = force_reprocess
    if force_reprocess or not os.path.exists(orbit_out):
        if not os.path.exists(HISTORICAL_TLE_PATH):
            raise FileNotFoundError(f"TLE file missing at {HISTORICAL_TLE_PATH}")
        df_orbit = build_historical_orbit_csv(
            tle_path=HISTORICAL_TLE_PATH,
            output_path=orbit_out,
        )
        status["historical_orbit"] = f"OK — {len(df_orbit)} TLE epochs"
        orbit_rebuilt = True
        upstream_rebuilt = True
    else:
        df_orbit = pd.read_csv(orbit_out, parse_dates=["timestamp"])
        df_orbit["timestamp"] = pd.to_datetime(df_orbit["timestamp"], utc=True)
        status["historical_orbit"] = f"Loaded from cache — {len(df_orbit)} records"

    # Step 3: Build historical features (invalidate when orbit stage rebuilt)
    if orbit_rebuilt or not os.path.exists(features_out):
        df_features = build_historical_features(
            orbit_path=orbit_out,
            output_path=features_out,
        )
        status["features"] = f"OK — {len(df_features)} records"
        upstream_rebuilt = True
    else:
        df_features = pd.read_csv(features_out, parse_dates=["timestamp"])
        df_features["timestamp"] = pd.to_datetime(df_features["timestamp"], utc=True)
        status["features"] = f"Loaded from cache — {len(df_features)} records"

    # Step 4: Merge orbital features with space weather (invalidate when any upstream stage rebuilt)
    if upstream_rebuilt or not os.path.exists(combined_out):
        df_combined = merge_orbital_weather(df_features, df_weather)
        df_combined.to_csv(combined_out, index=False)
        matched = df_combined["Kp"].notna().sum() if "Kp" in df_combined.columns else 0
        if len(df_combined) == 0:
            raise RuntimeError("Combined dataset is empty after merging features and weather.")
        status["combined"] = (
            f"OK — {len(df_combined)} records, "
            f"{matched} with weather data ({matched/len(df_combined):.0%})"
        )
    else:
        df_combined = pd.read_csv(combined_out, parse_dates=["timestamp"])
        df_combined["timestamp"] = pd.to_datetime(df_combined["timestamp"], utc=True)
        matched = df_combined["Kp"].notna().sum() if "Kp" in df_combined.columns else 0
        status["combined"] = (
            f"Loaded from cache — {len(df_combined)} records, "
            f"{matched} with weather data"
        )

    status["output_dir"] = str(out_root)
    return status


def merge_orbital_weather(
    df_features: pd.DataFrame,
    df_weather: pd.DataFrame,
) -> pd.DataFrame:
    """
    Left-join orbital features onto daily OMNI2 data by UTC calendar date.

    Scientific note: OMNI2 daily values are averages over a whole UTC day.
    The TLE epoch is an instantaneous estimate. This join provides
    environmental context for the day of each TLE epoch — not an
    epoch-exact measurement.
    """
    df_feat = df_features.copy()
    df_feat["_join_date"] = pd.to_datetime(df_feat["timestamp"], utc=True).dt.strftime("%Y-%m-%d")

    df_weath = df_weather.copy()
    df_weath["_join_date"] = pd.to_datetime(df_weath["date"], utc=True).dt.strftime("%Y-%m-%d")

    weather_cols = [
        "_join_date",
        "scalar_B_nT", "Bz_GSM_nT",
        "plasma_temperature_K", "proton_density_cm3",
        "solar_wind_speed_km_s", "flow_pressure_nPa",
        "kp_scaled", "Kp", "Dst_nT", "Ap_nT", "F10_7_sfu",
    ]
    weather_cols = [c for c in weather_cols if c in df_weath.columns]

    df_merged = df_feat.merge(
        df_weath[weather_cols],
        on="_join_date",
        how="left",
    )
    df_merged = df_merged.drop(columns=["_join_date"], errors="ignore")

    n_joined = df_merged["Kp"].notna().sum() if "Kp" in df_merged.columns else 0
    print(f"[data_pipeline] Merged: {len(df_merged)} orbital records, "
          f"{n_joined} with weather data ({n_joined/len(df_merged):.0%})")

    df_merged = df_merged.sort_values("timestamp").reset_index(drop=True)
    return df_merged


def get_pipeline_status() -> dict:
    """Return current status of each data file."""
    files = {
        "OMNI2 raw data": RAW_WEATHER_PATH,
        "Historical TLE": HISTORICAL_TLE_PATH,
        "Space weather CSV": WEATHER_PATH,
        "Historical orbit CSV": ORBIT_PATH,
        "Historical features CSV": FEATURES_PATH,
        "Combined dataset CSV": COMBINED_PATH,
        "Anomaly candidates CSV": CANDIDATES_PATH,
        "Isolation Forest model": MODEL_PATH,
    }
    status = {}
    for label, path in files.items():
        if os.path.exists(path):
            size = os.path.getsize(path)
            status[label] = f"Present ({size:,} bytes)"
        else:
            status[label] = "Missing"
    return status


if __name__ == "__main__":
    print("Running full data pipeline...")
    status = run_full_pipeline()
    for step, msg in status.items():
        print(f"  {step}: {msg}")
