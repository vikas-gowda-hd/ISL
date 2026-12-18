"""7-day mean orbit height baseline and residual correction (causal as-of and retrospective)."""

import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestRegressor

from src.witness import daily, weather

WEATHER_LAG_BUFFER_DAYS = 1  # At end of day D (D+1 00:00 UTC), only weather up to D-1 is used.


def as_of_panel(st):
    """Build strictly causal origin-day feature histories using only records with known <= cutoff."""
    df = st.df
    w = weather()
    realized = daily(st).height
    all_days = realized.index
    if not len(all_days):
        raise ValueError("No daily height records available for backtest.")

    heights_km = (
        398600.4418 * (df.period_s.to_numpy() / (2 * np.pi)) ** 2
    ) ** (1 / 3) - 6378.137
    known_arr = df.known.to_numpy()
    t_arr = df.t.to_numpy()
    day_naive = df.stamp.dt.tz_convert("UTC").dt.tz_localize(None).dt.floor("D").to_numpy()

    weather_cols = ["kp", "ap", "f107", "wind", "dst"]
    rows = []
    for origin in all_days:
        cutoff = (origin + pd.Timedelta(days=1)).timestamp()
        avail = (known_arr <= cutoff) & (t_arr <= cutoff)
        origin_naive = origin.tz_convert("UTC").tz_localize(None)
        win_start = (origin_naive - pd.Timedelta(days=7)).to_datetime64()
        win_end = origin_naive.to_datetime64()
        mask = avail & (day_naive >= win_start) & (day_naive <= win_end)
        win_index = pd.date_range(
            origin - pd.Timedelta(days=7), origin, freq="D", tz="UTC"
        )
        if mask.any():
            idx_days = pd.DatetimeIndex(day_naive[mask]).tz_localize("UTC")
            h_win = (
                pd.Series(heights_km[mask], index=idx_days)
                .groupby(level=0)
                .median()
                .reindex(win_index)
            )
        else:
            h_win = pd.Series(np.nan, index=win_index)

        origin_height = float(h_win.iloc[-1])
        losses = -1000.0 * h_win.diff()
        recent = losses.iloc[1:]  # last 7 days (D-6 .. D)
        decline = float(recent.median()) if recent.notna().sum() >= 4 else np.nan
        scatter = float(recent.std()) if recent.notna().sum() >= 4 else np.nan
        last_loss = float(recent.iloc[-1])

        weather_day = origin - pd.Timedelta(days=WEATHER_LAG_BUFFER_DAYS)
        if weather_day in w.index:
            w_vals = {c: float(w.at[weather_day, c]) for c in weather_cols}
        else:
            w_vals = {c: np.nan for c in weather_cols}

        rows.append(
            {
                "origin": origin,
                "height": origin_height,
                "decline": decline,
                "scatter": scatter,
                "last_loss": last_loss,
                **w_vals,
            }
        )

    panel = pd.DataFrame(rows).set_index("origin")
    panel["realized_height"] = realized
    return panel


def backtest(st, mode="as_of"):
    if mode not in ("as_of", "retrospective"):
        raise ValueError("mode must be 'as_of' or 'retrospective'")

    if mode == "as_of":
        data = as_of_panel(st)
        x = data[["kp", "ap", "f107", "wind", "dst", "decline", "scatter", "last_loss"]]
        realized = data["realized_height"]
        origin_height = data["height"]
    else:
        data = daily(st)
        # Retrospective: uses full-archive daily medians without collection-time cutoff.
        x = data[["kp", "ap", "f107", "wind", "dst"]].shift(1)
        x["decline"] = data.loss_m.rolling(7, min_periods=4).median()
        x["scatter"] = data.loss_m.rolling(7, min_periods=4).std()
        x["last_loss"] = data.loss_m
        realized = data.height
        origin_height = data.height

    output = []
    for horizon in range(1, 8):
        base = origin_height - x.decline * horizon / 1000
        truth = realized.shift(-horizon)
        ok = (
            base.notna()
            & truth.notna()
            & (data.index.year == (data.index + pd.Timedelta(days=horizon)).year)
        )
        training = ok & (data.index.year == 2024)
        if not training.any():
            raise ValueError(f"No valid 2024 training pairs for horizon {horizon}")
        train_medians = x[training].median().fillna(0.0)
        filled = x.fillna(train_medians)
        model = RandomForestRegressor(
            n_estimators=100, min_samples_leaf=10, random_state=42, n_jobs=1
        )
        model.fit(filled[training], (truth - base)[training])
        test = ok & (data.index.year > 2024)
        pred = base[test] + model.predict(filled[test])
        error = (truth[test] - pred).abs()
        cal_errors = error[error.index.year == 2025]
        if cal_errors.empty:
            raise ValueError(f"No valid 2025 calibration pairs for horizon {horizon}")
        radius = cal_errors.quantile(0.90, interpolation="higher")
        output.append(
            pd.DataFrame(
                dict(
                    lead=horizon,
                    reference_km=truth[test],
                    forecast_km=pred,
                    trend_km=base[test],
                    persistence_km=origin_height[test],
                    halfwidth_km=radius,
                    inside=error <= radius,
                    year=pred.index.year,
                )
            )
        )
    return pd.concat(output).rename_axis("origin").reset_index()


def stats(rows):
    result = []
    for horizon, part in rows[rows.year == 2026].groupby("lead"):
        out = dict(
            days=horizon,
            n=len(part),
            coverage_pct=100 * part.inside.mean(),
            band_km=part.halfwidth_km.iloc[0],
        )
        for col in ["forecast", "trend", "persistence"]:
            out[col + "_mae_km"] = abs(part[col + "_km"] - part.reference_km).mean()
        result.append(out)
    return pd.DataFrame(result)


def boost_proxy(alt_km, dv_m_s):
    """Illustrative tangential prograde impulse from an ideal circular orbit."""
    if not 150 <= alt_km <= 500 or not 0 <= dv_m_s <= 10:
        raise ValueError("Outside the classroom model range.")
    mu = 398600.4418
    radius = 6378.137 + alt_km
    v = np.sqrt(mu / radius) + dv_m_s / 1000
    sma = 1 / (2 / radius - v * v / mu)
    return sma - radius, 2 * (sma - radius)
