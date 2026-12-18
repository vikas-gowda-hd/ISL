"""Pass-by-pass counterfactual replay and calendar-split empirical timing bands."""

import numpy as np
import pandas as pd

from src.geometry import DAY, BENGALURU, passes, match, utc, overlap, look
from src.witness import sat_at

SLOT_WINDOWS_S = (10, 30, 60, 120)


def references(d, peak, cutoff, after, limit=12):
    """Closest sufficiently recent solution, separate from both decision branches."""
    times = d.t.to_numpy()
    a, b = np.searchsorted(times, [peak - limit * 3600, peak + limit * 3600])
    ix = np.arange(max(a, after + 1), b)
    ix = ix[(times[ix] > cutoff) & (d.known.values[ix] > cutoff)]
    return int(ix[np.argmin(abs(times[ix] - peak))]) if len(ix) else None


def pair_at(d, cutoff):
    k = np.flatnonzero(
        (d.known.values <= cutoff)
        & (d.t.values <= cutoff)
        & (d.t.values >= cutoff - 3 * DAY)
    )
    if len(k) < 2:
        return None
    return tuple(map(int, k[-2:]))


def replay(d, previous, update, cutoff, site=BENGALURU, mask=10, hours=24):
    if previous >= update or max(d.known.iloc[previous], d.known.iloc[update]) > cutoff:
        raise ValueError("Both updates must be available at the decision time.")
    if not 1 <= hours <= 72 or cutoff - d.t.iloc[previous] > 3 * DAY:
        raise ValueError("This pair is too old for the supported replay interval.")
    stop = cutoff + hours * 3600
    old, new = sat_at(d, previous), sat_at(d, update)
    oldpasses = passes(old, cutoff - 1000, stop + 1000, site, mask, step=10.0)
    fresh = passes(new, cutoff - 1000, stop + 1000, site, mask, step=10.0)
    pairs = [(match(oldpasses, p.peak), p) for p in fresh]
    pairs.extend((p, None) for p in oldpasses if not match(fresh, p.peak))
    result = []
    for a, b in pairs:
        peak = (b or a).peak
        if not cutoff <= peak < stop:
            continue
        k = references(d, peak, cutoff, update)
        ref = None
        if k is not None:
            ref = match(
                passes(sat_at(d, k), peak - 1800, peak + 1800, site, mask, step=10.0),
                peak,
            )
        result.append((a, b, ref, k))
    return sorted(result, key=lambda x: (x[1] or x[0]).peak)


def ineligibility_reason(d, idx):
    """Return None if idx is replay-eligible, else a human-readable reason string."""
    if not 0 < idx < len(d):
        return "Pick a record with an earlier comparison."
    known = d.known.to_numpy()
    cut = known[idx]
    if (known[idx + 1 :] <= cut).any():
        return "This late arrival was already superseded at collection time."
    before = np.flatnonzero(known[:idx] <= cut)
    if not len(before):
        return "No earlier orbital solution was collected by this decision time."
    prev = int(before[-1])
    if cut - float(d.t.iloc[prev]) > 3 * DAY:
        return "The newest available earlier solution exceeds the 72-hour freshness policy."
    return None


def resolve_prior_index(d, idx):
    """Return the index of the newest already-collected predecessor for idx, or raise ValueError."""
    reason = ineligibility_reason(d, idx)
    if reason is not None:
        raise ValueError(reason)
    known = d.known.to_numpy()
    cut = known[idx]
    before = np.flatnonzero(known[:idx] <= cut)
    return int(before[-1])


def eligible_updates(d):
    """Boolean mask of replay-eligible update indices shared across UI and backend."""
    n = len(d)
    mask = np.zeros(n, dtype=bool)
    known = d.known.to_numpy()
    times = d.t.to_numpy()
    later_min = np.full(n, np.inf)
    if n > 1:
        later_min[:-1] = np.minimum.accumulate(known[1:][::-1])[::-1]
    for idx in range(1, n):
        cut = known[idx]
        if cut >= later_min[idx]:
            continue
        before = np.flatnonzero(known[:idx] <= cut)
        if not len(before):
            continue
        prev = int(before[-1])
        if cut - times[prev] <= 3 * DAY:
            mask[idx] = True
    return pd.Series(mask, index=d.index)


def replay_update(d, idx, site, mask):
    prev = resolve_prior_index(d, idx)
    cut = float(d.known.iloc[idx])
    return prev, replay(d, prev, idx, cut, site, mask, 36)


def profiles(d, prev, idx, case, site, step=1):
    a, b, ref, k = case
    available = [p for p in (a, b, ref) if p]
    grid = np.arange(
        np.floor(min(p.rise for p in available)) - 20,
        np.ceil(max(p.end for p in available)) + 21,
        step,
    )
    curves = {}
    for label, ident in [
        ("Keep prior", prev),
        ("Accept update", idx),
        ("Later estimate", k),
    ]:
        if ident is not None:
            curves[label] = look(sat_at(d, ident), grid, site)
    return grid, curves


def distinguish(curves, mask):
    def rays(name):
        el, az, _ = curves[name]
        a, e = np.radians(az), np.radians(el)
        return np.stack(
            [np.sin(a) * np.cos(e), np.cos(a) * np.cos(e), np.sin(e)], axis=1
        )

    dep = np.degrees(
        np.arccos(
            np.clip((rays("Keep prior") * rays("Accept update")).sum(axis=1), -1, 1)
        )
    )
    dep[(curves["Keep prior"][0] < mask) | (curves["Accept update"][0] < mask)] = np.nan
    return dep


