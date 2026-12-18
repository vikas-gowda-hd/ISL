"""Streamlit research console. All replay paths read the pinned snapshot, never the live cache."""

import json
import os
from html import escape
from pathlib import Path

import numpy as np
import pandas as pd
import streamlit as st
import plotly.graph_objects as go

from src.geometry import BENGALURU, SITES, DAY, utc, overlap, passes, triangulate, ecef
from src.witness import (
    ROOT,
    DATA,
    SCENARIOS,
    study,
    stress,
    explain,
    physics,
    events,
    sat_at,
    verify_sources,
    file_hash,
    forecast_check_operational,
)
from src.replay import (
    replay_update,
    profiles,
    distinguish,
    eligible_updates,
    ineligibility_reason,
    overlap_outcomes,
    slot_sensitivity,
)
from src.observation import panorama_mask, rank, triangulation_trial
from src.weather_model import boost_proxy

DEFAULT_EV = ROOT / "evidence"
EV = DEFAULT_EV  # Backwards-compatible default constant.
PAGES = [
    "Pass replay",
    "Change review",
    "Timing reliability",
    "Stress lab",
    "Weather & altitude",
    "Observation planner",
    "Two-camera lab",
    "Benchmark report",
]
PAGE_REQUIRED_CSV = {
    "Pass replay": (),
    "Change review": (),
    "Timing reliability": ("passes", "timing_bands", "sgp4_disagreement"),
    "Stress lab": ("stress",),
    "Weather & altitude": ("height_metrics", "height_predictions", "weather_lags"),
    "Observation planner": (),
    "Two-camera lab": (),
    "Benchmark report": ("stress", "modern_reviews"),
}
C = ["#F7AC61", "#47DFBE", "#ACC8FF", "#E498C9", "#F8E38B"]
ARCHIVES = ["Assembly · 1998–99", "Modern · 2024–26"]
CONFIG = {"displaylogo": False, "displayModeBar": False, "responsive": True}


def active_run_dir() -> Path:
    """Return active evidence/run directory, honoring ORBIT_WITNESS_RUN_DIR."""
    override = os.environ.get("ORBIT_WITNESS_RUN_DIR", "").strip()
    if override:
        p = Path(override)
        return p if p.is_absolute() else (ROOT / p).resolve()
    return DEFAULT_EV


def _source_digest() -> str:
    """Compute a combined digest of source datasets so caches invalidate when files change."""
    parts = []
    for p in (
        ROOT / "data/raw/historical_tle/iss_historical_tle.txt",
        ROOT / "data/processed/iss_combined_dataset.csv",
        ROOT / "data/processed/iss_orbital_candidates.csv",
        DATA / "orbits.csv",
        DATA / "weather.csv",
        DATA / "events.csv",
    ):
        parts.append(f"{p.name}:{file_hash(p)}" if p.is_file() else f"{p.name}:missing")
    return "|".join(parts)


@st.cache_resource(show_spinner="Fitting the frozen model and checking the archive…")
def _trained_cached(history: bool, digest: str):
    return study(history)


def trained(history):
    return _trained_cached(bool(history), _source_digest())


@st.cache_data(show_spinner=False)
def _read_csv_cached(path_str: str, digest: str):
    return pd.read_csv(path_str)


def read_csv(name):
    path = active_run_dir() / (name + ".csv")
    if not path.is_file():
        raise FileNotFoundError(
            f"Missing required artifact '{name}.csv' in {active_run_dir()}."
        )
    return _read_csv_cached(str(path), file_hash(path))


def info():
    path = active_run_dir() / "results.json"
    if not path.is_file():
        raise FileNotFoundError(
            f"Missing required manifest 'results.json' in {active_run_dir()}."
        )
    return json.loads(path.read_text(encoding="utf-8"))


@st.cache_data(show_spinner=False)
def _operational_disagreement(digest: str):
    d = _trained_cached(False, digest).df
    return pd.concat([forecast_check_operational(d, h) for h in (6, 12, 24, 48, 72)])


def intro(no, title, subtitle):
    st.markdown(
        f"""<div class="ow-id">ORBIT WITNESS &nbsp; / &nbsp; {no:02d} &nbsp; &nbsp; • &nbsp; &nbsp; ISS &nbsp; 25544</div>
    <div class="ow-title">{title}</div><div class="ow-lead">{subtitle}</div>""",
        unsafe_allow_html=True,
    )


def figures(entries):
    body = "".join(
        f'<div><small>{escape(label)}</small><strong style="color:{color}">{escape(str(value))}</strong><span>{escape(note)}</span></div>'
        for label, value, note, color in entries
    )
    st.markdown('<div class="ow-strip">' + body + "</div>", unsafe_allow_html=True)


def chart(f, ylabel, height=315, xtitle="", time=False):
    f.update_layout(
        height=height,
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="#0a1320",
        margin=dict(l=16, r=18, b=12, t=42),
        hovermode="x unified",
        font=dict(size=12, color="#b9c9dd"),
        legend=dict(orientation="h", x=0, y=1.02, yanchor="bottom"),
        hoverlabel=dict(bgcolor="#142436", font_color="#eef5ff"),
    )
    f.update_yaxes(
        title=ylabel, gridcolor="#233346", zerolinecolor="#364c65", automargin=True
    )
    f.update_xaxes(title=xtitle, gridcolor="#152337", automargin=True)
    if time:
        f.update_xaxes(tickformat="%H:%M:%S")
    st.plotly_chart(f, theme=None, config=CONFIG, width="stretch")


def table(df, filename=None, **kwargs):
    st.dataframe(df, hide_index=True, width="stretch", **kwargs)
    if filename:
        st.download_button(
            "Export " + filename.replace("_", " "),
            df.to_csv(index=False),
            filename + ".csv",
            "text/csv",
            key=filename,
        )


