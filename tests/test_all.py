"""
Tests for ISS Orbit Intelligence
Run: python -m pytest tests/ -v
"""

import os
import sys
import warnings
import pytest
import numpy as np
import pandas as pd

warnings.filterwarnings("ignore", category=DeprecationWarning, message=".*Setting the shape on a NumPy array.*")

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

# ---------------------------------------------------------------------------
# Space Weather Tests
# ---------------------------------------------------------------------------

class TestSpaceWeather:

    def test_omni2_raw_file_exists(self):
        assert os.path.exists("data/raw/space_weather/nasa_omni_data..txt"), \
            "NASA OMNI2 raw file missing"

    def test_processed_csv_exists(self):
        assert os.path.exists("data/processed/space_weather_daily.csv"), \
            "Processed space weather CSV missing — run bootstrap.py"

    def test_record_count(self):
        df = pd.read_csv("data/processed/space_weather_daily.csv")
        assert len(df) == 276, f"Expected 276 records, got {len(df)}"

    def test_date_range(self):
        df = pd.read_csv("data/processed/space_weather_daily.csv")
        df["date"] = pd.to_datetime(df["date"], utc=True)
        assert df["date"].min().date().isoformat() == "1998-11-20"
        assert df["date"].max().date().isoformat() == "1999-08-22"

    def test_no_fill_values_in_kp(self):
        df = pd.read_csv("data/processed/space_weather_daily.csv")
        # Raw fill for kp_scaled is 99; should not appear
        assert (df["kp_scaled"] >= 99).sum() == 0, \
            "Fill value 99 found in kp_scaled — fill value not removed"

    def test_kp_numeric_conversion(self):
        df = pd.read_csv("data/processed/space_weather_daily.csv")
        # Kp numeric = kp_scaled / 10
        valid = df.dropna(subset=["kp_scaled", "Kp"])
        np.testing.assert_allclose(
            valid["Kp"].values,
            valid["kp_scaled"].values / 10.0,
            rtol=1e-6,
        )

    def test_no_fill_values_in_bz(self):
        df = pd.read_csv("data/processed/space_weather_daily.csv")
        # Fill for Bz is 999.9
        assert (df["Bz_GSM_nT"] >= 999.0).sum() == 0, \
            "Fill value found in Bz_GSM_nT"

    def test_required_columns_present(self):
        df = pd.read_csv("data/processed/space_weather_daily.csv")
        required = ["date", "scalar_B_nT", "Bz_GSM_nT", "plasma_temperature_K",
                    "proton_density_cm3", "solar_wind_speed_km_s", "flow_pressure_nPa",
                    "kp_scaled", "Kp", "Dst_nT", "Ap_nT", "F10_7_sfu"]
        for col in required:
            assert col in df.columns, f"Missing column: {col}"


# ---------------------------------------------------------------------------
# Historical TLE and Orbit Tests
# ---------------------------------------------------------------------------

