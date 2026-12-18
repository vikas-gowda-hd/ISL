"""Streamlit integration tests exercising both original and research navigation."""

import pytest
from streamlit.testing.v1 import AppTest
from src.witness import ROOT
from src.console import PAGES


@pytest.fixture(scope="module")
def app():
    with pytest.MonkeyPatch.context() as mp:
        mp.setenv("ORBIT_OFFLINE", "1")
        mp.chdir(ROOT)
        yield AppTest.from_file(str(ROOT / "app.py"), default_timeout=45).run()


def clean(a):
    assert not list(a.exception), [x.message for x in a.exception]
    assert not list(a.error), [x.value for x in a.error]


def view(a, name):
    a.sidebar.radio[0].set_value(name).run()
    clean(a)


def test_navigation(app):
    pages = app.sidebar.radio[0].options
    assert len(pages) == 16 and pages[:8] == PAGES
    for page in pages:
        view(app, page)
        if page == "Topocentric Ground Passes":
            app.button[0].click().run()
            clean(app)
            assert app.session_state["passes_df"] is not None


def test_modern_routing(app):
    view(app, "Change review")
    app.selectbox[0].select("Modern · 2024–26").run()
    app.selectbox[1].select("Test").run()
    app.selectbox[2].select("Silent change").run()
    clean(app)
    app.button[0].click().run()
    clean(app)
    assert app.sidebar.radio[0].value == "Pass replay"
    assert app.selectbox[0].value == "Modern · 2024–26"
    assert "16 Apr 2026" in app.selectbox[1].format_func(app.selectbox[1].value)
    app.slider[1].set_value(60).run()
    clean(app)


def test_alternate_modes(app):
    view(app, "Two-camera lab")
    next(x for x in app.radio if x.label == "Input").set_value(
        "Measured bearings"
    ).run()
    clean(app)
    assert len(app.info) > 0
    view(app, "Observation planner")
    app.toggle[0].set_value(True).run()
    clean(app)
    view(app, "Weather & altitude")
    app.slider[0].set_value(2).run()
    clean(app)
    view(app, "Stress lab")
    app.slider[0].set_value(0).run()
    clean(app)


def test_f5_anomaly_cutoff_slider_updates_kpis(app):
    import re

    view(app, "Unsupervised Anomaly Screening")
    slider = next(s for s in app.slider if s.key == "anomaly_score_cutoff")

    def filtered_count():
        md = "\n".join(m.value for m in app.markdown)
        m = re.search(r"Candidate Flags Filtered.*?telemetry-value[^>]*>(\d+)\s*/\s*935", md, re.S)
        assert m is not None, "Candidate Flags Filtered KPI card not found"
        return int(m.group(1))

    # Default 0.00 -> baseline 56 flags
    slider.set_value(0.0).run()
    clean(app)
    assert filtered_count() == 56
    # Extreme low cutoff -0.35 -> 0 flags and empty dataframe
    slider.set_value(-0.35).run()
    clean(app)
    assert filtered_count() == 0
    assert len(app.dataframe[0].value) == 0
    # High cutoff +0.10 -> strictly more than 56 flags
    slider.set_value(0.10).run()
    clean(app)
    assert filtered_count() > 56


def test_f6_orbital_dynamics_rates_and_empty_date(app):
    import json
    from datetime import date

    view(app, "Orbital Dynamics Analytics")
    rates_chart = app.get("plotly_chart")[3]
    spec = json.loads(rates_chart.proto.spec)
    assert len(spec["data"]) == 4

    app.date_input[0].set_value((date(1999, 6, 25), date(1999, 6, 25))).run()
    clean(app)
    assert any("No historical orbital epochs" in w.value for w in app.warning)


def test_f7_custom_review_floor_forwarded_to_replay(app):
    view(app, "Change review")
    app.selectbox[0].select("Modern · 2024–26").run()
    app.selectbox[1].select("Test").run()
    app.selectbox[2].select("Silent change").run()
    app.number_input[0].set_value(0.60).run()
    clean(app)
    app.button[0].click().run()
    clean(app)
    assert app.sidebar.radio[0].value == "Pass replay"
    md = "\n".join(m.value for m in app.markdown)
    assert "Custom floor 0.60 s" in md
    assert "default 0.25 s" in md