def ts(t):
    return utc(t).strftime("%d %b %Y  %H:%M:%S")


def archive(kind):
    return trained(kind == ARCHIVES[0])


def sorted_index(d, options):
    return d.loc[options, "delta_s"].abs().sort_values(ascending=False).index.to_list()


def label(d, i):
    r = d.loc[i]
    return f"{r.stamp:%d %b %Y  %H:%M:%S}   ·   {r.delta_s:+.3f} s   ·   {r.review}"


def replay_page():
    intro(
        1,
        "Would we have missed the pass?",
        "Compare two predictions against a later orbit estimate. The shaded intervals are camera slots centred on each predicted peak.",
    )
    a, b, c = st.columns([1, 1.6, 0.9])
    kind = a.selectbox("Archive", ARCHIVES, key="replay_archive")
    study_data = archive(kind)
    d = study_data.df
    selected = st.session_state.pop("review_to_replay", None)
    if selected and selected[0] == kind:
        st.session_state["case_" + kind] = int(selected[1])
        if len(selected) >= 3:
            st.session_state["replay_review_floor_" + kind] = float(selected[2])
    # Shared eligibility check with backend (supersession, predecessor existence, 72h freshness).
    valid = eligible_updates(d)
    if selected and selected[0] == kind and not valid.iat[selected[1]]:
        st.session_state.pop("case_" + kind, None)
        reason = ineligibility_reason(d, int(selected[1])) or "This solution is ineligible."
        st.warning(f"{reason} Showing the first eligible update instead.")
    options = sorted_index(d, d.index[valid])
    options = sorted(options, key=lambda i: d.review.iat[i] != "Silent change")
    ix = b.selectbox(
        "Orbit update · UTC",
        options,
        format_func=lambda i: label(d, i),
        key="case_" + kind,
        help="Backfills already superseded at collection and pairs older than 72 hours are excluded.",
    )
    review_floor = st.session_state.get("replay_review_floor_" + kind, 0.25)
    custom_review = physics(d, review_floor).review.iat[ix] if abs(review_floor - 0.25) > 1e-12 else d.review.iat[ix]
    default_review = d.review.iat[ix]
    station = c.selectbox("Station", list(SITES))
    site = SITES[station]
    u, v, w = st.columns([1.25, 1, 1])
    mask = v.slider("Minimum elevation (°)", 5, 45, 10, 5)
    window = w.slider("Camera slot (seconds)", 5, 180, 30, 5)
    prev, cases = replay_update(d, ix, site, mask)
    if not cases:
        st.warning(
            "No pass peaks above this elevation in 36 hours. Try a lower horizon or a different station."
        )
        return
    selection = u.selectbox(
        "Pass peak · UTC",
        list(range(len(cases))),
        format_func=lambda j: ts((cases[j][1] or cases[j][0]).peak),
        key=f"pass{kind}{ix}{station}{mask}",
    )
    case = cases[selection]
    p, q, r, k = case
    times, curves = profiles(d, prev, ix, case, site)
    change = f"{q.peak - p.peak:+.1f} s" if p and q else "Unpaired"

    def pretty(z):
        x = overlap(z, r, window)
        return f"{x:.1f} / {window} s" if x is not None else "Unavailable"

    figures(
        [
            ("Peak shift", change, "Updated minus prior", C[2]),
            ("Keep prior", pretty(p), "Overlap with later pass", C[0]),
            ("Accept update", pretty(q), "Overlap with later pass", C[1]),
            (
                "Update review",
                custom_review,
                (
                    f"Custom floor {review_floor:.2f} s · default 0.25 s: {default_review}"
                    if abs(review_floor - 0.25) > 1e-12
                    else f"Period step {d.delta_s.iat[ix]:+.3f} s"
                ),
                "#e1ebfb",
            ),
        ]
    )
    fig = go.Figure()
    for j, (name, (el, _az, _)) in enumerate(curves.items()):
        fig.add_scatter(
            x=pd.to_datetime(times, unit="s", utc=True),
            y=el,
            name=name,
            line=dict(
                color=C[j], width=2.8 if j < 2 else 2, dash="dot" if j == 2 else "solid"
            ),
            hovertemplate="%{y:.2f}°<extra></extra>",
        )
    for j, branch in enumerate((p, q)):
        if branch:
            fig.add_vrect(
                x0=utc(branch.peak - window / 2),
                x1=utc(branch.peak + window / 2),
                fillcolor=C[j],
                opacity=0.16,
                line_width=0,
            )
    fig.add_hline(
        y=mask,
        line_color="#8094ae",
        line_dash="dash",
        annotation_text=f"{mask}° horizon",
    )
    fig.update_yaxes(
        range=[0, max(alt for alt in [x[0].max() for x in curves.values()]) + 4]
    )
    chart(fig, "Elevation (°)", 310, "Time in UTC", True)
    if not study_data.historical and station == "Bengaluru" and mask == 10 and q:
        bands = read_csv("timing_bands")
        hours = (q.peak - d.t.iat[ix]) / 3600
        group = (
            "0–12 h"
            if hours < 12
            else "12–24 h"
            if hours < 24
            else "24–36 h"
            if hours < 36
            else "36+ h"
        )
        selected_band = bands[bands.age == group].set_index("measure")
        if np.isfinite(selected_band.band_s).all():
            delta = selected_band.band_s
            st.caption(
                f"2025 empirical timing bands for age {group} · Rise ±{delta['rise']:.2f} s · Peak ±{delta['peak']:.2f} s · End ±{delta['end']:.2f} s. These summarize midnight forecasts and are indicative for other decision times."
            )
        else:
            st.caption(
                "Insufficient calibration cases in this age group to quote a band."
            )
    if k is None or r is None:
        st.warning("A matching later pass is unavailable. Overlap cannot be scored.")
    if not p or not q:
        st.caption(
            "One branch has no matched pass within 15 minutes. A missing match is left unscored."
        )
    st.caption(
        "Geometric line of sight only. Both timelines are simulated. The later TLE is a consistency check, not a recorded sighting. "
        + (
            "Original publication times were unavailable. Replay uses the epoch as a hypothetical decision time."
            if study_data.historical
            else "Decision time uses the first SatChecker collection of the chosen update."
        )
    )
    with st.expander("Inspect the three estimates and export the sky track"):
        rows = []
        for i, name, branch in [
            (prev, "Keep prior", p),
            (ix, "Accept update", q),
            (k, "Later estimate", r),
        ]:
            if i is None:
                continue
            rows.append(
                {
                    "Branch": name,
                    "Orbit epoch UTC": ts(d.t.iat[i]),
                    "Rise UTC": ts(branch.rise) if branch else "—",
                    "Peak UTC": ts(branch.peak) if branch else "—",
                    "End UTC": ts(branch.end) if branch else "—",
                    "Peak elevation": round(branch.elevation, 3) if branch else None,
                }
            )
        table(pd.DataFrame(rows))
        st.write(
            "The reference is the closest later orbit epoch within 12 hours of the target peak, evaluated at the same station and horizon."
        )
        export = pd.DataFrame({"utc": pd.to_datetime(times, unit="s", utc=True)})
        for name, (el, az, _) in curves.items():
            export[name + " elevation_deg"] = el
            export[name + " azimuth_deg"] = az
        st.download_button(
            "Export sky track", export.to_csv(index=False), "sky_track.csv", "text/csv"
        )
    st.subheader("Where would the predictions look different?")
    sep = distinguish(curves, mask)
    if np.isfinite(sep).any():
        best = np.nanargmax(sep)
        err = st.number_input(
            "Assumed angular error per observation (°)", 0.0, 45.0, 1.0, step=0.25
        )
        result = (
            "Exceeds twice the selected error."
            if sep[best] > 2 * err
            else "The two error ranges overlap."
        )
        st.write(
            f"At **{ts(times[best])} UTC**, both tracks clear the horizon and their angular separation reaches **{sep[best]:.2f}°**. {result}"
        )
        table(
            pd.DataFrame(
                [
                    {
                        "Prediction": n,
                        "Azimuth (°)": round(v[1][best], 2),
                        "Elevation (°)": round(v[0][best], 2),
                    }
                    for n, v in curves.items()
                ][:2]
            )
        )
    else:
        st.info(
            "The two predictions have no simultaneous above-mask interval at one-second resolution."
        )
    if r is not None and (p is not None or q is not None):
        with st.expander("Camera slot sensitivity & break-even width"):
            sens = slot_sensitivity(p, q, r)
            sc = sens["curve"]
            def _fmt_touch(val):
                return "—" if val is None else f"{val:.1f} s"
            st.caption(
                "Minimum centered camera slot width required to first touch the later estimate pass "
                f"(above {mask}°): Keep prior **{_fmt_touch(sens['prior_first_touch_s'])}** · "
                f"Accept update **{_fmt_touch(sens['update_first_touch_s'])}**."
            )
            sf = go.Figure()
            for col_name, label_name, color_hex in [
                ("prior_overlap_s", "Keep prior", C[0]),
                ("update_overlap_s", "Accept update", C[1]),
            ]:
                if sc[col_name].notna().any():
                    sf.add_scatter(
                        x=sc["window_s"],
                        y=sc[col_name],
                        name=label_name,
                        line=dict(color=color_hex, width=2.4),
                    )
            sf.add_vline(
                x=window,
                line_dash="dash",
                line_color="#8094ae",
                annotation_text=f"Selected {window} s",
            )
            chart(sf, "Overlap with later pass (s)", 260, "Camera slot width (s)")
            table(sc.round(2), "slot_sensitivity")


