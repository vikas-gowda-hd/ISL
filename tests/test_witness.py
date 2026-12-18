"""Reproduce the headline claims and check assumptions against independent code paths."""

import io
import json
import numpy as np
import pandas as pd
import pytest
from PIL import Image
from skyfield.api import EarthSatellite, wgs84

from src.geometry import (
    BENGALURU,
    DAY,
    SITES,
    TS,
    epoch,
    parse,
    look,
    match,
    passes,
    overlap,
    utc,
    ecef,
    lighting,
    triangulate,
    site_frame,
    teme,
)
from src.witness import (
    ROOT,
    RAW,
    study,
    explain,
    stress,
    SCENARIOS,
    source,
    elements,
    dedup,
    forecast_check,
    weather,
    events,
    sat_at,
    file_hash,
    physics,
)
from src.replay import intervals, replay_update, replay, profiles, pair_at, distinguish
from src.observation import mask_at, runs, panorama_mask, rank, triangulation_trial
from src.weather_model import boost_proxy, stats

E = ROOT / "evidence"
REPORT = json.loads((E / "results.json").read_text())


@pytest.fixture(scope="module")
def modern():
    return study(False)


@pytest.fixture(scope="module")
def hist():
    return study(True)


@pytest.fixture(scope="module")
def base():
    return dedup(elements(source())).reset_index(drop=True)


def test_reference_files():
    for directory, key in [(ROOT, "inputs"), (E, "csv_sha256")]:
        for path, digest in REPORT[key].items():
            assert file_hash(directory / path) == digest, path


def test_raw_precision(hist):
    lines = RAW.read_text().splitlines()[::2]
    assert len({a[18:32] for a in lines}) == 1000
    assert len(source(True)) == 936
    d = hist.df
    assert len(d) == 935 and d.flag.sum() == 56
    assert d.loc[d.flag, "stamp"].dt.date.nunique() == 20
    assert (~d.nlargest(5, "delta_s").flag).sum() == 3
    assert d.loc[d.gap_h < 0.5, "step"].sum() == 0


def test_modern_partitions(modern):
    d = modern.df
    assert len(source()) == 3068 and len(d) == 2870
    assert d.stamp.is_monotonic_increasing and d.stamp.is_unique
    assert (d.gap_h * 3600 >= 60).all()
    for label, year in [("Fit", 2024), ("Calibration", 2025), ("Test", 2026)]:
        assert (d[d.split == label].stamp.dt.year == year).all()
    train = d[d.split == "Fit"][modern.names]
    pd.testing.assert_series_equal(modern.centres, train.median())
    np.testing.assert_allclose(
        modern.model[0].mean_,
        train.fillna(train.median()).mean(),
        rtol=1e-9,
        atol=1e-12,
    )


def test_previous_weather_and_fill(modern):
    d = modern.df
    w = weather()
    assert w.kp.dropna().between(0, 9).all()
    assert w.f107.dropna().max() < 999
    assert w.loc[w.wind_hours < 18, "wind"].isna().all()
    days = d.stamp.dt.floor("D") - pd.Timedelta(days=1)
    np.testing.assert_allclose(w.reindex(days).kp, d.kp, equal_nan=True)


def test_explain_single_feature(hist):
    data = explain(hist, 28)
    top = data.iloc[0]
    row = hist.df.iloc[28]
    x = row[hist.names].copy()
    x[top.feature] = hist.centres[top.feature]
    assert hist.model.decision_function([x.astype(float).values])[
        0
    ] - row.score == pytest.approx(top.score_change)


def test_review_causality(modern):
    d = modern.df
    cut = 1267
    earlier = physics(d.iloc[:cut])
    for name in ["limit_s", "review", "step"]:
        pd.testing.assert_series_equal(earlier[name], d[name].iloc[:cut])
    assert len(events(d)) == 9
    assert (events(d).updates > 0).all()


