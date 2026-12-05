#!/usr/bin/env python3
"""Fit and check Lumina's light/shadow derivation against the reference app.

Ground truth is the reference lighting app's own shadow / base / light, as
recorded in the layer names of ``images/Sphere UI and Color Rim Shadow
Highlight Ref Tester.kra`` (the user's annotations of the app's hex values).
Where a screenshot shows the target dots, the dot colours measured off the
screenshot are kept as a second, independent reading.

All values are the screenshots' own numbers, which are Display P3. Lumina
derives on the active layer's numbers, so on those layers this is exactly the
space it works in; the OKLCH maths uses the sRGB transfer curve, which P3
shares.

Usage:
    python3 tools/reference_calibration.py            # residual table
    python3 tools/reference_calibration.py --fit      # refit the constants
    python3 tools/reference_calibration.py --loo      # leave-one-out check

Error is OKLab distance x100 (roughly: 2 is a just-noticeable difference,
10 is clearly different, 25 is a different colour).
"""

import math
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src", "Lumina"))

import derivation as D  # noqa: E402

# (label, base, shadow, light) from the layer names.
NAMES = [
    ("blue 0000ff", "#0000ff", "#01002c", "#a32bae"),
    ("purple 743356", "#743356", "#2b0850", "#c25f42"),
    ("red ff0000", "#ff0000", "#a20003", "#ff8566"),
    ("green 00e700", "#00e700", "#00a793", "#ffffff"),
]
# (label, base, shadow, light) measured off the screenshots' target dots.
DOTS = [
    ("blue dots", "#0000b5", "#01002b", "#9b31b0"),
    ("purple dots", "#743256", "#280c4f", "#b56449"),
    ("red dots", "#f20000", "#950010", "#fe8c70"),
    ("blue 1a50b2", "#1a50b2", "#01255f", "#b56ac7"),
    ("green 9fbd24", "#9fbd24", "#018c48", "#ffe2c2"),
]

PARAMS = ["LIGHT_LIFT", "KEY_HUE", "LIGHT_HUE_CAP", "LIGHT_C_GAIN", "LIGHT_C_ADD",
          "SHADOW_DROP", "AMBIENT_HUE", "SHADOW_HUE_SWING", "SHADOW_C_GAIN",
          "SHADOW_C_ADD"]


def rgb(hx):
    return tuple(int(hx[i:i + 2], 16) for i in (1, 3, 5))


def hexs(c):
    return "#%02x%02x%02x" % tuple(c)


def delta_e(a, b):
    la, lb = D._rgb_to_oklab(a), D._rgb_to_oklab(b)
    return 100.0 * math.dist(la, lb)


def residuals(rows):
    out = []
    for label, base, shadow, light in rows:
        s, l = D.derive(rgb(base))
        out.append((label, base, shadow, hexs(s), delta_e(rgb(shadow), s),
                    light, hexs(l), delta_e(rgb(light), l)))
    return out


def score(rows):
    res = residuals(rows)
    return sum(r[4] + r[7] for r in res) / (2 * len(res))


def fit(rows, rounds=40):
    """Coordinate search over PARAMS, shrinking the step each round."""
    steps = {p: abs(getattr(D, p)) * 0.25 + 1e-3 for p in PARAMS}
    best = score(rows)
    for _ in range(rounds):
        improved = False
        for p in PARAMS:
            for sign in (+1, -1):
                old = getattr(D, p)
                setattr(D, p, old + sign * steps[p])
                trial = score(rows)
                if trial < best - 1e-6:
                    best, improved = trial, True
                else:
                    setattr(D, p, old)
        if not improved:
            steps = {p: s * 0.5 for p, s in steps.items()}
    return best


def table(rows, title):
    print(title)
    print("  %-14s %-8s | %-8s %-8s %5s | %-8s %-8s %5s" % (
        "case", "base", "shadow", "derived", "dE", "light", "derived", "dE"))
    for r in residuals(rows):
        print("  %-14s %-8s | %-8s %-8s %5.1f | %-8s %-8s %5.1f" % r)
    print("  mean dE: %.1f" % score(rows))


def main(argv):
    if "--fit" in argv:
        best = fit(NAMES + DOTS)
        print("fitted mean dE %.2f" % best)
        for p in PARAMS:
            print("  %s = %.4g" % (p, getattr(D, p)))
    if "--loo" in argv:
        rows = NAMES + DOTS
        saved = {p: getattr(D, p) for p in PARAMS}
        print("leave-one-out (fit on the rest, score the held-out case):")
        for i, row in enumerate(rows):
            for p, v in saved.items():
                setattr(D, p, v)
            fit(rows[:i] + rows[i + 1:], rounds=25)
            print("  %-14s held-out dE %.1f" % (row[0], score([row])))
        for p, v in saved.items():
            setattr(D, p, v)
    table(NAMES, "Layer names (ground truth):")
    table(DOTS, "Measured dots:")


if __name__ == "__main__":
    main(sys.argv[1:])
