#!/usr/bin/env python3
"""Fit Lumina's light (az, el) to the reference's measured hotspot (#40).

The reference hotspot is measured by tools/survey_dial.py at a stable
screen angle ~57 deg (y up) and rr ~0.63 across every capture. This sweeps
Lumina's own renderer to find the (azimuth, elevation) that reproduces that
geometry, so colour comparisons can run under a matched light instead of an
assumed one.

    python3 tools/fit_light_geometry.py
"""
import math
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                "..", "src", "Lumina"))
from color_engine import ColorEngine

SIZE = 200
lum = lambda p: 0.2126 * p[0] + 0.7152 * p[1] + 0.0722 * p[2]

# Reference target (tools/survey_dial.py, 17/19 captures).
REF_DIR_DEG = 57.0
REF_RR = 0.63


def hotspot(az, el, case=None):
    """Hotspot direction + radius for one (az, el).

    A flat mid-grey with a white light renders almost uniformly, which makes
    the luminance centroid collapse to the centre and is useless as a
    direction probe. Real target triads (dark shadow, saturated base) give
    the gradient the metric needs.
    """
    base, shadow, light = case or ((0.45, 0.18, 0.34), (0.17, 0.03, 0.31),
                                   (0.76, 0.37, 0.26))
    e = ColorEngine(resolution=SIZE)
    e.set_light_type("Sun")
    e.set_light_angle(az, el)
    e.set_light_intensity(1.0)
    e.set_light_color(light)
    e.set_shadow_color(shadow)
    e.set_highlight_color((1.0, 1.0, 1.0))
    e.set_ambient(0.0)
    e.set_sky_bounce(0.0)
    e.set_ground_bounce(0.0)
    px = e.render(base, SIZE, SIZE)
    c = (SIZE - 1) / 2.0
    r = SIZE / 2.0
    vals = []
    for y in range(SIZE):
        for x in range(SIZE):
            rr = math.hypot((x - c) / r, (y - c) / r)
            if rr > 0.85:
                continue
            vals.append((lum(px[y][x]), (x - c) / r, (y - c) / r))
    if not vals:
        return None
    peak = max(v[0] for v in vals)
    hot = [v for v in vals if v[0] >= peak * 0.9] or [max(vals)]
    tw = sum(v[0] for v in hot)
    dx = sum(v[1] * v[0] for v in hot) / tw
    dy = sum(v[2] * v[0] for v in hot) / tw
    # engine y is down; convert to screen math convention (y up).
    # dx/dy are already expressed in units of r, so the radius needs no
    # further scaling.
    ang = math.degrees(math.atan2(-dy, dx)) % 360
    return ang, math.hypot(dx, dy), len(hot) / float(len(vals))


def main():
    print("target: dir=%.1f deg rr=%.2f" % (REF_DIR_DEG, REF_RR))
    best = []
    for az in range(0, 360, 5):
        for el in (5, 10, 15, 20, 25, 30, 35, 40, 45, 50, 55, 60):
            got = hotspot(az, el)
            if not got:
                continue
            d = abs((got[0] - REF_DIR_DEG + 180) % 360 - 180)
            err = d + abs(got[1] - REF_RR) * 100
            best.append((err, az, el, got))
    best.sort()
    print("%5s %5s %8s %22s" % ("err", "az", "el", "dir/rr/area"))
    for err, az, el, got in best[:12]:
        print("%5.1f %5d %5.1f  %5.1f / %.2f  area=%.3f" % (
            err, az, el, got[0], got[1], got[2]))
    print("\nLumina default is az=287 el=45; reference hotspot implies a light "
          "from the upper right.")


if __name__ == "__main__":
    main()