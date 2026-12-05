#!/usr/bin/env python3
"""Compare Lumina against the native-resolution reference profile (#40).

Reference profile = whole-ring radial-band medians from the native
1000x1000 captures (see measure_references.py). No N.L sector split: the
reference light direction is unknown, so bands are the only valid
comparison. Lumina is rendered at the reference's own three target hexes
(layer names) under a head-on light, at ambient 0.0 and 0.10.

    python3 tools/compare_profiles.py
    python3 tools/compare_profiles.py --json
"""
import json
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "src", "Lumina"))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
from color_engine import ColorEngine
import measure_references as MR

SIZE = 200
BANDS = ((0.0, 0.2), (0.3, 0.5), (0.5, 0.7), (0.7, 0.8), (0.85, 0.93))
lum = lambda p: 0.2126 * p[0] + 0.7152 * p[1] + 0.0722 * p[2]

# Target hexes exactly as the layer names record them.
CASES = {
    "purple #743356": {
        "file": "FULL_purple_base.png",
        "base": "#743356", "shadow": "#2b0850", "light": "#c25f42"},
    "blue #0000FF": {
        "file": "FULL_blue_base.png",
        "base": "#0000FF", "shadow": "#01002c", "light": "#a32bae"},
    "green #00E700": {
        "file": "FULL_green_base.png",
        "base": "#00E700", "shadow": "#00a793", "light": "#ffffff"},
    "red #FF0000": {
        "file": "FULL_red_base.png",
        "base": "#ff0000", "shadow": "#a20003", "light": "#ff8566"},
    "orange #EA6218": {
        "file": "FULL_orange.png",
        "base": "#ea6218", "shadow": "#3c1608", "light": "#f7c299"},
}


def rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4))


def lumina_profile(case, amb, contrast=1.0, lkw=None):
    az = (lkw or {}).get('az', 0.0)
    el = (lkw or {}).get('el', 45.0)
    e = ColorEngine(resolution=SIZE)
    e.set_light_type("Sun")
    e.set_light_angle(az, el)
    e.set_light_intensity(1.0)
    e.set_light_color(rgb(case["light"]))
    e.set_shadow_color(rgb(case["shadow"]))
    e.set_highlight_color((1.0, 1.0, 1.0))
    e.set_ambient(amb)
    e.set_sky_bounce(0.0)
    e.set_ground_bounce(0.0)
    e.set_contrast(contrast)
    px = e.render(rgb(case["base"]), SIZE, SIZE)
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
    results = {}
    # Light geometry fitted from the reference's own hotspot
    # (tools/fit_light_geometry.py): the reference hotspot sits at screen
    # angle ~57 deg and rr ~0.63-0.70 in every capture, which Lumina
    # reproduces at az~302 / el~27. Lumina's shipped default is az287/el45.
    LIGHTS = {"fit302/27": dict(az=302.0, el=27.0),
              "default287/45": dict(az=287.0, el=45.0),
              "el90(headoff)": dict(az=302.0, el=90.0)}
    for label, case in CASES.items():
        path = os.path.join(MR.SW, case["file"])
        if not os.path.isfile(path):
            print("missing %s" % case["file"])
            continue
        m = MR.measure(case["file"])
        ref = {k: v["median"] for k, v in m["bands"].items()}
        rows = {}
        for lname, lkw in LIGHTS.items():
            for tag, kw in (("amb0", dict(amb=0.0)),
                            ("amb.10", dict(amb=0.10)),
                            ("amb.10 c0.7", dict(amb=0.10, contrast=0.7)),
                            ("amb.10 c1.3", dict(amb=0.10, contrast=1.3))):
                lp = lumina_profile(case, lkw=lkw, **kw)
                err = sum(abs(lp[b] - ref[b]) for b in ref)
                rows["%s %s" % (lname, tag)] = {"profile": lp,
                                                "err": round(err, 1)}
        best = min(rows.items(), key=lambda kv: kv[1]["err"])
        results[label] = {
            "reference": ref,
            "hotspot": m["hotspot"],
            "ui_status": m["knobs"].get("_status"),
            "contrast_knob": m["knobs"].get("contrast"),
            "variants": rows,
            "best": best[0],
            "best_err": best[1]["err"],
        }
    if "--json" in sys.argv:
        print(json.dumps(results, indent=1))
        return
    for label, r in results.items():
        print("=" * 74)
        print("%s   hotspot=%.0f@%.0fdeg rr=%.2f  ui=%s contrast_knob=%s" % (
            label, r["hotspot"]["luma"], r["hotspot"]["screen_angle_deg"],
            r["hotspot"]["rr"], r["ui_status"], r["contrast_knob"]))
        print("   %-13s %7s | %s" % ("band", "ref", "  ".join(
            "%-16s" % t for t in r["variants"])))
        for b in r["reference"]:
            print("   %-13s %7.1f | %s" % (b, r["reference"][b], "  ".join(
                "%+16.1f" % (r["variants"][t]["profile"][b] - r["reference"][b])
                for t in r["variants"])))
        print("   total abs err: " + "  ".join(
            "%s=%d" % (t, r["variants"][t]["err"]) for t in r["variants"]))
        print("   -> best: %s (err %d)" % (r["best"], r["best_err"]))


if __name__ == "__main__":
    main()