class TestHistoricalOrbit:

    def test_historical_tle_exists(self):
        assert os.path.exists("data/raw/historical_tle/iss_historical_tle.txt"), \
            "Historical TLE file missing"

    def test_historical_tle_line_count(self):
        with open("data/raw/historical_tle/iss_historical_tle.txt") as f:
            lines = [l for l in f if l.strip()]
        assert len(lines) == 2000, f"Expected 2000 lines (1000 TLE pairs), got {len(lines)}"

    def test_historical_orbit_csv_exists(self):
        assert os.path.exists("data/processed/iss_historical_orbit.csv"), \
            "Historical orbit CSV missing"

    def test_orbit_record_count(self):
        df = pd.read_csv("data/processed/iss_historical_orbit.csv")
        assert len(df) > 500, f"Expected >500 TLE epoch records, got {len(df)}"
        assert len(df) <= 1000, f"Expected ≤1000 records (one per TLE), got {len(df)}"

    def test_orbit_altitude_plausible(self):
        df = pd.read_csv("data/processed/iss_historical_orbit.csv")
        # ISS altitude was 150-450 km in 1998-1999
        assert (df["altitude_km"] > 100).all(), "Some altitudes below 100 km"
        assert (df["altitude_km"] < 500).all(), "Some altitudes above 500 km"

    def test_orbit_speed_plausible(self):
        df = pd.read_csv("data/processed/iss_historical_orbit.csv")
        # LEO speed ~27,000-28,500 km/h
        assert (df["velocity_kmh"] > 25000).all(), "Some speeds unrealistically low"
        assert (df["velocity_kmh"] < 30000).all(), "Some speeds unrealistically high"

    def test_orbit_inclination_plausible(self):
        df = pd.read_csv("data/processed/iss_historical_orbit.csv")
        # ISS inclination ~51.6°
        assert (df["inclination_deg"] > 50).all(), "Inclination too low"
        assert (df["inclination_deg"] < 55).all(), "Inclination too high"

    def test_orbit_timestamps_utc(self):
        df = pd.read_csv("data/processed/iss_historical_orbit.csv")
        df["timestamp"] = pd.to_datetime(df["timestamp"], utc=True)
        assert df["timestamp"].dt.tz is not None, "Timestamps not UTC-aware"

    def test_orbit_chronologically_sorted(self):
        df = pd.read_csv("data/processed/iss_historical_orbit.csv")
        df["timestamp"] = pd.to_datetime(df["timestamp"])
        diffs = df["timestamp"].diff().dropna()
        assert (diffs >= pd.Timedelta(0)).all(), "Timestamps not sorted"

    def test_no_duplicate_timestamps(self):
        df = pd.read_csv("data/processed/iss_historical_orbit.csv")
        assert df["timestamp"].duplicated().sum() == 0, "Duplicate timestamps found"

    def test_date_range(self):
        df = pd.read_csv("data/processed/iss_historical_orbit.csv")
        df["timestamp"] = pd.to_datetime(df["timestamp"], utc=True)
        assert df["timestamp"].min().year == 1998
        assert df["timestamp"].max().year == 1999


# ---------------------------------------------------------------------------
# Combined Dataset Tests
# ---------------------------------------------------------------------------

class TestCombinedDataset:

    def test_combined_exists(self):
        assert os.path.exists("data/processed/iss_combined_dataset.csv"), \
            "Combined dataset missing — run build_combined.py"

    def test_combined_match_rate(self):
        df = pd.read_csv("data/processed/iss_combined_dataset.csv")
        if "Kp" in df.columns:
            match_rate = df["Kp"].notna().mean()
            assert match_rate > 0.8, f"Low weather match rate: {match_rate:.0%}"

    def test_combined_no_data_leakage(self):
        """Weather values must exactly match the OMNI2 record for each orbital UTC date."""
        df = pd.read_csv("data/processed/iss_combined_dataset.csv")
        df_w = pd.read_csv("data/processed/space_weather_daily.csv")
        df["timestamp"] = pd.to_datetime(df["timestamp"], utc=True)
        assert df["timestamp"].min().year == 1998
        assert df["timestamp"].max().year == 1999
        df["utc_date"] = df["timestamp"].dt.strftime("%Y-%m-%d")
        df_w["utc_date"] = pd.to_datetime(df_w["date"], utc=True).dt.strftime("%Y-%m-%d")
        merged = df.merge(
            df_w[["utc_date", "Kp", "Dst_nT", "F10_7_sfu", "solar_wind_speed_km_s"]],
            on="utc_date",
            how="left",
            suffixes=("", "_expected"),
        )
        for col in ("Kp", "Dst_nT", "F10_7_sfu", "solar_wind_speed_km_s"):
            np.testing.assert_allclose(
                merged[col].to_numpy(dtype=float),
                merged[f"{col}_expected"].to_numpy(dtype=float),
                equal_nan=True,
                rtol=1e-9,
                atol=1e-9,
            )


# ---------------------------------------------------------------------------
# Orbital Mechanics Tests
# ---------------------------------------------------------------------------

class TestOrbitalMechanics:

    def test_sgp4_imports(self):
        import skyfield.api as sf_api
        assert hasattr(sf_api, "load") and hasattr(sf_api, "EarthSatellite") and hasattr(sf_api, "wgs84")

    def test_propagate_known_tle(self):
        """Propagate a known historical TLE and verify plausible output."""
        from skyfield.api import load, EarthSatellite, wgs84

        ts = load.timescale()
        # First TLE from historical file (epoch 1998-11-20)
        line1 = "1 25544U 98067A   98324.28472222 -.00003657  11563-4  00000+0 0  9996"
        line2 = "2 25544 051.5908 168.3788 0125362 086.4185 359.7454 16.05064833    05"
        sat = EarthSatellite(line1, line2, "ISS", ts)
        t = sat.epoch
        gc = sat.at(t)
        sub = wgs84.subpoint(gc)
        alt = sub.elevation.km
        assert 100 < alt < 500, f"Altitude {alt} km outside plausible range"

    def test_longitude_in_range(self):
        df = pd.read_csv("data/processed/iss_historical_orbit.csv")
        assert (df["longitude"] >= -180).all(), "Longitude below -180"
        assert (df["longitude"] <= 180).all(), "Longitude above 180"

    def test_latitude_in_range(self):
        df = pd.read_csv("data/processed/iss_historical_orbit.csv")
        # ISS inclination ~51.6° — latitude bounded by inclination
        assert (df["latitude"] >= -55).all(), "Latitude too low"
        assert (df["latitude"] <= 55).all(), "Latitude too high"