def test_f11_isolated_missing_artifact_error_isolation(tmp_path):
    import shutil

    partial_dir = tmp_path / "partial_run"
    partial_dir.mkdir()
    ev = ROOT / "evidence"
    for item in ev.iterdir():
        if item.name == "weather_lags.csv":
            continue
        if item.is_file():
            shutil.copy2(item, partial_dir / item.name)

    with pytest.MonkeyPatch.context() as mp:
        mp.setenv("ORBIT_OFFLINE", "1")
        mp.setenv("ORBIT_WITNESS_RUN_DIR", str(partial_dir))
        mp.chdir(ROOT)
        a = AppTest.from_file(str(ROOT / "app.py"), default_timeout=45).run()
        view(a, "Observation planner")
        view(a, "Two-camera lab")
        a.sidebar.radio[0].set_value("Weather & altitude").run()
        assert any("weather_lags.csv" in e.value for e in a.error)


def test_f15_live_track_antimeridian_breaks(app):
    import json

    view(app, "Live Ephemeris & Orbit Track")
    # Extend horizon so the track reliably crosses ±180°.
    app.slider[0].set_value(6.0).run()
    clean(app)
    fig_spec = json.loads(app.get("plotly_chart")[0].proto.spec)
    future_trace = next(tr for tr in fig_spec["data"] if "Propagated Vector" in tr.get("name", ""))
    assert None in future_trace["lon"]


def test_f7_review_floor_persists_across_page_navigation(app):
    view(app, "Change review")
    app.selectbox[0].select("Modern · 2024–26").run()
    app.number_input[0].set_value(0.55).run()
    clean(app)
    view(app, "Pass replay")
    view(app, "Change review")
    assert app.number_input[0].value == pytest.approx(0.55)


def test_f11_weather_missing_columns_shows_warning():
    import pandas as pd
    import streamlit as st

    real_read_csv = pd.read_csv

    def _stripped_weather_read(filepath_or_buffer, *args, **kwargs):
        df = real_read_csv(filepath_or_buffer, *args, **kwargs)
        if isinstance(filepath_or_buffer, str) and filepath_or_buffer.endswith("space_weather_daily.csv"):
            return df.drop(columns=["Kp", "F10_7_sfu", "Dst_nT"], errors="ignore")
        return df

    st.cache_data.clear()
    try:
        with pytest.MonkeyPatch.context() as mp:
            mp.setenv("ORBIT_OFFLINE", "1")
            mp.chdir(ROOT)
            mp.setattr(pd, "read_csv", _stripped_weather_read)
            a = AppTest.from_file(str(ROOT / "app.py"), default_timeout=45).run()
            view(a, "Space Environment & Weather")
            warn_text = " ".join(w.value for w in a.warning)
            for col in ("Kp", "F10_7_sfu", "Dst_nT"):
                assert col in warn_text
            md_text = " ".join(m.value for m in a.markdown)
            assert "Missing" in md_text
    finally:
        st.cache_data.clear()


def test_f13_clipped_pass_labels_and_clock_note(app):
    from datetime import datetime, timezone
    import pandas as pd
    from src.orbit_engine import format_visibility_passes_display

    sample = pd.DataFrame(
        [
            {
                "rise_time_utc": datetime(2026, 12, 18, 10, 0, 0, tzinfo=timezone.utc),
                "set_time_utc": datetime(2026, 12, 18, 10, 8, 0, tzinfo=timezone.utc),
                "duration_min": 8.0,
                "max_elevation_deg": 42.5,
                "az_at_rise_deg": 180.0,
                "az_at_max_deg": 90.0,
                "az_at_set_deg": 10.0,
                "rise_clipped": True,
                "set_clipped": False,
                "window_clipped": True,
            },
            {
                "rise_time_utc": datetime(2026, 12, 18, 12, 0, 0, tzinfo=timezone.utc),
                "set_time_utc": datetime(2026, 12, 18, 12, 9, 0, tzinfo=timezone.utc),
                "duration_min": 9.0,
                "max_elevation_deg": 61.0,
                "az_at_rise_deg": 200.0,
                "az_at_max_deg": 110.0,
                "az_at_set_deg": 20.0,
                "rise_clipped": False,
                "set_clipped": False,
                "window_clipped": False,
            },
        ]
    )
    formatted = format_visibility_passes_display(sample)
    assert "(clipped)" in formatted.loc[0, "Window Start / AOS (UTC)"]
    assert "(clipped)" not in formatted.loc[0, "Window End / LOS (UTC)"]
    assert formatted.loc[0, "WINDOW STATUS"] == "CLIPPED"
    assert "(clipped)" not in formatted.loc[1, "Window Start / AOS (UTC)"]
    assert "(clipped)" not in formatted.loc[1, "Window End / LOS (UTC)"]
    assert formatted.loc[1, "WINDOW STATUS"] == "COMPLETE"

    view(app, "Mission Overview")
    captions = " ".join(c.value for c in app.sidebar.caption)
    assert "Orbit snapshot computed at" in captions
    assert "(Refresh to recompute)" in captions

