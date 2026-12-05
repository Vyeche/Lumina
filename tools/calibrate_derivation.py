#!/usr/bin/env python3
"""Derivation calibration (Q-A/Q-C): fit on purple, validate everywhere else.

Reference triple for base #743356 (h=327.7, s=0.56, v=0.455):

  shadow #2b0850  (269deg, 90%, 31%)
  light  #c25f42  ( 14deg, 66%, 76%)

Two candidates, both in HSV like the product code (no new color space yet):

  A. scaled current model: highlight moves 76% of the way toward the warm
     key instead of 10%; shadow rotates ~58deg instead of ~25deg; shadow
     sat x1.6 (cap .95), light sat x1.15; tint 57%; shadow value x0.69.
  B. fixed offsets: shadow -58deg, light +46deg, same sat/value rules as A.

Each candidate is scored on purple (fit) and on red/green/blue/gray
(generalization). Flags mark suspicious outputs: neon shadow sat, light
more saturated than base + 0.3, hue jump > 90deg, shadow brighter than
base, light darker than base.

Usage:
    python3 tools/calibrate_derivation.py
"""

import colorsys
import sys

KEY_HUE = 29.0 / 360.0  # warm key light, matches product KEY_LIGHT_HUE


def _move_toward(h, target, frac):
    """Circular move from h toward target by frac of the angular distance."""
    d = (target - h) % 1.0
    if d > 0.5:
        d -= 1.0
    return (h + d * frac) % 1.0


def derive_current(h, s, v):
    """Today's product rule, approximated for comparison."""
    sat_gate = min(1.0, s / 0.35)
    light_h = _move_toward(h, KEY_HUE, min(0.10 * sat_gate, 0.07))
    shadow_h = (h - min(0.07 * sat_gate, 0.07)) % 1.0
    light = (light_h, s, v + (1.0 - v) * 0.45 if v > 0 else 0.0)
    shadow_v = max(v * 0.50, min(0.12, v * 0.90))
    shadow = (shadow_h, 0.0 if v < 0.20 else s, shadow_v)
    return light, shadow


def derive_A(h, s, v):
    """Scaled current model fitted to the purple triple."""
    sat_gate = min(1.0, s / 0.35)
    light_h = _move_toward(h, KEY_HUE, 0.76 * sat_gate)
    shadow_h = (h - 0.16 * sat_gate) % 1.0  # ~58deg at full gate
    light_s = min(0.98, s * 1.15)
    light_v = v + (1.0 - v) * 0.57 if v > 0 else 0.0
    shadow_s = 0.0 if v < 0.20 else min(0.95, s * 1.6)
    shadow_v = max(v * 0.50, min(0.12, v * 0.90))
    # Keep the product invariant: shadow strictly darker than base.
    shadow_v = min(shadow_v, v * 0.95)
    return (light_h, light_s, light_v), (shadow_h, shadow_s, shadow_v)


def derive_B(h, s, v):
    """Fixed offsets fitted to the purple triple."""
    light_h = (h + 46.0 / 360.0) % 1.0
    shadow_h = (h - 58.0 / 360.0) % 1.0
    light_s = min(0.98, s * 1.15)
    light_v = v + (1.0 - v) * 0.57 if v > 0 else 0.0
    shadow_s = 0.0 if v < 0.20 else min(0.95, s * 1.6)
    shadow_v = max(v * 0.50, min(0.12, v * 0.90))
    shadow_v = min(shadow_v, v * 0.95)
    return (light_h, light_s, light_v), (shadow_h, shadow_s, shadow_v)


def _hex(hsv):
    r, g, b = colorsys.hsv_to_rgb(*hsv)
    return "#%02x%02x%02x" % (round(r * 255), round(g * 255), round(b * 255))


def _hue_dist(a, b):
    d = abs(a - b) % 1.0
    return min(d, 1.0 - d)


def flags(base, light, shadow):
    out = []
    bh, bs, bv = base
    lh, ls, lv = light
    sh, ss, sv = shadow
    if ss > 0.95:
        out.append("neon-shadow")
    if ls > bs + 0.30:
        out.append("light-hotter-than-base+0.3")
    if _hue_dist(bh, lh) * 360 > 90:
        out.append("light-hue-jump>90")
    if _hue_dist(bh, sh) * 360 > 90:
        out.append("shadow-hue-jump>90")
    if sv >= bv:
        out.append("shadow-not-darker")
    if lv <= bv:
        out.append("light-not-lighter")
    return out


BASES = {
    "purple-ref": (327.7 / 360, 0.56, 0.455),
    "red": (0.0, 0.75, 0.85),
    "green": (1 / 3, 0.75, 0.85),
    "blue": (2 / 3, 0.75, 0.85),
    "gray": (0.0, 0.0, 0.55),
}

REFERENCE = {
    "purple-ref": ((14 / 360, 0.66, 0.76), (269 / 360, 0.90, 0.314)),
}


def main():
    cands = {"current": derive_current, "A-scaled": derive_A, "B-fixed": derive_B}
    for name, base in BASES.items():
        print("base %-10s hsv=(%d,%d%%,%d%%)" % (
            name, round(base[0] * 359) % 360,
            round(base[1] * 100), round(base[2] * 100)))
        for cname, fn in cands.items():
            light, shadow = fn(*base)
            fl = flags(base, light, shadow)
            print("  %-8s light %s (%3d,%2d%%,%2d%%)  shadow %s (%3d,%2d%%,%2d%%)%s" % (
                cname, _hex(light),
                round(light[0] * 359) % 360, round(light[1] * 100), round(light[2] * 100),
                _hex(shadow),
                round(shadow[0] * 359) % 360, round(shadow[1] * 100), round(shadow[2] * 100),
                ("  FLAGS: " + ",".join(fl)) if fl else ""))
        if name in REFERENCE:
            light, shadow = REFERENCE[name]
            print("  %-8s light %s  shadow %s  (reference)" % (
                "REF", _hex(light), _hex(shadow)))
        print()


if __name__ == "__main__":
    sys.exit(main())
