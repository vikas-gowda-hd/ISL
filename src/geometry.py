"""SGP4 pass geometry. Inputs are UTC Unix seconds, geodetic degrees and metres."""

import calendar
from dataclasses import dataclass
from datetime import datetime, timezone
from functools import lru_cache
from importlib.resources import files

import numpy as np
from scipy.optimize import minimize_scalar
from sgp4.api import Satrec, SGP4_ERRORS
from sgp4.io import verify_checksum
from skyfield.api import load, load_file, wgs84, EarthSatellite
from skyfield.sgp4lib import theta_GMST1982

TS = load.timescale(builtin=True)
DAY = 86400.0
JD0 = 2440587.5
BENGALURU = (12.9716, 77.5946, 920.0)
SITES = {
    "Bengaluru": BENGALURU,
    "Houston": (29.5597, -95.089, 19.0),
    "Korolyov": (55.7522, 37.6156, 156.0),
}


def parse(a, b):
    if (
        not isinstance(a, str)
        or not isinstance(b, str)
        or len(a) != 69
        or len(b) != 69
        or not a.startswith("1 25544U")
        or not b.startswith("2 25544 ")
        or not (a[-1] + b[-1]).isdigit()
    ):
        raise ValueError("Expected two 69-character ISS lines with checksums.")
    verify_checksum(a, b)
    try:
        yy = int(a[18:20])
        doy = float(a[20:32])
    except ValueError as exc:
        raise ValueError("Invalid TLE epoch year or day-of-year.") from exc
    year = 2000 + yy if yy < 57 else 1900 + yy
    max_doy = 367.0 if calendar.isleap(year) else 366.0
    if not np.isfinite(doy) or not (1.0 <= doy < max_doy):
        raise ValueError(
            f"TLE epoch day-of-year {doy} out of valid range [1, {int(max_doy)}) for {year}."
        )
    sat = Satrec.twoline2rv(a, b)
    if sat.error != 0:
        raise ValueError(SGP4_ERRORS.get(int(sat.error), f"SGP4 parse error {sat.error}"))
    if not (
        sat.satnum == 25544
        and 13 < sat.no_kozai * 1440 / (2 * np.pi) < 18
        and 0 <= sat.ecco < 0.1
        and 0 < sat.inclo < np.pi
        and np.isfinite(sat.bstar)
    ):
        raise ValueError("Invalid ISS orbit parameters.")
    return sat


def epoch(sat):
    return ((sat.jdsatepoch - JD0) + sat.jdsatepochF) * DAY


def utc(t):
    return datetime.fromtimestamp(float(t), timezone.utc)


def teme(sat, seconds):
    seconds = np.atleast_1d(np.asarray(seconds, dtype=float))
    if seconds.ndim != 1 or not seconds.size or not np.isfinite(seconds).all():
        raise ValueError("Expected a finite time vector")
    day, sec = np.divmod(seconds, DAY)
    err, r, v = sat.sgp4_array(day + JD0, sec / DAY)
    if err.any():
        raise ValueError(SGP4_ERRORS.get(int(err[err != 0][0]), "Propagation failed"))
    if not np.isfinite(r).all():
        raise ValueError("Non-finite SGP4 position")
    return r


@lru_cache(maxsize=512)
def site_frame(site):
    lat, lon, m = site
    if not (-90 <= lat <= 90 and -180 <= lon <= 180 and -500 <= m <= 10000):
        raise ValueError("Check latitude, longitude and height.")
    pos = wgs84.latlon(lat, lon, elevation_m=m).itrs_xyz.km
    phi, lam = np.radians([lat, lon])
    c, s = np.cos(phi), np.sin(phi)
    u, v = np.cos(lam), np.sin(lam)
    return pos, np.array([[-v, u, 0], [-s * u, -s * v, c], [c * u, c * v, s]])


@lru_cache(maxsize=4096)
def dut1(day):
    return TS.from_datetime(utc(day * DAY)).dut1


def ecef(sat, seconds):
    t = np.atleast_1d(np.asarray(seconds, dtype=float))
    r = teme(sat, t)
    if np.ptp(t) > 7 * DAY:
        raise ValueError("Use a maximum seven-day Earth rotation span.")
    day, sec = np.divmod(t, DAY)
    days = np.arange(int(day.min()), int(day.max()) + 2)
    offset = np.interp(t, days * DAY, [dut1(int(d)) for d in days])
    angle = theta_GMST1982(day + JD0, (sec + offset) / DAY)[0]
    c, s = np.cos(angle), np.sin(angle)
    x, y, z = r.T
    return np.stack([c * x + s * y, -s * x + c * y, z], axis=1)


def look(sat, times, site=BENGALURU):
    origin, basis = site_frame(tuple(site))
    vec = (ecef(sat, times) - origin) @ basis.T
    east, north, up = vec.T
    horiz = np.hypot(east, north)
    return (
        np.degrees(np.arctan2(up, horiz)),
        np.degrees(np.arctan2(east, north)) % 360,
        np.hypot(horiz, up),
    )


@dataclass(frozen=True)
class Pass:
    rise: float
    peak: float
    end: float
    elevation: float


