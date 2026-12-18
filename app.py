"""
ISS Orbit Intelligence — Flight Dynamics & Space Environment Operations Platform
===============================================================================
A scientifically grounded orbital mechanics, space weather, and unsupervised anomaly
screening dashboard.

Lead Developer & System Architect: Revaa M, Rishitha R, Harini S
BGS College of Engineering and Technology 

"""

import os
import sys

if __name__ == "__main__" and os.environ.get("_ORBIT_WITNESS_STREAMLIT_LAUNCHED") != "1":
    _in_streamlit = False
    if "streamlit" in sys.modules:
        try:
            from streamlit.runtime.scriptrunner import get_script_run_ctx

            _in_streamlit = get_script_run_ctx() is not None
        except Exception:
            _in_streamlit = False
    if not _in_streamlit:
        _root = os.path.dirname(os.path.abspath(__file__))
        _venv_py = os.path.join(_root, ".venv", "bin", "python")
        if not os.path.isfile(_venv_py):
            _venv_py = os.path.join(_root, ".venv", "Scripts", "python.exe")
        _py = _venv_py if os.path.isfile(_venv_py) else sys.executable
        _port = os.environ.get("PORT", "8501")
        _host = os.environ.get("HOST", "0.0.0.0" if "PORT" in os.environ else "127.0.0.1")
        _env = os.environ.copy()
        _env["_ORBIT_WITNESS_STREAMLIT_LAUNCHED"] = "1"
        _env.setdefault("PYTHONUTF8", "1")
        _env.setdefault("OPENBLAS_NUM_THREADS", "1")
        _env.setdefault("OMP_NUM_THREADS", "1")
        _cmd = [
            _py,
            "-m",
            "streamlit",
            "run",
            os.path.abspath(__file__),
            "--server.address",
            _host,
            "--server.port",
            _port,
            "--server.headless",
            "true",
            "--browser.gatherUsageStats",
            "false",
        ]
        if _host == "0.0.0.0":
            _cmd += [
                "--server.enableCORS",
                "false",
                "--server.enableXsrfProtection",
                "false",
            ]
        os.execve(_py, _cmd, _env)

from html import escape
import json
import math
import warnings
import pandas as pd
import streamlit as st
import plotly.express as px
import plotly.graph_objects as go
from plotly.subplots import make_subplots
from datetime import datetime, timezone, timedelta

warnings.filterwarnings("ignore", category=DeprecationWarning)
warnings.filterwarnings("ignore", category=FutureWarning)
warnings.filterwarnings("ignore", message=".*Setting the shape on a NumPy array.*")
warnings.filterwarnings("ignore", message=".*use_container_width.*")
warnings.filterwarnings("ignore", message=".*st.components.v1.html.*")
sys.path.insert(0, os.path.dirname(__file__))

