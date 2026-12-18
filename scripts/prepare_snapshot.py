"""Convert local source files to a compact, auditable, pinned research snapshot."""

import argparse
import hashlib
import json
from pathlib import Path

import sys
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.geometry import parse

SAT = "https://satchecker.cps.iau.org/tools/get-tle-data/?id=25544&id_type=catalog"
OMNI = "https://spdf.gsfc.nasa.gov/pub/data/omni/low_res_omni/"
UNTIL = "2026-12-18 00:00:00 UTC"  # exclusive epoch and hourly weather boundary


def digest(f):
    return hashlib.sha256(f.read_bytes()).hexdigest()


def prepare(src, out):
    out.mkdir(exist_ok=True, parents=True)
    data = json.loads((src / "sat.json").read_text())
    if data.get("count") != len(data.get("data", [])):
        raise ValueError(
            f"SatChecker count mismatch: header={data.get('count')}, rows={len(data.get('data', []))}"
        )
    chosen, rows = {}, []
    for r in data["data"]:
        if (
            "2024" <= r["epoch"] < UNTIL
            and r["date_collected"] <= "2026-12-18 13:54:00 UTC"
        ):
            a, b = r["tle_line1"], r["tle_line2"]
            if r.get("satellite_id") != 25544:
                raise ValueError(f"Unexpected satellite_id: {r.get('satellite_id')}")
            parse(a, b)
            rows.append((r["date_collected"], r["data_source"], a, b))
    for row in sorted(rows):
        chosen.setdefault(row[2][18:32], row)
    tle = pd.DataFrame(
        [chosen[k] for k in sorted(chosen)],
        columns=["collected", "source", "line1", "line2"],
    )
    tle.to_csv(out / "orbits.csv", index=False)
    dfs = []
    files = {"sat.json": SAT}
    # Word numbers from the SPDF omni2.text format guide, one-based.
    fields = {
        25: ("wind", 9999),
        39: ("kp", 99),
        41: ("dst", 99999),
        50: ("ap", 999),
        51: ("f107", 999.9),
    }
    for year in (2024, 2025, 2026):
        file = "omni2_%d.dat" % year
        files[file] = OMNI + file
        raw = pd.read_csv(src / file, header=None, sep=r"\s+")
        if raw.shape[1] != 55 or not (raw[0] == year).all():
            raise ValueError("Invalid OMNI2 layout")
        dt = (
            pd.Timestamp(year=year, month=1, day=1, tz="UTC")
            + pd.to_timedelta(raw[1] - 1, unit="D")
            + pd.to_timedelta(raw[2], unit="h")
        )
        if not dt.is_unique or not (dt.diff().dropna() == pd.Timedelta("1h")).all():
            raise ValueError("Missing or repeated hourly time")
        obs = pd.DataFrame(
            {k: raw[i - 1].mask(raw[i - 1] == fill) for i, (k, fill) in fields.items()}
        )
        obs.index = dt
        obs.kp /= 10
        obs = obs.loc[obs.index < pd.Timestamp(UNTIL)]
        daily = obs.resample("D").mean()
        counts = obs.resample("D").count()
        dfs.append(daily.where(counts >= 18).join(counts.add_suffix("_hours")))
    weather = pd.concat(dfs)
    weather.index.name = "day"
    weather.to_csv(out / "weather.csv", date_format="%Y-%m-%d", float_format="%.8f")
    info = {
        "archive": data["source"],
        "version": data["version"],
        "inputs": {k: {"sha256": digest(src / k), "url": v} for k, v in files.items()},
        "selected_before_dedup": len(rows),
        "unique_precise_epochs": len(tle),
        "exclusive_epoch_end": UNTIL,
        "rule": "Earliest SatChecker collection per exact TLE epoch. Keep the first sorted source for ties.",
        "daily_weather": "Arithmetic means of valid hourly entries with at least 18 valid hours per variable. Kp divided by 10. Missing stays blank.",
        "outputs": {k: digest(out / k) for k in ["weather.csv", "orbits.csv"]},
    }
    (out / "provenance.json").write_text(json.dumps(info, indent=2) + "\n")
    print(
        tle.groupby(tle.line1.str[18:20]).size(),
        weather.count(),
        weather.dropna().tail(),
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("source", type=Path)
    p.add_argument("output", type=Path)
    args = p.parse_args()
    prepare(args.source, args.output)
