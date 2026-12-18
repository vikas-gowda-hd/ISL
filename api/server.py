"""FastAPI entrypoint, CORS, health/stations endpoints, routers, and 1 Hz WebSocket."""

from __future__ import annotations

import asyncio
import json
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone

from fastapi import FastAPI, HTTPException, Query, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from api.routes import ephemeris, labs, replay, reviews, weather
from api.schemas import json_safe_response, to_json_safe
from api.state import (
    build_telemetry_packet,
    get_results,
    get_run_id,
    get_tle_info,
    module_availability,
    parse_optional_utc,
)
from src.ephemeris_helpers import (
    format_ist_display,
    format_ist_iso,
    format_utc_display,
    format_utc_iso,
)
from src.geometry import BENGALURU, SITES, epoch, parse, utc
from src.orbit_engine import GROUND_STATIONS
from src.witness import ROOT

ALLOWED_ORIGINS = [
    "http://localhost:3000",
    "http://127.0.0.1:3000",
    "http://localhost:5173",
    "http://127.0.0.1:5173",
]


@asynccontextmanager
async def lifespan(_app: FastAPI):
    yield


app = FastAPI(
    title="Orbit Witness API",
    version="1.0.0",
    description="FastAPI scientific & telemetry backend over pure src/ modules for ISS (NORAD 25544).",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(ephemeris.router)
app.include_router(replay.router)
app.include_router(reviews.router)
app.include_router(weather.router)
app.include_router(labs.router)

_STATIC_DIR = ROOT / "static"
if _STATIC_DIR.is_dir():
    app.mount("/static", StaticFiles(directory=str(_STATIC_DIR)), name="static")

_WEB_DIST_DIR = ROOT / "web" / "dist"
_WEB_INDEX = _WEB_DIST_DIR / "index.html"
_WEB_ASSETS = _WEB_DIST_DIR / "assets"
if _WEB_ASSETS.is_dir():
    app.mount("/assets", StaticFiles(directory=str(_WEB_ASSETS)), name="assets")

_RESERVED_PREFIXES = ("api", "ws", "static", "docs", "redoc", "openapi.json", "assets")


@app.get("/api/health")
def health():
    now = datetime.now(timezone.utc)
    tle, src_label, src_kind = get_tle_info(refresh=False)
    tle_epoch_iso = None
    tle_age_h = None
    if tle is not None:
        satrec = parse(tle[1], tle[2])
        ep = utc(epoch(satrec))
        tle_epoch_iso = format_utc_iso(ep)
        tle_age_h = (now - ep).total_seconds() / 3600.0
    try:
        report = get_results()
        code_sha = report.get("code_sha256", {})
        run_id = report.get("run_id", get_run_id())
    except OSError:
        code_sha = {}
        run_id = get_run_id()

    modules = module_availability()
    overall = "ok" if all(m.get("available", False) for m in modules.values()) else "degraded"
    return json_safe_response(
        {
            "status": overall,
            "run_id": run_id,
            "code_sha256": code_sha,
            "tle_epoch_utc": tle_epoch_iso,
            "tle_age_hours": tle_age_h,
            "tle_source": src_label,
            "tle_source_kind": src_kind,
            "server_time_utc": format_utc_iso(now),
            "server_time_utc_display": format_utc_display(now),
            "server_time_ist": format_ist_iso(now),
            "server_time_ist_display": format_ist_display(now),
            "modules": modules,
        }
    )


@app.get("/api/stations")
def stations():
    site_map = [
        {
            "id": key.lower().replace(" ", "_").replace("(", "").replace(")", ""),
            "name": name,
            "lat": float(meta["lat"]),
            "lon": float(meta["lon"]),
            "alt_m": float(meta["elevation_m"]),
            "datum": "WGS-84 ellipsoidal",
            "description": meta["description"],
            "is_default": key == "Bengaluru",
        }
        for key, meta in GROUND_STATIONS.items()
        for name in (key,)
    ]
    return json_safe_response(
        {
            "run_id": get_run_id(),
            "datum": "WGS-84 ellipsoidal height (meters)",
            "default": {
                "name": "Bengaluru",
                "lat": float(BENGALURU[0]),
                "lon": float(BENGALURU[1]),
                "alt_m": float(BENGALURU[2]),
            },
            "sites": {
                name: {"lat": float(v[0]), "lon": float(v[1]), "alt_m": float(v[2])}
                for name, v in SITES.items()
            },
            "stations": site_map,
        }
    )


@app.websocket("/ws/iss-live")
async def ws_iss_live(
    websocket: WebSocket,
    lat: float = Query(default=12.9716, ge=-90.0, le=90.0),
    lon: float = Query(default=77.5946, ge=-180.0, le=180.0),
    alt_m: float = Query(default=920.0, ge=-500.0, le=10000.0),
    speed: float = Query(default=1.0, ge=0.0, le=3600.0),
    refresh: bool = Query(default=False),
):
    await websocket.accept()
    tle, src_label, src_kind = get_tle_info(refresh=refresh)
    if tle is None:
        await websocket.send_json({"error": "No valid ISS TLE is available."})
        await websocket.close(code=1011)
        return

    now = datetime.now(timezone.utc)
    satrec = parse(tle[1], tle[2])
    ep_dt = utc(epoch(satrec))
    # When cached TLE is outside 72h policy, start simulation at TLE epoch and label explicitly.
    sim_dt = ep_dt if abs((now - ep_dt).total_seconds()) > 72.0 * 3600.0 else now
    mode = "archived_epoch_frozen" if sim_dt == ep_dt and src_kind == "fallback_stale" else "live_stream"
    cur_lat, cur_lon, cur_alt = float(lat), float(lon), float(alt_m)
    cur_speed = float(speed)
    paused = False

    try:
        while True:
            packet = build_telemetry_packet(
                tle, src_label, src_kind, sim_dt, cur_lat, cur_lon, cur_alt, include_elements=False
            )
            packet["speed"] = cur_speed
            packet["paused"] = paused
            packet["mode"] = mode
            packet["run_id"] = get_run_id()
            await websocket.send_json(to_json_safe(packet))

            try:
                raw_msg = await asyncio.wait_for(websocket.receive_text(), timeout=1.0)
                cmd = json.loads(raw_msg)
                if isinstance(cmd, dict):
                    if "at_utc" in cmd and cmd["at_utc"]:
                        sim_dt = parse_optional_utc(str(cmd["at_utc"]))
                        mode = "scrubbed"
                    if "speed" in cmd:
                        cur_speed = max(0.0, min(3600.0, float(cmd["speed"])))
                    if "paused" in cmd:
                        paused = bool(cmd["paused"])
                    if "lat" in cmd:
                        cur_lat = max(-90.0, min(90.0, float(cmd["lat"])))
                    if "lon" in cmd:
                        cur_lon = max(-180.0, min(180.0, float(cmd["lon"])))
                    if "alt_m" in cmd:
                        cur_alt = max(-500.0, min(10000.0, float(cmd["alt_m"])))
                    if cmd.get("refresh"):
                        new_tle, new_label, new_kind = get_tle_info(refresh=True)
                        if new_tle is not None:
                            tle, src_label, src_kind = new_tle, new_label, new_kind
            except asyncio.TimeoutError:
                if not paused:
                    sim_dt = sim_dt + timedelta(seconds=cur_speed)
            except (json.JSONDecodeError, ValueError, TypeError):
                await websocket.send_json({"warning": "Ignored malformed control message."})
    except WebSocketDisconnect:
        return


@app.get("/")
def serve_root():
    if _WEB_INDEX.is_file():
        return FileResponse(str(_WEB_INDEX), media_type="text/html")
    return json_safe_response(
        {
            "service": "Orbit Witness API",
            "status": "ok",
            "run_id": get_run_id(),
            "frontend_hint": (
                "Built frontend not found at web/dist/index.html. "
                "Run 'npm --prefix web run build' for single-port serving, "
                "or 'npm --prefix web run dev' for live dev mode."
            ),
            "docs": "/docs",
            "health": "/api/health",
        }
    )


@app.get("/{full_path:path}")
def serve_spa_fallback(full_path: str):
    head = full_path.split("/", 1)[0]
    if head in _RESERVED_PREFIXES:
        raise HTTPException(status_code=404, detail="Not Found")
    if _WEB_DIST_DIR.is_dir():
        candidate = (_WEB_DIST_DIR / full_path).resolve()
        if candidate.is_relative_to(_WEB_DIST_DIR.resolve()) and candidate.is_file():
            return FileResponse(str(candidate))
    if _WEB_INDEX.is_file():
        return FileResponse(str(_WEB_INDEX), media_type="text/html")
    raise HTTPException(status_code=404, detail="Not Found")
