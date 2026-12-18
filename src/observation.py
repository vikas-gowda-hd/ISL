"""Observer planning tools. Sky masks start at true north, then every 45° clockwise."""

import numpy as np
import pandas as pd
from PIL import Image
from src.geometry import look, lighting, triangulate, utc


def mask_at(angles, heights):
    h = np.asarray(heights, float)
    if h.shape != (8,) or not np.isfinite(h).all() or (h < 0).any() or (h > 90).any():
        raise ValueError("Supply eight horizon angles from 0 to 90 degrees.")
    return np.interp(angles, np.arange(8) * 45, h, period=360)


def panorama_mask(file):
    """Draft only. Assume a north-left level full sphere, and bright/open sky above."""
    with Image.open(file) as image:
        w, h = image.size
        if w != 2 * h or w < 360 or w * h > 24000000:
            raise ValueError(
                "Use a 2:1 equirectangular panorama, 360 px wide to 24 MP."
            )
        pixels = np.asarray(image.convert("RGB").resize((720, 360)), float)[:180]
    # Estimate the local sky colour from the zenith and require a sustained change.
    ref = np.median(pixels[:16], axis=0)
    diff = np.linalg.norm(pixels - ref, axis=2) > 65
    hits = diff[:-2] & diff[1:-1] & diff[2:]
    degrees = np.where(hits.any(axis=0), (180 - np.argmax(hits, axis=0)) / 2, 0)
    return [
        int(np.round(np.median(degrees[np.arange(i - 5, i + 6) % 720])))
        for i in range(0, 720, 90)
    ]


def runs(condition):
    edges = np.diff(np.r_[0, np.asarray(condition, dtype=int), 0])
    return list(zip(np.flatnonzero(edges == 1), np.flatnonzero(edges == -1)))


def rank(sat, peak, locations, mask=10, optical=False, cloud_limit=60):
    times = np.arange(np.floor(peak) - 900, np.floor(peak) + 901)
    rows = []
    lines = {}
    for name, site, h, cloud in locations:
        if not name or name in lines:
            raise ValueError("Use a unique label for each point.")
        alt, az, _ = look(sat, times, site)
        obstruction = np.maximum(mask_at(az, h), mask)
        ok = alt >= obstruction
        if optical:
            sun, lit = lighting(sat, times, site)
            ok &= (sun <= -6) & lit
            if cloud is not None and cloud > cloud_limit:
                ok[:] = False
        intervals = runs(ok)
        a, b = max(intervals, key=lambda x: x[1] - x[0], default=(0, 0))
        rows.append(
            dict(
                site=name,
                total_s=int(ok.sum()),
                longest_s=int(b - a),
                start_utc=utc(times[a]).isoformat() if b > a else "—",
                cloud_pct=cloud,
            )
        )
        lines[name] = (times, alt, obstruction, ok)
    return pd.DataFrame(rows).sort_values(
        ["longest_s", "total_s"], ascending=False
    ), lines


def triangulation_trial(sat, time, a, b, sigma, skew, n=300):
    """Simulate two-camera ray triangulation.

    The returned central height ``h`` (plus ``gap`` and ``angle``) is computed
    from the unperturbed sightlines at observer B offset ``skew`` seconds.
    The returned ``heights`` array contains only valid Monte Carlo draws under
    Gaussian angular noise ``sigma`` (invalid behind-camera or low-angle draws
    are dropped, so ``len(heights)`` may be less than ``n``).
    """
    if not 0 <= sigma <= 10 or not -60 <= skew <= 60 or not 1 <= n <= 10000:
        raise ValueError("Invalid simulation parameters.")

    def ray(site, t):
        alt, az, _ = look(sat, [t], site)
        if alt[0] <= 0:
            raise ValueError("Both observers need the ISS above the horizon.")
        return np.array([az[0], alt[0]])

    ra, rb = ray(a, time), ray(b, time + skew)
    xyz, h, gap, angle = triangulate(a, b, ra, rb)
    noise = np.random.default_rng(42).normal(0, sigma, (n, 4))
    heights = []
    for r in noise:
        u, v = ra + r[:2], rb + r[2:]
        u[0] %= 360
        v[0] %= 360
        try:
            heights.append(triangulate(a, b, u, v)[1])
        except ValueError:
            continue
    if not heights:
        raise ValueError("No usable trials under these settings")
    return h, gap, angle, np.array(heights), ra, rb