# ---------------------------------------------------------------------------
# Streamlit App Configuration
# ---------------------------------------------------------------------------
st.set_page_config(
    page_title="Orbit Witness | ISS Orbit Intelligence",
    page_icon=":material/orbit:",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ---------------------------------------------------------------------------
# Aerospace Mission Control Design System (CSS)
# Zero amateur emojis. Monospace telemetry readouts. High-contrast dark palette.
# ---------------------------------------------------------------------------
st.markdown("""
<style>

html, body, [class*="css"] {
    font-family: 'Inter', -apple-system, BlinkMacSystemFont, sans-serif;
    color: #cbd5e1;
}

.stApp {
    background-color: #070b13;
}

.block-container {
    padding-top: 1.2rem;
    padding-bottom: 2.5rem;
    max-width: 98% !important;
}

/* Sidebar styling */
[data-testid="stSidebar"] {
    background-color: #0b111e;
    border-right: 1px solid #1e293b;
}

[data-testid="stSidebar"] .stMarkdown {
    color: #94a3b8;
}

/* Sidebar radio buttons: convert to sleek technical navigation */
[data-testid="stSidebar"] [data-testid="stRadio"] > div {
    gap: 4px;
}

[data-testid="stSidebar"] [data-testid="stRadio"] label {
    background: transparent;
    border: 1px solid transparent;
    padding: 8px 12px;
    border-radius: 4px;
    font-size: 0.85rem;
    font-weight: 500;
    letter-spacing: 0.3px;
    color: #94a3b8 !important;
    transition: all 0.15s ease-in-out;
}

[data-testid="stSidebar"] [data-testid="stRadio"] label:hover {
    background: #111a2e;
    border-color: #1e293b;
    color: #e2e8f0 !important;
}

[data-testid="stSidebar"] [data-testid="stRadio"] label[data-checked="true"],
[data-testid="stSidebar"] [data-testid="stRadio"] div[role="radiogroup"] > label:has(input:checked) {
    background: #0f233d !important;
    border: 1px solid #0284c7 !important;
    color: #38bdf8 !important;
    box-shadow: 0 0 10px rgba(2, 132, 199, 0.2);
}

/* Mission Control Header Banner */
.mission-header {
    background: linear-gradient(90deg, #0d1728 0%, #0a1120 100%);
    border: 1px solid #1e293b;
    border-left: 3px solid #0284c7;
    padding: 14px 20px;
    border-radius: 4px;
    margin-bottom: 1.2rem;
    display: flex;
    justify-content: space-between;
    align-items: center;
}

.mission-title {
    font-size: 1.25rem;
    font-weight: 700;
    letter-spacing: 1.2px;
    text-transform: uppercase;
    color: #f8fafc;
    margin: 0;
}

.mission-subtitle {
    font-size: 0.75rem;
    letter-spacing: 0.8px;
    text-transform: uppercase;
    color: #64748b;
    margin: 2px 0 0 0;
}

.status-badge-row {
    display: flex;
    gap: 8px;
    align-items: center;
}

.status-chip {
    font-family: 'JetBrains Mono', monospace;
    font-size: 0.7rem;
    font-weight: 600;
    padding: 3px 8px;
    border-radius: 3px;
    letter-spacing: 0.5px;
    text-transform: uppercase;
}

.chip-live {
    background: rgba(16, 185, 129, 0.12);
    border: 1px solid #10b981;
    color: #34d399;
}

.chip-cached {
    background: rgba(245, 158, 11, 0.12);
    border: 1px solid #f59e0b;
    color: #fbbf24;
}

.chip-nominal {
    background: rgba(2, 132, 199, 0.12);
    border: 1px solid #0284c7;
    color: #38bdf8;
}

.chip-alert {
    background: rgba(239, 68, 68, 0.12);
    border: 1px solid #ef4444;
    color: #f87171;
}

/* Telemetry Card Containers */
.telemetry-card {
    background: #0d1424;
    border: 1px solid #1e293b;
    border-radius: 4px;
    padding: 12px 16px;
    position: relative;
}

.telemetry-tag {
    font-family: 'JetBrains Mono', monospace;
    font-size: 0.68rem;
    font-weight: 600;
    letter-spacing: 1px;
    text-transform: uppercase;
    color: #64748b;
    margin-bottom: 4px;
}

.telemetry-value {
    font-family: 'JetBrains Mono', monospace;
    font-size: 1.35rem;
    font-weight: 700;
    color: #f8fafc;
    letter-spacing: 0.5px;
}

.telemetry-sub {
    font-size: 0.72rem;
    color: #94a3b8;
    margin-top: 4px;
}

/* Headings */
h1, h2, h3, h4 {
    font-family: 'Inter', sans-serif;
    color: #f8fafc !important;
    font-weight: 600;
}

h1 { font-size: 1.4rem !important; letter-spacing: 0.5px; }
h2 { font-size: 1.15rem !important; letter-spacing: 0.3px; margin-top: 0.8rem; border-bottom: 1px solid #1e293b; padding-bottom: 6px; }
h3 { font-size: 0.95rem !important; text-transform: uppercase; letter-spacing: 0.5px; color: #94a3b8 !important; }

/* Custom scientific alert banner */
.alert-banner {
    padding: 10px 14px;
    border-radius: 4px;
    font-size: 0.82rem;
    margin: 8px 0 14px 0;
    border: 1px solid transparent;
}

.alert-info {
    background: #091a2e;
    border-color: #0284c7;
    color: #bae6fd;
}

.alert-warn {
    background: #241607;
    border-color: #d97706;
    color: #fed7aa;
}

.alert-danger {
    background: #260d10;
    border-color: #dc2626;
    color: #fecaca;
}

.alert-success {
    background: #061e16;
    border-color: #059669;
    color: #a7f3d0;
}

/* Tables and dataframes */
[data-testid="stDataFrame"] {
    border: 1px solid #1e293b;
    border-radius: 4px;
    background: #0b111e;
}

/* Monospace tables */
.dataframe td, .dataframe th {
    font-family: 'JetBrains Mono', monospace !important;
    font-size: 0.78rem !important;
}

/* Divider */
hr {
    border-color: #1e293b !important;
    margin: 1.2rem 0 !important;
}

/* Buttons */
.stButton button {
    background: #0284c7;
    color: #ffffff;
    font-family: 'JetBrains Mono', monospace;
    font-size: 0.8rem;
    font-weight: 600;
    letter-spacing: 0.8px;
    text-transform: uppercase;
    border: 1px solid #0369a1;
    border-radius: 4px;
    padding: 8px 16px;
    transition: all 0.15s ease;
}

.stButton button:hover {
    background: #0369a1;
    border-color: #38bdf8;
    color: #ffffff;
    box-shadow: 0 0 10px rgba(56, 189, 248, 0.3);
}

/* Download buttons */
.stDownloadButton button {
    background: transparent;
    color: #38bdf8;
    font-family: 'JetBrains Mono', monospace;
    font-size: 0.78rem;
    font-weight: 500;
    border: 1px solid #0284c7;
    border-radius: 4px;
}

.stDownloadButton button:hover {
    background: rgba(2, 132, 199, 0.15);
    border-color: #38bdf8;
    color: #ffffff;
}

/* Sliders and inputs */
.stSlider [data-baseweb="slider"] {
    color: #0284c7;
}

.stSelectbox label, .stNumberInput label, .stSlider label {
    font-family: 'JetBrains Mono', monospace;
    font-size: 0.72rem;
    text-transform: uppercase;
    letter-spacing: 0.8px;
    color: #94a3b8;
}

/* Tabs */
.stTabs [data-baseweb="tab-list"] {
    gap: 4px;
    border-bottom: 1px solid #1e293b;
}

.stTabs [data-baseweb="tab"] {
    background: transparent;
    font-family: 'JetBrains Mono', monospace;
    font-size: 0.8rem;
    letter-spacing: 0.5px;
    color: #94a3b8;
    border-radius: 4px 4px 0 0;
    padding: 8px 16px;
    border: 1px solid transparent;
}

.stTabs [aria-selected="true"] {
    background: #0d1728 !important;
    border: 1px solid #1e293b !important;
    border-bottom: 1px solid #070b13 !important;
    color: #38bdf8 !important;
}
</style>
""", unsafe_allow_html=True)

# ---------------------------------------------------------------------------
# Plotly Unified Mission Control Theme
# ---------------------------------------------------------------------------
CHART_LAYOUT = dict(
    paper_bgcolor="#070b13",
    plot_bgcolor="#0b111e",
    font=dict(family="JetBrains Mono, monospace", size=10, color="#94a3b8"),
    xaxis=dict(
        gridcolor="#162238",
        zerolinecolor="#1e293b",
        showline=True,
        linecolor="#1e293b",
    ),
    yaxis=dict(
        gridcolor="#162238",
        zerolinecolor="#1e293b",
        showline=True,
        linecolor="#1e293b",
    ),
    margin=dict(l=55, r=25, t=35, b=35),
    legend=dict(
        font=dict(family="Inter, sans-serif", size=10, color="#cbd5e1"),
        bgcolor="rgba(11, 17, 30, 0.85)",
        bordercolor="#1e293b",
        borderwidth=1,
    ),
)

CYAN   = "#38bdf8"
BLUE   = "#3b82f6"
GREEN  = "#10b981"
AMBER  = "#f59e0b"
RED    = "#ef4444"
PURPLE = "#a855f7"
SLATE  = "#64748b"

# ---------------------------------------------------------------------------
# Cached Data Loaders
# ---------------------------------------------------------------------------
@st.cache_data(ttl=300, show_spinner=False)
def load_space_weather():
    path = "data/processed/space_weather_daily.csv"
    if not os.path.exists(path):
        return None
    df = pd.read_csv(path)
    df["date"] = pd.to_datetime(df["date"], utc=True)
    return df

@st.cache_data(ttl=600, show_spinner=False)
def load_historical_orbit():
    path = "data/processed/iss_historical_orbit.csv"
    if not os.path.exists(path):
        return None
    df = pd.read_csv(path)
    df["timestamp"] = pd.to_datetime(df["timestamp"], utc=True)
    return df

@st.cache_data(ttl=600, show_spinner=False)
def load_historical_features():
    path = "data/processed/iss_historical_features.csv"
    if not os.path.exists(path):
        return None
    df = pd.read_csv(path)
    df["timestamp"] = pd.to_datetime(df["timestamp"], utc=True)
    return df

@st.cache_data(ttl=600, show_spinner=False)
def load_combined_dataset():
    path = "data/processed/iss_combined_dataset.csv"
    if not os.path.exists(path):
        return None
    df = pd.read_csv(path)
    df["timestamp"] = pd.to_datetime(df["timestamp"], utc=True)
    return df

@st.cache_data(ttl=600, show_spinner=False)
def load_anomaly_candidates():
    path = "data/processed/iss_orbital_candidates.csv"
    if not os.path.exists(path):
        return None
    df = pd.read_csv(path)
    df["timestamp"] = pd.to_datetime(df["timestamp"], utc=True)
    return df

@st.cache_data(ttl=60, show_spinner=False)
def get_model_metadata():
    path = "models/model_metadata.json"
    if not os.path.exists(path):
        return None
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


@st.cache_data(ttl=600, show_spinner=False)
def count_historical_raw_tles():
    path = "data/raw/historical_tle/iss_historical_tle.txt"
    if not os.path.exists(path):
        return None
    with open(path, "r", encoding="utf-8") as f:
        return sum(1 for ln in f if ln.strip().startswith("1 "))

@st.cache_resource(show_spinner=False)
def get_orbit_engine_imports():
    from src.orbit_engine import (
        get_current_tle, build_satellite, propagate_position,
        compute_orbit_track, calculate_visibility_passes,
        compute_elevation_profile, GROUND_STATIONS,
    )
    return (
        get_current_tle, build_satellite, propagate_position,
        compute_orbit_track, calculate_visibility_passes,
        compute_elevation_profile, GROUND_STATIONS,
    )

# ---------------------------------------------------------------------------
# Helper: Compute Dynamic Orbital Elements & Metrics from Satellite Model
# ---------------------------------------------------------------------------
def compute_dynamic_elements(sat):
    """
    Computes true dynamic orbital parameters from the SGP4 satellite model.
    Earth standard gravitational parameter mu = 398600.4418 km^3/s^2.
    WGS84 equatorial radius R_E = 6378.137 km.
    """
    model = sat.model
    # Kozai mean motion in radians per second:
    n_rad_s = model.no_kozai / 60.0
    mean_motion_rev_day = model.no_kozai * 1440.0 / (2.0 * math.pi)
    period_min = 1440.0 / mean_motion_rev_day if mean_motion_rev_day > 0 else 0.0

    # Semi-major axis from Kepler's Third Law: a = (mu / n^2)^(1/3)
    if n_rad_s > 0:
        semi_major_axis_km = (398600.4418 / (n_rad_s ** 2)) ** (1.0 / 3.0)
    else:
        semi_major_axis_km = 6790.0

    eccentricity = float(model.ecco)
    inclination_deg = math.degrees(model.inclo)
    raan_deg = math.degrees(model.nodeo)
    argp_deg = math.degrees(model.argpo)
    bstar = float(model.bstar)

    r_earth = 6378.137
    perigee_alt_km = semi_major_axis_km * (1.0 - eccentricity) - r_earth
    apogee_alt_km  = semi_major_axis_km * (1.0 + eccentricity) - r_earth
    mean_alt_km    = semi_major_axis_km - r_earth

    return {
        "mean_motion_rev_day": mean_motion_rev_day,
        "period_min": period_min,
        "semi_major_axis_km": semi_major_axis_km,
        "eccentricity": eccentricity,
        "inclination_deg": inclination_deg,
        "raan_deg": raan_deg,
        "argp_deg": argp_deg,
        "bstar": bstar,
        "perigee_alt_km": perigee_alt_km,
        "apogee_alt_km": apogee_alt_km,
        "mean_alt_km": mean_alt_km,
    }


def _split_antimeridian_track(lats, lons, texts=None):
    """Insert None breaks wherever consecutive longitudes jump across the antimeridian (±180°)."""
    lats_list = list(lats)
    lons_list = list(lons)
    texts_list = list(texts) if texts is not None else None
    out_lat, out_lon = [], []
    out_txt = [] if texts_list is not None else None
    for i, (la, lo) in enumerate(zip(lats_list, lons_list)):
        if i > 0 and lo is not None and lons_list[i - 1] is not None and abs(lo - lons_list[i - 1]) > 180.0:
            out_lat.append(None)
            out_lon.append(None)
            if out_txt is not None:
                out_txt.append(None)
        out_lat.append(la)
        out_lon.append(lo)
        if out_txt is not None:
            out_txt.append(texts_list[i])
    return (out_lat, out_lon, out_txt) if out_txt is not None else (out_lat, out_lon)


def _render_tle_freshness_bar(tle_source: str, epoch_dt: datetime, calc_utc: datetime, key_suffix: str):
    """Display calculation UTC timestamp, TLE epoch age, freshness status, and refresh button."""
    age_h = (calc_utc - epoch_dt).total_seconds() / 3600.0
    policy_label = "FRESH (≤72h)" if abs(age_h) <= 72.0 else "STALE / ARCHIVED (>72h)"
    c_info, c_btn = st.columns([3.0, 1.4])
    with c_info:
        st.caption(
            f"Source: **{tle_source}** · TLE Epoch: **{epoch_dt:%Y-%m-%d %H:%M:%S UTC}** · "
            f"Calculated: **{calc_utc:%Y-%m-%d %H:%M:%S UTC}** · Age: **{age_h:.1f} h** · Status: **{policy_label}**"
        )
    with c_btn:
        if st.button("REFRESH LIVE TLE CACHE", key=f"refresh_tle_{key_suffix}"):
            from src.orbit_engine import clear_tle_cache
            clear_tle_cache()
            st.rerun()

# ---------------------------------------------------------------------------
# Helper: Precision Client-Side Live Ticking UTC Chronometer
# ---------------------------------------------------------------------------
def render_live_utc_clock():
    """Renders a precision client-side live ticking UTC digital chronometer."""
    clock_html = """
    <div style="background:#070b13; border:1px solid #1e293b; border-radius:4px; padding:6px 10px; display:flex; align-items:center; justify-content:space-between; font-family:'JetBrains Mono',monospace; font-size:11px; margin-top:2px;">
        <span style="color:#64748b; font-weight:600; display:flex; align-items:center; gap:6px;">
            <span style="width:6px; height:6px; background:#10b981; border-radius:50%; display:inline-block; box-shadow:0 0 6px #10b981;"></span>
            UTC CLOCK
        </span>
        <span id="live-utc-tick" style="color:#38bdf8; font-weight:700;">--:--:-- UTC</span>
    </div>
    <script>
    function updateClock() {
        const now = new Date();
        const pad = (n) => String(n).padStart(2, '0');
        const str = now.getUTCFullYear() + '-' +
                    pad(now.getUTCMonth() + 1) + '-' +
                    pad(now.getUTCDate()) + ' ' +
                    pad(now.getUTCHours()) + ':' +
                    pad(now.getUTCMinutes()) + ':' +
                    pad(now.getUTCSeconds()) + ' UTC';
        const el = document.getElementById('live-utc-tick');
        if (el) el.textContent = str;
    }
    updateClock();
    setInterval(updateClock, 1000);
    </script>
    """
    st.iframe(clock_html, height=47)

# ---------------------------------------------------------------------------
# Sidebar Navigation & Operational Status
# ---------------------------------------------------------------------------
from src.console import PAGES, display, trained
with st.sidebar:
    st.markdown("""
    <div style="padding: 6px 0 16px 0; border-bottom: 1px solid #1e293b; margin-bottom: 14px;">
        <div style="font-family: 'JetBrains Mono', monospace; font-size: 0.65rem; color: #0284c7; letter-spacing: 1.5px; text-transform: uppercase; font-weight: 700;">ISS ORBIT INTELLIGENCE   /   25544</div>
        <div style="font-size: 1.05rem; font-weight: 700; color: #f8fafc; letter-spacing: 0.5px;">ORBIT WITNESS</div>
        <div style="font-size: 0.72rem; color: #64748b; margin-top: 2px;">Orbital analysis · Research edition</div>
    </div>
    """, unsafe_allow_html=True)

    if 'route_next' in st.session_state:
        st.session_state['ow_page']=st.session_state.pop('route_next')
    page = st.radio(
        "MISSION MODULE",
        PAGES + [
            "Mission Overview",
            "Live Ephemeris & Orbit Track",
            "Orbital Dynamics Analytics",
            "Unsupervised Anomaly Screening",
            "Space Environment & Weather",
            "Topocentric Ground Passes",
            "Historical TLE & Orbital Data Explorer",
            "Mission & Data Architecture",
        ],
        key="ow_page", label_visibility="collapsed",
    )

    st.markdown("""
    <div style="font-family: 'JetBrains Mono', monospace; font-size: 0.68rem; color: #64748b; line-height: 1.7;">
        <div>PROPAGATOR : <span style="color:#94a3b8">SGP4 / WGS-84 SITE</span></div>
        <div>EPHEMERIS  : <span style="color:#38bdf8">TLE ARCHIVE + LIVE</span></div>
        <div>ENV FEED   : <span style="color:#10b981">NASA OMNI2 · ARCHIVE</span></div>
        <div>STATION    : <span style="color:#f8fafc">USER SELECTED</span></div>
    </div>
    """, unsafe_allow_html=True)

    render_live_utc_clock()
    _orbit_snapshot_slot = st.empty()
    _saved_calc = st.session_state.get("last_orbit_calc_utc")
    if _saved_calc is not None:
        _orbit_snapshot_slot.caption(
            f"Orbit snapshot computed at {_saved_calc:%Y-%m-%d %H:%M:%S} UTC (Refresh to recompute)"
        )
    else:
        _orbit_snapshot_slot.caption(
            "Orbit snapshot not yet computed this session (Refresh to recompute)"
        )

    # Project Developers in Sidebar Footer
    st.markdown("""
    <div style="margin-top: 18px; border-top: 1px solid #1e293b; padding-top: 12px; font-family: 'JetBrains Mono', monospace;">
        <div style="font-size: 0.60rem; color: #64748b; letter-spacing: 1px; text-transform: uppercase;">Lead Developers & Architects</div>
        <div style="font-size: 0.82rem; font-weight: 700; color: #38bdf8; letter-spacing: 0.5px; margin-top: 3px; line-height: 1.5;">Revaa M &bull; Rishitha R &bull; Harini S</div>
    </div>
    """, unsafe_allow_html=True)


# ---------------------------------------------------------------------------
# Helper: Top Header Ribbon with Dynamic Orbital Parameters
# ---------------------------------------------------------------------------
def render_header(status_text: str = "LIVE", is_live: bool = True, dyn_elem: dict = None):
    badge_class = "chip-live" if is_live else "chip-cached"
    if dyn_elem:
        subtitle = (
            f"NORAD ID 25544 &bull; COSPAR 1998-067A &bull; "
            f"SEMI-MAJOR AXIS {dyn_elem['semi_major_axis_km']:.1f} KM &bull; "
            f"INCLINATION {dyn_elem['inclination_deg']:.2f}&deg; &bull; "
            f"PERIOD {dyn_elem['period_min']:.2f} MIN"
        )
    else:
        subtitle = "NORAD ID 25544 &bull; COSPAR 1998-067A &bull; LOW EARTH ORBIT SATELLITE"

    st.markdown(f"""
    <div class="mission-header">
        <div>
            <div class="mission-title">International Space Station (ZARYA) &bull; Flight Dynamics</div>
            <div class="mission-subtitle">{subtitle}</div>
        </div>
        <div class="status-badge-row">
            <span class="status-chip chip-nominal">SGP4 ENGINE</span>
            <span class="status-chip chip-nominal" title="Zero cloud/database dependency: fully autonomous file-based storage">NO DATABASE / FILE-BASED STORAGE</span>
            <span class="status-chip {badge_class}">{status_text}</span>
        </div>
    </div>
    """, unsafe_allow_html=True)


# ===========================================================================
# MODULE 1: MISSION OVERVIEW
# ===========================================================================
def checked_time(sat):
    now=datetime.now(timezone.utc)
    when=sat.epoch.utc_datetime()
    if abs((now-when).total_seconds())>72*3600:
        st.warning(f"Stale elements. Showing an archived orbit at {when:%d %b %Y %H:%M UTC}. Current predictions are disabled until a fresh TLE is available.")
        return when
    return now

if page in PAGES:
    display(page)
elif page == "Mission Overview":
    (get_current_tle, build_satellite, propagate_position,
     compute_orbit_track, calculate_visibility_passes,
     compute_elevation_profile, GROUND_STATIONS) = get_orbit_engine_imports()

    tle_result, tle_source = get_current_tle()
    is_live = "Live" in tle_source or "CelesTrak" in tle_source

    if tle_result:
        name, line1, line2 = tle_result
        sat = build_satellite(name, line1, line2)
        dyn_elem = compute_dynamic_elements(sat)
        now_utc = checked_time(sat)
        pos = propagate_position(sat, now_utc)
        epoch_dt = sat.epoch.utc_datetime()
        calc_utc = datetime.now(timezone.utc)
        st.session_state["last_orbit_calc_utc"] = calc_utc
        _orbit_snapshot_slot.caption(
            f"Orbit snapshot computed at {calc_utc:%Y-%m-%d %H:%M:%S} UTC (Refresh to recompute)"
        )
        tle_age_h = (calc_utc - epoch_dt).total_seconds() / 3600.0

        render_header(status_text=escape(tle_source), is_live=is_live, dyn_elem=dyn_elem)
        _render_tle_freshness_bar(tle_source, epoch_dt, calc_utc, "overview")

        st.markdown("""
        <div style="background: #0b111e; border: 1px solid #1e293b; border-left: 3px solid #10b981; border-radius: 4px; padding: 10px 16px; margin: 10px 0 16px 0; font-family: 'JetBrains Mono', monospace; font-size: 0.73rem; color: #94a3b8; display: flex; align-items: center; justify-content: space-between;">
            <div>
                <span style="color: #10b981; font-weight: 700;">AUTONOMOUS SYSTEM:</span> Zero External Database &bull; Local SGP4 Engine Active &bull; No Snowflake or Cloud DB Required
            </div>
            <div style="color: #64748b; font-size: 0.68rem;">STANDALONE EDGE INSTANCE</div>
        </div>
        """, unsafe_allow_html=True)

        # Subpoint coordinate formatting
        lat_dir = "N" if pos["latitude"] >= 0 else "S"
        lon_dir = "E" if pos["longitude"] >= 0 else "W"
        lat_str = f"{abs(pos['latitude']):.4f}&deg; {lat_dir}"
        lon_str = f"{abs(pos['longitude']):.4f}&deg; {lon_dir}"
        alt_str = f"{pos['altitude_km']:.2f} km"
        speed_kmh_str = f"{pos['velocity_kmh']:,.1f} km/h"
        speed_kms_str = f"{pos['velocity_kmh'] / 3600.0:.3f} km/s"
        delta_alt = pos['altitude_km'] - dyn_elem['mean_alt_km']

        # 6 Primary Telemetry Cards (Fully Dynamic)
        c1, c2, c3, c4, c5, c6 = st.columns(6)
        with c1:
            st.markdown(f"""
            <div class="telemetry-card">
                <div class="telemetry-tag">Subpoint Latitude</div>
                <div class="telemetry-value">{lat_str}</div>
                <div class="telemetry-sub">WGS-84 Geodetic</div>
            </div>
            """, unsafe_allow_html=True)
        with c2:
            st.markdown(f"""
            <div class="telemetry-card">
                <div class="telemetry-tag">Subpoint Longitude</div>
                <div class="telemetry-value">{lon_str}</div>
                <div class="telemetry-sub">Equatorial Meridian</div>
            </div>
            """, unsafe_allow_html=True)
        with c3:
            st.markdown(f"""
            <div class="telemetry-card">
                <div class="telemetry-tag">Geometric Altitude</div>
                <div class="telemetry-value">{alt_str}</div>
                <div class="telemetry-sub">&Delta; vs Mean: {delta_alt:+.1f} km</div>
            </div>
            """, unsafe_allow_html=True)
        with c4:
            st.markdown(f"""
            <div class="telemetry-card">
                <div class="telemetry-tag">Orbital Velocity</div>
                <div class="telemetry-value">{speed_kms_str}</div>
                <div class="telemetry-sub">{speed_kmh_str}</div>
            </div>
            """, unsafe_allow_html=True)
        with c5:
            st.markdown(f"""
            <div class="telemetry-card">
                <div class="telemetry-tag">Orbital Period</div>
                <div class="telemetry-value">{dyn_elem['period_min']:.2f} min</div>
                <div class="telemetry-sub">{dyn_elem['mean_motion_rev_day']:.4f} rev / day</div>
            </div>
            """, unsafe_allow_html=True)
        with c6:
            age_badge = "color:#34d399" if tle_age_h < 48 else "color:#fbbf24"
            st.markdown(f"""
            <div class="telemetry-card">
                <div class="telemetry-tag">Ephemeris Age</div>
                <div class="telemetry-value" style="{age_badge}">{tle_age_h:.1f} hrs</div>
                <div class="telemetry-sub">Epoch: {epoch_dt.strftime('%m-%d %H:%M UTC')}</div>
            </div>
            """, unsafe_allow_html=True)

        st.markdown("<div style='height: 12px;'></div>", unsafe_allow_html=True)

        # Main Orbit Track Plot
        col_map, col_spec = st.columns([2.5, 1])

        with col_map:
            st.markdown("### Ground Track & Subsatellite Point")
            track_past = compute_orbit_track(sat, now_utc - timedelta(minutes=46), duration_minutes=46, step_seconds=45)
            track_future = compute_orbit_track(sat, now_utc, duration_minutes=92, step_seconds=45)

            past_lat, past_lon = _split_antimeridian_track(track_past["latitude"], track_past["longitude"])
            fut_lat, fut_lon = _split_antimeridian_track(track_future["latitude"], track_future["longitude"])

            fig = go.Figure()

            # Past orbit segment
            fig.add_trace(go.Scattergeo(
                lat=past_lat,
                lon=past_lon,
                mode="lines",
                line=dict(color="#334155", width=1.8, dash="dot"),
                name="Past Track (-46m)",
                hoverinfo="none",
            ))

            # Future orbit segment
            fig.add_trace(go.Scattergeo(
                lat=fut_lat,
                lon=fut_lon,
                mode="lines",
                line=dict(color=CYAN, width=2.2),
                name="Projected Orbit (+92m)",
                hovertemplate="Lat: %{lat:.2f}&deg;<br>Lon: %{lon:.2f}&deg;<extra></extra>",
            ))

            # Ground Station Bengaluru
            fig.add_trace(go.Scattergeo(
                lat=[12.9716],
                lon=[77.5946],
                mode="markers+text",
                marker=dict(size=7, color=AMBER, symbol="triangle-up"),
                text=["BENGALURU"],
                textfont=dict(family="JetBrains Mono", size=10, color=AMBER),
                textposition="top right",
                name="Bengaluru GS",
            ))

            # Current ISS Subpoint Marker
            fig.add_trace(go.Scattergeo(
                lat=[pos["latitude"]],
                lon=[pos["longitude"]],
                mode="markers+text",
                marker=dict(size=12, color=RED, symbol="circle", line=dict(color="#ffffff", width=1.5)),
                text=["ISS"],
                textfont=dict(family="JetBrains Mono", size=11, color="#ffffff"),
                textposition="bottom right",
                name="ISS at chart origin",
                hovertemplate="<b>ISS (ZARYA)</b><br>Lat: %{lat:.4f}&deg;<br>Lon: %{lon:.4f}&deg;<br>Alt: " + f"{pos['altitude_km']:.1f} km<extra></extra>",
            ))

            fig.update_layout(
                geo=dict(
                    showland=True,
                    landcolor="#0f172a",
                    showocean=True,
                    oceancolor="#070b13",
                    showcoastlines=True,
                    coastlinecolor="#1e293b",
                    showcountries=True,
                    countrycolor="#162238",
                    showframe=False,
                    projection_type="natural earth",
                    bgcolor="#070b13",
                ),
                height=420,
                margin=dict(l=0, r=0, t=10, b=10),
                paper_bgcolor="#070b13",
                legend=dict(
                    orientation="h",
                    yanchor="bottom",
                    y=1.02,
                    xanchor="right",
                    x=1,
                    font=dict(family="JetBrains Mono", size=10, color="#94a3b8"),
                ),
            )
            st.plotly_chart(fig, width="stretch", config={"topojsonURL":"/app/static/"})

        with col_spec:
            st.markdown("### Keplerian Orbital Elements")
            st.markdown(f"""
            <div style="background:#0b111e; border:1px solid #1e293b; border-radius:4px; padding:14px; font-family:'JetBrains Mono',monospace; font-size:0.75rem; line-height:2.0;">
                <div style="display:flex; justify-content:space-between; border-bottom:1px solid #162238; padding-bottom:4px;">
                    <span style="color:#64748b">INCLINATION (i)</span>
                    <span style="color:#38bdf8; font-weight:600;">{dyn_elem['inclination_deg']:.4f}&deg;</span>
                </div>
                <div style="display:flex; justify-content:space-between; border-bottom:1px solid #162238; padding:4px 0;">
                    <span style="color:#64748b">ECCENTRICITY (e)</span>
                    <span style="color:#f8fafc; font-weight:600;">{dyn_elem['eccentricity']:.7f}</span>
                </div>
                <div style="display:flex; justify-content:space-between; border-bottom:1px solid #162238; padding:4px 0;">
                    <span style="color:#64748b">SEMI-MAJOR AXIS (a)</span>
                    <span style="color:#f8fafc; font-weight:600;">{dyn_elem['semi_major_axis_km']:.2f} km</span>
                </div>
                <div style="display:flex; justify-content:space-between; border-bottom:1px solid #162238; padding:4px 0;">
                    <span style="color:#64748b">PERIGEE / APOGEE</span>
                    <span style="color:#f8fafc; font-weight:600;">{dyn_elem['perigee_alt_km']:.1f} / {dyn_elem['apogee_alt_km']:.1f} km</span>
                </div>
                <div style="display:flex; justify-content:space-between; border-bottom:1px solid #162238; padding:4px 0;">
                    <span style="color:#64748b">RAAN (&Omega;)</span>
                    <span style="color:#f8fafc; font-weight:600;">{dyn_elem['raan_deg']:.4f}&deg;</span>
                </div>
                <div style="display:flex; justify-content:space-between; border-bottom:1px solid #162238; padding:4px 0;">
                    <span style="color:#64748b">ARG OF PERIGEE (&omega;)</span>
                    <span style="color:#f8fafc; font-weight:600;">{dyn_elem['argp_deg']:.4f}&deg;</span>
                </div>
                <div style="display:flex; justify-content:space-between; border-bottom:1px solid #162238; padding:4px 0;">
                    <span style="color:#64748b">MEAN MOTION (n)</span>
                    <span style="color:#f8fafc; font-weight:600;">{dyn_elem['mean_motion_rev_day']:.6f} rev/d</span>
                </div>
                <div style="display:flex; justify-content:space-between; padding-top:4px;">
                    <span style="color:#64748b">BSTAR DRAG TERM</span>
                    <span style="color:#f8fafc; font-weight:600;">{dyn_elem['bstar']:.4e} 1/ER</span>
                </div>
            </div>
            """, unsafe_allow_html=True)

            st.markdown("<div style='height: 10px;'></div>", unsafe_allow_html=True)
            st.markdown("### Operational Subsystems")
            df_weath = load_space_weather()
            df_orbit = load_historical_orbit()
            meta = get_model_metadata()

            st.markdown(f"""
            <div style="background:#0b111e; border:1px solid #1e293b; border-radius:4px; padding:12px 14px; font-size:0.75rem; font-family:'JetBrains Mono',monospace;">
                <div style="display:flex; justify-content:space-between; margin-bottom:6px;">
                    <span style="color:#94a3b8;">HISTORICAL ARCHIVE</span>
                    <span style="color:#10b981; font-weight:600;">{len(df_orbit) if df_orbit is not None else 0} EPOCHS</span>
                </div>
                <div style="display:flex; justify-content:space-between; margin-bottom:6px;">
                    <span style="color:#94a3b8;">OMNI2 SOLAR WIND</span>
                    <span style="color:#10b981; font-weight:600;">{len(df_weath) if df_weath is not None else 0} DAILY REC</span>
                </div>
                <div style="display:flex; justify-content:space-between;">
                    <span style="color:#94a3b8;">ANOMALY DETECTOR</span>
                    <span style="color:#38bdf8; font-weight:600;">{meta['model_type'] if meta else 'NOT LOADED'}</span>
                </div>
            </div>
            """, unsafe_allow_html=True)

    else:
        render_header(status_text="OFFLINE", is_live=False)
        st.markdown("""
        <div class="alert-banner alert-warn">
            <b>EPHEMERIS FEED ALERT:</b> Live network queries timed out. Ensure network availability or verify local cache.
        </div>
        """, unsafe_allow_html=True)

    # Historical Telemetry Benchmark Summary Bar
    st.markdown("---")
    st.markdown("### Historical Orbit Estimates (1998-11-20 to 1999-08-22 Early Assembly Period)")

    df_orbit = load_historical_orbit()
    df_weath = load_space_weather()
    meta = get_model_metadata()
    candidates = load_anomaly_candidates()

    b1, b2, b3, b4 = st.columns(4)
    with b1:
        if df_orbit is not None:
            st.markdown(f"""
            <div class="telemetry-card">
                <div class="telemetry-tag">Cataloged TLE Epochs</div>
                <div class="telemetry-value">{len(df_orbit):,}</div>
                <div class="telemetry-sub">{df_orbit['timestamp'].min().strftime('%Y-%m-%d')} to {df_orbit['timestamp'].max().strftime('%Y-%m-%d')}</div>
            </div>
            """, unsafe_allow_html=True)
    with b2:
        if df_orbit is not None:
            st.markdown(f"""
            <div class="telemetry-card">
                <div class="telemetry-tag">Historical Altitude Range</div>
                <div class="telemetry-value">{df_orbit['altitude_km'].min():.0f} &ndash; {df_orbit['altitude_km'].max():.0f} km</div>
                <div class="telemetry-sub">Mean: {df_orbit['altitude_km'].mean():.1f} km</div>
            </div>
            """, unsafe_allow_html=True)
    with b3:
        if df_weath is not None:
            st.markdown(f"""
            <div class="telemetry-card">
                <div class="telemetry-tag">NASA OMNI2 Observations</div>
                <div class="telemetry-value">{len(df_weath)} Days</div>
                <div class="telemetry-sub">100% Date Matched to TLEs</div>
            </div>
            """, unsafe_allow_html=True)
    with b4:
        if candidates is not None and meta is not None:
            st.markdown(f"""
            <div class="telemetry-card">
                <div class="telemetry-tag">Candidate Flags Filtered</div>
                <div class="telemetry-value" style="color:#38bdf8">{len(candidates)}</div>
                <div class="telemetry-sub">Isolation Forest (Contamination {meta.get('contamination', 0.05):.0%})</div>
            </div>
            """, unsafe_allow_html=True)

    n_raw_tles = count_historical_raw_tles()
    if df_orbit is not None and not df_orbit.empty:
        min_idx = df_orbit["altitude_km"].idxmin()
        min_row = df_orbit.loc[min_idx]
        alt_min = float(df_orbit["altitude_km"].min())
        alt_max = float(df_orbit["altitude_km"].max())
        min_date_str = min_row["timestamp"].strftime("%B %d, %Y")
        min_inc_str = f"{float(min_row['inclination_deg']):.2f}&deg;"
        raw_tle_note = (
            f"{len(df_orbit):,} whole-second records were retained from {n_raw_tles:,} TLEs."
            if n_raw_tles is not None
            else f"{len(df_orbit):,} whole-second records were retained."
        )
        st.markdown(f"""
        <div class="alert-banner alert-info" style="margin-top: 14px;">
            <b>HISTORICAL ORBITAL ENVELOPE AUDIT ({alt_min:.0f}&ndash;{alt_max:.0f} KM):</b> The historical minimum altitude ({alt_min:.2f} km) corresponds
            to the initial post-launch orbital insertion state of Zarya (FGB) on {min_date_str} ({min_inc_str} inclination)
            immediately following Proton-K launch from Baikonur, prior to circularization burns raising the orbit. {raw_tle_note}
        </div>
        """, unsafe_allow_html=True)


# ===========================================================================
# MODULE 2: LIVE EPHEMERIS & ORBIT TRACK
# ===========================================================================
elif page == "Live Ephemeris & Orbit Track":
    (get_current_tle, build_satellite, propagate_position,
     compute_orbit_track, calculate_visibility_passes,
     compute_elevation_profile, GROUND_STATIONS) = get_orbit_engine_imports()

    tle_result, tle_source = get_current_tle()
    is_live = "Live" in tle_source or "CelesTrak" in tle_source

    if not tle_result:
        render_header(status_text="OFFLINE", is_live=False)
        st.error("Ephemeris data unavailable across all online and local sources.")
        st.stop()

    name, line1, line2 = tle_result
    sat = build_satellite(name, line1, line2)
    dyn_elem = compute_dynamic_elements(sat)
    now_utc = checked_time(sat)
    pos = propagate_position(sat, now_utc)
    epoch_dt = sat.epoch.utc_datetime()
    calc_utc = datetime.now(timezone.utc)
    st.session_state["last_orbit_calc_utc"] = calc_utc
    _orbit_snapshot_slot.caption(
        f"Orbit snapshot computed at {calc_utc:%Y-%m-%d %H:%M:%S} UTC (Refresh to recompute)"
    )
    tle_age_h = (calc_utc - epoch_dt).total_seconds() / 3600.0

    render_header(status_text=escape(tle_source), is_live=is_live, dyn_elem=dyn_elem)
    _render_tle_freshness_bar(tle_source, epoch_dt, calc_utc, "track")

    # Dynamic Configuration Toolbar
    c_ctrl1, c_ctrl2, c_ctrl3, c_ctrl4 = st.columns([1, 1, 1, 1])
    with c_ctrl1:
        lookahead_hours = st.slider("PROPAGATION HORIZON (HOURS)", min_value=1.0, max_value=12.0, value=2.0, step=0.5)
    with c_ctrl2:
        step_res = st.selectbox("TRAJECTORY STEP RESOLUTION", [15, 30, 60, 90], index=1, format_func=lambda s: f"{s} SECONDS")
    with c_ctrl3:
        proj_mode = st.selectbox("GEODETIC PROJECTION", ["equirectangular", "natural earth", "orthographic"], index=0, format_func=lambda p: p.upper())
    with c_ctrl4:
        show_horizon = st.checkbox("DISPLAY BENGALURU STATION", value=True)

    # Propagate tracks dynamically
    track_future = compute_orbit_track(sat, now_utc, duration_minutes=int(lookahead_hours * 60), step_seconds=step_res)
    track_past = compute_orbit_track(sat, now_utc - timedelta(minutes=int(dyn_elem['period_min'])), duration_minutes=int(dyn_elem['period_min']), step_seconds=step_res)

    past_lat, past_lon = _split_antimeridian_track(track_past["latitude"], track_past["longitude"])
    fut_lat, fut_lon, fut_txt = _split_antimeridian_track(
        track_future["latitude"],
        track_future["longitude"],
        [t.strftime("%H:%M:%SZ") for t in track_future["timestamp"]],
    )

    # Map visualization
    fig_track = go.Figure()

    fig_track.add_trace(go.Scattergeo(
        lat=past_lat,
        lon=past_lon,
        mode="lines",
        line=dict(color="#334155", width=1.5, dash="dot"),
        name="Trailing Orbit (-1 Period)",
        hoverinfo="none",
    ))

    fig_track.add_trace(go.Scattergeo(
        lat=fut_lat,
        lon=fut_lon,
        mode="lines",
        line=dict(color=CYAN, width=2.5),
        name=f"Propagated Vector (+{lookahead_hours}h)",
        hovertemplate="Time: %{text}<br>Lat: %{lat:.3f}&deg;<br>Lon: %{lon:.3f}&deg;<extra></extra>",
        text=fut_txt,
    ))

    # Bengaluru station marker
    if show_horizon:
        fig_track.add_trace(go.Scattergeo(
            lat=[12.9716],
            lon=[77.5946],
            mode="markers+text",
            marker=dict(size=8, color=AMBER, symbol="triangle-up"),
            text=["Bengaluru"],
            textfont=dict(family="JetBrains Mono", size=10, color=AMBER),
            textposition="top right",
            name="Bengaluru Station",
        ))

    # Current Position Marker
    fig_track.add_trace(go.Scattergeo(
        lat=[pos["latitude"]],
        lon=[pos["longitude"]],
        mode="markers+text",
        marker=dict(size=14, color=RED, symbol="circle", line=dict(color="#ffffff", width=2)),
        text=["ISS T+0"],
        textfont=dict(family="JetBrains Mono", size=11, color="#ffffff"),
        textposition="bottom center",
        name="ISS at chart origin",
    ))

    fig_track.update_layout(
        geo=dict(
            showland=True,
            landcolor="#0f172a",
            showocean=True,
            oceancolor="#070b13",
            showcoastlines=True,
            coastlinecolor="#1e293b",
            showcountries=True,
            countrycolor="#162238",
            showframe=False,
            projection_type=proj_mode,
            bgcolor="#070b13",
        ),
        height=480,
        margin=dict(l=0, r=0, t=10, b=10),
        paper_bgcolor="#070b13",
        legend=dict(
            orientation="h",
            yanchor="bottom",
            y=1.02,
            xanchor="right",
            x=1,
            font=dict(family="JetBrains Mono", size=10, color="#94a3b8"),
        ),
    )
    st.plotly_chart(fig_track, width="stretch", config={"topojsonURL":"/app/static/"})

    # Subpoint Telemetry Strip & Altitude Curve
    c_sub1, c_sub2 = st.columns([1, 2])
    with c_sub1:
        st.markdown("### Ephemeris Properties")
        st.markdown(f"""
        <div style="background:#0b111e; border:1px solid #1e293b; border-radius:4px; padding:14px; font-family:'JetBrains Mono',monospace; font-size:0.75rem; line-height:2.0;">
            <div style="display:flex; justify-content:space-between; border-bottom:1px solid #162238; padding-bottom:4px;">
                <span style="color:#64748b">LINE 1</span>
                <span style="color:#94a3b8;">{line1[:28]}...</span>
            </div>
            <div style="display:flex; justify-content:space-between; border-bottom:1px solid #162238; padding:4px 0;">
                <span style="color:#64748b">LINE 2</span>
                <span style="color:#94a3b8;">{line2[:28]}...</span>
            </div>
            <div style="display:flex; justify-content:space-between; border-bottom:1px solid #162238; padding:4px 0;">
                <span style="color:#64748b">EPOCH UTC</span>
                <span style="color:#f8fafc;">{epoch_dt.strftime('%Y-%m-%d %H:%M:%SZ')}</span>
            </div>
            <div style="display:flex; justify-content:space-between; border-bottom:1px solid #162238; padding:4px 0;">
                <span style="color:#64748b">CURRENT ALT</span>
                <span style="color:#38bdf8;">{pos['altitude_km']:.2f} km</span>
            </div>
            <div style="display:flex; justify-content:space-between; padding-top:4px;">
                <span style="color:#64748b">INERTIAL SPEED</span>
                <span style="color:#10b981;">{pos['velocity_kmh']:,.1f} km/h</span>
            </div>
        </div>
        """, unsafe_allow_html=True)

    with c_sub2:
        st.markdown("### Dynamic Altitude Profile vs Mission Horizon")
        fig_alt = px.line(
            track_future,
            x="timestamp",
            y="altitude_km",
            labels={"timestamp": "UTC Time", "altitude_km": "Altitude (km)"},
            color_discrete_sequence=[CYAN],
        )
        fig_alt.add_hline(
            y=dyn_elem['mean_alt_km'], line_dash="dash", line_color=SLATE,
            annotation_text=f"Mean Altitude ({dyn_elem['mean_alt_km']:.1f} km)", annotation_font_color=SLATE,
            annotation_position="bottom right"
        )
        fig_alt.update_layout(**CHART_LAYOUT, height=210)
        st.plotly_chart(fig_alt, width="stretch")


# ===========================================================================
# MODULE 3: ORBITAL DYNAMICS ANALYTICS
# ===========================================================================
elif page == "Orbital Dynamics Analytics":
    render_header(status_text="ARCHIVE TELEMETRY", is_live=False)

    df_orbit = load_historical_orbit()
    df_feat = load_historical_features()

    if df_orbit is None or df_feat is None:
        st.error("Historical dataset not located in processed storage. Run bootstrap pipeline.")
        st.stop()

    # Time Filter with safe handling
    min_date = df_orbit["timestamp"].min().date()
    max_date = df_orbit["timestamp"].max().date()

    col_flt1, col_flt2 = st.columns([2, 1])
    with col_flt1:
        sel_dates = st.date_input(
            "TEMPORAL ANALYSIS WINDOW",
            value=(min_date, max_date),
            min_value=min_date,
            max_value=max_date,
        )

    # Robust multi-date handling
    if isinstance(sel_dates, (tuple, list)):
        if len(sel_dates) == 2:
            d0 = pd.Timestamp(sel_dates[0], tz="UTC")
            d1 = pd.Timestamp(sel_dates[1], tz="UTC") + pd.Timedelta(days=1)
            sub_orbit = df_orbit[(df_orbit["timestamp"] >= d0) & (df_orbit["timestamp"] < d1)]
            sub_feat  = df_feat[(df_feat["timestamp"] >= d0) & (df_feat["timestamp"] < d1)]
        elif len(sel_dates) == 1:
            d0 = pd.Timestamp(sel_dates[0], tz="UTC")
            sub_orbit = df_orbit[df_orbit["timestamp"] >= d0]
            sub_feat  = df_feat[df_feat["timestamp"] >= d0]
        else:
            sub_orbit, sub_feat = df_orbit, df_feat
    else:
        sub_orbit, sub_feat = df_orbit, df_feat

    with col_flt2:
        st.markdown(f"""
        <div style="font-family:'JetBrains Mono',monospace; font-size:0.75rem; color:#94a3b8; padding-top:28px;">
            WINDOW CADENCE: <span style="color:#38bdf8;">{len(sub_orbit)} / {len(df_orbit)} UNIQUE EPOCHS</span>
        </div>
        """, unsafe_allow_html=True)

    if sub_orbit.empty:
        st.warning("No historical orbital epochs fall within the selected date window. Widen the date range to inspect dynamics.")
        st.stop()

    # Dynamic Metric Row
    m1, m2, m3, m4, m5 = st.columns(5)
    with m1:
        st.markdown(f"""
        <div class="telemetry-card">
            <div class="telemetry-tag">Subsampled Epochs</div>
            <div class="telemetry-value">{len(sub_orbit)}</div>
        </div>
        """, unsafe_allow_html=True)
    with m2:
        st.markdown(f"""
        <div class="telemetry-card">
            <div class="telemetry-tag">Mean Altitude</div>
            <div class="telemetry-value">{sub_orbit['altitude_km'].mean():.1f} km</div>
        </div>
        """, unsafe_allow_html=True)
    with m3:
        st.markdown(f"""
        <div class="telemetry-card">
            <div class="telemetry-tag">Mean Velocity</div>
            <div class="telemetry-value">{sub_orbit['velocity_kmh'].mean():,.0f} km/h</div>
        </div>
        """, unsafe_allow_html=True)
    with m4:
        st.markdown(f"""
        <div class="telemetry-card">
            <div class="telemetry-tag">Inclination (&deg;)</div>
            <div class="telemetry-value">{sub_orbit['inclination_deg'].mean():.4f}&deg;</div>
        </div>
        """, unsafe_allow_html=True)
    with m5:
        st.markdown(f"""
        <div class="telemetry-card">
            <div class="telemetry-tag">Eccentricity</div>
            <div class="telemetry-value">{sub_orbit['eccentricity'].mean():.6f}</div>
        </div>
        """, unsafe_allow_html=True)

    st.markdown("<div style='height: 14px;'></div>", unsafe_allow_html=True)

    # Multi-Variable Diagnostic Views
    tab_alt, tab_inc, tab_motion, tab_rates = st.tabs([
        "ALTITUDE & SPEED EVOLUTION",
        "INCLINATION & ECCENTRICITY",
        "MEAN MOTION & BSTAR DRAG",
        "RATE DERIVATIVES (NORMALIZED)",
    ])

    with tab_alt:
        fig_as = make_subplots(
            rows=2, cols=1, shared_xaxes=True, vertical_spacing=0.08,
            subplot_titles=("GEODETIC ALTITUDE (KM)", "INERTIAL ORBITAL VELOCITY (KM/H)")
        )
        fig_as.add_trace(go.Scatter(
            x=sub_orbit["timestamp"], y=sub_orbit["altitude_km"],
            mode="lines+markers", marker=dict(size=3, color=CYAN), line=dict(color=CYAN, width=1.2),
            name="Altitude",
        ), row=1, col=1)
        fig_as.add_trace(go.Scatter(
            x=sub_orbit["timestamp"], y=sub_orbit["velocity_kmh"],
            mode="lines+markers", marker=dict(size=3, color=BLUE), line=dict(color=BLUE, width=1.2),
            name="Velocity",
        ), row=2, col=1)
        fig_as.update_layout(**CHART_LAYOUT, height=440, showlegend=False)
        st.plotly_chart(fig_as, width="stretch")

    with tab_inc:
        fig_ie = make_subplots(
            rows=2, cols=1, shared_xaxes=True, vertical_spacing=0.08,
            subplot_titles=("ORBITAL INCLINATION (DEG)", "ORBITAL ECCENTRICITY")
        )
        fig_ie.add_trace(go.Scatter(
            x=sub_orbit["timestamp"], y=sub_orbit["inclination_deg"],
            mode="lines+markers", marker=dict(size=3, color=GREEN), line=dict(color=GREEN, width=1.2),
            name="Inclination",
        ), row=1, col=1)
        fig_ie.add_trace(go.Scatter(
            x=sub_orbit["timestamp"], y=sub_orbit["eccentricity"],
            mode="lines+markers", marker=dict(size=3, color=PURPLE), line=dict(color=PURPLE, width=1.2),
            name="Eccentricity",
        ), row=2, col=1)
        fig_ie.update_layout(**CHART_LAYOUT, height=440, showlegend=False)
        st.plotly_chart(fig_ie, width="stretch")

    with tab_motion:
        fig_mb = make_subplots(
            rows=2, cols=1, shared_xaxes=True, vertical_spacing=0.08,
            subplot_titles=("MEAN MOTION (REV / DAY)", "BSTAR PSEUDO-BALLISTIC COEFFICIENT (1/ER)")
        )
        fig_mb.add_trace(go.Scatter(
            x=sub_orbit["timestamp"], y=sub_orbit["mean_motion_rev_day"],
            mode="lines+markers", marker=dict(size=3, color=AMBER), line=dict(color=AMBER, width=1.2),
            name="Mean Motion",
        ), row=1, col=1)
        fig_mb.add_trace(go.Scatter(
            x=sub_orbit["timestamp"], y=sub_orbit["bstar"],
            mode="lines+markers", marker=dict(size=3, color=RED), line=dict(color=RED, width=1.2),
            name="BSTAR",
        ), row=2, col=1)
        fig_mb.update_layout(**CHART_LAYOUT, height=440, showlegend=False)
        st.plotly_chart(fig_mb, width="stretch")

    with tab_rates:
        st.markdown("""
        <div class="alert-banner alert-info">
            <b>SCIENTIFIC DERIVATIVE FORMULATION:</b> TLE element sets occur at non-uniform time intervals (&Delta;t ranging from hours to days). 
            Change rates are strictly normalized per elapsed day (&Delta;h / &Delta;t) to prevent artificial distortion from observation cadence gaps.
        </div>
        """, unsafe_allow_html=True)
        sub_feat_clean = sub_feat.sort_values("timestamp").dropna(subset=["altitude_rate_km_day"]).copy()
        if "speed_rate_kmh_day" not in sub_feat_clean.columns and "velocity_kmh" in sub_feat_clean.columns and "time_gap_days" in sub_feat_clean.columns:
            dt_pos = sub_feat_clean["time_gap_days"].where(sub_feat_clean["time_gap_days"] > 0)
            sub_feat_clean["speed_rate_kmh_day"] = sub_feat_clean["velocity_kmh"].diff() / dt_pos
        if "inclination_rate_deg_day" not in sub_feat_clean.columns and "inclination_deg" in sub_feat_clean.columns and "time_gap_days" in sub_feat_clean.columns:
            dt_pos = sub_feat_clean["time_gap_days"].where(sub_feat_clean["time_gap_days"] > 0)
            sub_feat_clean["inclination_rate_deg_day"] = sub_feat_clean["inclination_deg"].diff() / dt_pos
        fig_rates = make_subplots(
            rows=2, cols=2,
            subplot_titles=(
                "ALTITUDE VARIATION RATE (KM / DAY)",
                "VELOCITY VARIATION RATE (KM/H / DAY)",
                "INCLINATION DRIFT RATE (DEG / DAY)",
                "EPOCH CADENCE INTERVAL (DAYS)",
            )
        )
        fig_rates.add_trace(go.Scatter(
            x=sub_feat_clean["timestamp"], y=sub_feat_clean["altitude_rate_km_day"],
            mode="lines", line=dict(color=CYAN, width=1.2), name="Alt Rate",
        ), row=1, col=1)
        if "speed_rate_kmh_day" in sub_feat_clean.columns:
            fig_rates.add_trace(go.Scatter(
                x=sub_feat_clean["timestamp"], y=sub_feat_clean["speed_rate_kmh_day"],
                mode="lines", line=dict(color=BLUE, width=1.2), name="Speed Rate",
            ), row=1, col=2)
        if "inclination_rate_deg_day" in sub_feat_clean.columns:
            fig_rates.add_trace(go.Scatter(
                x=sub_feat_clean["timestamp"], y=sub_feat_clean["inclination_rate_deg_day"],
                mode="lines", line=dict(color=GREEN, width=1.2), name="Inc Rate",
            ), row=2, col=1)
        fig_rates.add_trace(go.Scatter(
            x=sub_feat_clean["timestamp"], y=sub_feat_clean["time_gap_days"],
            mode="lines", line=dict(color=AMBER, width=1.2), name="Interval",
        ), row=2, col=2)
        fig_rates.update_layout(**CHART_LAYOUT, height=450, showlegend=False)
        st.plotly_chart(fig_rates, width="stretch")


# ===========================================================================
# MODULE 4: UNSUPERVISED ANOMALY SCREENING
# ===========================================================================
elif page == "Unsupervised Anomaly Screening":
    render_header(status_text="ISOLATION FOREST", is_live=False)

    meta = get_model_metadata()
    candidates = load_anomaly_candidates()
    df_combined = load_combined_dataset()

    if meta is None or candidates is None or df_combined is None:
        st.error("Model or combined dataset artifacts not initialized. Run bootstrap script.")
        st.stop()

    avail_features = [c for c in meta.get("feature_names", []) if c in df_combined.columns]
    if not avail_features:
        st.error("No model feature columns found in combined dataset.")
        st.stop()

    st.markdown("""
    <div class="alert-banner alert-info">
        <b>SCIENTIFIC CONTEXT & LIMITATION:</b> The Isolation Forest model screens for statistical outliers in multidimensional orbital features 
        (altitude, rate derivatives, drag, and geomagnetic indices). In low Earth orbit during assembly (1998&ndash;1999), 
        flags may reflect orbit reboost maneuvers, attitude changes, or sensor estimation jumps &mdash; 
        <b>they do not indicate spacecraft damage or functional failures</b>.
    </div>
    """, unsafe_allow_html=True)

    # Dynamic Threshold & Exploration Filter (evaluated before KPI cards so KPIs stay synchronized)
    col_t1, col_t2 = st.columns([1.5, 1])
    with col_t1:
        score_cutoff = st.slider(
            "DYNAMIC RESIDUAL SCORE CUTOFF (FILTER OUTLIERS STRICTLY BELOW THRESHOLD)",
            min_value=-0.35, max_value=0.10, value=0.0, step=0.01,
            key="anomaly_score_cutoff",
        )
    with col_t2:
        x_axis_feat = st.selectbox("FEATURE SPACE X-AXIS", avail_features, index=0)
        y_axis_feat = st.selectbox("FEATURE SPACE Y-AXIS", avail_features, index=min(1, len(avail_features)-1))

    if "anomaly_score" not in df_combined.columns:
        archive_scores = trained(True).df[["stamp", "score", "split"]].rename(
            columns={"stamp": "timestamp", "score": "anomaly_score"}
        )
        df_combined = df_combined.merge(archive_scores, on="timestamp", how="left")
        candidates = df_combined.dropna(subset=["anomaly_score"])
    df_scored = df_combined.dropna(subset=["anomaly_score"]).sort_values("timestamp")
    normal_pts = df_scored[df_scored["anomaly_score"] >= score_cutoff]
    flagged_pts = df_scored[df_scored["anomaly_score"] < score_cutoff]

    n_total = len(df_scored)
    n_train = int(meta["n_training_records"])
    n_hold = int(meta["n_holdout_records"])
    if "split" in flagged_pts.columns:
        n_flag_train = int((flagged_pts["split"] == "Fit").sum())
        n_flag_hold = int((flagged_pts["split"] == "Test").sum())
    else:
        cutoff_ts = df_scored["timestamp"].iloc[n_train - 1] if 0 < n_train <= n_total else None
        n_flag_train = int((flagged_pts["timestamp"] <= cutoff_ts).sum()) if cutoff_ts is not None else 0
        n_flag_hold = len(flagged_pts) - n_flag_train
    n_base_flags = int(meta.get("n_train_anomalies", 0)) + int(meta.get("n_hold_anomalies", 0))
    pct_flagged = (len(flagged_pts) / n_total) if n_total else 0.0

    # Model Specification Strip (reactive to active cutoff)
    k1, k2, k3, k4 = st.columns(4)
    with k1:
        st.markdown(f"""
        <div class="telemetry-card">
            <div class="telemetry-tag">Algorithm</div>
            <div class="telemetry-value">{meta['model_type']}</div>
            <div class="telemetry-sub">n_estimators: {meta['n_estimators']}</div>
        </div>
        """, unsafe_allow_html=True)
    with k2:
        st.markdown(f"""
        <div class="telemetry-card">
            <div class="telemetry-tag">Contamination</div>
            <div class="telemetry-value">{meta['contamination']:.0%}</div>
            <div class="telemetry-sub">Baseline Cutoff 0.00 ({n_base_flags} / {meta['n_total_scored']})</div>
        </div>
        """, unsafe_allow_html=True)
    with k3:
        st.markdown(f"""
        <div class="telemetry-card">
            <div class="telemetry-tag">Train / Holdout Split</div>
            <div class="telemetry-value">{n_train} / {n_hold}</div>
            <div class="telemetry-sub">{n_train} + {n_hold} = {n_total} Scored Records*</div>
        </div>
        """, unsafe_allow_html=True)
    with k4:
        st.markdown(f"""
        <div class="telemetry-card">
            <div class="telemetry-tag">Candidate Flags Filtered</div>
            <div class="telemetry-value" style="color:#f87171;">{len(flagged_pts)} / {n_total}</div>
            <div class="telemetry-sub">{n_flag_train} Train + {n_flag_hold} Holdout ({pct_flagged:.1%})</div>
        </div>
        """, unsafe_allow_html=True)

    n_raw_tles = count_historical_raw_tles()
    n_retained = len(df_combined)
    n_dropped = max(0, n_retained - n_total)
    first_ts_str = df_combined["timestamp"].min().strftime("%b %d, %Y %H:%M:%S UTC") if n_retained else "N/A"
    train_pct = (100.0 * n_train / n_total) if n_total else 0.0
    hold_pct = (100.0 * n_hold / n_total) if n_total else 0.0
    raw_prefix = (
        f"The original processing retained {n_retained:,} rounded timestamps from {n_raw_tles:,} distinct raw TLEs."
        if n_raw_tles is not None
        else f"The original processing retained {n_retained:,} rounded timestamps."
    )
    st.markdown(f"""
    <div style="font-family: 'JetBrains Mono', monospace; font-size: 0.72rem; color: #64748b; margin-top: 6px; padding: 6px 12px; background: #0b111e; border: 1px solid #162238; border-radius: 4px;">
        *<b>EPOCH RECORD COUNT AUDIT:</b> {raw_prefix} Computing inter-epoch rate derivatives (&Delta;h/&Delta;t, &Delta;v/&Delta;t) requires two consecutive observations; thus the initial boundary row ({first_ts_str}) has no preceding record and produces NaN for rate features. Dropping {n_dropped:,} boundary/incomplete row(s) leaves {n_total:,} complete feature vectors. The chronological split yields {n_train:,} training records ({train_pct:.0f}%) and {n_hold:,} holdout records ({hold_pct:.0f}%), where {n_train:,} + {n_hold:,} = {n_total:,}.
    </div>
    """, unsafe_allow_html=True)

    st.markdown("<div style='height: 12px;'></div>", unsafe_allow_html=True)

    # Decision Score Timeline
    if "anomaly_score" in df_combined.columns:
        st.markdown("### Decision Function Residual Timeline")

        fig_score = go.Figure()
        fig_score.add_trace(go.Scatter(
            x=normal_pts["timestamp"], y=normal_pts["anomaly_score"],
            mode="markers", marker=dict(size=4, color="#334155"),
            name="Nominal State",
            hovertemplate="Time: %{x}<br>Score: %{y:.4f}<extra></extra>",
        ))
        fig_score.add_trace(go.Scatter(
            x=flagged_pts["timestamp"], y=flagged_pts["anomaly_score"],
            mode="markers", marker=dict(size=7, color=RED, symbol="circle-open", line=dict(width=2)),
            name=f"Anomaly Candidate (Score < {score_cutoff:.2f})",
            hovertemplate="Time: %{x}<br>Score: %{y:.4f} (OUTLIER)<extra></extra>",
        ))
        fig_score.add_hline(
            y=score_cutoff, line_dash="dash", line_color=AMBER,
            annotation_text=f"Selected Threshold ({score_cutoff:.2f})", annotation_font_color=AMBER,
            annotation_position="bottom left"
        )
        fig_score.update_layout(**CHART_LAYOUT, height=320, yaxis_title="Isolation Score (Residual)")
        st.plotly_chart(fig_score, width="stretch")

        # Dynamic 2D Feature Space Inspector
        st.markdown(f"### Multidimensional Feature Space Projection: {x_axis_feat} vs {y_axis_feat}")
        fig_scatter = px.scatter(
            df_scored,
            x=x_axis_feat,
            y=y_axis_feat,
            color="anomaly_score",
            color_continuous_scale="RdBu_r",
            hover_data=["timestamp", "anomaly_score"],
            labels={x_axis_feat: x_axis_feat.upper(), y_axis_feat: y_axis_feat.upper(), "anomaly_score": "Residual Score"},
        )
        fig_scatter.update_layout(**CHART_LAYOUT, height=380)
        st.plotly_chart(fig_scatter, width="stretch")

    # Dynamic Candidate Table with Cutoff Applied
    st.markdown("### Screened Candidate Catalog (Active Threshold Filter)")
    disp_cols = ["timestamp", "anomaly_score", "altitude_km", "altitude_rate_km_day", "velocity_kmh", "inclination_deg", "bstar", "Kp", "Dst_nT"]
    disp_cols = [c for c in disp_cols if c in candidates.columns]

    filtered_candidates = candidates[candidates["anomaly_score"] < score_cutoff][disp_cols].copy().sort_values("anomaly_score")
    filtered_candidates["timestamp"] = filtered_candidates["timestamp"].dt.strftime("%Y-%m-%d %H:%M:%SZ")

    st.dataframe(
        filtered_candidates,
        width="stretch",
        height=320,
    )


# ===========================================================================
# MODULE 5: SPACE ENVIRONMENT & WEATHER
# ===========================================================================
elif page == "Space Environment & Weather":
    render_header(status_text="NASA OMNI2 COMPOSITE", is_live=False)

    df_weath = load_space_weather()
    if df_weath is None or df_weath.empty:
        st.error("Space weather data file is missing or empty.")
        st.stop()

    required_weather_cols = [
        "date",
        "Kp",
        "F10_7_sfu",
        "Dst_nT",
        "Ap_nT",
        "solar_wind_speed_km_s",
        "proton_density_cm3",
        "scalar_B_nT",
        "Bz_GSM_nT",
    ]
    missing_weather_cols = [c for c in required_weather_cols if c not in df_weath.columns]
    if missing_weather_cols:
        st.warning(
            "Space weather dataset is missing expected column(s): "
            + ", ".join(missing_weather_cols)
            + ". Affected KPI cards and plots are skipped."
        )

    def _weather_kpi(col: str, fmt: str, unit: str = "") -> str:
        if col not in df_weath.columns:
            return "Missing"
        series = pd.to_numeric(df_weath[col], errors="coerce").dropna()
        if series.empty:
            return "N/A"
        return f"{series.mean():{fmt}}{unit}"

    st.markdown("""
    <div class="alert-banner alert-info">
        <b>ENVIRONMENTAL DATA PROVENANCE (NASA OMNI2 COMPOSITE):</b> OMNI2 combines multi-source space-physics measurements:
        <ul style="margin: 6px 0 2px 20px; padding: 0;">
            <li><b>Interplanetary L1 Spacecraft (ACE, Wind):</b> Solar wind bulk velocity, IMF scalar magnitude |B|, Bz (GSM), proton density, and flow pressure measured at Sun-Earth L1 (~1.5M km upstream) and time-shifted to Earth's bow shock nose.</li>
            <li><b>Ground Geomagnetic Observatories:</b> Planetary Kp and Ap indices derived from 13 sub-auroral ground magnetometer stations (GFZ Potsdam); Dst ring-current index computed from 4 low-latitude geomagnetic observatories (Kyoto University).</li>
            <li><b>Ground Solar Radio Observatory:</b> F10.7 solar flux index (2800 MHz) measured at the Penticton DRAO radio telescope in British Columbia, Canada, serving as an operational proxy for solar EUV thermospheric heating.</li>
        </ul>
    </div>
    """, unsafe_allow_html=True)

    # Weather KPI Row
    w1, w2, w3, w4, w5 = st.columns(5)
    with w1:
        st.markdown(f"""
        <div class="telemetry-card">
            <div class="telemetry-tag">Mean F10.7 Index</div>
            <div class="telemetry-value">{_weather_kpi('F10_7_sfu', '.1f', ' sfu')}</div>
            <div class="telemetry-sub">Solar Radio Flux (10.7 cm)</div>
        </div>
        """, unsafe_allow_html=True)
    with w2:
        st.markdown(f"""
        <div class="telemetry-card">
            <div class="telemetry-tag">Planetary Kp Mean</div>
            <div class="telemetry-value">{_weather_kpi('Kp', '.2f')}</div>
            <div class="telemetry-sub">Scaled Planetary K-Index</div>
        </div>
        """, unsafe_allow_html=True)
    with w3:
        st.markdown(f"""
        <div class="telemetry-card">
            <div class="telemetry-tag">Ring Current Dst</div>
            <div class="telemetry-value">{_weather_kpi('Dst_nT', '.1f', ' nT')}</div>
            <div class="telemetry-sub">Storm Threshold: &le; -50 nT</div>
        </div>
        """, unsafe_allow_html=True)
    with w4:
        st.markdown(f"""
        <div class="telemetry-card">
            <div class="telemetry-tag">Mean SW Velocity</div>
            <div class="telemetry-value">{_weather_kpi('solar_wind_speed_km_s', '.0f', ' km/s')}</div>
            <div class="telemetry-sub">L1 Solar Wind Plasma</div>
        </div>
        """, unsafe_allow_html=True)
    with w5:
        st.markdown(f"""
        <div class="telemetry-card">
            <div class="telemetry-tag">Proton Density</div>
            <div class="telemetry-value">{_weather_kpi('proton_density_cm3', '.1f', ' cm&sup3;')}</div>
            <div class="telemetry-sub">Ion Concentration</div>
        </div>
        """, unsafe_allow_html=True)

    st.markdown("<div style='height: 14px;'></div>", unsafe_allow_html=True)

    if "date" not in df_weath.columns:
        st.warning("Cannot render space-weather time-series plots because column 'date' is missing.")
        st.stop()

    # Diagnostic Plots
    tab_geo, tab_plasma, tab_imf = st.tabs([
        "GEOMAGNETIC INDICES (KP, DST, AP)",
        "SOLAR RADIO FLUX (F10.7)",
        "INTERPLANETARY MAGNETIC FIELD (B, BZ)",
    ])

    with tab_geo:
        geo_specs = [
            ("Kp", "PLANETARY KP INDEX", "bar", CYAN),
            ("Dst_nT", "EQUATORIAL DST INDEX (NT)", "line", RED),
            ("Ap_nT", "PLANETARY AP INDEX (NT)", "bar", GREEN),
        ]
        present_geo = [s for s in geo_specs if s[0] in df_weath.columns]
        if not present_geo:
            st.warning("Missing geomagnetic columns: Kp, Dst_nT, Ap_nT.")
        else:
            fig_geo = make_subplots(
                rows=len(present_geo), cols=1, shared_xaxes=True, vertical_spacing=0.06,
                subplot_titles=tuple(s[1] for s in present_geo)
            )
            for idx_row, (col_name, _, kind_plot, color_hex) in enumerate(present_geo, start=1):
                if kind_plot == "bar":
                    fig_geo.add_trace(go.Bar(
                        x=df_weath["date"], y=df_weath[col_name],
                        marker_color=color_hex, name=col_name,
                    ), row=idx_row, col=1)
                else:
                    fig_geo.add_trace(go.Scatter(
                        x=df_weath["date"], y=df_weath[col_name],
                        mode="lines", line=dict(color=color_hex, width=1.4), name=col_name,
                    ), row=idx_row, col=1)
                if col_name == "Dst_nT":
                    fig_geo.add_hline(
                        y=-50, line_dash="dash", line_color=AMBER, row=idx_row, col=1,
                        annotation_text="Moderate Storm Threshold (-50 nT)", annotation_font_color=AMBER,
                    )
            fig_geo.update_layout(**CHART_LAYOUT, height=max(280, 175 * len(present_geo)), showlegend=False)
            st.plotly_chart(fig_geo, width="stretch")

    with tab_plasma:
        plasma_specs = [
            ("F10_7_sfu", "SOLAR FLUX INDEX F10.7 (SFU)", AMBER),
            ("solar_wind_speed_km_s", "SOLAR WIND BULK VELOCITY (KM/S)", BLUE),
        ]
        present_plasma = [s for s in plasma_specs if s[0] in df_weath.columns]
        if not present_plasma:
            st.warning("Missing solar flux / plasma columns: F10_7_sfu, solar_wind_speed_km_s.")
        else:
            fig_plasma = make_subplots(
                rows=len(present_plasma), cols=1, shared_xaxes=True, vertical_spacing=0.08,
                subplot_titles=tuple(s[1] for s in present_plasma)
            )
            for idx_row, (col_name, _, color_hex) in enumerate(present_plasma, start=1):
                fig_plasma.add_trace(go.Scatter(
                    x=df_weath["date"], y=df_weath[col_name],
                    mode="lines", line=dict(color=color_hex, width=1.5), name=col_name,
                ), row=idx_row, col=1)
            fig_plasma.update_layout(**CHART_LAYOUT, height=max(260, 210 * len(present_plasma)), showlegend=False)
            st.plotly_chart(fig_plasma, width="stretch")

    with tab_imf:
        imf_specs = [
            ("scalar_B_nT", "IMF SCALAR MAGNITUDE B (NT)", CYAN),
            ("Bz_GSM_nT", "IMF BZ COMPONENT GSM COORDINATES (NT)", PURPLE),
        ]
        present_imf = [s for s in imf_specs if s[0] in df_weath.columns]
        if not present_imf:
            st.warning("Missing IMF columns: scalar_B_nT, Bz_GSM_nT.")
        else:
            fig_imf = make_subplots(
                rows=len(present_imf), cols=1, shared_xaxes=True, vertical_spacing=0.08,
                subplot_titles=tuple(s[1] for s in present_imf)
            )
            for idx_row, (col_name, _, color_hex) in enumerate(present_imf, start=1):
                fig_imf.add_trace(go.Scatter(
                    x=df_weath["date"], y=df_weath[col_name],
                    mode="lines", line=dict(color=color_hex, width=1.4), name=col_name,
                ), row=idx_row, col=1)
                if col_name == "Bz_GSM_nT":
                    fig_imf.add_hline(y=0.0, line_dash="dash", line_color=SLATE, row=idx_row, col=1)
            fig_imf.update_layout(**CHART_LAYOUT, height=max(260, 210 * len(present_imf)), showlegend=False)
            st.plotly_chart(fig_imf, width="stretch")


# ===========================================================================
# MODULE 6: TOPOCENTRIC GROUND PASSES (FULLY DYNAMIC & PERSISTENT)
# ===========================================================================
elif page == "Topocentric Ground Passes":
    (get_current_tle, build_satellite, propagate_position,
     compute_orbit_track, calculate_visibility_passes,
     compute_elevation_profile, GROUND_STATIONS) = get_orbit_engine_imports()

    tle_result, tle_source = get_current_tle()
    is_live = "Live" in tle_source or "CelesTrak" in tle_source

    if not tle_result:
        render_header(status_text="OFFLINE", is_live=False)
        st.error("Ephemeris feed offline.")
        st.stop()

    name, line1, line2 = tle_result
    sat = build_satellite(name, line1, line2)
    dyn_elem = compute_dynamic_elements(sat)
    render_header(status_text=escape(tle_source), is_live=is_live, dyn_elem=dyn_elem)

    st.markdown("""
    <div class="alert-banner alert-info">
        <b>TOPOCENTRIC LINE-OF-SIGHT GEOMETRY:</b> Pass predictions determine geometric line-of-sight elevation and azimuth 
        from the specified topocentric station location. Operational communications require link budget closure, 
        antenna pointing limits, and local terrain clearance.
    </div>
    """, unsafe_allow_html=True)

    # Station Selection Configuration (Supports Presets + Custom Geodetic Coordinates)
    col_st1, col_st2, col_st3 = st.columns([1.2, 1, 1])
    with col_st1:
        station_choices = list(GROUND_STATIONS.keys()) + ["Custom Coordinate Definition..."]
        station_sel = st.selectbox("TRACKING STATION SELECTION", station_choices, index=0)

    with col_st2:
        min_elev = st.slider("MINIMUM HORIZON ELEVATION (&deg;)", min_value=5.0, max_value=30.0, value=10.0, step=1.0)
    with col_st3:
        pass_horizon_h = st.slider("LOOKAHEAD HORIZON (HOURS)", min_value=6, max_value=72, value=24, step=6)

    # Handle Custom vs Preset Station Data
    if station_sel == "Custom Coordinate Definition...":
        c_cust1, c_cust2, c_cust3, c_cust4 = st.columns(4)
        with c_cust1:
            cust_name = escape(st.text_input("STATION DESIGNATION", value="Custom Station Alpha"))
        with c_cust2:
            cust_lat = st.number_input("GEODETIC LATITUDE (DEG N)", min_value=-90.0, max_value=90.0, value=12.9716, format="%.4f")
        with c_cust3:
            cust_lon = st.number_input("GEODETIC LONGITUDE (DEG E)", min_value=-180.0, max_value=180.0, value=77.5946, format="%.4f")
        with c_cust4:
            cust_elev = st.number_input("WGS-84 ELLIPSOIDAL HEIGHT (M)", min_value=-500.0, max_value=8848.0, value=920.0, step=10.0)

        active_station_payload = {
            "name": cust_name,
            "lat": cust_lat,
            "lon": cust_lon,
            "elevation_m": cust_elev,
            "description": f"{cust_name} ({cust_lat:.4f}&deg; N, {cust_lon:.4f}&deg; E, {cust_elev}m)",
        }
    else:
        active_station_payload = dict(GROUND_STATIONS[station_sel])
        active_station_payload["name"] = station_sel

    st.markdown(f"""
    <div style="font-family:'JetBrains Mono',monospace; font-size:0.75rem; color:#94a3b8; margin-bottom:12px;">
        STATION PARAMS: <span style="color:#f8fafc">{active_station_payload['description']}</span> &bull; 
        COORD: <span style="color:#38bdf8">{active_station_payload['lat']:.4f}&deg; N, {active_station_payload['lon']:.4f}&deg; E</span> &bull; 
        HEIGHT: <span style="color:#f8fafc">{active_station_payload['elevation_m']} m (WGS-84)</span>
    </div>
    """, unsafe_allow_html=True)

    # Initialize session state for pass persistence across interactions
    if "passes_df" not in st.session_state:
        st.session_state["passes_df"] = None
    if "passes_station" not in st.session_state:
        st.session_state["passes_station"] = None

    pass_key=(tuple(active_station_payload.items()),min_elev,pass_horizon_h,line1,line2)
    if st.session_state.get('ow_pass_key')!=pass_key:
        st.session_state["passes_df"]=None
        st.session_state['ow_pass_key']=pass_key
    pass_start=checked_time(sat)
    st.session_state["last_orbit_calc_utc"] = datetime.now(timezone.utc)
    _orbit_snapshot_slot.caption(
        f"Orbit snapshot computed at {st.session_state['last_orbit_calc_utc']:%Y-%m-%d %H:%M:%S} UTC (Refresh to recompute)"
    )
    if st.button("EXECUTE VISIBILITY PASS CALCULATION"):
        with st.spinner("Propagating SGP4 topocentric line-of-sight vectors..."):
            now_utc = pass_start
            calc_df = calculate_visibility_passes(
                sat,
                station=active_station_payload,
                start_dt=now_utc,
                duration_hours=pass_horizon_h,
                min_elevation_deg=min_elev,
                time_step_seconds=10,
            )
            st.session_state["passes_df"] = calc_df
            st.session_state["passes_station"] = active_station_payload

    passes_df = st.session_state["passes_df"]
    station_cached = st.session_state.get("passes_station", active_station_payload)

    if passes_df is not None:
        if len(passes_df) == 0:
            st.markdown(f"""
            <div class="alert-banner alert-warn">
                No passes exceed the {min_elev}&deg; elevation horizon mask for {station_cached['name']} in the next {pass_horizon_h} hours.
            </div>
            """, unsafe_allow_html=True)
        else:
            st.markdown(f"""
            <div class="alert-banner alert-success">
                Calculated {len(passes_df)} geometric visibility passes above {min_elev}&deg; elevation for {station_cached['name']}.
            </div>
            """, unsafe_allow_html=True)

            # Pass Table with Explicit Clipped-Window Labels
            from src.orbit_engine import format_visibility_passes_display

            if "window_clipped" in passes_df.columns:
                n_clipped = int(passes_df["window_clipped"].astype(bool).sum())
                if n_clipped > 0:
                    st.warning(f"{n_clipped} pass(es) intersect the start or end of the search window and may be incomplete.")
            st.dataframe(format_visibility_passes_display(passes_df), width="stretch")

            # Dynamic Pass Inspector: Allow selecting ANY discovered pass for curve & polar plot
            st.markdown("---")
            pass_labels = [
                (
                    f"Pass {i+1}: "
                    f"{'Start (clipped)' if bool(p.get('rise_clipped', False)) else 'AOS'} {p['rise_time_utc'].strftime('%H:%M:%S UTC')} | "
                    f"Peak {p['max_elevation_deg']:.1f}° | Dur {p['duration_min']:.1f}m"
                    + (" [CLIPPED]" if bool(p.get("window_clipped", False)) else "")
                )
                for i, p in passes_df.iterrows()
            ]
            selected_pass_idx = st.selectbox("SELECT PASS TO INSPECT SKYTRACK & ELEVATION", range(len(passes_df)), format_func=lambda i: pass_labels[i])
            chosen_pass = passes_df.iloc[selected_pass_idx]

            col_prof1, col_prof2 = st.columns([1.5, 1])

            with col_prof1:
                st.markdown(f"### Elevation Angle Curve • Peak {chosen_pass['max_elevation_deg']:.1f}° ({chosen_pass['duration_min']:.1f} min)")
                profile_df = compute_elevation_profile(
                    sat, station_cached,
                    chosen_pass["rise_time_utc"], chosen_pass["set_time_utc"],
                )

                fig_curve = go.Figure()
                fig_curve.add_trace(go.Scatter(
                    x=profile_df["time_utc"], y=profile_df["elevation_deg"],
                    mode="lines", fill="tozeroy",
                    line=dict(color=CYAN, width=2.2),
                    fillcolor="rgba(56, 189, 248, 0.12)",
                    name="Elevation",
                ))
                fig_curve.add_hline(
                    y=min_elev, line_dash="dash", line_color=AMBER,
                    annotation_text=f"Horizon Mask ({min_elev}&deg;)", annotation_font_color=AMBER
                )
                fig_curve.update_layout(
                    **CHART_LAYOUT, height=300,
                    xaxis_title="UTC Time", yaxis_title="Elevation Angle (&deg;)",
                    yaxis_range=[-5, 92],
                )
                st.plotly_chart(fig_curve, width="stretch")

            with col_prof2:
                st.markdown("### Topocentric Polar Skytrack")
                vis = profile_df[profile_df["elevation_deg"] >= 0].copy()
                fig_polar = go.Figure(go.Scatterpolar(
                    r=90.0 - vis["elevation_deg"],
                    theta=vis["azimuth_deg"],
                    mode="lines+markers",
                    marker=dict(size=3, color=CYAN),
                    line=dict(color=CYAN, width=2.0),
                    name="Trajectory",
                ))
                fig_polar.add_trace(go.Scatterpolar(
                    r=[90.0 - chosen_pass["max_elevation_deg"]],
                    theta=[chosen_pass["az_at_max_deg"]],
                    mode="markers",
                    marker=dict(size=10, color=RED, symbol="circle"),
                    name="Peak Zenith",
                ))
                fig_polar.update_layout(
                    polar=dict(
                        bgcolor="#0b111e",
                        radialaxis=dict(
                            tickvals=[0, 30, 60, 90],
                            ticktext=["90&deg;", "60&deg;", "30&deg;", "0&deg;"],
                            gridcolor="#162238",
                            linecolor="#1e293b",
                        ),
                        angularaxis=dict(
                            tickmode="array",
                            tickvals=[0, 90, 180, 270],
                            ticktext=["N", "E", "S", "W"],
                            gridcolor="#162238",
                            direction="clockwise",
                            rotation=90,
                        ),
                    ),
                    paper_bgcolor="#070b13",
                    font=dict(family="JetBrains Mono", size=9, color="#94a3b8"),
                    height=300,
                    margin=dict(l=20, r=20, t=20, b=20),
                    showlegend=False,
                )
                st.plotly_chart(fig_polar, width="stretch")


# ===========================================================================
# MODULE 7: HISTORICAL TLE & ORBITAL DATA EXPLORER
# ===========================================================================
elif page == "Historical TLE & Orbital Data Explorer":
    render_header(status_text="DATA CATALOG", is_live=False)

    tab_o, tab_w, tab_c, tab_a = st.tabs([
        "ORBITAL TLE EPHEMERIS",
        "SPACE WEATHER DAILY",
        "UNIFIED COMBINED DATASET",
        "ANOMALY CANDIDATE CATALOG",
    ])

    with tab_o:
        df = load_historical_orbit()
        if df is not None:
            st.markdown(f"**Records:** {len(df):,} &bull; **Span:** {df['timestamp'].min().strftime('%Y-%m-%d')} to {df['timestamp'].max().strftime('%Y-%m-%d')}")
            st.dataframe(df, width="stretch", height=420)
            st.download_button(
                "EXPORT ORBITAL EPHEMERIS CSV",
                df.to_csv(index=False).encode(),
                "iss_historical_orbit.csv",
                "text/csv"
            )

    with tab_w:
        df = load_space_weather()
        if df is not None:
            st.markdown(f"**Records:** {len(df):,} &bull; **Span:** {df['date'].min().strftime('%Y-%m-%d')} to {df['date'].max().strftime('%Y-%m-%d')}")
            st.dataframe(df, width="stretch", height=420)
            st.download_button(
                "EXPORT SPACE WEATHER CSV",
                df.to_csv(index=False).encode(),
                "space_weather_daily.csv",
                "text/csv"
            )

    with tab_c:
        df = load_combined_dataset()
        if df is not None:
            st.markdown(f"**Records:** {len(df):,} &bull; **Time Alignment:** UTC Calendar Date Joined Left")
            st.dataframe(df, width="stretch", height=420)
            st.download_button(
                "EXPORT UNIFIED DATASET CSV",
                df.to_csv(index=False).encode(),
                "iss_combined_dataset.csv",
                "text/csv"
            )

    with tab_a:
        df = load_anomaly_candidates()
        if df is not None:
            st.markdown(f"**Filtered Candidates:** {len(df)} records &bull; Unsupervised Outliers")
            st.dataframe(df, width="stretch", height=420)
            st.download_button(
                "EXPORT ANOMALY CANDIDATES CSV",
                df.to_csv(index=False).encode(),
                "iss_orbital_candidates.csv",
                "text/csv"
            )


# ===========================================================================
# MODULE 8: MISSION & DATA ARCHITECTURE
# ===========================================================================
elif page == "Mission & Data Architecture":
    render_header(status_text="SYSTEM SPECIFICATION", is_live=False)
    df_orbit_arch = load_historical_orbit()
    meta_arch = get_model_metadata() or {}
    n_arch_epochs = len(df_orbit_arch) if df_orbit_arch is not None else 0
    n_arch_scored = int(meta_arch.get("n_total_scored", 0))
    n_arch_train = int(meta_arch.get("n_training_records", 0))
    n_arch_hold = int(meta_arch.get("n_holdout_records", 0))
    n_arch_feat = len(meta_arch.get("feature_names", []))

    from src.console import active_run_dir

    _arch_run_dir = active_run_dir()
    _arch_results_path = _arch_run_dir / "results.json"
    _arch_results = json.loads(_arch_results_path.read_text(encoding="utf-8")) if _arch_results_path.is_file() else {}
    _arch_mod = _arch_results.get("models", {}).get("modern", {})
    _arch_mod_rows = sum(v.get("rows", 0) for v in _arch_mod.values()) if _arch_mod else 0
    _arch_pairs = _arch_results.get("pass_test", {}).get("both_branches", 0)

    st.markdown("### System Architecture & Dual-Pipeline Flow")
    st.markdown(f"""
    ```text
    +----------------------------------------------------------------------------------------------+
    |                              TRACK A — LEGACY 1998-99 PIPELINE                               |
    +----------------------------------------------------------------------------------------------+
      Space-Track GP TLEs (1998-99) + NASA OMNI2 Daily (same-day context)
        -> src/orbit_engine.py + src/space_weather.py + src/data_pipeline.py
        -> {n_arch_epochs} epochs -> {n_arch_scored} scored ({n_arch_train} train / {n_arch_hold} holdout)
        -> {n_arch_feat} pinned baseline features (StandardScaler + IsolationForest, {meta_arch.get('n_estimators', 200)} trees, {int(meta_arch.get('contamination', 0.05)*100)}%)
        -> Isolated raw rebuilds: bootstrap.py --rebuild-legacy --out runs/<id> --mode baseline|experimental

    +----------------------------------------------------------------------------------------------+
    |                        TRACK B — MODERN ORBIT WITNESS (2024-26)                              |
    +----------------------------------------------------------------------------------------------+
      IAU CPS SatChecker (2024-26, collection timestamps) + NASA SPDF OMNI2 hourly->daily (prev day)
        -> scripts/prepare_snapshot.py -> data/witness/ (SHA-256 verified by src/witness.py)
        -> src/geometry.py (SGP4 TEME -> GMST82/UT1 -> WGS-84 ENU; step=10 s + Brent peak refinement)
             |
             +--> Change Review & Stress Lab (src/witness.py: IF + independent period-step rule)
             +--> Pass Replay & Timing Bands (src/replay.py: {_arch_mod_rows:,} modern rows, {_arch_pairs:,} 2026 pairs)
             +--> Causal As-Of Height Backtest (src/weather_model.py: known <= cutoff, D-1 weather lag)
             +--> Observation Planner & Two-Camera Lab (src/observation.py: DE421 lighting, ray geometry)
             +--> Operational Position Check (src/witness.py: excludes reversed/late starts)
        -> benchmark.py --out runs/<id> -> verified evidence/ (run: {_arch_results.get('run_id', _arch_run_dir.name)})
        -> build_demo.py -> OrbitWitness-Demo.html (offline interactive casebook)
    ```
    """)

    st.markdown("### Autonomous Architecture & Cloud Disambiguation")
    st.markdown("""
    - **No Database / File-Based Storage:** The system is engineered as an entirely self-contained aerospace analytics platform utilizing local file-based storage (`data/processed/`, `data/witness/`, `models/`). It computes all flight dynamics, topocentric horizon geometry, and ML anomaly predictions locally. It does **not** connect to Snowflake, BigQuery, Supabase, or external SQL databases.
    - **Local Process Execution:** All TLE parsing, SGP4 orbital propagation, and Scikit-learn inferences execute locally on the host Python process with zero database daemon overhead.
    - **Disabled Usage Telemetry:** Streamlit telemetry collection is disabled (`gatherUsageStats = false`) to ensure zero unapproved outbound analytics calls.
    """)

    st.markdown("### Authoritative Data Sources & Provenance")
    st.markdown("""
    - **CelesTrak:** Primary source for current NORAD Two-Line Element (TLE) and General Perturbations (GP) ephemeris (`https://celestrak.org`).
    - **IAU CPS SatChecker (2024–2026 Modern Suite):** Archived historical ISS GP solutions with SatChecker collection timestamps powering the Orbit Witness replay, timing-band, and causal height-backtest modules (`data/witness/`).
    - **Space-Track.org:** Department of Defense 18th Space Defense Squadron historical satellite catalog archive (1998–1999 early assembly).
    - **NASA OMNIWeb SPDF:** Multi-source space weather composite comprising:
      - *Sun-Earth L1 Spacecraft (ACE, Wind):* In situ solar wind bulk velocity, IMF magnitude |B|, Bz (GSM), proton density, and flow pressure time-shifted to the Earth's bow shock nose.
      - *Ground Geomagnetic Observatories:* Planetary Kp/Ap calculated by GFZ Potsdam from 13 sub-auroral ground magnetometer stations; Dst ring-current index calculated by Kyoto University from 4 near-equatorial magnetic observatories.
      - *Ground Solar Radio Telescope:* F10.7 solar radio flux index measured at 2800 MHz by the Penticton DRAO radio observatory in British Columbia, Canada.
    - **Skyfield & SGP4:** Algorithmic implementation by Brandon Rhodes, complying with AIAA 2006-6753 Spacetrack Report No. 3 (Hoots & Roehrich / Vallado et al.).
    """)

    st.markdown("### Operational Limitations & Guidelines")
    st.markdown(f"""
    1. **TLE Fidelity:** TLEs represent mean orbital elements averaged over secular perturbations. Agreement varies with orbit age, fit quality and manoeuvres. No fixed error guarantee is available.
    2. **Ground Station Pass Predictions:** Pass computations represent strict geometric line-of-sight. Multipath propagation, RF atmospheric refraction, local horizon mask obstruction, and transmitter link margins must be independently evaluated for communications closure.
    3. **Space Weather Context:** Daily averages provide historical context. The lag comparison does not prove causation.
    4. **Statistical Anomaly Candidates:** Flagged records in TLE-derived data represent mathematical outliers in orbital feature space (e.g. reboost burns, attitude changes, or tracking cadence gaps) and must never be interpreted as confirmed onboard spacecraft failures or hardware damage.
    5. **Epoch Count Alignment:** {n_arch_epochs} retained historical epochs yield {n_arch_scored} valid feature records because the initial boundary epoch has no preceding state for rate calculation (&Delta;h/&Delta;t). Chronological 80/20 partitioning produces {n_arch_train} training records and {n_arch_hold} holdout validation records ({n_arch_train} + {n_arch_hold} = {n_arch_scored}).
    """)

    # Project Attribution & Research Credits
    st.markdown("""
    <div style="background: #0d1424; border: 1px solid #1e293b; border-left: 3px solid #38bdf8; border-radius: 4px; padding: 20px 24px; margin-top: 2rem;">
        <div style="font-family: 'JetBrains Mono', monospace; font-size: 0.68rem; color: #64748b; letter-spacing: 1.5px; text-transform: uppercase; margin-bottom: 6px;">PROJECT ATTRIBUTION & RESEARCH CREDITS</div>
        <div style="font-size: 1.15rem; font-weight: 700; color: #f8fafc; letter-spacing: 0.5px;">System Developers & Orbital Mechanics Architects: <span style="color: #38bdf8;">Revaa M &bull; Rishitha R &bull; Harini S</span></div>
        <div style="font-size: 0.8rem; color: #94a3b8; margin-top: 6px; line-height: 1.6;">
            Full system engineering, SGP4 orbital propagation, data validation pipelines for NASA OMNI2 space weather, Isolation Forest unsupervised machine learning modeling, topocentric geometric pass prediction algorithms, and telemetry mission-control UI/UX design.
        </div>
    </div>
    """, unsafe_allow_html=True)
