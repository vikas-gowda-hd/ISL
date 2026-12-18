"""Export a network-free interactive casebook. Run after the benchmark."""

import argparse
import json
from pathlib import Path
import pandas as pd

from src.geometry import BENGALURU, utc
from src.replay import overlap_outcomes, profiles, replay_update

PEAK_TIE_TOLERANCE_S = 1e-3

# Stable epoch lookup specs instead of fragile integer row indices.
CASE_SPECS = [
    ("original", "1998-11-24 11:34:10+00:00", 0),
    ("original", "1998-11-23 08:22:14+00:00", 0),
    ("original", "1999-06-03 14:38:42+00:00", 0),
    ("modern", "2025-09-04 02:26:37.946976+00:00", 0),
    ("modern", "2026-04-16 20:16:06.008736+00:00", 0),
    ("modern", "2026-06-22 17:40:44.812992+00:00", 0),
]


def _lookup_index(frame: pd.DataFrame, stamp_iso: str) -> int:
    matches = frame.index[frame["stamp"].astype(str) == stamp_iso]
    if len(matches):
        return int(matches[0])
    target_ts = pd.Timestamp(stamp_iso).timestamp()
    return int((frame["t"] - target_ts).abs().idxmin())


def build(run_dir: Path, out_html: Path) -> None:
    report = json.loads((run_dir / "results.json").read_text(encoding="utf-8"))
    report.setdefault("run_id", run_dir.name)

    frames = {
        "original": pd.read_csv(run_dir / "original_reviews.csv"),
        "modern": pd.read_csv(run_dir / "modern_reviews.csv"),
    }
    examples = []
    for group, stamp_iso, which in CASE_SPECS:
        frame = frames[group]
        i = _lookup_index(frame, stamp_iso)
        j, pairs = replay_update(frame, i, BENGALURU, 10)
        complete = [p for p in pairs if all(x is not None for x in p)]
        if not complete:
            continue
        case = complete[which]
        a, b, c, k = case
        t, curves = profiles(frame, j, i, case, BENGALURU)
        examples.append(
            dict(
                date=utc(frame.t[i]).strftime("%d %b %Y"),
                kind=group,
                illustration=(group == "original"),
                review=str(frame.review[i]),
                alert=bool(frame.flag[i]),
                delta=float(frame.delta_s[i]),
                score=float(frame.score[i]),
                epochs=[
                    utc(frame.t[x]).strftime("%d %b %Y %H:%M:%S") for x in [j, i, k]
                ],
                peaks=[float(p.peak) for p in (a, b, c)],
                rise=float(c.rise),
                end=float(c.end),
                start=float(t[0]),
                tracks=[x[0].round(3).tolist() for x in curves.values()],
            )
        )

    passes_df = pd.read_csv(run_dir / "passes.csv")
    slot_path = run_dir / "slot_overlaps.csv"
    if slot_path.is_file():
        slot_df = pd.read_csv(slot_path)
    else:
        slot_df = overlap_outcomes(passes_df, year=2026)

    slot_30 = {}
    if len(slot_df):
        s30 = slot_df[slot_df.window_s == 30]
        if len(s30):
            slot_30 = {
                k: int(v) for k, v in s30.iloc[0].to_dict().items()
            }

    test_2026 = passes_df[(passes_df.year == 2026) & (passes_df.status == "Paired")].dropna(
        subset=["old_peak_s"]
    )
    delta_abs = test_2026.peak_s.abs() - test_2026.old_peak_s.abs()
    pt = report["pass_test"]
    pt.setdefault("prior_closer", int((delta_abs > PEAK_TIE_TOLERANCE_S).sum()))
    pt.setdefault("peak_ties", int((delta_abs.abs() <= PEAK_TIE_TOLERANCE_S).sum()))
    pt.setdefault("slot_overlap_30s", slot_30)
    pt["tie_tolerance_s"] = float(pt.get("tie_tolerance_s", PEAK_TIE_TOLERANCE_S))

    orig_df = frames["original"]
    mod_df = frames["modern"]
    cov_df = pd.read_csv(run_dir / "coverage.csv")
    status_2026 = passes_df[passes_df.year == 2026].status.value_counts().to_dict()
    report["counts"] = dict(
        orig_scored=int(len(orig_df)),
        orig_flags=int(orig_df.flag.sum()),
        orig_flag_dates=int(pd.to_datetime(orig_df.loc[orig_df.flag, "stamp"], utc=True).dt.date.nunique()),
        mod_scored=int(len(mod_df)),
        mod_fit=int((mod_df.split == "Fit").sum()),
        mod_cal=int((mod_df.split == "Calibration").sum()),
        mod_test=int((mod_df.split == "Test").sum()),
        coverage_total=int(len(cov_df)),
        coverage_available=int(cov_df.available.sum()),
        no_ref_2026=int(status_2026.get("No reference", 0)),
        prior_only_2026=int(status_2026.get("Prior only", 0)),
    )

    report["cases"] = examples
    report["height"] = pd.read_csv(run_dir / "height_metrics.csv").to_dict("records")
    report["stress"] = (
        pd.read_csv(run_dir / "stress.csv")
        .query("fraction==0.5")
        .groupby("scenario")[["flip_percent", "dropped"]]
        .mean()
        .reset_index()
        .to_dict("records")
    )
    template = (Path(__file__).resolve().parent / "scripts/demo_template.html").read_text(
        encoding="utf-8"
    )
    out_html.write_text(
        template.replace("__SNAPSHOT__", json.dumps(report, allow_nan=False)),
        encoding="utf-8",
    )


def main() -> None:
    root = Path(__file__).resolve().parent
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--run-dir",
        type=Path,
        default=root / "evidence",
        help="Source benchmark/evidence directory (default: evidence/).",
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=root / "OrbitWitness-Demo.html",
        help="Output HTML path (default: OrbitWitness-Demo.html).",
    )
    args = parser.parse_args()
    run_dir = args.run_dir if args.run_dir.is_absolute() else (root / args.run_dir).resolve()
    out_html = args.out if args.out.is_absolute() else (root / args.out).resolve()
    build(run_dir, out_html)


if __name__ == "__main__":
    main()