def calendar(d):
    """One decision per day, using collection times. Hold late estimates for comparison."""
    rows = []
    coverage = []
    last = utc(d.t.max()).date()
    for stamp in pd.date_range(
        "2025-01-01", last, freq="D", tz="UTC", inclusive="left"
    ):
        cut = stamp.timestamp()
        ids = pair_at(d, cut)
        if ids is None:
            coverage.append([stamp, 0, False])
            continue
        a, b = ids
        cases = replay(d, a, b, cut)
        coverage.append([stamp, len(cases), True])
        for prior, accepted, later, k in cases:
            if not accepted:
                status = "Prior only"
            elif k is None:
                status = "No reference"
            elif not later:
                status = "No matching reference pass"
            elif utc(d.known.iloc[k]).year != stamp.year:
                status = "Cross-year reference"
            else:
                status = "Paired"
            p = accepted or prior
            row = dict(
                day=stamp.date().isoformat(),
                year=stamp.year,
                status=status,
                old_id=a,
                new_id=b,
                ref_id=k,
                peak=utc(p.peak).isoformat(),
                age_h=(p.peak - d.t.iloc[b]) / 3600,
            )
            if status == "Paired":
                for key in ["rise", "peak", "end"]:
                    row[key + "_s"] = getattr(accepted, key) - getattr(later, key)
                    row["old_" + key + "_s"] = (
                        getattr(prior, key) - getattr(later, key) if prior else np.nan
                    )
                row["accepted_overlap_s"] = overlap(accepted, later, 30)
                row["prior_overlap_s"] = overlap(prior, later, 30)
                for w in SLOT_WINDOWS_S:
                    if w == 30:
                        continue
                    row[f"accepted_overlap_{w}s"] = overlap(accepted, later, w)
                    row[f"prior_overlap_{w}s"] = overlap(prior, later, w)
            rows.append(row)
    return pd.DataFrame(rows), pd.DataFrame(
        coverage, columns=["date", "passes", "available"]
    )


def overlap_outcomes(cases, windows=SLOT_WINDOWS_S, year=2026, tol=1e-6):
    """Aggregate camera slot overlap outcomes (equal, improved, worsened, zero_to_positive)."""
    df = cases[cases.status == "Paired"]
    if year is not None:
        df = df[df.year == year]
    rows = []
    for w in windows:
        acc_col = "accepted_overlap_s" if w == 30 else f"accepted_overlap_{w}s"
        pri_col = "prior_overlap_s" if w == 30 else f"prior_overlap_{w}s"
        if acc_col not in df.columns or pri_col not in df.columns:
            continue
        sub = df.dropna(subset=[acc_col, pri_col])
        acc = sub[acc_col].to_numpy(dtype=float)
        pri = sub[pri_col].to_numpy(dtype=float)
        diff = acc - pri
        improved = int((diff > tol).sum())
        worsened = int((diff < -tol).sum())
        equal = int((np.abs(diff) <= tol).sum())
        zero_to_positive = int(((pri <= tol) & (acc > tol)).sum())
        both_zero = int(((pri <= tol) & (acc <= tol)).sum())
        rows.append(
            dict(
                window_s=int(w),
                n=int(len(sub)),
                equal=equal,
                improved=improved,
                worsened=worsened,
                zero_to_positive=zero_to_positive,
                both_zero=both_zero,
            )
        )
    return pd.DataFrame(rows)


def intervals(cases):
    df = cases[cases.status == "Paired"]
    results = []
    for name, lo, hi in [
        ("All", 0, np.inf),
        ("0–12 h", 0, 12),
        ("12–24 h", 12, 24),
        ("24–36 h", 24, 36),
        ("36+ h", 36, np.inf),
    ]:
        s = df[(df.age_h >= lo) & (df.age_h < hi)]
        for measure in ["rise", "peak", "end"]:
            col = measure + "_s"
            cal = s[s.year == 2025][col].abs()
            test = s[s.year == 2026][col].abs()
            band = (
                cal.quantile(0.90, interpolation="higher") if len(cal) >= 30 else np.nan
            )
            results.append(
                dict(
                    age=name,
                    measure=measure,
                    cal_n=len(cal),
                    test_n=len(test),
                    band_s=band,
                    coverage_pct=100 * (test <= band).mean()
                    if np.isfinite(band)
                    else np.nan,
                    test_median_s=test.median(),
                    test_p95_s=test.quantile(0.95),
                )
            )
    return pd.DataFrame(results)


def first_touch_slot_s(branch, ref):
    """Minimum centered camera slot width (s) for branch peak to overlap [ref.rise, ref.end]."""
    if not branch or not ref:
        return None
    if ref.rise <= branch.peak <= ref.end:
        return 0.0
    if branch.peak < ref.rise:
        return float(2.0 * (ref.rise - branch.peak))
    return float(2.0 * (branch.peak - ref.end))


def slot_sensitivity(prior, update, ref, widths=None):
    """Sweep camera slot widths against a reference pass using exact overlap geometry."""
    grid = np.arange(5, 185, 5, dtype=float) if widths is None else np.asarray(widths, dtype=float)
    rows = []
    for w in grid:
        rows.append(
            {
                "window_s": float(w),
                "prior_overlap_s": overlap(prior, ref, float(w)),
                "update_overlap_s": overlap(update, ref, float(w)),
            }
        )
    return {
        "curve": pd.DataFrame(rows),
        "prior_first_touch_s": first_touch_slot_s(prior, ref),
        "update_first_touch_s": first_touch_slot_s(update, ref),
    }