def review_page():
    intro(
        2,
        "What did the model overlook?",
        "A separate period-change rule checks every eligible update. Silent changes are review candidates, with no automatic claim about a burn or a fault.",
    )
    a, b, c = st.columns(3)
    saved_archive_key = "review_archive_saved"
    default_archive_idx = (
        ARCHIVES.index(st.session_state[saved_archive_key])
        if st.session_state.get(saved_archive_key) in ARCHIVES
        else 0
    )
    kind = a.selectbox(
        "Archive",
        ARCHIVES,
        index=default_archive_idx,
        key="review_archive",
    )
    st.session_state[saved_archive_key] = kind
    s = archive(kind)
    split = b.selectbox(
        "Partition", ["All", "Fit", "Test"] + ([] if s.historical else ["Calibration"])
    )
    saved_floor_key = "review_floor_saved_" + kind
    floor = c.number_input(
        "Minimum step (s)",
        0.01,
        60.0,
        value=float(st.session_state.get(saved_floor_key, 0.25)),
        step=0.05,
    )
    st.session_state[saved_floor_key] = float(floor)
    d = physics(s.df, floor)
    part = d if split == "All" else d[d.split == split]
    silent = part.review == "Silent change"
    figures(
        [
            ("Reviewed", f"{len(part):,}", "Orbit updates", C[2]),
            ("Model alerts", str(part.flag.sum()), "Score below zero", C[0]),
            ("Independent steps", str(part.step.sum()), "Above the local limit", C[1]),
            ("Silent changes", str(silent.sum()), "Step without ML alert", C[3]),
        ]
    )
    a, b = st.columns([1, 2])
    group = a.selectbox(
        "Review category",
        ["All"]
        + [
            x
            for x in (
                "Silent change",
                "Both",
                "Model only",
                "Check sampling",
                "Neither",
            )
            if x in set(part.review)
        ],
    )
    ids = sorted_index(
        part, part.index if group == "All" else part.index[part.review == group]
    )
    ix = b.selectbox("Inspect update · UTC", ids, format_func=lambda i: label(d, i))
    row = d.loc[ix]
    result = explain(s, ix)
    left, right = st.columns([1.25, 1])
    with left:
        st.subheader("Neighbouring orbit estimates")
        subset = d.iloc[max(0, ix - 10) : ix + 11]
        f = go.Figure()
        f.add_scatter(
            x=subset.stamp,
            y=subset.period_s,
            name="Period",
            mode="lines+markers",
            line_color=C[2],
            marker=dict(
                color=[C[0] if alert else C[2] for alert in subset.flag], size=7
            ),
        )
        f.add_scatter(
            x=[row.stamp],
            y=[row.period_s],
            name="Selected",
            mode="markers",
            marker=dict(size=14, color=C[1], symbol="diamond"),
        )
        chart(f, "Mean period (s)", 265)
    with right:
        st.subheader("Evidence")
        st.write(f"**{row.review}** · {row.evidence}.")
        st.write(
            f"Mean period changed by **{row.delta_s:+.4f} s** in {row.gap_h:.3f} hours. The local limit is {row.limit_s:.4f} s. Model score **{row.score:+.4f}**."
        )
        if row.step:
            st.caption(
                "Longer periods suggest increased mean orbital size. Establishing a particular manoeuvre requires external evidence."
            )
        if row.followup != "—":
            st.write(f"Later evidence · **{row.followup}**")
        if row.imputed:
            st.warning(f"{row.imputed} missing feature(s) used fit-period medians.")
        if ix > 0 and st.button("Replay this update", type="primary"):
            st.session_state["review_to_replay"] = (kind, ix, float(floor))
            st.session_state["route_next"] = "Pass replay"
            st.session_state["replay_archive"] = kind
            st.rerun()
    with st.expander("Why did the model score this record this way?", expanded=True):
        st.caption(
            "Replace one input at a time with its fit-period median. A positive score change means the replacement made the record less unusual. Effects are dependent and cannot be added."
        )
        table(result)
    with st.expander("Review rules, mission dates and all records"):
        st.write(
            "A step must exceed the larger of the selected floor and six robust standard deviations around the previous median. Gaps under 30 minutes or over 36 hours are set aside. Persistence requires two later records retaining at least half the step. Only the follow-up uses future observations."
        )
        st.caption(
            "NASA case studies cover the named UTC date and the next day. Windows can overlap. These examples are incomplete, so they cannot establish precision or recall."
        )
        table(
            events(d),
            column_config={
                "source": st.column_config.LinkColumn("NASA", display_text="Source")
            },
        )
        table(
            part[
                [
                    "stamp",
                    "split",
                    "period_s",
                    "delta_s",
                    "gap_h",
                    "limit_s",
                    "score",
                    "flag",
                    "review",
                    "followup",
                    "imputed",
                ]
            ],
            "orbital_reviews",
            height=300,
        )


