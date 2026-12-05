#!/usr/bin/env python3
"""Joint global fit: ONE (az, el, ambient, contrast) for all five colours (#40).

Per-colour best fits disagree, so the question that matters is whether any
single setting is good for all of them. This sweeps the parameter space once
and scores each candidate by the summed absolute band error across every
reference colour, and also reports the worst colour so a compromise that
wrecks one colour cannot hide behind four good ones.

Rendered at 120 px: radial band medians are scale-invariant, and this keeps
the sweep tractable.

    python3 tools/fit_global.py
    python3 tools/fit_global.py --json
"""
import json
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "src", "Lumina"))
sys.path.insert(0, HERE)
from color_engine import ColorEngine
import measure_references as MR

SIZE = 120
BANDS = ((0.0, 0.2), (0.3, 0.5), (0.5, 0.7), (0.7, 0.8), (0.85, 0.93))
lum = lambda p: 0.2126 * p[0] + 0.7152 * p[1] + 0.0722 * p[2]

CASES = {
    "purple": ("FULL_purple_base.png", "#743356", "#2b0850", "#c25f42"),
    "blue":   ("FULL_blue_base.png", "#0000FF", "#01002c", "#a32bae"),
    "green":  ("FULL_green_base.png", "#00E700", "#00a793", "#ffffff"),
    "red":    ("FULL_red_base.png", "#ff0000", "#a20003", "#ff8566"),
    # Orange is EXCLUDED from the fit: orange_EA6218_reference has no
    # settings panel and no swatch dots, so its base is known (#EA6218 from
    # the layer name) but its shadow and highlight are not. Comparing it
    # would mean fitting against invented targets.
}

# Radial band medians are whole-ring averages, so they are invariant to
# azimuth: rotating the light about the view axis only rotates the pattern.
# Azimuth is therefore constrained by the hotspot, not by these bands
# (see tools/fit_light_geometry.py). The sweep below scans azimuth only to
# demonstrate that invariance, and scores on the rest.


def rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4))


def profile(az, el, amb, contrast, base, shadow, light):
    e = ColorEngine(resolution=SIZE)
    e.set_light_type("Sun")
    e.set_light_angle(az, el)
    e.set_light_intensity(1.0)
    e.set_light_color(rgb(light))
    e.set_shadow_color(rgb(shadow))
    e.set_highlight_color((1.0, 1.0, 1.0))
    e.set_ambient(amb)
    e.set_sky_bounce(0.0)
    e.set_ground_bounce(0.0)
    e.set_contrast(contrast)
    px = e.render(rgb(base), SIZE, SIZE)
    c = (SIZE - 1) / 2.0
    r = SIZE / 2.0
    out = {}
    for lo, hi in BANDS:
        v = [lum(px[y][x]) for y in range(SIZE) for x in range(SIZE)
             if lo <= math.hypot((x - c) / r, (y - c) / r) <= hi]
        v.sort()
        out["%.2f-%.2f" % (lo, hi)] = round(v[len(v) // 2], 1) if v else None
    return out


def main():
    refs = {}
    for name, (f, _b, _s, _l) in CASES.items():
        p = os.path.join(MR.SW, f)
        if not os.path.isfile(p):
            print("missing %s" % f)
            continue
        m = MR.measure(f)
        refs[name] = {k: v["median"] for k, v in m["bands"].items()}
    # Azimuth is scanned once, at the best elevation, purely to show the
    # rotation-invariance of ring medians.
    results = []
    for el in (15, 20, 25, 30, 35, 40, 45, 50, 60, 75):
        for amb in (0.0, 0.05, 0.10):
            for con in (0.3, 0.5, 0.6, 0.7, 0.85, 1.0, 1.3):
                per = {}
                for name, (_f, b, s, l) in CASES.items():
                    if name not in refs:
                        continue
                    pr = profile(0.0, el, amb, con, b, s, l)
                    per[name] = sum(abs(pr[k] - refs[name][k]) for k in refs[name])
                if per:
                    results.append((sum(per.values()), max(per.values()),
                                    0.0, el, amb, con, per))
    results.sort()
    print("%6s %6s %4s %5s %5s  worst" % ("total", "worst", "el", "amb", "con"))
    for tot, worst, az, el, amb, con, per in results[:8]:
        print("%6.0f %6.0f %4d %5.2f %5.2f  %s" % (
            tot, worst, el, amb, con, max(per, key=per.get)))
    # azimuth invariance demo at the winner
    tot, worst, az, el, amb, con, _per = results[0]
    same = []
    for a in (0, 90, 180, 270):
        pr = {}
        for name, (_f, b, s, l) in CASES.items():
            p = profile(a, el, amb, con, b, s, l)
            pr[name] = sum(abs(p[k] - refs[name][k]) for k in refs[name])
        same.append((a, round(sum(pr.values()), 1)))
    print("\nazimuth invariance at el=%g amb=%g con=%g: %s" % (
        el, amb, con, ", ".join("az%d=%.1f" % t for t in same)))
    # per-band detail for the winner
    print("\nper-band detail at the global best (el=%g amb=%g con=%g):" % (el, amb, con))
    for name, (_f, b, s, l) in CASES.items():
        pr = profile(0.0, el, amb, con, b, s, l)
        print("  %-7s" % name + "  ".join(
            "%s:%.0f/%.0f" % (k, refs[name][k], pr[k]) for k in refs[name]))
    if "--json" in sys.argv:
        print(json.dumps([{"total": t, "worst": w, "el": e, "amb": am,
                            "con": c, "per": p}
                           for t, w, a, e, am, c, p in results[:20]], indent=1))


if __name__ == "__main__":
    main()