#!/usr/bin/env python3
"""Blast radius of the display clamp across every lighting term (#40, s.4).

Each case is built cumulatively so a term's *incremental* effect is measured,
not assumed: the material luminance is recorded before and after, and the
display-stage additions (rim, glow) are separated because they are applied
AFTER the contrast stage and therefore already bypass the clamp.

Structural note this tool makes explicit: specular, ambient and sky/ground
fill are all folded into ``_material_body`` and so pass through the clamp;
rim and glow are added in the display stage after it and do not.

    python3 tools/hdr_blast_radius.py
"""
import json
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "src", "Lumina"))
import ref_native as R
from diagnostic_hdr import HDRRenderEngine
from centre_base_check import ciede2000, srgb_to_lab

SIZE = 240
LIGHT_DEG = 57.0
FRACS = (0.10, 0.25, 0.40, 0.55, 0.70, 0.80, 0.88, 0.94)

TRIADS = {
    "purple": ("Color_base_Purple_743356.jpeg.png", "#2b0850", "#743356", "#c25f42"),
    "blue":   ("blue_color_base_forBlue0000FF.jpeg.png", "#01002c", "#0000FF", "#a32bae"),
    "green":  ("green_color_base_forGreen00E700.jpeg.png", "#00a793", "#00E700", "#ffffff"),
    "red":    ("red_color_base_ff0000.jpeg.png", "#a20003", "#ff0000", "#ff8566"),
}

# cumulative term stacks; rim/glow are display-stage, the rest are material
CASES = [
    ("1 diffuse only",        dict(ambient=0.0, sky=0.0, ground=0.0, spec=0.0, rim=0.0, glow=0.0)),
    ("2 +ambient",            dict(ambient=0.10, sky=0.0, ground=0.0, spec=0.0, rim=0.0, glow=0.0)),
    ("3 +sky/ground fill",    dict(ambient=0.10, sky=0.05, ground=0.05, spec=0.0, rim=0.0, glow=0.0)),
    ("4 +specular",           dict(ambient=0.10, sky=0.05, ground=0.05, spec=0.24, rim=0.0, glow=0.0)),
    ("5 +rim (display stage)", dict(ambient=0.10, sky=0.05, ground=0.05, spec=0.24, rim=0.14, glow=0.0)),
    ("6 +glow (display stage)", dict(ambient=0.10, sky=0.05, ground=0.05, spec=0.24, rim=0.14, glow=0.5)),
    ("7 all terms",           dict(ambient=0.10, sky=0.05, ground=0.05, spec=0.24, rim=0.14, glow=0.5)),
]


def rgb01(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4))


def build(mode, cfg, shadow, base, light, az=302.0, el=27.0, amb_override=None):
    e = HDRRenderEngine(resolution=SIZE, hdr_mode=mode)
    e.set_light_type("Sun")
    e.set_light_angle(az, el)
    e.set_light_intensity(1.0)
    e.set_shadow_color(rgb01(shadow))
    e.set_light_color(rgb01(light))
    e.set_highlight_color((1.0, 1.0, 1.0))
    amb = cfg["ambient"] if amb_override is None else amb_override
    e.set_ambient(amb)
    e.set_sky_bounce(cfg["sky"])
    e.set_ground_bounce(cfg["ground"])
    e.set_spec_max(cfg["spec"])
    e.set_rim_light(cfg["rim"])
    e.set_glow_intensity(cfg["glow"])
    e.set_glow_radius(50.0)
    return e


def measure(e, base):
    px = e.render(rgb01(base), SIZE, SIZE)
    lums = [(0.2126 * p[0] + 0.7152 * p[1] + 0.0722 * p[2])
            for row in px for p in row]
    inside = [l for row in e._mask_grid for m in row if m for l in [1]]
    mat = [v for row in e._material_body for p in row
           for v in [(0.2126 * p[0] + 0.7152 * p[1] + 0.0722 * p[2])]]
    n = sum(1 for row in e._mask_grid for m in row if m)
    clip254 = sum(1 for row in px for p in row
                  if p[0] >= 254 or p[1] >= 254 or p[2] >= 254)
    clip250 = sum(1 for row in px for p in row
                  if p[0] >= 250 or p[1] >= 250 or p[2] >= 250)
    peak = max((max(p) for row in px for p in row))
    return {"peak_rgb": peak, "peak_mat_luma": round(max(mat), 4),
            "mean_disp_luma": round(sum(lums) / len(lums), 2),
            "pct_ge250": round(100.0 * clip250 / max(1, len(px) * SIZE), 3),
            "pct_ge254": round(100.0 * clip254 / max(1, len(px) * SIZE), 3),
            "n_mask": n, "ext_sat": e.ext_saturated_px, "_px": px}