def timing_page():
    intro(
        3,
        "How far apart are the predictions?",
        "Daily Bengaluru replays, 10° minimum elevation. Each prediction uses only orbital solutions collected by midnight UTC.",
    )
    data = read_csv("passes")
    bands = read_csv("timing_bands")
    measure = st.segmented_control(
        "Pass event",
        ["Rise", "Peak", "End"],
        default="Peak",
        selection_mode="single",
        required=True,
    ).lower()
    ref = bands[bands.measure == measure].iloc[0]
    facts = info()["pass_test"]
    figures(
        [
            ("2025 calibration", str(int(ref.cal_n)), "Matched passes", C[2]),
            ("90% band", f"±{ref.band_s:.2f} s", "2025 absolute difference", C[1]),
            ("2026 comparison", str(int(ref.test_n)), "Matched passes", C[2]),
            ("Inside band", f"{ref.coverage_pct:.1f}%", "2026 matched sample", C[0]),
        ]
    )
    sub = data[(data.year == 2026) & (data.status == "Paired")]
    f = go.Figure()
    f.add_scatter(
        x=sub.day,
        y=sub[measure + "_s"].abs(),
        mode="markers",
        name="Absolute difference",
        marker=dict(size=5, color=C[2]),
    )
    f.add_hline(
        y=ref.band_s, line_color=C[1], annotation_text="2025 band", line_dash="dash"
    )
    f.update_yaxes(type="log")
    chart(f, "Seconds · logarithmic", 310)
    st.caption(
        "Near-zero differences below plotting resolution may be invisible. Bands measure agreement with another TLE. Neither reference is independent telemetry."
    )
    st.subheader("Does accepting an update help?")
    peak_ties = facts.get("peak_ties")
    prior_closer = facts.get("prior_closer")
    tie_note = (
        f" (prior closer in **{prior_closer}**, tied within tolerance in **{peak_ties}**)"
        if peak_ties is not None and prior_closer is not None
        else ""
    )
    st.write(
        f"Across {facts['both_branches']} matched 2026 passes, the new peak was closer to the later estimate in **{facts['new_closer']}** cases{tie_note}. Median absolute peak difference changed from **{facts['old_median_abs_s']:.3f} s** to **{facts['new_median_abs_s']:.3f} s**. Worst updated difference was **{facts['new_max_abs_s']:.2f} s**."
    )
    slot_path = active_run_dir() / "slot_overlaps.csv"
    slot_df = (
        read_csv("slot_overlaps")
        if slot_path.is_file()
        else overlap_outcomes(data, year=2026)
    )
    if len(slot_df):
        s30 = slot_df[slot_df.window_s == 30]
        if len(s30):
            r30 = s30.iloc[0]
            st.write(
                f"Camera slot overlap (30 s window): **{int(r30.equal)}** equal, **{int(r30.improved)}** improved, **{int(r30.worsened)}** worsened ({int(r30.zero_to_positive)} moved from 0 to positive overlap)."
            )
        with st.expander("Camera slot overlap outcomes by window length"):
            table(slot_df, "slot_overlaps")
    st.caption(
        "The headline timing values always cover the peak. The age groups below follow the selected event. Missing bands have fewer than 30 calibration points."
    )
    table(bands[bands.measure == measure].round(3), "timing_by_age")
    with st.expander("Excluded cases and raw comparisons"):
        table(pd.crosstab(data.year, data.status).reset_index())
        table(data, "pass_comparisons", height=275)
    st.subheader("Position disagreement by forecast horizon")
    pos_mode = st.radio(
        "Position evaluation mode",
        ["Epoch Separation (Retrospective)", "Operational Collection-Time Mode"],
        horizontal=True,
        key="position_eval_mode",
    )
    if pos_mode == "Operational Collection-Time Mode":
        op_path = active_run_dir() / "sgp4_disagreement_operational.csv"
        pos = (
            read_csv("sgp4_disagreement_operational")
            if op_path.is_file()
            else _operational_disagreement(_source_digest())
        )
        mode_caption = (
            "Operational collection-time mode excludes reversed arrivals, late-collected 2024 fit epochs, "
            "and pairs where the starting solution was collected after the target epoch."
        )
    else:
        pos = read_csv("sgp4_disagreement")
        mode_caption = (
            "Retrospective mode compares TEME positions at the first later epoch from the nominal horizon "
            "through six hours beyond it, ignoring collection time. Each horizon uses available pairs from the same year."
        )
    summary = (
        pos[pos.year == 2026]
        .groupby("horizon_h")
        .km.agg(
            n="size",
            median_km="median",
            p90_km=lambda v: v.quantile(0.90),
            p99_km=lambda v: v.quantile(0.99),
        )
    )
    table(summary.reset_index().round(3), "position_disagreement")
    st.caption(mode_caption)