@pytest.mark.parametrize("kind", SCENARIOS)
def test_clean_controls_and_stress(modern, base, kind):
    clean, _ = stress(modern, kind, 0, 42, base)
    assert clean["flips"] == clean["dropped"] == 0 and clean["mean_abs_shift"] < 1e-12
    a, _ = stress(modern, kind, 0.25, 42, base)
    b, _ = stress(modern, kind, 0.25, 42, base)
    assert a == b
    assert a["targets"] == 229
    if kind == "Missing updates":
        assert a["dropped"] == 229
    if kind == "Duplicate records":
        assert a["flips"] == 0 and a["dropped"] == 0


@pytest.mark.parametrize("i", [0, 500, 1300, 2100, 2869])
def test_topocentric_skyfield_agreement(modern, i):
    sat = sat_at(modern.df, i)
    s = EarthSatellite.from_satrec(sat, TS)
    t = epoch(sat) + np.arange(0, DAY, 241)
    ref = TS.from_datetimes([utc(x) for x in t])
    for site in SITES.values():
        alt, az, dist = (s - wgs84.latlon(*site)).at(ref).altaz()
        a, b, r = look(sat, t, site)
        assert abs(alt.degrees - a).max() < 1e-4
        assert abs((az.degrees - b + 180) % 360 - 180).max() < 1e-4
        assert abs(r - dist.km).max() < 0.001


def test_all_crossings(modern):
    s = sat_at(modern.df, 512)
    t = epoch(s)
    seq = passes(s, t, t + 2 * DAY)
    fine = passes(s, t, t + 2 * DAY, step=1)
    assert len(seq) == len(fine) > 0
    for p, q in zip(seq, fine):
        assert p.rise < p.peak < p.end
        assert abs(p.peak - q.peak) < 0.12
        np.testing.assert_allclose(look(s, [p.rise, p.end])[0], 10, atol=0.002)
    assert passes(s, t, t + DAY, (89.0, 12.0, 2.0), 10) == []


def test_replay_case(hist):
    d = hist.df
    idx = d.loc[d.review == "Silent change", "delta_s"].abs().idxmax()
    assert d.loc[idx, "delta_s"] == pytest.approx(53.6882, abs=0.001)
    prev, cases = replay_update(d, idx, BENGALURU, 10)
    old, new, ref, k = cases[0]
    assert k > idx > prev
    assert overlap(old, ref, 30) == 0 and overlap(new, ref, 30) == 30
    assert new.peak - old.peak == pytest.approx(216.22, abs=0.05)
    assert overlap(None, ref, 30) is None and match([ref], ref.peak + 901) is None
    grid, m = profiles(d, prev, idx, cases[0], BENGALURU)
    sep = distinguish(m, 10)
    assert np.isfinite(sep).any() and len(sep) == len(grid)
    assert np.nanmax(sep) <= 180


def test_cutoff(modern):
    d = modern.df
    cut = pd.Timestamp("2026-08-12", tz="UTC").timestamp()
    i, j = pair_at(d, cut)
    assert d.known.iloc[i] <= cut and d.known.iloc[j] <= cut
    with pytest.raises(ValueError):
        replay(d, i, j, d.known.iloc[j] - 1)
    for _, _, _, k in replay(d, i, j, cut):
        if k is not None:
            assert d.known.iloc[k] > cut and d.t.iloc[k] > cut


def test_band_held_out():
    cases = pd.read_csv(E / "passes.csv")
    latest = cases[(cases.status == "Paired") & (cases.year == 2026)]
    crit = intervals(cases)
    p = crit[(crit.age == "All") & (crit.measure == "peak")].iloc[0]
    assert len(latest) == 902 and p.cal_n == 956
    assert (latest.peak_s.abs() <= p.band_s).sum() == 862
    tol_s = float(REPORT["pass_test"]["peak_tie_tolerance_s"])
    delta_abs = latest.peak_s.abs() - latest.old_peak_s.abs()
    assert (delta_abs < -tol_s).sum() == 580
    assert (delta_abs > tol_s).sum() == 312
    assert (delta_abs.abs() <= tol_s).sum() == 10
    assert (latest.peak_s.abs() < latest.old_peak_s.abs()).sum() == 584
    assert "models/model_metadata.json" in REPORT["inputs"]
    assert "sgp4_disagreement_operational.csv" in REPORT["csv_sha256"]
    assert "slot_overlaps.csv" in REPORT["csv_sha256"]
    cases.loc[cases.year == 2026, "peak_s"] = 999
    pd.testing.assert_series_equal(crit.band_s, intervals(cases).band_s)
    assert np.isnan(crit.loc[crit.age == "0–12 h", "band_s"]).all()