def _refine_peak(sat, lo, hi, site):
    """Uniform bounded Brent refinement around coarse bracket over relative offset dt."""
    sub = np.linspace(lo, hi, 21)
    alts = look(sat, sub, site)[0]
    k = int(np.argmax(alts))
    b_lo = float(sub[max(0, k - 1)])
    b_hi = float(sub[min(len(sub) - 1, k + 1)])
    center = float(sub[k])
    if b_hi <= b_lo:
        return center, float(alts[k])
    # Parameterize over relative offset dt so Unix epoch scale (~1.7e9) never stops Brent early.
    res = minimize_scalar(
        lambda dt: -float(look(sat, center + dt, site)[0][0]),
        bounds=(b_lo - center, b_hi - center),
        method="bounded",
        options={"xatol": 1e-4},
    )
    t_peak = center + float(res.x)
    return t_peak, float(-res.fun)


def passes(sat, start, stop, site=BENGALURU, mask=10.0, step=10.0):
    """Return complete crossings only. Coarse scan, uniform peak refinement, and bisection."""
    if not (0 <= mask < 90 and 0.5 <= step <= 60 and 0 < stop - start <= DAY * 4):
        raise ValueError("Invalid horizon, time step or search duration")
    grid = np.linspace(start, stop, int(np.ceil((stop - start) / step)) + 1)
    alt = look(sat, grid, site)[0]
    ids = (
        np.where(
            (alt[1:-1] >= alt[:-2]) & (alt[1:-1] > alt[2:]) & (alt[1:-1] >= mask - 1)
        )[0]
        + 1
    )
    if not len(ids):
        return []
    refined = [
        _refine_peak(sat, float(grid[i - 1]), float(grid[i + 1]), site) for i in ids
    ]
    peak = np.array([r[0] for r in refined], dtype=float)
    heights = np.array([r[1] for r in refined], dtype=float)
    valid = heights > mask
    peak, heights = peak[valid], heights[valid]
    if not len(peak):
        return []
    inside = np.tile(peak, 2)
    outside = np.r_[np.maximum(start, peak - 900), np.minimum(stop, peak + 900)]
    below = look(sat, outside, site)[0] < mask
    complete = below[: len(peak)] & below[len(peak) :]
    for _ in range(18):
        mid = (inside + outside) / 2
        above = look(sat, mid, site)[0] >= mask
        inside[above] = mid[above]
        outside[~above] = mid[~above]
    rise, end = np.split((inside + outside) / 2, 2)
    return [
        Pass(*map(float, r))
        for r, ok in zip(zip(rise, peak, end, heights), complete)
        if ok
    ]


def match(seq, t, tolerance=900):
    p = min(seq, key=lambda p: abs(p.peak - t), default=None)
    return p if p and abs(p.peak - t) <= tolerance else None


def overlap(pred, ref, window):
    """Seconds shared by the planned camera slot around pred.peak and reference pass."""
    if window <= 0:
        raise ValueError("Window must be positive")
    if pred is None or ref is None:
        return None
    return max(
        0.0,
        min(pred.peak + window / 2, ref.end) - max(pred.peak - window / 2, ref.rise),
    )


@lru_cache(maxsize=1)
def sun_data():
    return load_file(str(files("skyfield_data").joinpath("data", "de421.bsp")))


def lighting(sat, times, site):
    eph = sun_data()
    t = TS.from_datetimes([utc(x) for x in times])
    ground = wgs84.latlon(site[0], site[1], elevation_m=site[2])
    sun_alt = (
        (eph["earth"] + ground).at(t).observe(eph["sun"]).apparent().altaz()[0].degrees
    )
    illuminated = EarthSatellite.from_satrec(sat, TS).at(t).is_sunlit(eph)
    return sun_alt, illuminated


def sightline(az, el):
    if not (np.isfinite(az) and np.isfinite(el) and 0 <= az <= 360 and -90 <= el <= 90):
        raise ValueError("Check bearing and elevation")
    a, e = np.radians([az, el])
    return np.array([np.sin(a) * np.cos(e), np.cos(a) * np.cos(e), np.sin(e)])


def triangulate(site_a, site_b, ray_a, ray_b):
    """Closest approach of two forward sightlines, in the same Earth-fixed frame."""
    p, B = site_frame(tuple(site_a))
    q, C = site_frame(tuple(site_b))
    u = B.T @ sightline(*ray_a)
    v = C.T @ sightline(*ray_b)
    angle = np.degrees(np.arccos(np.clip(u @ v, -1, 1)))
    if min(angle, 180 - angle) < 1 or np.linalg.norm(p - q) < 1:
        raise ValueError("Insufficient baseline or sightline separation below 1°")
    s, t = np.linalg.lstsq(np.stack([u, -v], axis=1), q - p, rcond=None)[0]
    if min(s, t) <= 0:
        raise ValueError("The intersection lies behind a camera.")
    x, y = p + s * u, q + t * v
    point = (x + y) / 2
    h = np.hypot(*point[:2])
    # Ellipsoid geodetic height via Bowring latitude.
    a = 6378.137
    b = a * (1 - 1 / 298.257223563)
    t = np.arctan2(point[2] * a, h * b)
    lat = np.arctan2(
        point[2] + (a * a / b - b) * np.sin(t) ** 3,
        h - (a - b * b / a) * np.cos(t) ** 3,
    )
    height = (
        h * np.cos(lat)
        + point[2] * np.sin(lat)
        - np.hypot(a * np.cos(lat), b * np.sin(lat))
    )
    return point, float(height), float(np.linalg.norm(x - y)), float(angle)