def stress_page():
    intro(
        4,
        "How easily do decisions change?",
        "Perturb a copy of the 2026 records. The model, training medians and original observations remain fixed.",
    )
    a, b, c = st.columns(3)
    kind = a.selectbox("Perturbation", SCENARIOS, index=1)
    pct = b.slider("Target share (%)", 0, 90, 25, 5)
    seed = c.number_input("Random seed", 0, 999999, 42)
    descriptions = [
        "Round selected epochs to the nearest hour. Recompute rates and weather joins.",
        "Remove selected updates and recompute differences across the gaps.",
        "Duplicate selected rows before deduplication. The retained sample should remain unchanged.",
        "Substitute the preceding orbital solution while retaining the selected timestamp.",
        "Mask four environmental inputs, then fill with 2024 medians.",
        "Add zero-mean Gaussian noise with 0.15 s standard deviation to the orbital period.",
    ]
    st.caption(descriptions[SCENARIOS.index(kind)])
    s = trained(False)
    row, comp = stress(s, kind, pct / 100, seed)
    figures(
        [
            ("Targeted", row["targets"], "Selected records", C[2]),
            (
                "Retained",
                f"{row['paired']} / {row['total']}",
                "Matched timestamps",
                C[1],
            ),
            ("Decisions changed", row["flips"], "Across retained rows", C[0]),
            ("Flip rate", f"{row['flip_percent']:.2f}%", "Stability metric", C[3]),
        ]
    )
    f = go.Figure()
    for key, name, c in [
        ("score", "Original", C[2]),
        ("changed_score", "Perturbed", C[0]),
    ]:
        f.add_scatter(
            x=comp.index,
            y=comp[key],
            mode="lines",
            name=name,
            line=dict(color=c, width=1.5),
        )
    f.add_hline(y=0, line_dash="dash", line_color="#dae4fa")
    chart(f, "Forest score")
    st.caption(
        "Recomputed features can affect neighbouring records. Missing rows are excluded from the flip denominator. Stability does not establish accuracy."
    )
    table(comp[comp.flipped].reset_index(), "changed_decisions", height=210)
    st.subheader("Repeated trials")
    runs = read_csv("stress")
    sm = (
        runs.groupby(["scenario", "fraction"])
        .agg(
            seeds=("seed", "size"),
            mean_flips=("flips", "mean"),
            mean_dropped=("dropped", "mean"),
            mean_flip_pct=("flip_percent", "mean"),
            max_flip_pct=("flip_percent", "max"),
        )
        .reset_index()
    )
    table(sm.round(3), "stress_summary", height=320)


