#!/usr/bin/env python3
"""#40 matrix: light geometry x tonal variant, per-colour per-region error.

Rows    : current 287/45 vs reference_candidate 302/27, x ambient 0.10 / 0.00
Columns : tonal ramp 'linear' (shipped) vs 'srgb_ramp' (diagnostic)
Regions : centre patch, three radial bands, hotspot, aggregate

Every reference number is measured from the native-bounds layer export, not
from a canvas-padded or JPEG-exported proxy. Orange is excluded: its capture
has no settings panel and no swatch dots, so its shadow/highlight targets are
unknown and comparing against invented values would be fabricated
calibration data.

    python3 tools/variant_matrix.py
    python3 tools/variant_matrix.py --json
"""
import json
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "src", "Lumina"))
import ref_native as R
from diagnostic_tonal import TonalVariantEngine
from centre_base_check import ciede2000, srgb_to_lab

LIGHT_DEG = 57.0
SIZE = 300
FRACS = (0.10, 0.25, 0.40, 0.55, 0.70, 0.80, 0.88, 0.94)

# Native-bounds capture, sampled swatch dots, nominal layer-label hexes.
CASES = {
    "purple": ("Color_base_Purple_743356.jpeg.png",
               "#2b0850", "#743356", "#c25f42", (78, 380), (169, 380), (263, 380)),
    "blue":   ("blue_color_base_forBlue0000FF.jpeg.png",
               "#01002c", "#0000FF", "#a32bae", None, None, None),
    "green":  ("green_color_base_forGreen00E700.jpeg.png",
               "#00a793", "#00E700", "#ffffff", None, None, None),
    "red":    ("red_color_base_ff0000.jpeg.png",
               "#a20003", "#ff0000", "#ff8566", None, None, None),
}

GEOMETRIES = {"current_287/45": (287.0, 45.0),
              "reference_candidate_302/27": (302.0, 27.0)}
AMBIENTS = (0.10, 0.00)
VARIANTS = ("linear", "srgb_ramp")


def rgb01(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4))


def build(az, el, amb, variant, shadow, base, light):
    e = TonalVariantEngine(variant=variant, resolution=SIZE)
    e.set_light_type("Sun")
    e.set_light_angle(az, el)
    e.set_light_intensity(1.0)
    e.set_shadow_color(rgb01(shadow))
    e.set_light_color(rgb01(light))
    e.set_highlight_color((1.0, 1.0, 1.0))
    e.set_ambient(amb)
    e.set_sky_bounce(0.0)
    e.set_ground_bounce(0.0)
    return e


