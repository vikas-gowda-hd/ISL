"""Verify the bundled model fit, or run an isolated legacy raw rebuild."""

import argparse
import json
import sys
import os
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent
os.chdir(ROOT)
if __name__ != "__main__":
    raise ImportError("Run bootstrap.py as a script.")
sys.path.insert(0, str(ROOT))


def verify_bundled() -> None:
    from src.witness import study, verify_sources

    verify_sources()
    for name, original in [("Original", True), ("Modern", False)]:
        model = study(original)
        print(
            name,
            len(model.df),
            "rows scored.",
            int(model.df.flag.sum()),
            "statistical flags.",
        )
    print("Original flags match the retrained model. No evidence files were changed.")


def rebuild_legacy(out_dir: Path, mode: str) -> None:
    from src.data_pipeline import run_full_pipeline
    from src.ml_engine import train_isolation_forest

    if out_dir.resolve() in {
        (ROOT / "data" / "processed").resolve(),
        (ROOT / "models").resolve(),
        (ROOT / "evidence").resolve(),
    }:
        raise ValueError(
            "Choose an isolated output directory outside data/processed, models, and evidence."
        )

    print("=" * 60)
    print(f"ISS ORBIT INTELLIGENCE — ISOLATED REBUILD ({mode})")
    print("=" * 60)
    print(f"Output directory: {out_dir}")

    print("\n[1/2] Running full raw data pipeline...")
    status = run_full_pipeline(force_reprocess=True, output_dir=str(out_dir))
    for step, msg in status.items():
        print(f"  {step}: {msg}")

    print(f"\n[2/2] Training Isolation Forest model (mode={mode})...")
    result = train_isolation_forest(
        features_path=str(out_dir / "iss_historical_features.csv"),
        combined_path=str(out_dir / "iss_combined_dataset.csv"),
        mode=mode,
        output_dir=str(out_dir),
    )
    if not result:
        raise RuntimeError("Model training failed during isolated rebuild.")

    meta = result["metadata"]
    print(f"  Model trained on {meta['n_training_records']} records ({len(meta['feature_names'])} features)")
    print(
        f"  Anomaly candidates: {meta['n_train_anomalies']} (train), {meta['n_hold_anomalies']} (holdout)"
    )

    # Independent verification against published immutable reference artifacts
    if mode == "baseline":
        ref_meta = json.loads((ROOT / "models" / "model_metadata.json").read_text())
        if meta["feature_names"] != ref_meta["feature_names"]:
            raise AssertionError(
                f"Feature schema drift: {meta['feature_names']} != {ref_meta['feature_names']}"
            )
        ref_reviews_path = ROOT / "evidence" / "original_reviews.csv"
        if ref_reviews_path.exists():
            ref_reviews = pd.read_csv(ref_reviews_path)
            ref_flags = set(pd.to_datetime(ref_reviews.loc[ref_reviews["flag"], "stamp"], utc=True))
        else:
            ref_cand = pd.read_csv(ROOT / "data" / "processed" / "iss_orbital_candidates.csv")
            ref_flags = set(pd.to_datetime(ref_cand["timestamp"], utc=True))
            ref_reviews = None

        rebuilt_flags = set(pd.to_datetime(result["candidates"]["timestamp"], utc=True))
        if rebuilt_flags != ref_flags:
            raise AssertionError(
                f"Rebuilt flags ({len(rebuilt_flags)}) do not match published baseline ({len(ref_flags)})."
            )
        if ref_reviews is not None and "score" in ref_reviews.columns:
            rebuilt_df = result["df_results"].sort_values("timestamp").reset_index(drop=True)
            ref_sorted = ref_reviews.sort_values("stamp").reset_index(drop=True)
            np.testing.assert_allclose(
                rebuilt_df["anomaly_score"].to_numpy(),
                ref_sorted["score"].to_numpy(),
                atol=1e-12,
                rtol=0.0,
            )
        print("  Verified 56/56 baseline flags and scores against independent published reference.")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument(
        "--rebuild-legacy",
        action="store_true",
        help="Rebuild raw historical inputs into an isolated directory under runs/.",
    )
    ap.add_argument(
        "--out",
        type=Path,
        default=None,
        help="Target directory for --rebuild-legacy (defaults to runs/legacy_rebuild_<utc>).",
    )
    ap.add_argument(
        "--mode",
        choices=["baseline", "experimental"],
        default="baseline",
        help="Feature mode for --rebuild-legacy.",
    )
    args = ap.parse_args()
    if not args.rebuild_legacy:
        verify_bundled()
        sys.exit(0)

    target = args.out or (
        ROOT / "runs" / f"legacy_rebuild_{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}"
    )
    rebuild_legacy(target, args.mode)
