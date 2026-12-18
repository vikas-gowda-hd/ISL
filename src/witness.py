"""Frozen experiments, independent physical checks, and reproducible stress scenarios."""

from dataclasses import dataclass
from pathlib import Path
import json
import hashlib

import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from src.geometry import DAY, epoch, parse, teme, utc

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "witness"
LEGACY = ROOT / "data" / "processed"
RAW = ROOT / "data/raw/historical_tle/iss_historical_tle.txt"
LEVEL_FIELDS = [
    "period_s",
    "ecc",
    "inclination",
    "bstar",
    "gap_h",
    "period_rate",
    "bstar_change",
    "kp",
    "dst",
    "f107",
    "wind",
]
FIELDS = [
    "delta_s",
    "delta_ecc",
    "delta_inclination",
    "bstar",
    "gap_h",
    "period_rate",
    "bstar_change",
    "kp",
    "dst",
    "f107",
    "wind",
]
SCENARIOS = [
    "Clock rounding",
    "Missing updates",
    "Duplicate records",
    "Stale elements",
    "Missing weather",
    "Measurement noise",
]


def file_hash(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def verify_sources():
    for name, digest in json.loads((DATA / "provenance.json").read_text())[
        "outputs"
    ].items():
        if file_hash(DATA / name) != digest:
            raise ValueError("Snapshot checksum mismatch for " + name)


def weather():
    return pd.read_csv(
        DATA / "weather.csv", index_col="day", parse_dates=["day"]
    ).tz_localize("UTC")


def source(legacy=False):
    if legacy:
        lines = RAW.read_text().splitlines()
        if len(lines) % 2:
            raise ValueError("Unpaired TLE")
        d = pd.DataFrame({"line1": lines[::2], "line2": lines[1::2]})
    else:
        verify_sources()
        d = pd.read_csv(DATA / "orbits.csv")
    sats = [parse(a, b) for a, b in zip(d.line1, d.line2)]
    d["t"] = [epoch(s) for s in sats]
    if not (np.diff(d.t) > 0).all():
        raise ValueError("Expected ordered, distinct epochs")
    if legacy:
        # Restore the original CSV alignment while retaining the precise propagation epoch.
        d["stamp"] = pd.to_datetime(d.t.round(), unit="s", utc=True)
        d = d.drop_duplicates("stamp").reset_index(drop=True)
        d["known"] = d.t
    else:
        d["stamp"] = pd.to_datetime(
            (d.t * 1e6).round().astype("int64"), unit="us", utc=True
        ).astype("datetime64[ns, UTC]")
        d["known"] = pd.to_datetime(d.collected, utc=True).map(lambda x: x.timestamp())
        if (d.known < d.t).any():
            raise ValueError("Collection precedes epoch")
    return d


def dedup(d):
    # Identical/near-identical solutions amplify rate features. Keep earliest epoch.
    return (
        d.sort_values("t", kind="stable")
        .loc[lambda x: x.t.diff().fillna(np.inf) >= 60]
        .copy()
    )


def elements(d):
    d = d.copy()
    s = [parse(a, b) for a, b in zip(d.line1, d.line2)]
    d["period_s"] = [2 * np.pi * 60 / x.no_kozai for x in s]
    d["ecc"] = [x.ecco for x in s]
    d["inclination"] = [np.degrees(x.inclo) for x in s]
    d["bstar"] = [x.bstar for x in s]
    return d


def derivatives(d):
    d = d.copy()
    d["gap_h"] = d.t.diff() / 3600
    d["delta_s"] = d.period_s.diff()
    d["delta_ecc"] = d.ecc.diff()
    d["delta_inclination"] = d.inclination.diff()
    d["period_rate"] = d.delta_s / d.gap_h.where(d.gap_h > 0)
    d["bstar_change"] = d.bstar.diff()
    return d


def with_weather(d):
    # Previous UTC day only. Archived observations do not imply real-time availability.
    w = weather()
    prev = pd.to_datetime(d.t, unit="s", utc=True).dt.floor("D") - pd.Timedelta(days=1)
    return d.join(w[["kp", "dst", "wind", "f107"]], on=prev)


def prepare_new():
    return with_weather(derivatives(dedup(elements(source())))).reset_index(drop=True)


def fit(x, seed=42):
    if not np.isfinite(x).all():
        raise ValueError("Invalid training data")
    model = make_pipeline(
        StandardScaler(),
        IsolationForest(
            n_estimators=200, contamination=0.05, random_state=seed, n_jobs=1
        ),
    )
    model.fit(x)
    return model


def physics(d, floor=0.25):
    """Independent period-step review. Next observations only corroborate retrospectively."""
    if not (0.01 <= floor <= 60):
        raise ValueError("Choose a step threshold between 0.01 and 60 seconds")
    d = d.copy()
    reliable = d.gap_h.between(0.5, 36)
    jump = d.delta_s.where(reliable)
    # Robust baseline based exclusively on previous valid changes.
    prior = jump.shift(1).rolling(40, min_periods=10)
    med = prior.median().fillna(0)
    scatter = prior.apply(
        lambda x: np.nanmedian(abs(x - np.nanmedian(x))), raw=True
    ).fillna(0)
    d["limit_s"] = np.maximum(floor, 6 * 1.4826 * scatter)
    d["drift_s"] = jump - med
    d["step"] = d.drift_s.abs() >= d.limit_s
    d["evidence"] = np.select(
        [~reliable, d.step & (d.delta_s > 0), d.step],
        ["Gap outside review range", "Longer orbital period", "Shorter orbital period"],
        "Within step limit",
    )
    d["review"] = np.select(
        [~reliable, d.flag & d.step, ~d.flag & d.step, d.flag],
        ["Check sampling", "Both", "Silent change", "Model only"],
        "Neither",
    )
    d["followup"] = "—"
    values = d.period_s.to_numpy()
    times = d.t.to_numpy()
    for i in np.flatnonzero(d.step):
        step_val = float(d.delta_s.iloc[i])
        j = np.searchsorted(times, times[i] + 1800)
        k = np.searchsorted(times, times[j] + 1800) if j < len(times) else j
        if (
            k >= len(times)
            or times[k] - times[i] > DAY * 2
            or not np.isfinite(step_val)
            or step_val == 0
        ):
            state = "Insufficient follow-up"
        else:
            prior_val = values[i - 1] if i > 0 else values[i] - step_val
            residual = (values[[j, k]] - prior_val) / step_val
            state = "Persists" if np.min(residual) >= 0.5 else "Weakens or reverses"
        d.at[d.index[i], "followup"] = state
    return d


@dataclass
class Study:
    df: pd.DataFrame
    model: object
    names: list
    centres: pd.Series
    historical: bool


def study(historical=False):
    if historical:
        raw = source(True)
        data = pd.read_csv(LEGACY / "iss_combined_dataset.csv")
        if not pd.to_datetime(data.timestamp, utc=True).equals(raw.stamp):
            raise ValueError("The historical CSV no longer matches its original TLEs.")
        d = derivatives(elements(raw))
        if not np.allclose(
            86400 / data.mean_motion_rev_day, d.period_s, atol=1e-6, rtol=0
        ):
            raise ValueError("Mean motion and archive disagree.")
        d = (
            d.drop(columns=["bstar", "bstar_change"])
            .join(data.drop(columns=["timestamp"]))
            .iloc[1:]
            .reset_index(drop=True)
        )
        names = json.loads((ROOT / "models/model_metadata.json").read_text())[
            "feature_names"
        ]
        train = np.arange(len(d)) < 748
        d["split"] = np.where(train, "Fit", "Test")
        centres = d.loc[train, names].median()
    else:
        d = prepare_new().iloc[1:].reset_index(drop=True)
        names = FIELDS
        train = d.stamp.dt.year == 2024
        d["split"] = d.stamp.dt.year.map(
            {2024: "Fit", 2025: "Calibration", 2026: "Test"}
        )
        centres = d.loc[train, names].median()
    d["imputed"] = d[names].isna().sum(axis=1)
    x = d[names].fillna(centres).to_numpy()
    model = fit(x[train])
    d["score"] = model.decision_function(x)
    d["flag"] = d.score < 0
    if not historical:
        levels = d[LEVEL_FIELDS].fillna(d.loc[train, LEVEL_FIELDS].median()).to_numpy()
        d["level_flag"] = fit(levels[train]).decision_function(levels) < 0
    if historical:
        saved = pd.read_csv(LEGACY / "iss_orbital_candidates.csv")
        flag_stamps = set(d.stamp[d.flag])
        if set(pd.to_datetime(saved.timestamp, utc=True)) != flag_stamps:
            raise ValueError(
                "Historical flags differ from the original fit. Check locked versions."
            )
        ref_reviews = ROOT / "evidence" / "original_reviews.csv"
        if ref_reviews.exists():
            ref = pd.read_csv(ref_reviews)
            if set(pd.to_datetime(ref.loc[ref["flag"], "stamp"], utc=True)) != flag_stamps:
                raise ValueError(
                    "Historical flags differ from independent evidence/original_reviews.csv reference."
                )
    return Study(physics(d), model, names, centres, historical)


def explain(st, i):
    row = st.df.iloc[i]
    x = row[st.names].to_numpy(dtype=float)
    x = np.where(np.isnan(x), st.centres.to_numpy(), x)
    samples = np.tile(x, (len(x), 1))
    np.fill_diagonal(samples, st.centres.to_numpy())
    effects = st.model.decision_function(samples) - row.score
    return pd.DataFrame(
        dict(
            feature=st.names,
            value=x,
            training_median=st.centres.to_numpy(),
            score_change=effects,
        )
    ).sort_values("score_change", ascending=False)


def events(d):
    output = []
    for e in pd.read_csv(DATA / "events.csv").itertuples():
        t = pd.Timestamp(e.date, tz="UTC")
        if t > d.stamp.max() or t + pd.Timedelta("2D") < d.stamp.min():
            continue
        win = d[(d.stamp >= t) & (d.stamp < t + pd.Timedelta("2D"))]
        output.append(
            dict(
                day=e.date,
                event=e.event,
                updates=len(win),
                alerts=int(win.flag.sum()),
                steps=int(win.step.sum()),
                silent=int((win.review == "Silent change").sum()),
                source=e.source,
            )
        )
    return pd.DataFrame(output)


def perturb(base, kind, fraction, seed):
    if kind not in SCENARIOS or not 0 <= fraction <= 1:
        raise ValueError("Invalid experiment settings")
    rng = np.random.default_rng(seed)
    data = base.copy()
    pool = data.index[data.stamp.dt.year == 2026]
    ids = np.sort(rng.choice(pool, size=int(len(pool) * fraction), replace=False))
    if kind == "Missing updates":
        data = data.drop(ids)
    elif kind == "Clock rounding":
        data.loc[ids, "t"] = np.round(data.loc[ids, "t"] / 3600) * 3600
    elif kind == "Duplicate records":
        data = pd.concat([data, data.loc[ids]])
    elif kind == "Stale elements":
        cols = ["period_s", "inclination", "ecc", "bstar"]
        data.loc[ids, cols] = data[cols].shift(1).loc[ids].values
    elif kind == "Measurement noise":
        data.loc[ids, "period_s"] += rng.normal(0, 0.15, len(ids))
    data = with_weather(derivatives(dedup(data)))
    if kind == "Missing weather":
        data.loc[ids, ["wind", "kp", "dst", "f107"]] = np.nan
    return data, len(ids)


def stress(st, kind, fraction=0.2, seed=42, base=None):
    if st.historical:
        raise ValueError("Stress scenarios use the frozen modern model.")
    if base is None:
        base = dedup(elements(source())).reset_index(drop=True)
    data, targets = perturb(base, kind, fraction, seed)
    data = data[data.stamp.dt.year == 2026]
    ref = st.df[st.df.split == "Test"].set_index("stamp")
    if data.empty:
        raise ValueError("No remaining test data")
    x = data[st.names].fillna(st.centres).to_numpy()
    score = st.model.decision_function(x)
    comp = ref.loc[data.stamp, ["score", "flag"]].copy()
    comp["changed_score"] = score
    comp["flipped"] = comp.flag != (score < 0)
    return dict(
        scenario=kind,
        seed=int(seed),
        fraction=fraction,
        targets=targets,
        total=len(ref),
        paired=len(comp),
        dropped=len(ref) - len(comp),
        flips=int(comp.flipped.sum()),
        flip_percent=100 * comp.flipped.mean(),
        mean_abs_shift=abs(comp.score - score).mean(),
    ), comp


def sat_at(d, i):
    row = d.iloc[i]
    return parse(row.line1, row.line2)


def forecast_check(d, hours):
    """Epoch Separation (Retrospective): nearest future epoch at/after horizon within 6 h."""
    if hours <= 0:
        raise ValueError("Horizon must be positive")
    times = d.t.values
    sats = [parse(a, b) for a, b in zip(d.line1, d.line2)]
    rows = []
    for i, j in enumerate(np.searchsorted(times, times + 3600 * hours)):
        if j >= len(d) or times[j] - times[i] > (hours + 6) * 3600:
            continue
        if utc(times[j]).year != utc(times[i]).year:
            continue
        residual = teme(sats[i], times[j])[0] - teme(sats[j], times[j])[0]
        rows.append(
            (
                i,
                j,
                utc(times[i]).year,
                hours,
                (times[j] - times[i]) / 3600,
                np.linalg.norm(residual),
            )
        )
    return pd.DataFrame(
        rows, columns=["start_id", "end_id", "year", "horizon_h", "actual_h", "km"]
    )


def forecast_check_operational(d, hours):
    """Operational collection-time position comparison enforcing known <= target and causal fit."""
    if hours <= 0:
        raise ValueError("Horizon must be positive")
    times = d.t.to_numpy()
    known = d.known.to_numpy()
    years = d.stamp.dt.year.to_numpy()
    known_years = pd.to_datetime(known, unit="s", utc=True).year.to_numpy()
    reversed_arrival = np.r_[False, known[1:] < known[:-1]]
    late_fit_epoch = (years == 2024) & (known_years > 2024)
    sats = [parse(a, b) for a, b in zip(d.line1, d.line2)]
    rows = []
    not_collected_excluded = 0
    for i, j in enumerate(np.searchsorted(times, times + 3600 * hours)):
        if reversed_arrival[i] or late_fit_epoch[i]:
            continue
        if j >= len(d) or times[j] - times[i] > (hours + 6) * 3600:
            continue
        if years[j] != years[i]:
            continue
        if known[i] > times[j]:
            not_collected_excluded += 1
            continue
        residual = teme(sats[i], times[j])[0] - teme(sats[j], times[j])[0]
        rows.append(
            (
                i,
                j,
                int(years[i]),
                hours,
                float((times[j] - times[i]) / 3600),
                float((times[j] - known[i]) / 3600),
                float(np.linalg.norm(residual)),
            )
        )
    out = pd.DataFrame(
        rows,
        columns=[
            "start_id",
            "end_id",
            "year",
            "horizon_h",
            "actual_h",
            "receipt_lead_h",
            "km",
        ],
    )
    out.attrs["summary"] = {
        "reversed_arrivals_excluded": int(reversed_arrival.sum()),
        "late_fit_epochs_excluded": int(late_fit_epoch.sum()),
        "not_collected_in_time_excluded": int(not_collected_excluded),
        "evaluated_pairs": int(len(out)),
    }
    return out


def daily(st):
    df = st.df
    # Keplerian mean height proxy in km, avoiding instantaneous latitude differences.
    a = (398600.4418 * (df.period_s / (2 * np.pi)) ** 2) ** (1 / 3) - 6378.137
    daily = a.set_axis(df.stamp).resample("D").median().rename("height")
    return weather().join(daily).assign(loss_m=-1000 * daily.diff())


def lags(st):
    d = daily(st)
    out = []
    for field in ["kp", "ap", "f107"]:
        for lag in range(6):
            pair = pd.concat([d.loss_m, d[field].shift(lag)], axis=1).dropna()
            out.append(
                dict(
                    variable=field,
                    lag_days=lag,
                    n=len(pair),
                    spearman=pair.loss_m.corr(pair[field], method="spearman"),
                )
            )
    return pd.DataFrame(out)