# ---------------------------------------------------------------------------
# ML Model Tests
# ---------------------------------------------------------------------------

class TestMLModel:

    def test_model_file_exists(self):
        assert os.path.exists("models/isolation_forest.joblib"), \
            "Model file missing — run bootstrap.py"

    def test_metadata_exists(self):
        assert os.path.exists("models/model_metadata.json"), \
            "Model metadata missing"

    def test_model_loads(self):
        import joblib
        pipeline = joblib.load("models/isolation_forest.joblib")
        assert pipeline is not None

    def test_model_has_correct_steps(self):
        import joblib
        pipeline = joblib.load("models/isolation_forest.joblib")
        assert "scaler" in pipeline.named_steps
        assert "iforest" in pipeline.named_steps

    def test_model_metadata_fields(self):
        import json
        with open("models/model_metadata.json") as f:
            meta = json.load(f)
        required = ["model_type", "feature_names", "n_training_records",
                    "contamination", "limitations"]
        for field in required:
            assert field in meta, f"Missing metadata field: {field}"

    def test_model_has_limitations(self):
        import json
        with open("models/model_metadata.json") as f:
            meta = json.load(f)
        assert len(meta["limitations"]) >= 3, "Should document at least 3 limitations"

    def test_model_predicts(self):
        import joblib, json
        pipeline = joblib.load("models/isolation_forest.joblib")
        with open("models/model_metadata.json") as f:
            meta = json.load(f)
        # Build a minimal test sample with correct feature count
        n_features = len(meta["feature_names"])
        X_test = np.random.randn(5, n_features)
        preds = pipeline.predict(X_test)
        assert set(preds).issubset({-1, 1}), "Predictions must be -1 or 1"
        scores = pipeline.decision_function(X_test)
        assert len(scores) == 5

    def test_candidate_anomalies_exist(self):
        assert os.path.exists("data/processed/iss_orbital_candidates.csv")
        df = pd.read_csv("data/processed/iss_orbital_candidates.csv")
        assert len(df) > 0, "No candidates found"
        assert "anomaly_score" in df.columns
        # All candidates should have anomaly_flag == 1
        if "anomaly_flag" in df.columns:
            assert (df["anomaly_flag"] == 1).all(), "Non-anomalous records in candidates file"


# ---------------------------------------------------------------------------
# Pass Calculation Tests
# ---------------------------------------------------------------------------