def lumina_ray(e, base):
    rows = e.render(rgb01(base), SIZE, SIZE)
    mid = (SIZE - 1) / 2.0
    rad = SIZE / 2.0
    ang = math.radians(LIGHT_DEG)
    out = []
    for f in FRACS:
        c = int(round(mid + math.cos(ang) * rad * f))
        r = int(round(mid - math.sin(ang) * rad * f))
        v = [tuple(rows[r + dy][c + dx])
             for dy in (-2, -1, 0, 1, 2) for dx in (-2, -1, 0, 1, 2)]
        v.sort(key=R.LUMA)
        out.append(v[len(v) // 2])
    return out


def reference(name):
    cap, sh, base, li, ds, db, dl = CASES[name]
    px, (W, H) = R.load(os.path.join(R.NAT, cap))
    cx, cy, r = R.fit_sphere(px, W, H)
    ray = R.ray_luma(px, W, H, cx, cy, r, LIGHT_DEG, FRACS)
    centre = R.patch(px, W, H, cx, cy, 3)
    dots = {}
    if ds:
        dots = {"shadow": R.patch(px, W, H, ds[0], ds[1], 2),
                "base": R.patch(px, W, H, db[0], db[1], 2),
                "light": R.patch(px, W, H, dl[0], dl[1], 2)}
    return {"ray": ray, "centre": centre, "dots": dots,
            "nominal": {"shadow": sh, "base": base, "light": li}}


def hotspot_stats(vals):
    """Peak position and the >=90%-of-peak centroid along the ray domain."""
    lums = [R.LUMA(v) for v in vals]
    peak = max(lums)
    i = lums.index(peak)
    hot = [j for j, l in enumerate(lums) if l >= peak * 0.9]
    return {"peak_frac": round(FRACS[i], 3), "peak_luma": round(peak, 1),
            "hot_frac": round(sum(hot) / len(hot), 3)}


def main():
    refs = {n: reference(n) for n in CASES}
    out = {}
    print("reference ray (luma) at r=%s" % (FRACS,))
    for n in CASES:
        print("  %-7s %s" % (n, " ".join("%5.0f" % R.LUMA(v) for v in refs[n]["ray"])))
    print()

    for gname, (az, el) in GEOMETRIES.items():
        for amb in AMBIENTS:
            for variant in VARIANTS:
                key = "%s amb=%.2f %s" % (gname, amb, variant)
                agg = 0
                per = {}
                for n in CASES:
                    _cap, sh, base, li, _a, _b, _c = CASES[n]
                    e = build(az, el, amb, variant, sh, base, li)
                    ray = lumina_ray(e, base)
                    ref = refs[n]["ray"]
                    bands = [abs(R.LUMA(a) - R.LUMA(b)) for a, b in zip(ray, ref)]
                    ctr_err = abs(R.LUMA(ray[0]) - R.LUMA(ref[0]))
                    dE = ciede2000(srgb_to_lab(ray[0]), srgb_to_lab(ref[0]))
                    tot = sum(bands) + ctr_err
                    agg += tot
                    per[n] = {"centre_err": round(ctr_err, 1),
                              "centre_dE00": round(dE, 2),
                              "band_errs": [round(b, 1) for b in bands],
                              "total": round(tot, 1),
                              "ray": [round(R.LUMA(v), 1) for v in ray],
                              "hotspot": hotspot_stats(ray)}
                out[key] = {"total": round(agg, 1), "per": per}
    order = sorted(out.items(), key=lambda kv: kv[1]["total"])
    print("%-52s %7s" % ("configuration", "TOTAL"))
    for k, v in order:
        print("%-52s %7.1f" % (k, v["total"]))
    best = order[0]
    print("\nbest: %s\n" % best[0])

    for n in CASES:
        print("--- %s   (reference ray: %s)" % (
            n, " ".join("%3.0f" % R.LUMA(v) for v in refs[n]["ray"])))
        dots = refs[n]["dots"]
        if dots:
            print("    sampled dots: shadow=%s base=%s light=%s" % (
                R.hex_of(dots["shadow"]), R.hex_of(dots["base"]),
                R.hex_of(dots["light"])))
        print("    %-48s %6s %6s %6s %6s" % (
            "configuration", "ctr", "dE00", "band", "agg"))
        for k, v in order:
            p = v["per"][n]
            be = sum(p["band_errs"]) / len(p["band_errs"])
            print("    %-48s %6.1f %6.2f %6.1f %6.1f  ray=%s" % (
                k, p["centre_err"], p["centre_dE00"], be, p["total"],
                " ".join("%3.0f" % x for x in p["ray"])))
        print()

    print("per-band error vectors (r=%s):" % (FRACS,))
    for n in CASES:
        print("  %s" % n)
        for k, v in order:
            print("    %-48s %s" % (k, " ".join("%5.1f" % b
                                               for b in v["per"][n]["band_errs"])))
    print("\npeak position / luma along the lit ray:")
    for k, v in order:
        hs = {n: v["per"][n]["hotspot"] for n in CASES}
        print("  %-52s %s" % (k, "  ".join(
            "%s r=%.2f/%.0f" % (n[:3], hs[n]["peak_frac"], hs[n]["peak_luma"])
            for n in CASES)))
    print("\nreference peak:")
    for n in CASES:
        hs = hotspot_stats(refs[n]["ray"])
        print("  %-52s %s r=%.2f/%.0f" % ("reference", n[:3], hs["peak_frac"], hs["peak_luma"]))
    if "--json" in sys.argv:
        print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()