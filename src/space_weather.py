"""
Space Weather Data Processing Module
Parses NASA OMNI2 daily data files, applies fill-value masking,
converts year+DOY to UTC dates, and saves processed CSV.
"""

import os
import pandas as pd
import numpy as np
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DEFAULT_RAW_PATH = str(BASE_DIR / "data" / "raw" / "space_weather" / "nasa_omni_data..txt")
DEFAULT_PROCESSED_PATH = str(BASE_DIR / "data" / "processed" / "space_weather_daily.csv")

# ---------------------------------------------------------------------------
# NASA OMNI2 fill values for the 13 selected columns
# Source: https://omniweb.gsfc.nasa.gov/omniweb/html/ow_data.html
# ---------------------------------------------------------------------------
FILL_VALUES = {
    "scalar_B_nT": 999.9,
    "Bz_GSM_nT": 999.9,
    "plasma_temperature_K": 9999999.0,
    "proton_density_cm3": 999.9,
    "solar_wind_speed_km_s": 9999.0,
    "flow_pressure_nPa": 99.99,
    "kp_scaled": 99,
    "Dst_nT": 99999,
    "Ap_nT": 999,
    "F10_7_sfu": 999.9,
}

# Column names matching the 13-column OMNI2 format file
COLUMN_NAMES = [
    "year",
    "day_of_year",
    "hour",
    "scalar_B_nT",
    "Bz_GSM_nT",
    "plasma_temperature_K",
    "proton_density_cm3",
    "solar_wind_speed_km_s",
    "flow_pressure_nPa",
    "kp_scaled",
    "Dst_nT",
    "Ap_nT",
    "F10_7_sfu",
]


def load_raw_omni2(filepath: str) -> pd.DataFrame:
    """
    Load the raw NASA OMNI2 .lst text file.
    Returns a DataFrame with column names applied.
    """
    path = Path(filepath)
    if not path.exists():
        raise FileNotFoundError(f"OMNI2 data file not found: {filepath}")

    df = pd.read_csv(
        filepath,
        sep=r"\s+",
        header=None,
        names=COLUMN_NAMES,
        engine="python",
    )
    return df


def apply_fill_values(df: pd.DataFrame, fill_values: dict | None = None) -> pd.DataFrame:
    """
    Replace NASA documented fill values with NaN.
    Preserves valid zero measurements.
    """
    df = df.copy()
    fills = FILL_VALUES if fill_values is None else fill_values
    for col, fill in fills.items():
        if col in df.columns:
            # Use absolute comparison for integer-like fills,
            # and near-equality for floats
            mask = df[col] >= fill * 0.9999
            df.loc[mask, col] = np.nan
    return df


def build_date_column(df: pd.DataFrame) -> pd.DataFrame:
    """
    Convert year + day_of_year to a proper UTC date.
    OMNI2 daily files have hour=0 (00:00 UTC).
    """
    df = df.copy()
    df["date"] = pd.to_datetime(
        df["year"].astype(str) + "-" + df["day_of_year"].astype(str),
        format="%Y-%j",
        utc=True,
    )
    return df


def compute_kp_numeric(df: pd.DataFrame) -> pd.DataFrame:
    """
    Compute human-readable Kp from OMNI's integer encoding.
    OMNI stores Kp*10 (e.g., 10→1.0, 13→1+≈1.3, 17→1−≈1.7, 20→2.0).
    Preserves raw kp_scaled column alongside numeric Kp.
    """
    df = df.copy()
    df["Kp"] = df["kp_scaled"] / 10.0
    # Mask where kp_scaled was fill
    df.loc[df["kp_scaled"].isna(), "Kp"] = np.nan
    return df


def process_space_weather(
    raw_path: str = DEFAULT_RAW_PATH,
    output_path: str = DEFAULT_PROCESSED_PATH,
    expected_rows: int | None = 276,
    date_bounds: tuple[str, str] | None = ("1998-11-20", "1999-08-22"),
    fill_values: dict | None = None,
) -> pd.DataFrame:
    """
    Full processing pipeline:
    1. Load raw OMNI2 text
    2. Apply fill-value masking
    3. Convert year+DOY to UTC date
    4. Compute Kp numeric
    5. Validate row counts and optional date bounds
    6. Save CSV

    Returns the processed DataFrame.
    """
    df = load_raw_omni2(raw_path)
    print(f"[space_weather] Loaded {len(df)} raw records from {raw_path}")
    if df.empty:
        raise ValueError(f"OMNI2 data file is empty: {raw_path}")

    df = apply_fill_values(df, fill_values=fill_values)
    df = build_date_column(df)
    df = compute_kp_numeric(df)

    # Reorder: date first
    ordered_cols = [
        "date",
        "year",
        "day_of_year",
        "hour",
        "scalar_B_nT",
        "Bz_GSM_nT",
        "plasma_temperature_K",
        "proton_density_cm3",
        "solar_wind_speed_km_s",
        "flow_pressure_nPa",
        "kp_scaled",
        "Kp",
        "Dst_nT",
        "Ap_nT",
        "F10_7_sfu",
    ]
    df = df[ordered_cols]

    if expected_rows is not None and len(df) != expected_rows:
        raise ValueError(f"Expected {expected_rows} OMNI2 records, got {len(df)}")
    if date_bounds is not None:
        lo_dt = pd.Timestamp(date_bounds[0], tz="UTC")
        hi_dt = pd.Timestamp(date_bounds[1], tz="UTC")
        if df["date"].min() < lo_dt or df["date"].max() > hi_dt:
            raise ValueError(
                f"OMNI2 dates {df['date'].min().date()}..{df['date'].max().date()} exceed bounds {lo_dt.date()}..{hi_dt.date()}"
            )
    print(f"[space_weather] Date range: {df['date'].min().date()} to {df['date'].max().date()}")
    print("[space_weather] Missing values per column:")
    print(df.isna().sum().to_string())

    # Save
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    df.to_csv(output_path, index=False)
    print(f"[space_weather] Saved to {output_path}")

    return df


def load_processed_space_weather(
    path: str = DEFAULT_PROCESSED_PATH,
) -> pd.DataFrame:
    """Load the processed space-weather CSV."""
    df = pd.read_csv(path, parse_dates=["date"])
    df["date"] = pd.to_datetime(df["date"], utc=True)
    return df


if __name__ == "__main__":
    df = process_space_weather()
    print("\nSample records:")
    print(df.head())