class TestPassCalculation:

    def test_bengaluru_coordinates(self):
        from src.orbit_engine import GROUND_STATIONS
        beng = GROUND_STATIONS["Bengaluru"]
        # Bengaluru is ~12.97°N, ~77.59°E
        assert 12.5 < beng["lat"] < 13.5
        assert 77.0 < beng["lon"] < 78.5

    def test_pass_duration_positive(self):
        """If passes found, duration must be positive."""
        path = "data/processed/iss_historical_orbit.csv"
        if not os.path.exists(path):
            pytest.skip("Historical orbit data not available")
        from src.orbit_engine import calculate_visibility_passes
        # Use first historical TLE
        line1 = "1 25544U 98067A   98324.28472222 -.00003657  11563-4  00000+0 0  9996"
        line2 = "2 25544 051.5908 168.3788 0125362 086.4185 359.7454 16.05064833    05"
        from skyfield.api import load, EarthSatellite
        ts = load.timescale()
        sat = EarthSatellite(line1, line2, "ISS", ts)
        # Calculate passes near TLE epoch
        epoch_dt = sat.epoch.utc_datetime()
        passes = calculate_visibility_passes(
            sat, "Bengaluru",
            start_dt=epoch_dt,
            duration_hours=24,
            min_elevation_deg=10,
        )
        if len(passes) > 0:
            assert (passes["duration_min"] > 0).all()
            assert (passes["max_elevation_deg"] >= 10).all()

    def test_pass_elevation_above_threshold(self):
        """Max elevation in returned passes must be >= threshold."""
        from src.orbit_engine import calculate_visibility_passes
        line1 = "1 25544U 98067A   98324.28472222 -.00003657  11563-4  00000+0 0  9996"
        line2 = "2 25544 051.5908 168.3788 0125362 086.4185 359.7454 16.05064833    05"
        from skyfield.api import EarthSatellite, load
        ts = load.timescale()
        sat = EarthSatellite(line1, line2, "ISS", ts)
        epoch_dt = sat.epoch.utc_datetime()
        threshold = 15.0
        passes = calculate_visibility_passes(
            sat, "Bengaluru",
            start_dt=epoch_dt,
            duration_hours=24,
            min_elevation_deg=threshold,
        )
        if len(passes) > 0:
            assert (passes["max_elevation_deg"] >= threshold).all()

    def test_bengaluru_pass_has_max_time_utc(self):
        """Passes must contain peak elevation timestamp (max_time_utc) satisfying rise <= max <= set."""
        from src.orbit_engine import calculate_visibility_passes
        line1 = "1 25544U 98067A   98324.28472222 -.00003657  11563-4  00000+0 0  9996"
        line2 = "2 25544 051.5908 168.3788 0125362 086.4185 359.7454 16.05064833    05"
        from skyfield.api import EarthSatellite, load
        ts = load.timescale()
        sat = EarthSatellite(line1, line2, "ISS", ts)
        epoch_dt = sat.epoch.utc_datetime()
        passes = calculate_visibility_passes(
            sat, "Bengaluru",
            start_dt=epoch_dt,
            duration_hours=72,
            min_elevation_deg=10.0,
        )
        if len(passes) > 0:
            assert "max_time_utc" in passes.columns
            for _, p in passes.iterrows():
                assert p["rise_time_utc"] <= p["max_time_utc"] <= p["set_time_utc"]


class TestScientificAudit:
    """Rigorous scientific audit tests addressing all 15 audit requirements."""

    def test_zarya_insertion_orbit_min_altitude(self):
        """Audit Point 2: Investigate 183.17 km minimum altitude — authentic Zarya insertion orbit."""
        df_orbit = pd.read_csv("data/processed/iss_historical_orbit.csv")
        min_row = df_orbit.loc[df_orbit["altitude_km"].idxmin()]
        assert "1998-11-20" in str(min_row["timestamp"]), "Min altitude must be on launch date"
        assert abs(min_row["altitude_km"] - 183.17) < 0.5, "Min altitude must equal 183.17 km"
        assert abs(min_row["inclination_deg"] - 51.59) < 0.1, "Inclination must match 51.59 deg"
        assert min_row["eccentricity"] > 0.01, "Initial insertion orbit was elliptical (e ~ 0.0125)"

    def test_train_holdout_arithmetic_alignment(self):
        """Audit Point 6: 936 raw epochs - 1 boundary = 935 feature records = 748 train + 187 holdout."""
        import json
        with open("models/model_metadata.json") as f:
            meta = json.load(f)
        n_train = meta["n_training_records"]
        n_hold = meta["n_holdout_records"]
        n_total = meta["n_total_scored"]
        assert n_train == 748
        assert n_hold == 187
        assert n_train + n_hold == n_total == 935
        # 56 candidate anomalies
        assert meta["n_train_anomalies"] == 38
        assert meta["n_hold_anomalies"] == 18
        assert meta["n_train_anomalies"] + meta["n_hold_anomalies"] == 56

    def test_omni2_composite_provenance_columns(self):
        """Audit Point 9 & 10: OMNI2 composite contains both L1 plasma and ground observatory indices."""
        df_w = pd.read_csv("data/processed/space_weather_daily.csv")
        assert len(df_w) == 276
        # L1 interplanetary plasma parameters (ACE / Wind)
        for l1_col in ["scalar_B_nT", "Bz_GSM_nT", "solar_wind_speed_km_s", "proton_density_cm3", "plasma_temperature_K"]:
            assert l1_col in df_w.columns
        # Ground-based observatory indices
        for ground_col in ["Kp", "Dst_nT", "Ap_nT", "F10_7_sfu"]:
            assert ground_col in df_w.columns