def weather_page():
    intro(
        5,
        "Can weather improve the forecast?",
        "Daily mean-height proxy from orbital period. Solar and geomagnetic indices come from NASA OMNI2. Missing hours remain missing in the source snapshot.",
    )
    results = read_csv("height_metrics")
    lead = st.slider("Forecast horizon (days)", 1, 7, 7)
    r = results.iloc[lead - 1]
    figures(
        [
            ("Forecast pairs", int(r.n), "2026 sample", C[2]),
            (
                "Median trend",
                f"{r.trend_mae_km * 1000:.0f} m",
                "Mean absolute error",
                C[1],
            ),
            (
                "Trend + forest",
                f"{r.forecast_mae_km * 1000:.0f} m",
                "Mean absolute error",
                C[0],
            ),
            (
                "Unchanged height",
                f"{r.persistence_mae_km * 1000:.0f} m",
                "Mean absolute error",
                C[2],
            ),
        ]
    )
    pred = read_csv("height_predictions")
    sub = pred[(pred.year == 2026) & (pred.lead == lead)]
    x = pd.to_datetime(sub.origin, utc=True) + pd.Timedelta(days=lead)
    f = go.Figure()
    for sign in (1, -1):
        f.add_scatter(
            x=x,
            y=sub.forecast_km + sign * sub.halfwidth_km,
            showlegend=sign < 0,
            name="2025 residual band",
            line=dict(width=0),
            fill="tonexty" if sign < 0 else None,
            fillcolor="rgba(247,172,97,.12)",
            hoverinfo="skip",
        )
    for col, name, color in [
        ("forecast_km", "Trend + forest", C[0]),
        ("trend_km", "Median trend", C[1]),
        ("reference_km", "Later daily estimate", C[2]),
    ]:
        f.add_scatter(x=x, y=sub[col], name=name, line=dict(width=1.8, color=color))
    chart(f, "Height proxy (km)", 345)
    best = min(["trend", "forecast", "persistence"], key=lambda c: r[c + "_mae_km"])
    st.write(
        "Lowest observed mean absolute error at this horizon · **"
        + {
            "trend": "median trend",
            "forecast": "trend plus forest",
            "persistence": "unchanged height",
        }[best]
        + "**."
    )
    st.caption(
        "Daily medians of Keplerian semi-major axis minus 6,378.137 km. The model learns residuals over a seven-day median decline. It has no advance notice of burns. Gaps are omitted. This is a historical comparison."
    )
    table(results.round(4), "height_metrics")
    with st.expander("Explore weather lags and an idealised reboost"):
        lag = read_csv("weather_lags")
        st.caption(
            "Spearman correlation with daily loss in the height proxy, using weather from 0–5 days earlier. Manoeuvres can confound these values. Correlation cannot establish drag causation."
        )
        table(lag.round(4), "weather_lags")
        h = st.slider("Starting circular altitude (km)", 150, 500, 410)
        dv = st.slider("Prograde impulse (m/s)", 0.0, 10.0, 1.0, 0.1)
        delta, apo = boost_proxy(h, dv)
        st.write(
            f"Idealised change in semi-major axis **{delta:.3f} km**. The opposite apsis rises **{apo:.3f} km**. This two-body example ignores drag and finite burn duration."
        )


def pass_choice(key, site, personal=False):
    d = trained(False).df
    choices = ["Archive", "Latest available TLE"] if personal else ["Archive"]
    mode = (
        st.radio("Orbit source", choices, horizontal=True, key="source" + key)
        if personal
        else "Archive"
    )
    if mode == "Archive":
        options = d.index[d.stamp.dt.year == 2026].to_list()[::-1]
        i = st.selectbox(
            "Orbit epoch · UTC",
            options,
            format_func=lambda j: ts(d.t.iat[j]),
            key="epoch" + key,
        )
        sat = sat_at(d, i)
        start = d.t.iat[i]
        st.caption(
            "This historical geometry starts at the TLE epoch. No operational availability or actual sighting is implied."
        )
    else:
        from src.orbit_engine import get_current_tle
        from src.geometry import parse, epoch
        import time

        tle, reason = get_current_tle()
        start = time.time()
        if not tle:
            raise ValueError("No TLE available. Choose the archive.")
        sat = parse(tle[1], tle[2])
        st.caption(reason + " · epoch " + ts(epoch(sat)) + " UTC")
        if abs(start - epoch(sat)) > 3 * DAY:
            raise ValueError(
                "Latest available TLE is outside the 72-hour freshness policy. Use the archive."
            )
        token = tle[1]
        if (
            token != st.session_state.get("live_token")
            or start - st.session_state.get("live_start", 0) > 300
        ):
            st.session_state.update(live_token=token, live_start=start)
        start = st.session_state.live_start
    seq = passes(sat, start, start + 2 * DAY, site, 10)
    if not seq:
        raise ValueError("No complete pass above 10° at this site in 48 hours.")
    seq.sort(key=lambda p: -p.elevation)
    idx = st.selectbox(
        "Pass peak · UTC",
        range(len(seq)),
        format_func=lambda k: f"{ts(seq[k].peak)}  ·  {seq[k].elevation:.1f}°",
        key="which" + key,
    )
    return sat, seq[idx]


def coordinates(name, default):
    columns = st.columns(3)
    return tuple(
        c.number_input(f"{name} · {label}", lo, hi, float(value), format="%.5f")
        for c, label, lo, hi, value in zip(
            columns,
            ["Latitude", "Longitude", "Height (m)"],
            [-90.0, -180.0, -500.0],
            [90.0, 180.0, 10000.0],
            default,
        )
    )


