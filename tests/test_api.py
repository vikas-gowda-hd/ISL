"""Comprehensive FastAPI + WebSocket test suite using TestClient (offline-safe)."""

from __future__ import annotations

import json
import math
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from api.server import app
from src.witness import ROOT


@pytest.fixture(scope="module")
def client():
    with pytest.MonkeyPatch.context() as mp:
        mp.setenv("ORBIT_OFFLINE", "1")
        with TestClient(app) as tc:
            yield tc


def _strict_json(resp):
    assert resp.status_code == 200, resp.text
    # Ensure strict RFC-8259 JSON with no NaN / Infinity tokens.
    return json.loads(resp.text, parse_constant=lambda c: (_ for _ in ()).throw(AssertionError(f"Non-finite JSON token: {c}")))


def test_no_streamlit_or_app_imports_in_api():
    api_dir = ROOT / "api"
    for py_file in sorted(Path(api_dir).rglob("*.py")):
        src = py_file.read_text(encoding="utf-8")
        assert "import streamlit" not in src, py_file
        assert "from streamlit" not in src, py_file
        assert "import app" not in src, py_file
        assert "from app import" not in src, py_file


def test_health_and_stations(client):
    health = _strict_json(client.get("/api/health"))
    assert health["status"] == "ok"
    assert health["run_id"] == "post_audit_verified"
    assert "server_time_utc" in health and "server_time_ist" in health
    assert health["tle_source_kind"] in ("live", "cached_offline", "fallback_stale")
    for mod_key in (
        "ephemeris",
        "witness_snapshot",
        "replay",
        "reviews",
        "legacy_weather",
        "altitude_study",
        "position_disagreement",
        "stress",
        "benchmark",
    ):
        assert health["modules"][mod_key]["available"] is True, mod_key

    stations = _strict_json(client.get("/api/stations"))
    assert "WGS-84" in stations["datum"]
    assert stations["default"]["name"] == "Bengaluru"
    assert stations["default"]["alt_m"] == 920.0
    assert len(stations["stations"]) >= 3

    world = _strict_json(client.get("/static/world_110m.json"))
    assert world["type"] == "Topology"
    assert "land" in world["objects"]


def test_single_port_spa_serving_and_api_404(client):
    web_index = ROOT / "web" / "dist" / "index.html"
    root_resp = client.get("/")
    assert root_resp.status_code == 200
    if web_index.is_file():
        assert "text/html" in root_resp.headers["content-type"]
        assert "Orbit Witness" in root_resp.text
        spa_resp = client.get("/pass-replay")
        assert spa_resp.status_code == 200
        assert "text/html" in spa_resp.headers["content-type"]
    else:
        body = root_resp.json()
        assert "frontend_hint" in body

    miss = client.get("/api/does-not-exist")
    assert miss.status_code == 404
    assert "application/json" in miss.headers["content-type"]
    assert miss.json()["detail"] == "Not Found"


def test_ws_iss_live_and_control_message(client):
    with client.websocket_connect("/ws/iss-live?lat=12.9716&lon=77.5946&alt_m=920&speed=1") as ws:
        frame = json.loads(
            ws.receive_text(),
            parse_constant=lambda c: (_ for _ in ()).throw(AssertionError(f"Non-finite JSON: {c}")),
        )
        assert math.isfinite(frame["lat"]) and -90.0 <= frame["lat"] <= 90.0
        assert math.isfinite(frame["lon"]) and -180.0 <= frame["lon"] <= 180.0
        assert math.isfinite(frame["alt_km"]) and 150.0 < frame["alt_km"] < 600.0
        assert len(frame["ecef_km"]) == 3 and all(math.isfinite(v) for v in frame["ecef_km"])
        assert "status_sentence" in frame and "station_look" in frame

        # Send time-warp + scrub command without dropping the socket.
        ws.send_text(json.dumps({"speed": 60, "at_utc": "2026-12-18T12:00:00Z", "paused": True}))
        frame2 = json.loads(ws.receive_text())
        assert frame2["speed"] == 60.0
        assert frame2["paused"] is True
        assert frame2["timestamp_utc"].startswith("2026-12-18T12:00:00")