def ray(e, base):
    rows = e.render(rgb01(base), SIZE, SIZE)
    mid = (SIZE - 1) / 2.0
    rad = SIZE / 2.0
    a = math.radians(LIGHT_DEG)
    out = []
    for f in FRACS:
        c = int(round(mid + math.cos(a) * rad * f))
        r = int(round(mid - math.sin(a) * rad * f))
        v = sorted((tuple(rows[r + dy][c + dx])
                    for dy in (-2, -1, 0, 1, 2) for dx in (-2, -1, 0, 1, 2)),
                   key=R.LUMA)
        out.append(R.LUMA(v[len(v) // 2]))
    return out


def main():
    out = {}
    ref = {}
    for n, (cap, sh, b, li) in TRIADS.items():
        p = os.path.join(R.NAT, cap)
        if not os.path.isfile(p):
            continue
        q, (W, H) = R.load(p)
        cx, cy, r = R.fit_sphere(q, W, H)
        ref[n] = [R.LUMA(v) for v in R.ray_luma(q, W, H, cx, cy, r, LIGHT_DEG, FRACS)]

    print("=" * 96)
    print("A. TERM-BY-TERM BLAST RADIUS  (candidate geometry 302/27, ambient 0.10)")
    print("=" * 96)
    for colour in TRIADS:
        cap, sh, b, li = TRIADS[colour]
        print("\n--- %s  base=%s" % (colour, b))
        print("%-26s %-9s %-9s %-8s %-8s %-9s %-9s" % (
            "case", "mode", "peakRGB", "peakMat", "meanLum", "%>=250", "%>=254"))
        prev = {}
        for label, cfg in CASES:
            row = {}
            for mode in ("stock", "extended"):
                e = build(mode, cfg, sh, b, li)
                m = measure(e, b)
                row[mode] = m
                print("%-26s %-9s %-9d %-8.3f %-8.2f %-9.3f %-9.3f" % (
                    label if mode == "stock" else "", mode, m["peak_rgb"],
                    m["peak_mat_luma"], m["mean_disp_luma"],
                    m["pct_ge250"], m["pct_ge254"]))
            if prev:
                inc_s = row["stock"]["peak_rgb"] - prev["stock"]["peak_rgb"]
                inc_e = row["extended"]["peak_rgb"] - prev["extended"]["peak_rgb"]
                print("%-26s %-9s incremental peakRGB: stock %+d  extended %+d"
                      % ("", "->", inc_s, inc_e))
            prev = row
        out.setdefault(colour, {})[label] = {
            k: {kk: vv for kk, vv in v.items() if not kk.startswith("_")}
            for k, v in row.items()}
        if colour in ref:
            rs = ray(build("stock", CASES[-1][1], sh, b, li), b)
            re_ = ray(build("extended", CASES[-1][1], sh, b, li), b)
            print("    reference ray : %s" % " ".join("%5.0f" % v for v in ref[colour]))
            print("    stock  ray    : %s   |err|=%.0f"
                  % (" ".join("%5.0f" % v for v in rs),
                     sum(abs(x - y) for x, y in zip(rs, ref[colour]))))
            print("    extend ray    : %s   |err|=%.0f"
                  % (" ".join("%5.0f" % v for v in re_),
                     sum(abs(x - y) for x, y in zip(re_, ref[colour]))))

    print("\n" + "=" * 96)
    print("B. WHITE-SPHERE INTENSITY SERIES (all terms at defaults)")
    print("=" * 96)
    print("%-9s %-9s %-10s %-10s %-9s %-9s" % (
        "intensity", "mode", "peakMatLuma", "peakRGB", "%>=250", "ext_sat_px"))
    for inten in (1, 5, 50, 500):
        for mode in ("stock", "extended"):
            e = HDRRenderEngine(resolution=128, hdr_mode=mode)
            e.set_light_type("Sun")
            e.set_light_angle(302, 27)
            e.set_light_intensity(float(inten))
            e.set_shadow_color((1.0, 1.0, 1.0))
            e.set_light_color((1.0, 1.0, 1.0))
            e.set_highlight_color((1.0, 1.0, 1.0))
            e.set_ambient(0.10)
            e.set_sky_bounce(0.05)
            e.set_ground_bounce(0.05)
            e.set_rim_light(0.14)
            e.set_glow_intensity(0.0)
            m = measure(e, "#ffffff")
            print("%-9d %-9s %-10.3f %-10d %-9.3f %-9d" % (
                inten, mode, m["peak_mat_luma"], m["peak_rgb"],
                m["pct_ge250"], m["ext_sat"]))

    print("\n" + "=" * 96)
    print("C. PER-REFERENCE PROFILE SUMMARY (all terms, candidate geometry)")
    print("=" * 96)
    print("%-8s %-9s %-10s %-10s %-8s %-8s" % (
        "colour", "ambient", "stock_err", "ext_err", "d(stock)", "d(ext)"))
    summary = {}
    for n, (cap, sh, b, li) in TRIADS.items():
        if n not in ref:
            continue
        for amb in (0.10, 0.00):
            cfg = dict(CASES[-1][1])
            cfg["ambient"] = amb
            rs = ray(build("stock", cfg, sh, b, li, amb_override=amb), b)
            re_ = ray(build("extended", cfg, sh, b, li, amb_override=amb), b)
            es = sum(abs(x - y) for x, y in zip(rs, ref[n]))
            ee = sum(abs(x - y) for x, y in zip(re_, ref[n]))
            ds = sum(abs(x - y) for x, y in zip(rs, ref[n])) / len(rs)
            de = sum(abs(x - y) for x, y in zip(re_, ref[n])) / len(re_)
            print("%-8s %-9.2f %-10.0f %-10.0f %-8.1f %-8.1f" % (n, amb, es, ee, ds, de))
            summary.setdefault(n, {})["amb=%.2f" % amb] = {
                "stock_err": round(es, 1), "ext_err": round(ee, 1),
                "stock_ray": [round(v, 1) for v in rs],
                "ext_ray": [round(v, 1) for v in re_],
                "ref_ray": [round(v, 1) for v in ref[n]]}
    out["profiles"] = summary
    if "--json" in sys.argv:
        print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()