def plan_page():
    intro(
        6,
        "Which spot gives the longest view?",
        "Compare two nearby viewpoints during one pass. Enter your surveyed skyline angles or edit a draft extracted from a panorama.",
    )
    with st.expander("Observer locations and skyline masks", expanded=True):
        st.caption(
            "The starting masks are illustrative. Both points initially share the Bengaluru preset to isolate obstruction effects. Angles are measured clockwise from true north."
        )
        locations = []
        for name, default in [
            ("A", [0] * 8),
            ("B", [10, 20, 30, 45, 32, 20, 10, 5]),
        ]:
            coords = coordinates(name, BENGALURU)
            file = st.file_uploader(
                f"{name} · Optional full sphere, north at left edge, horizon centred",
                type=["png", "jpg", "jpeg"],
                key="photo" + name,
            )
            if file:
                file.seek(0)
                default = panorama_mask(file)
                st.caption(
                    "Colour-based draft only. Verify each direction manually, especially with clouds or low contrast."
                )
            m = st.text_input(
                f"{name} · N, NE, E, SE, S, SW, W, NW (degrees)",
                ",".join(map(str, default)),
                key=name + str(default),
            )
            values = [float(k) for k in m.split(",")]
            cloud = st.number_input(
                f"{name} · Optional cloud cover (%)",
                0,
                100,
                None,
                placeholder="Unknown",
            )
            locations.append((name, coords, values, cloud))
    sat, p = pass_choice("plan", locations[0][1], True)
    optical = st.toggle(
        "Require ISS sunlight and observer Sun elevation at or below −6°", value=False
    )
    cutoff = (
        st.slider("Exclude supplied cloud estimates above (%)", 0, 100, 60)
        if optical
        else 100
    )
    data, curves = rank(sat, p.peak, locations, 10, optical, cutoff)
    table(data, "viewpoints")
    f = go.Figure()
    for j, (name, (t, el, mask, ok)) in enumerate(curves.items()):
        x = pd.to_datetime(t, unit="s", utc=True)
        f.add_scatter(
            x=x, y=el, name=name + " elevation", line_color=C[j], opacity=0.55
        )
        f.add_scatter(
            x=x, y=mask, name=name + " skyline", line=dict(dash="dot", color=C[j])
        )
        f.add_scatter(
            x=x,
            y=np.where(ok, el, np.nan),
            name=name + " clear",
            line=dict(width=5, color=C[j]),
        )
    f.update_yaxes(range=[0, 92])
    chart(f, "Elevation (°)", 330, "UTC", True)
    st.caption(
        "One-second samples within 15 minutes either side of A’s peak. Unknown cloud cover is ignored. Brightness, haze, terrain between bearings and local safety are unverified."
    )
    if data.longest_s.max() == 0:
        st.warning("Neither location clears these conditions.")
    elif data.longest_s.nunique() == 1:
        st.write("Both locations have an equally long continuous interval.")
    else:
        st.write(
            f"**Point {data.site.iloc[0]}** offers the longest continuous interval under these inputs."
        )


def camera_page():
    intro(
        7,
        "Two lines of sight, one estimate",
        "Intersect two Earth-fixed viewing rays. The simulation shows how clock skew and direction errors affect the result.",
    )
    mode = st.radio(
        "Input", ["Simulated bearings", "Measured bearings"], horizontal=True
    )
    a = coordinates("Camera A", BENGALURU)
    b = coordinates("Camera B", (12.2958, 76.6394, 770.0))
    st.caption(
        "Illustrative starting coordinates near Bengaluru and Mysuru. Use surveyed positions, true north bearings and ellipsoidal heights for a real measurement."
    )
    if mode == "Measured bearings":
        rays = []
        for label0 in ("A", "B"):
            c, d, e = st.columns(3)
            t = c.text_input(
                label0 + " · UTC timestamp", placeholder="YYYY-MM-DDTHH:MM:SS.sssZ"
            )
            az = d.number_input(
                label0 + " · Azimuth (°)", 0.0, 360.0, None, format="%.5f"
            )
            el = e.number_input(
                label0 + " · Elevation (°)", 0.0, 90.0, None, format="%.5f"
            )
            rays.append((t, az, el))
        if any(not t or az is None or el is None for t, az, el in rays):
            st.info("Enter both calibrated measurements to estimate altitude.")
            return
        try:
            t1, t2 = [pd.Timestamp(r[0]) for r in rays]
        except (TypeError, ValueError, OverflowError):
            raise ValueError(
                "Enter valid ISO 8601 timestamps with an explicit timezone."
            ) from None
        if (
            any(pd.isna(t) or t.tzinfo is None for t in (t1, t2))
            or abs((t1 - t2).total_seconds()) > 0.1
        ):
            raise ValueError(
                "Use timezone-aware observations within 0.1 seconds of one another."
            )
        xyz, h, gap, angle = triangulate(a, b, rays[0][1:], rays[1][1:])
        d = trained(False).df
        i = int((d.t - t1.timestamp()).abs().idxmin())
        if abs(d.t.iloc[i] - t1.timestamp()) <= DAY:
            dr = np.linalg.norm(ecef(sat_at(d, i), t1.timestamp())[0] - xyz)
            st.write(
                f"3D separation from nearest archived TLE propagated to camera A time · **{dr:.2f} km**"
            )
        else:
            st.caption(
                "No archived orbit epoch within 24 hours for an independent model comparison."
            )
    else:
        sat, p = pass_choice("pair", a)
        sigma = st.slider("Angular noise σ (°)", 0.0, 3.0, 0.15, 0.05)
        skew = st.slider("Camera B clock skew (s)", -5.0, 5.0, 0.0, 0.1)
        h, gap, angle, heights, ra, rb = triangulation_trial(
            sat, p.peak, a, b, sigma, skew
        )
        st.caption(
            f"Synthetic input at A peak. A azimuth/elevation {ra[0]:.2f}° / {ra[1]:.2f}°. B {rb[0]:.2f}° / {rb[1]:.2f}°. Both rays come from SGP4. This tests geometry only."
        )
        lo, hi = np.quantile(heights, [0.05, 0.95])
        st.write(
            f"Central 90% of {len(heights)} valid draws out of 300 · **{lo:.2f} to {hi:.2f} km**. Fixed seed 42."
        )
        f = go.Figure(
            go.Histogram(
                x=heights, marker_color=C[1], nbinsx=30, name="Simulated estimates"
            )
        )
        chart(f, "Trials", 240, "Estimated height (km)")
    figures(
        [
            ("Height", f"{h:.2f} km", "Closest-ray midpoint", C[1]),
            ("Ray miss distance", f"{gap:.2f} km", "Lower is better", C[0]),
            ("Crossing angle", f"{angle:.2f}°", "Rays below 1° rejected", C[2]),
        ]
    )
    if gap > 5 or h < 150 or h > 550:
        st.warning(
            "Large mismatch or implausible height. Recheck calibration and timing."
        )