def test_ephemeris_snapshot_track_and_passes(client):
    snap = _strict_json(client.get("/api/ephemeris/snapshot"))
    assert snap["run_id"] == "post_audit_verified"
    assert "computed_at_utc" in snap and "tle_age_hours" in snap
    assert "elements" in snap and "inclination_deg" in snap["elements"]

    track = _strict_json(client.get("/api/ephemeris/track?minutes=360&step_s=30"))
    assert track["segment_count"] >= 2
    for seg in track["segments"]:
        for a, b in zip(seg, seg[1:]):
            assert abs(b["lon"] - a["lon"]) <= 180.0

    pass_resp = _strict_json(client.get("/api/ephemeris/passes?hours=48&min_elev_deg=10&include_profiles=true"))
    assert pass_resp["count"] > 0
    for p in pass_resp["passes"]:
        for flag in ("rise_clipped", "set_clipped", "window_clipped"):
            assert isinstance(p[flag], bool)
        assert "UTC" in p["peak_utc_display"] and "IST" in p["peak_ist_display"]
        assert "profile" in p and len(p["profile"]) > 0


def test_replay_assembly_and_reversed_modern_update(client):
    asm_updates = _strict_json(client.get("/api/replay/updates?archive=assembly"))
    assert asm_updates["eligible_count"] > 0
    asm_featured = asm_updates["featured"][0]
    assert "24 Nov 1998" in asm_featured["label"]

    asm_replay = _strict_json(
        client.post(
            "/api/replay/run",
            json={
                "archive": "assembly",
                "update_idx": asm_featured["update_idx"],
                "lat": 12.9716,
                "lon": 77.5946,
                "alt_m": 920.0,
                "min_elev_deg": 10.0,
                "slot_seconds": 30.0,
                "min_step_s": 0.60,
            },
        )
    )
    assert abs(asm_replay["peak_shift_s"] - 216.218) < 0.05
    assert asm_replay["prior_overlap_s"] == pytest.approx(0.0, abs=1e-6)
    assert asm_replay["updated_overlap_s"] == pytest.approx(30.0, abs=1e-6)
    rc = asm_replay["review_classification"]
    assert rc["custom_min_step_s"] == 0.60 and rc["default_min_step_s"] == 0.25
    assert "1998" in asm_replay["branches"]["updated"]["peak_utc_display"]
    assert "IST" in asm_replay["branches"]["updated"]["peak_ist_display"]
    bc = asm_replay["benchmark_context"]
    assert (bc["new_closer"], bc["prior_closer"], bc["peak_ties"]) == (580, 312, 10)
    assert bc["slot_overlap_30s"]["equal"] == 901
    assert bc["slot_overlap_30s"]["improved"] == 1
    assert bc["slot_overlap_30s"]["worsened"] == 0

    # F10: Modern eligible list includes all 7 reversed-arrival updates and replay succeeds.
    mod_updates = _strict_json(client.get("/api/replay/updates?archive=modern"))
    assert mod_updates["reversed_arrivals_eligible"] == 7
    rev_update = next(u for u in mod_updates["updates"] if u["reversed_arrival"])
    mod_replay = _strict_json(
        client.post(
            "/api/replay/run",
            json={
                "archive": "modern",
                "update_idx": rev_update["update_idx"],
                "min_step_s": 0.50,
            },
        )
    )
    assert mod_replay["review_classification"]["custom_min_step_s"] == 0.50
    assert "UTC" in mod_replay["branches"]["updated"]["peak_utc_display"]

    csv_resp = client.get(f"/api/replay/export.csv?archive=assembly&update_idx={asm_featured['update_idx']}")
    assert csv_resp.status_code == 200
    assert "text/csv" in csv_resp.headers["content-type"]
    assert "angular_separation_deg" in csv_resp.text.splitlines()[0]

    tr_op = _strict_json(client.get("/api/replay/timing-reliability?mode=operational"))
    tr_retro = _strict_json(client.get("/api/replay/timing-reliability?mode=retrospective"))
    assert tr_op["position_operational_summary"]["6"]["reversed_arrivals_excluded"] == 7
    assert tr_retro["mode"] == "retrospective"