def test_position_residuals(modern):
    rows = forecast_check(modern.df.iloc[:85], 12)
    assert len(rows) > 0 and rows.actual_h.between(12, 18).all()
    assert (rows.end_id > rows.start_id).all() and (rows.km >= 0).all()


def test_height_report():
    records = pd.read_csv(E / "height_predictions.csv")
    metrics = stats(records)
    pd.testing.assert_frame_equal(
        metrics, pd.read_csv(E / "height_metrics.csv"), check_exact=False, rtol=1e-7
    )
    assert (metrics.trend_mae_km < metrics.forecast_mae_km).all()
    assert abs(boost_proxy(405, 0)[0]) < 1e-8
    assert boost_proxy(405, 1)[1] > 0


def test_obstruction_masks_and_panorama():
    assert mask_at([337.5], [0, 0, 0, 0, 0, 0, 0, 40])[0] == 20
    assert runs([True, False, True, True]) == [(0, 1), (2, 4)]
    with pytest.raises(ValueError):
        mask_at([15], [1, 2, 3])
    test = io.BytesIO()
    im = Image.new("RGB", (720, 360), "black")
    im.paste("white", (0, 0, 720, 120))
    im.save(test, format="PNG")
    test.seek(0)
    assert panorama_mask(test) == [30] * 8


def test_visibility_and_triangulation(modern):
    s = sat_at(modern.df, -1)
    p = max(passes(s, epoch(s), epoch(s) + DAY * 2), key=lambda r: r.elevation)
    a, b = BENGALURU, (12.2958, 76.6394, 770.0)
    sites = [("clear", a, [0] * 8, None), ("blocked", a, [90] * 8, 0)]
    scores, _ = rank(s, p.peak, sites)
    assert scores.total_s.iloc[0] > 0 and scores.total_s.iloc[1] == 0
    sun, lit = lighting(s, [p.peak, p.end], a)
    assert np.isfinite(sun).all() and lit.dtype == bool
    optical, _ = rank(s, p.peak, sites, optical=True)
    assert optical.total_s.sum() <= scores.total_s.sum()
    h, gap, angle, samples, ra, rb = triangulation_trial(s, p.peak, a, b, 0, 0)
    assert gap < 1e-7 and 200 < h < 500 and samples.std() < 1e-6
    np.testing.assert_allclose(
        triangulate(a, b, ra, rb)[0], ecef(s, [p.peak])[0], atol=1e-6
    )
    with pytest.raises(ValueError):
        triangulate(a, a, ra, ra)


def test_fail_closed(modern):
    d = modern.df.iloc[80]
    with pytest.raises(ValueError):
        parse(d.line1[:-1] + str((int(d.line1[-1]) + 1) % 10), d.line2)
    with pytest.raises(ValueError):
        parse(d.line1, d.line2.replace("25544", "25545"))
    with pytest.raises(ValueError):
        site_frame((91, 0, 0))
    sat = parse(d.line1, d.line2)
    with pytest.raises(ValueError):
        passes(sat, epoch(sat), epoch(sat) + DAY, step=0)
    with pytest.raises(ValueError):
        teme(sat, [np.nan])


# ---------------------------------------------------------------------------
# Audit Regression Tests (F1, F2, F3, F4, F8, F9, F10, F12, F14, F15)
# ---------------------------------------------------------------------------