def report_page():
    run_dir = active_run_dir()
    report = info()
    run_id = report.get("run_id", run_dir.name)
    intro(
        8,
        "Benchmark report",
        f"Recorded local measurements for run '{run_id}'. Use the command below to create a separate run on your own machine.",
    )
    tests = report["timing"]
    batch = tests["batch"]
    queue = tests["concurrent"]
    figures(
        [
            (
                "Propagated states",
                f"{batch['finite']:,}",
                f"{batch['elapsed_s']:.2f} s per batch",
                C[1],
            ),
            (
                "Parallel searches",
                queue["queries"],
                f"{queue['threads']} worker threads",
                C[2],
            ),
            ("Mismatches", queue["mismatches"], "Against sequential calls", C[0]),
            (
                "Stress scenarios",
                len(read_csv("stress")),
                f"Run {run_id}",
                C[3],
            ),
        ]
    )
    st.subheader("Backend latency")
    table(
        pd.DataFrame(
            [dict(workload=key, **tim) for key, tim in tests.items() if "n" in tim]
        ).round(3)
    )
    st.caption(
        f"Reference environment · {report['system']} on {report['platform']} · Python {report['python']} · {report['cores_visible']} visible logical CPUs. Active directory: {run_dir.name}. Warm calls exclude page rendering, model training and network traffic."
    )
    st.subheader("Model behaviour across years")
    dat = read_csv("modern_reviews")
    table(
        dat.groupby("split", sort=False)
        .agg(
            rows=("flag", "size"),
            change_model_flags=("flag", "sum"),
            level_model_flags=("level_flag", "sum"),
            imputed_rows=("imputed", lambda col: (col > 0).sum()),
        )
        .reset_index()
    )
    st.caption(
        "The absolute-level model flagged many records as the orbit changed across years. The change-feature model is an exploratory redesign after inspecting that drift. Flag rates measure sensitivity, not accuracy. The modern 2026 split is retrospective."
    )
    st.code("python -m pytest -q\npython benchmark.py --repeat 50", "bash")
    st.download_button(
        "Export measured results",
        (run_dir / "results.json").read_bytes(),
        "results.json",
        "application/json",
    )
    with st.expander("Source trace and checksums"):
        st.json(json.loads((DATA / "provenance.json").read_text()))
        st.json(report)
        st.markdown(
            "[IAU CPS SatChecker](https://satchecker.readthedocs.io/en/latest/tools_data_access.html) · [NASA SPDF OMNI2](https://spdf.gsfc.nasa.gov/pub/data/omni/low_res_omni/) · [CelesTrak on consistency](https://celestrak.org/columns/v04n05/index.php)"
        )


def display(page):
    st.markdown(
        """<style>
    .block-container{max-width:1450px!important;padding:1.7rem 3.5% 3rem}
    .ow-id{color:#61dabe;font:600 11px monospace;letter-spacing:1.6px;margin:0 0 8px}
    .ow-title{color:#f1f5fc;font-size:clamp(28px,3vw,41px);font-weight:650;line-height:1.13;letter-spacing:-1.25px}
    .ow-lead{color:#adbed3;max-width:890px;font-size:15px;line-height:1.5;margin:9px 0 5px}
    .ow-strip{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,190px),1fr));border:1px solid #253548;border-radius:10px;overflow:hidden;background:#0c1726}
    .ow-strip div{padding:15px 18px;border-right:1px solid #223045}
    .ow-strip div:last-child{border:none}.ow-strip small{display:block;text-transform:uppercase;font:11px monospace;letter-spacing:1px;color:#afc1d9}
    .ow-strip strong{display:block;margin:5px 0 2px;font-size:clamp(19px,1.8vw,28px);letter-spacing:-.7px;font-variant-numeric:tabular-nums}
    .ow-strip span{font-size:12px;color:#a0b2ca}
    [data-testid="stCaptionContainer"] p{color:#93a8c2;font-size:13px}
    [data-testid="stSidebar"] [data-testid="stRadio"] label{padding:5px 9px;letter-spacing:0}
    [data-testid="stSidebar"] [data-testid="stRadio"] label p{font-size:14px}
    @media(max-width:680px){.block-container{padding-top:3.5rem}.ow-strip{grid-template-columns:repeat(2,minmax(0,1fr))}.ow-strip div{padding:12px}}
    </style>""",
        unsafe_allow_html=True,
    )
    try:
        verify_sources()
        run_dir = active_run_dir()
        required = PAGE_REQUIRED_CSV.get(page, ())
        if page == "Benchmark report" or required:
            report = info()
            if page == "Benchmark report":
                if any(
                    not (run_dir / f).is_file() or file_hash(run_dir / f) != h
                    for f, h in report["csv_sha256"].items()
                ) or any(
                    file_hash(ROOT / f) != h for f, h in report["inputs"].items()
                ):
                    st.error(
                        "Source or evidence checksum changed. Restore the bundled files or build a fresh run directory before quoting these results."
                    )
                    return
            else:
                for name in required:
                    fname = name + ".csv"
                    fpath = run_dir / fname
                    if not fpath.is_file():
                        st.error(
                            f"Missing required artifact '{fname}' in {run_dir.name} for '{page}'."
                        )
                        return
                    expected = report.get("csv_sha256", {}).get(fname)
                    if expected and file_hash(fpath) != expected:
                        st.error(
                            f"Checksum mismatch for '{fname}' in {run_dir.name}. Restore the bundled files or rebuild a fresh run directory."
                        )
                        return
                for rel, h in report.get("inputs", {}).items():
                    if file_hash(ROOT / rel) != h:
                        st.error(
                            "Source checksum changed. Restore the bundled files before quoting these results."
                        )
                        return
        [
            replay_page,
            review_page,
            timing_page,
            stress_page,
            weather_page,
            plan_page,
            camera_page,
            report_page,
        ][PAGES.index(page)]()
    except (ValueError, OSError, OverflowError, FileNotFoundError) as exc:
        st.error(str(exc))