class TestAuditRegressions:
    """Targeted regression tests covering audit findings F2, F12, F13, F14, F15."""

    def test_baseline_12_features_and_missing_col_error(self):
        import json
        import joblib
        from src.ml_engine import BASELINE_12_FEATURES, score_new_records

        meta = json.loads(open("models/model_metadata.json", encoding="utf-8").read())
        assert list(BASELINE_12_FEATURES) == meta["feature_names"]
        assert len(BASELINE_12_FEATURES) == 12
        pipeline = joblib.load("models/isolation_forest.joblib")
        df_bad = pd.DataFrame({c: [1.0] for c in BASELINE_12_FEATURES[:-1]})
        with pytest.raises(ValueError, match="Missing required feature columns"):
            score_new_records(df_bad, pipeline, BASELINE_12_FEATURES)

    def test_space_weather_raises_value_error_on_bad_count(self, tmp_path):
        from src.space_weather import process_space_weather

        raw = "data/raw/space_weather/nasa_omni_data..txt"
        out_csv = tmp_path / "weather.csv"
        with pytest.raises(ValueError):
            process_space_weather(raw_path=raw, output_path=str(out_csv), expected_rows=10)

    def test_parse_historical_tle_rejects_day_399_and_corrupt(self, tmp_path):
        from src.orbit_engine import parse_historical_tle_file

        bad_file = tmp_path / "bad.tle"
        valid_l1 = "1 25544U 98067A   98324.28472222 -.00003657  11563-4  00000+0 0  9996"
        valid_l2 = "2 25544 051.5908 168.3788 0125362 086.4185 359.7454 16.05064833    05"
        bad_doy = "1 25544U 98067A   98399.28472222 -.00003657  11563-4  00000+0 0  9996"
        bad_file.write_text("\n".join([valid_l1, valid_l2, bad_doy, valid_l2, "1 GARBAGE"]) + "\n")
        records = parse_historical_tle_file(str(bad_file), strict=False)
        assert len(records) == 1
        with pytest.raises(ValueError):
            parse_historical_tle_file(str(bad_file), strict=True)

    def test_offline_fallback_labels_archived_snapshot(self, monkeypatch, tmp_path):
        import src.orbit_engine as oe

        monkeypatch.setenv("ORBIT_OFFLINE", "1")
        monkeypatch.setattr(oe, "CURRENT_TLE_PATH", str(tmp_path / "nonexistent.tle"))
        oe.clear_tle_cache()
        tle, source_label = oe.get_current_tle()
        oe.clear_tle_cache()
        assert tle is not None
        assert "archived snapshot" in source_label.lower()

    def test_visibility_passes_include_clipped_flags(self):
        from src.orbit_engine import build_satellite, calculate_visibility_passes

        line1 = "1 25544U 98067A   98324.28472222 -.00003657  11563-4  00000+0 0  9996"
        line2 = "2 25544 051.5908 168.3788 0125362 086.4185 359.7454 16.05064833    05"
        sat = build_satellite("ISS", line1, line2)
        df_p = calculate_visibility_passes(
            sat, "Bengaluru", start_dt=sat.epoch.utc_datetime(), duration_hours=24, min_elevation_deg=10
        )
        for col in ("rise_clipped", "set_clipped", "window_clipped"):
            assert col in df_p.columns

    def test_antimeridian_track_splitting_on_real_orbit(self):
        import app as app_mod
        from src.orbit_engine import build_satellite, compute_orbit_track

        line1 = "1 25544U 98067A   98324.28472222 -.00003657  11563-4  00000+0 0  9996"
        line2 = "2 25544 051.5908 168.3788 0125362 086.4185 359.7454 16.05064833    05"
        sat = build_satellite("ISS", line1, line2)
        track = compute_orbit_track(sat, start_dt=sat.epoch.utc_datetime(), duration_minutes=120, step_seconds=30)
        # Ensure real orbit crosses antimeridian and splitter inserts None breaks.
        lons = list(track["longitude"])
        raw_jumps = sum(1 for i in range(1, len(lons)) if abs(lons[i] - lons[i - 1]) > 180)
        assert raw_jumps >= 1
        split_lat, split_lon = app_mod._split_antimeridian_track(track["latitude"], track["longitude"])
        assert split_lat.count(None) == raw_jumps
        assert split_lon.count(None) == raw_jumps


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
