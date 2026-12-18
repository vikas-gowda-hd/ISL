"""Pydantic v2 request/response models and strict JSON-safe serializers."""

from __future__ import annotations

import math
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Literal, Optional

import numpy as np
import pandas as pd
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field


def to_json_safe(obj: Any) -> Any:
    """Recursively convert NumPy/Pandas/datetime values to strict RFC-8259 JSON values."""
    if obj is None:
        return None
    if isinstance(obj, bool):
        return obj
    if isinstance(obj, np.bool_):
        return bool(obj)
    if isinstance(obj, (int, np.integer)):
        return int(obj)
    if isinstance(obj, (float, np.floating)):
        val = float(obj)
        return val if math.isfinite(val) else None
    if isinstance(obj, str):
        return obj
    if isinstance(obj, Path):
        return str(obj)
    if isinstance(obj, pd.Timestamp):
        if pd.isna(obj):
            return None
        dt = obj.to_pydatetime()
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")
    if isinstance(obj, datetime):
        dt = obj if obj.tzinfo is not None else obj.replace(tzinfo=timezone.utc)
        return dt.isoformat().replace("+00:00", "Z")
    if isinstance(obj, np.ndarray):
        return [to_json_safe(v) for v in obj.tolist()]
    if isinstance(obj, pd.DataFrame):
        return [to_json_safe(row) for row in obj.to_dict(orient="records")]
    if isinstance(obj, pd.Series):
        return [to_json_safe(v) for v in obj.tolist()]
    if isinstance(obj, (list, tuple)):
        return [to_json_safe(v) for v in obj]
    if isinstance(obj, dict):
        return {str(k): to_json_safe(v) for k, v in obj.items()}
    try:
        if pd.isna(obj):
            return None
    except (TypeError, ValueError):
        pass
    return str(obj)


def json_safe_response(payload: Any, status_code: int = 200) -> JSONResponse:
    """Return a JSONResponse with all NaN/Inf/NumPy values sanitized."""
    return JSONResponse(content=to_json_safe(payload), status_code=status_code)


class ReplayRequest(BaseModel):
    archive: Literal["assembly", "modern"] = "assembly"
    update_idx: Optional[int] = None
    epoch_iso: Optional[str] = None
    lat: float = Field(default=12.9716, ge=-90.0, le=90.0)
    lon: float = Field(default=77.5946, ge=-180.0, le=180.0)
    alt_m: float = Field(default=920.0, ge=-500.0, le=10000.0)
    min_elev_deg: float = Field(default=10.0, ge=0.0, lt=90.0)
    slot_seconds: float = Field(default=30.0, gt=0.0, le=600.0)
    min_step_s: float = Field(default=0.25, ge=0.01, le=60.0)
    pass_idx: int = Field(default=0, ge=0)


class ObservationLocation(BaseModel):
    name: str = Field(..., min_length=1, max_length=64)
    lat: float = Field(default=12.9716, ge=-90.0, le=90.0)
    lon: float = Field(default=77.5946, ge=-180.0, le=180.0)
    alt_m: float = Field(default=920.0, ge=-500.0, le=10000.0)
    horizon_mask_deg: list[float] = Field(default_factory=lambda: [0.0] * 8, min_length=8, max_length=8)
    cloud_pct: Optional[float] = Field(default=None, ge=0.0, le=100.0)


class ObservationRequest(BaseModel):
    locations: list[ObservationLocation] = Field(..., min_length=1, max_length=8)
    source: Literal["archive", "latest"] = "archive"
    epoch_idx: Optional[int] = None
    pass_idx: int = Field(default=0, ge=0)
    min_elev_deg: float = Field(default=10.0, ge=0.0, lt=90.0)
    optical: bool = False
    cloud_limit_pct: float = Field(default=60.0, ge=0.0, le=100.0)


class TwoCameraSite(BaseModel):
    lat: float = Field(..., ge=-90.0, le=90.0)
    lon: float = Field(..., ge=-180.0, le=180.0)
    alt_m: float = Field(default=0.0, ge=-500.0, le=10000.0)


class MeasuredRay(BaseModel):
    timestamp_utc: str
    azimuth_deg: float = Field(..., ge=0.0, le=360.0)
    elevation_deg: float = Field(..., ge=0.0, le=90.0)


class TwoCameraRequest(BaseModel):
    mode: Literal["simulated", "measured"] = "simulated"
    camera_a: TwoCameraSite = Field(
        default_factory=lambda: TwoCameraSite(lat=12.9716, lon=77.5946, alt_m=920.0)
    )
    camera_b: TwoCameraSite = Field(
        default_factory=lambda: TwoCameraSite(lat=12.2958, lon=76.6394, alt_m=770.0)
    )
    epoch_idx: Optional[int] = None
    pass_idx: int = Field(default=0, ge=0)
    sigma_deg: float = Field(default=0.15, ge=0.0, le=10.0)
    clock_skew_s: float = Field(default=0.0, ge=-60.0, le=60.0)
    n_trials: int = Field(default=300, ge=1, le=10000)
    measured_a: Optional[MeasuredRay] = None
    measured_b: Optional[MeasuredRay] = None
