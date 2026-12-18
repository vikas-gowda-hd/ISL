"""Space weather (OMNI2) and causal as-of vs retrospective altitude forecast routes."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Literal, Optional

import pandas as pd
from fastapi import APIRouter, HTTPException, Query

from api.schemas import json_safe_response
from api.state import get_csv, get_results, get_run_id, load_legacy_csv
from src.ephemeris_helpers import format_utc_iso
from src.weather_model import WEATHER_LAG_BUFFER_DAYS, boost_proxy
from src.witness import DATA

router = APIRouter(prefix="/api/weather", tags=["weather"])

LEGACY_WEATHER_EXPECTED = (
    "date",
    "Kp",
    "Ap_nT",
    "F10_7_sfu",
    "Dst_nT",
    "solar_wind_speed_km_s",
    "proton_density_cm3",
    "scalar_B_nT",
    "Bz_GSM_nT",
)


@router.get("/space-environment")
def get_space_environment(
    source: Literal["legacy", "modern"] = Query(default="legacy"),
):
    if source == "legacy":
        df = load_legacy_csv("space_weather_daily.csv")
        if df is None:
            raise HTTPException(
                status_code=503,
                detail="data/processed/space_weather_daily.csv is missing.",
            )
        expected = LEGACY_WEATHER_EXPECTED
        summary_cols = ("F10_7_sfu", "Kp", "Dst_nT", "Ap_nT", "solar_wind_speed_km_s", "proton_density_cm3")
        mode = "omni2_legacy_daily_1998_1999"
    else:
        wpath = DATA / "weather.csv"
        if not wpath.is_file():
            raise HTTPException(status_code=503, detail="data/witness/weather.csv is missing.")
        df = pd.read_csv(wpath)
        expected = ("day", "kp", "ap", "f107", "dst", "wind")
        summary_cols = ("f107", "kp", "dst", "ap", "wind")
        mode = "omni2_modern_daily_2024_2026"

    missing_columns = [c for c in expected if c not in df.columns]
    summary = {}
    for col in summary_cols:
        if col in df.columns:
            s = pd.to_numeric(df[col], errors="coerce").dropna()
            summary[col] = {
                "mean": float(s.mean()) if not s.empty else None,
                "min": float(s.min()) if not s.empty else None,
                "max": float(s.max()) if not s.empty else None,
                "valid_days": int(len(s)),
                "missing_days": int(len(df) - len(s)),
            }
        else:
            summary[col] = None

    return json_safe_response(
        {
            "run_id": get_run_id(),
            "source": source,
            "mode": mode,
            "computed_at_utc": format_utc_iso(datetime.now(timezone.utc)),
            "row_count": int(len(df)),
            "missing_columns": missing_columns,
            "summary": summary,
            "rows": df.to_dict(orient="records"),
        }
    )


@router.get("/altitude-study")
def get_altitude_study(
    lead: Optional[int] = Query(default=None, ge=1, le=7),
    boost_alt_km: float = Query(default=410.0, ge=150.0, le=500.0),
    boost_dv_m_s: float = Query(default=1.0, ge=0.0, le=10.0),
):
    metrics_df = get_csv("height_metrics")
    preds_df = get_csv("height_predictions")
    lags_df = get_csv("weather_lags")
    report = get_results()

    preds_view = preds_df if lead is None else preds_df[preds_df["lead"] == lead]
    if "year" in preds_view.columns:
        preds_2026 = preds_view[preds_view["year"] == 2026]
    else:
        preds_2026 = preds_view
    delta_sma_km, opp_apsis_km = boost_proxy(boost_alt_km, boost_dv_m_s)

    return json_safe_response(
        {
            "run_id": report.get("run_id", get_run_id()),
            "mode": report.get("parameters", {}).get("height_backtest_mode", "as_of"),
            "weather_lag_buffer_days": report.get("parameters", {}).get(
                "weather_lag_buffer_days", WEATHER_LAG_BUFFER_DAYS
            ),
            "computed_at_utc": format_utc_iso(datetime.now(timezone.utc)),
            "height_metrics": metrics_df.to_dict(orient="records"),
            "height_backtest_comparison": report.get("height_backtest_comparison"),
            "weather_lags": lags_df.to_dict(orient="records"),
            "predictions_lead_filter": lead,
            "predictions_2026": preds_2026.to_dict(orient="records"),
            "boost_proxy": {
                "starting_alt_km": boost_alt_km,
                "prograde_dv_m_s": boost_dv_m_s,
                "delta_sma_km": delta_sma_km,
                "opposite_apsis_rise_km": opp_apsis_km,
                "note": "Two-body circular impulse illustration; ignores drag and finite burn duration.",
            },
        }
    )