def test_f1_causal_backtest_invariance(modern):
    """Deleting/corrupting records collected after cutoff leaves earlier causal forecasts identical."""
    from src.weather_model import backtest
    from src.witness import Study

    cutoff = pd.Timestamp("2026-03-01", tz="UTC")
    full = backtest(modern, mode="as_of")

    cut_df = modern.df[modern.df.known <= cutoff.timestamp()].copy().reset_index(drop=True)
    truncated_study = Study(
        cut_df,
        modern.model,
        modern.names,
        modern.centres,
        modern.historical,
    )
    trunc = backtest(truncated_study, mode="as_of")

    # Compare forecast features/predictions for origins at least 7 days before cutoff.
    limit_origin = "2026-02-21"
    cols = ["origin", "lead", "forecast_km", "trend_km", "persistence_km", "halfwidth_km"]
    a = full[(full.year == 2026) & (full.origin <= limit_origin)][cols].reset_index(drop=True)
    b = trunc[(trunc.year == 2026) & (trunc.origin <= limit_origin)][cols].reset_index(drop=True)
    assert len(a) > 0
    pd.testing.assert_frame_equal(a, b, check_exact=True)


def test_f2_isolated_rebuild_and_immutable_guard(tmp_path):
    """bootstrap.py --rebuild-legacy isolates outputs and refuses immutable directories."""
    import subprocess
    import sys

    for forbidden in ("data/processed", "models", "evidence"):
        proc = subprocess.run(
            [
                sys.executable,
                str(ROOT / "bootstrap.py"),
                "--rebuild-legacy",
                "--out",
                str(ROOT / forbidden),
                "--mode",
                "baseline",
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        assert proc.returncode != 0

    out_dir = tmp_path / "legacy_baseline_run"
    proc = subprocess.run(
        [
            sys.executable,
            str(ROOT / "bootstrap.py"),
            "--rebuild-legacy",
            "--out",
            str(out_dir),
            "--mode",
            "baseline",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr or proc.stdout
    meta = json.loads((out_dir / "model_metadata.json").read_text(encoding="utf-8"))
    assert len(meta["feature_names"]) == 12
    assert meta["n_train_anomalies"] + meta["n_hold_anomalies"] == 56


def test_f3_peak_refinement_and_tie_symmetry(modern):
    """Refined peaks agree across step=5 vs step=10 and rise/end converge within 0.01 s."""
    sat = sat_at(modern.df, 512)
    t = epoch(sat)
    p5 = passes(sat, t, t + 2 * DAY, step=5.0)
    p10 = passes(sat, t, t + 2 * DAY, step=10.0)
    assert len(p5) == len(p10) > 0
    for a, b in zip(p5, p10):
        assert abs(a.peak - b.peak) <= 1e-3
        assert abs(a.rise - b.rise) < 0.01
        assert abs(a.end - b.end) < 0.01


def test_f4_overlap_outcomes_published_passes():
    """Published 2026 Bengaluru 30 s overlap outcomes: 901 equal, 1 improved, 0 worsened."""
    from src.replay import overlap_outcomes

    cases = pd.read_csv(E / "passes.csv")
    out = overlap_outcomes(cases, windows=(30,), year=2026)
    row = out.iloc[0]
    assert int(row.n) == 902
    assert int(row.equal) == 901
    assert int(row.improved) == 1
    assert int(row.worsened) == 0


def test_f8_physics_index_zero_no_wraparound():
    """Row 0 follow-up must never wrap around to the tail of the DataFrame and guards step_val==0."""
    n = 10
    d = pd.DataFrame(
        {
            "t": np.arange(n, dtype=float) * 3600.0,
            "gap_h": np.full(n, 1.0),
            "period_s": np.full(n, 5560.0),
            "delta_s": np.zeros(n),
            "flag": np.zeros(n, dtype=bool),
        }
    )
    d.loc[0, "delta_s"] = 10.0
    # Huge sentinel in tail row would flip followup to "Weakens or reverses" if index 0 wrapped to -1.
    d.loc[n - 1, "period_s"] = 999999.0
    out = physics(d, floor=0.25)
    assert out.loc[0, "followup"] == "Persists"

    # Zero delta_s / non-finite guard must not divide by zero.
    d_zero = d.copy()
    d_zero.loc[0, "delta_s"] = 0.0
    out_zero = physics(d_zero, floor=0.25)
    assert out_zero.loc[0, "followup"] == "—"


def test_f9_operational_position_exclusions(modern):
    """Operational position check excludes reversed arrivals, late 2024 fit epochs, and late starts."""
    from src.witness import forecast_check_operational

    res = forecast_check_operational(modern.df, 24)
    summary = res.attrs["summary"]
    for key in (
        "reversed_arrivals_excluded",
        "late_fit_epochs_excluded",
        "not_collected_in_time_excluded",
        "evaluated_pairs",
    ):
        assert key in summary
    assert summary["evaluated_pairs"] == len(res)
    assert summary["reversed_arrivals_excluded"] == 7
    assert (res["receipt_lead_h"] >= 0).all()


def test_f10_replay_eligibility_consistency(modern):
    """eligible_updates and ineligibility_reason agree across reversed, superseded, and stale rows."""
    from src.replay import eligible_updates, ineligibility_reason

    d = modern.df
    elig = eligible_updates(d)
    for idx in [21, 28, 33, 40, 153, 188, 2644]:
        assert bool(elig.iloc[idx]) == (ineligibility_reason(d, idx) is None)

    # Synthetic superseded row: next row has earlier known time.
    sup = d.iloc[:10].copy().reset_index(drop=True)
    sup.loc[5, "known"] = sup.loc[6, "known"] + 60.0
    assert "superseded" in (ineligibility_reason(sup, 5) or "").lower()

    # Synthetic >72h stale predecessor row.
    stale = d.iloc[:5].copy().reset_index(drop=True)
    stale.loc[2, "known"] = stale.loc[1, "t"] + 4 * DAY
    stale.loc[3:, "known"] = stale.loc[2, "known"] + DAY
    assert "72-hour" in (ineligibility_reason(stale, 2) or "").lower()


def test_f12_benchmark_refuses_immutable_dirs(tmp_path):
    """benchmark.py CLI refuses evidence/, models/, data/, and non-empty directories."""
    import subprocess
    import sys

    for target in (ROOT / "evidence", ROOT / "models", ROOT / "data"):
        proc = subprocess.run(
            [sys.executable, str(ROOT / "benchmark.py"), "--out", str(target), "--repeat", "1"],
            capture_output=True,
            text=True,
            check=False,
        )
        assert proc.returncode != 0

    non_empty = tmp_path / "occupied"
    non_empty.mkdir()
    (non_empty / "marker.txt").write_text("x", encoding="utf-8")
    proc = subprocess.run(
        [sys.executable, str(ROOT / "benchmark.py"), "--out", str(non_empty), "--repeat", "1"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode != 0


def test_f14_parse_rejects_out_of_range_doy(modern):
    """src.geometry.parse rejects impossible day-of-year 399."""
    row = modern.df.iloc[80]
    bad_l1 = row.line1[:20] + "399" + row.line1[23:]
    with pytest.raises(ValueError):
        parse(bad_l1, row.line2)


def test_f15_build_demo_labels_dates_and_metrics(tmp_path):
    """build_demo.py emits full UTC/IST JS formatting, preserved review labels, and split metrics."""
    import build_demo

    out_html = tmp_path / "demo.html"
    build_demo.build(E, out_html)
    html = out_html.read_text(encoding="utf-8")
    for token in (
        "UTC",
        "IST",
        "getUTCFullYear",
        "Historical illustration",
        '"review": "Both"',
        '"review": "Silent change"',
        "Closer-peak timing:",
        "Camera slot overlap (30 s window,",
    ):
        assert token in html, f"Missing expected token in generated demo HTML: {token}"


def test_orbit_engine_naive_datetimes_and_corrupt_tail_fallback(tmp_path, monkeypatch, modern):
    """orbit_engine handles naive datetimes cleanly and skips corrupt tail pairs in fallback #4."""
    from datetime import datetime, timezone
    from src import orbit_engine as oe

    row = modern.df.iloc[80]
    sat = oe.build_satellite("ISS (ZARYA)", row.line1, row.line2)
    naive_start = datetime(2026, 1, 1, 0, 0, 0)
    track = oe.compute_orbit_track(sat, naive_start, duration_minutes=2, step_seconds=60)
    assert len(track) == 3
    assert track["timestamp"].iloc[0].tzinfo == timezone.utc

    prof = oe.compute_elevation_profile(
        sat, "Bengaluru", datetime(2026, 1, 1, 0, 0, 0), datetime(2026, 1, 1, 0, 5, 0), step_seconds=60
    )
    assert len(prof) > 0

    # Naive retrieved_utc in meta JSON should not raise TypeError inside _network_tle
    tle_file = tmp_path / "iss_current.tle"
    meta_file = tmp_path / "iss_current_meta.json"
    tle_file.write_text(f"ISS (ZARYA)\n{row.line1}\n{row.line2}\n", encoding="utf-8")
    meta_file.write_text(json.dumps({"retrieved_utc": "2026-01-01T00:00:00"}), encoding="utf-8")
    monkeypatch.setattr(oe, "CURRENT_TLE_PATH", str(tle_file))
    oe.clear_tle_cache()
    tle, src_label = oe.get_current_tle.__wrapped__() if hasattr(oe.get_current_tle, "__wrapped__") else oe._network_tle.__wrapped__(0, "1")
    assert tle is not None and "since retrieval]" in src_label

    # Fallback #4 skips a corrupt checksum pair at tail and returns earlier valid ISS pair
    bad_l1 = row.line1[:-1] + ("0" if row.line1[-1] != "0" else "1")
    hist_file = tmp_path / "hist.txt"
    hist_file.write_text(
        f"ISS (ZARYA)\n{row.line1}\n{row.line2}\nISS (ZARYA)\n{bad_l1}\n{row.line2}\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(oe, "CURRENT_TLE_PATH", str(tmp_path / "missing.tle"))
    monkeypatch.setattr(oe, "FALLBACK_TLE_PATH", str(tmp_path / "missing2.tle"))
    monkeypatch.setattr(oe, "HISTORICAL_TLE_PATH", str(hist_file))
    tle_fb, src_fb = oe._network_tle.__wrapped__(1, "1")
    assert tle_fb == ("ISS (ZARYA)", row.line1, row.line2)
    assert "Historical Archive Epoch" in src_fb


def test_slot_sensitivity_matches_overlap(hist):
    """slot_sensitivity sweep matches overlap() exactly and reports analytical break-even width."""
    from src.replay import first_touch_slot_s, slot_sensitivity

    d = hist.df
    idx = d.loc[d.review == "Silent change", "delta_s"].abs().idxmax()
    _, cases = replay_update(d, idx, BENGALURU, 10)
    old, new, ref, _ = cases[0]
    sens = slot_sensitivity(old, new, ref)
    df = sens["curve"]
    assert len(df) == 36
    assert (df["window_s"].diff().dropna() > 0).all()
    assert (df["prior_overlap_s"].diff().dropna() >= -1e-9).all()
    assert (df["update_overlap_s"].diff().dropna() >= -1e-9).all()
    # Exact agreement with overlap() at 30 s
    r30 = df[df.window_s == 30].iloc[0]
    assert r30.prior_overlap_s == pytest.approx(overlap(old, ref, 30), abs=1e-9)
    assert r30.update_overlap_s == pytest.approx(overlap(new, ref, 30), abs=1e-9)
    assert sens["update_first_touch_s"] == 0.0
    assert sens["prior_first_touch_s"] > 0.0
    assert first_touch_slot_s(None, ref) is None
    assert first_touch_slot_s(new, None) is None