def test_reviews_dynamic_cutoff_and_tle_explorer(client):
    r_low = _strict_json(client.get("/api/reviews?archive=assembly&cutoff=-0.35"))
    r_zero = _strict_json(client.get("/api/reviews?archive=assembly&cutoff=0.0"))
    r_high = _strict_json(client.get("/api/reviews?archive=assembly&cutoff=0.10"))

    assert r_low["anomaly_screening"]["filtered_flags"] == 0
    assert r_zero["anomaly_screening"]["filtered_flags"] == 56
    assert r_high["anomaly_screening"]["filtered_flags"] > 56
    assert r_low["anomaly_screening"]["baseline_reference_label"] == "56 / 935"
    assert r_zero["anomaly_screening"]["baseline_reference_label"] == "56 / 935"

    tles = _strict_json(client.get("/api/analytics/tles?archive=modern&limit=10&search=25544"))
    assert tles["total"] > 0 and len(tles["rows"]) == 10
    # Default sort is newest-first (descending by epoch).
    assert tles["sort"] == "desc"
    assert str(tles["rows"][0]["stamp"]).startswith("2026-12")
    assert tles["rows"][0]["stamp"] >= tles["rows"][-1]["stamp"]


def test_analytics_dynamics_rates_and_empty_window(client):
    modern = _strict_json(client.get("/api/analytics/dynamics?archive=modern"))
    assert modern["archive"] == "modern"
    assert modern["empty"] is False
    assert modern["date_bounds"]["min"].startswith("2024")
    assert modern["date_bounds"]["max"].startswith("2026-12")
    assert "altitude_rate_km_day" in modern["rate_series"][0]
    assert "speed_rate_kmh_day" in modern["rate_series"][0]
    assert "inclination_rate_deg_day" in modern["rate_series"][0]
    assert "time_gap_days" in modern["rate_series"][0]

    empty = _strict_json(
        client.get("/api/analytics/dynamics?archive=assembly&start_date=1999-06-25&end_date=1999-06-25")
    )
    assert empty["empty"] is True
    assert empty["summary"]["mean_altitude_km"] is None
    assert empty["orbit_series"] == []

    full = _strict_json(client.get("/api/analytics/dynamics?archive=assembly"))
    assert full["empty"] is False
    assert full["summary"]["epochs"] == 936
    assert "speed_rate_kmh_day" in full["rate_series"][0]
    assert "inclination_rate_deg_day" in full["rate_series"][0]


def test_weather_labs_and_benchmark(client):
    weath = _strict_json(client.get("/api/weather/space-environment"))
    assert weath["missing_columns"] == []
    assert weath["row_count"] == 276

    alt = _strict_json(client.get("/api/weather/altitude-study?lead=1"))
    assert alt["mode"] == "as_of"
    assert alt["height_metrics"][0]["n"] == 291
    assert alt["height_backtest_comparison"] is not None

    obs = _strict_json(
        client.post(
            "/api/labs/observation",
            json={
                "locations": [
                    {"name": "A", "lat": 12.9716, "lon": 77.5946, "alt_m": 920.0, "horizon_mask_deg": [0] * 8},
                    {"name": "B", "lat": 12.9716, "lon": 77.5946, "alt_m": 920.0, "horizon_mask_deg": [20] * 8},
                ],
                "source": "archive",
            },
        )
    )
    assert len(obs["ranking"]) == 2
    assert "twilight_eligible" in obs["available_passes"][0]
    assert "observer_sun_deg" in obs["selected_pass"]

    cam = _strict_json(
        client.post(
            "/api/labs/two-camera",
            json={
                "mode": "simulated",
                "camera_a": {"lat": 12.9716, "lon": 77.5946, "alt_m": 920.0},
                "camera_b": {"lat": 12.2958, "lon": 76.6394, "alt_m": 770.0},
                "sigma_deg": 0.15,
                "clock_skew_s": 0.2,
                "n_trials": 50,
            },
        )
    )
    assert 150.0 < cam["unperturbed_central_height_km"] < 550.0
    assert "Unperturbed sightlines" in cam["height_label"]
    assert cam["monte_carlo"]["requested_draws"] == 50
    assert cam["monte_carlo"]["retained_draws"] > 0

    stress = _strict_json(client.get("/api/labs/stress"))
    assert stress["row_count"] > 0 and len(stress["summary"]) > 0

    bench = _strict_json(client.get("/api/benchmark"))
    assert bench["run_id"] == "post_audit_verified"
    pt = bench["results"]["pass_test"]
    assert (pt["new_closer"], pt["prior_closer"], pt["peak_ties"]) == (580, 312, 10)
    assert pt["slot_overlap_30s"]["equal"] == 901
    assert pt["slot_overlap_30s"]["improved"] == 1
    assert pt["slot_overlap_30s"]["worsened"] == 0
    assert "track_a_legacy" in bench["architecture"] and "track_b_modern" in bench["architecture"]
