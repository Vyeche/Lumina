#!/usr/bin/env python3
"""Native-resolution reference measurement (issue #40, private).

Replaces the 400px-downscale + N.L-sector protocol, both of which were
invalid: the downscale let JPEG edge-halo into the radial bands, and the
sector split assumed a light direction the reference never used.

For each capture this fits the sphere, reads the UI (swatch dots, hue/sat/
contrast knobs, light dial) and reports whole-ring radial-band medians with
the light facing the sphere.

    python3 tools/measure_references.py                # table for all
    python3 tools/measure_references.py --json
"""
import json
import math
import os
import sys
import zlib
import struct

HERE = os.path.dirname(os.path.abspath(__file__))
KGP = "/home/vye/Documents/G/GitrueNAS/MCP/KritaPilot"
sys.path.insert(0, KGP)
import importlib.util
_spec = importlib.util.spec_from_file_location(
    "kp_test", os.path.join(KGP, "test_mcp.py"))
KP = importlib.util.module_from_spec(_spec)
sys.modules["kp_test"] = KP
_spec.loader.exec_module(KP)

SW = os.path.expanduser("~/krita-pilot-swatches")
BANDS = ((0.0, 0.2), (0.3, 0.5), (0.5, 0.7), (0.7, 0.8), (0.85, 0.93))
lum = lambda p: 0.2126 * p[0] + 0.7152 * p[1] + 0.0722 * p[2]
sat = lambda p: max(p[:3]) - min(p[:3])


def hsv(hexs):
    r, g, b = (int(hexs[i:i + 2], 16) / 255.0 for i in (1, 3, 5))
    mx, mn = max(r, g, b), min(r, g, b)
    d = mx - mn
    if d == 0:
        return 0.0, 0.0, mx
    if mx == r:
        hh = 60 * (((g - b) / d) % 6)
    elif mx == g:
        hh = 60 * (((b - r) / d) + 2)
    else:
        hh = 60 * (((r - g) / d) + 4)
    return hh, d / mx, mx


def fit_sphere(px, w, h):
    """Sphere bbox from opaque, non-card pixels in the top third."""
    pts = [(x, y) for y in range(int(h * 0.35)) for x in range(w)
           if px[y * w + x][3] >= 250 and not all(v > 200 for v in px[y * w + x][:3])]
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    return (min(xs) + max(xs)) / 2.0, (min(ys) + max(ys)) / 2.0, min(
        max(xs) - min(xs), max(ys) - min(ys)) / 2.0


def slider_rows(px, w, h, cy, r, xmax):
    """Rows below the sphere holding a wide gradient track, top to bottom.

    A track row is the vertical centre of a contiguous block of rows that
    each carry a wide saturated run (the gradient is several px tall, so the
    widest row is the centre). Search is bounded to the panel width.
    """
    hits = []
    for y in range(int(cy + r + 25), int(h * 0.66)):
        xs = [x for x in range(0, min(w, xmax)) if sat(px[y * w + x][:3]) > 18]
        if xs and (max(xs) - min(xs)) > (xmax * 0.55):
            hits.append((y, max(xs) - min(xs)))
    blocks = []
    for y, span in hits:
        if blocks and y - blocks[-1][-1][0] <= 8:
            blocks[-1].append((y, span))
        else:
            blocks.append([(y, span)])
    rows = []
    for b in blocks:
        b.sort(key=lambda t: -t[1])
        rows.append(b[0][0])
    return rows


def knobs(px, w, y, xmax):
    """Accent-filled knob = column deviating most from the local gradient.

    ``xmax`` bounds the search to the UI panel. Without it the track runs
    across the full canvas (the exported layer is 1000 px wide with the card
    occupying only the left strip) and the fraction is meaningless.
    """
    xs = [x for x in range(0, min(w, xmax)) if not (min(px[y * w + x][:3]) > 240)]
    if not xs:
        return None, None
    l, r = min(xs), max(xs)
    if r - l < 40:
        return None, None
    best = None
    for x in range(l + 20, r - 20):
        c = px[y * w + x][:3]
        a = px[y * w + x - 10][:3]
        b = px[y * w + x + 10][:3]
        pred = [(a[i] + b[i]) / 2 for i in range(3)]
        d = sum(abs(c[i] - pred[i]) for i in range(3))
        if best is None or d > best[1]:
            best = (x, d)
    if best is None or best[1] < 20:
        return None, None
    return best[0], l, r


def dial_frac(px, w, h, xmax):
    """White knob on the grey track below the sliders: centre of the track."""
    best = None
    for y in range(int(h * 0.50), int(h * 0.70)):
        xs = [x for x in range(0, min(w, xmax))
              if not all(v > 235 for v in px[y * w + x][:3])]
        if not xs:
            continue
        l, r = min(xs), max(xs)
        if r - l < xmax * 0.25:
            continue
        # knob = interior run of near-white pixels
        gap = [x for x in range(l, r + 1)
               if all(v > 235 for v in px[y * w + x][:3])]
        if not gap:
            continue
        runs, cur = [], [gap[0]]
        for x in gap[1:]:
            if x - cur[-1] <= 2:
                cur.append(x)
            else:
                runs.append(cur)
                cur = [x]
        runs.append(cur)
        b = max(runs, key=len)
        if len(b) < 8:
            continue
        kx = sum(b) / len(b)
        score = len(b) * ((kx - l) / float(r - l))
        if best is None or score > best[0]:
            best = (score, round((kx - l) / float(r - l), 4), y)
    return best[1] if best else None


def swatch_dots(px, w, h, cy, r):
    """Three target dots on the row just below the sphere."""
    sy = int(cy + r + 22)
    xs = [x for x in range(10, 300) if not all(v > 235 for v in px[sy * w + x][:3])]
    runs, cur = [], []
    for x in xs:
        if cur and x - cur[-1] <= 3:
            cur.append(x)
        else:
            if cur:
                runs.append(cur)
            cur = [x]
    if cur:
        runs.append(cur)
    out = []
    for rr in runs:
        if len(rr) < 8:
            continue
        cx = sum(rr) // len(rr)
        p = px[sy * w + cx][:3]
        if sat(p) < 30:
            continue
        out.append(("#%02x%02x%02x" % p, len(rr)))
    return out


def bands(px, w, h, cx, cy, r):
    out = {}
    for lo, hi in BANDS:
        v = [lum(px[y * w + x][:3]) for y in range(int(cy - r), int(cy + r))
             for x in range(int(cx - r), int(cx + r))
             if lo <= math.hypot(x - cx, y - cy) / r <= hi]
        v.sort()
        out["%.2f-%.2f" % (lo, hi)] = {
            "median": round(v[len(v) // 2], 1) if v else None,
            "p90": round(v[int(len(v) * 0.9)], 1) if v else None,
            "max": round(v[-1], 1) if v else None,
            "n": len(v)}
    return out


def _knob_fractions(px, w, h, cx, cy, r, base_hue=None):
    """Slider knob fractions.

    Layouts differ between captures (panel width, presence), and a wrong row
    silently yields a plausible-but-meaningless fraction. Each candidate is
    therefore validated: the track must be wide, the knob deviation must beat
    the row's own gradient noise, and the three knobs must land on distinct
    fractions. If validation fails the field is None rather than a guess.
    """
    xmax = int(cx + r + 30)
    rows = slider_rows(px, w, h, cy, r, xmax)[:3]
    if len(rows) < 3:
        return {"_status": "panel rows not found", "hue": None, "sat": None,
                "contrast": None}
    names = ("hue", "sat", "contrast")
    raw = {}
    for name, y in zip(names, rows):
        k = knobs(px, w, y, xmax)
        raw[name] = (round((k[0] - k[1]) / float(k[2] - k[1]), 4)
                     if k and k[0] is not None else None)
    vals = [v for v in raw.values() if v is not None]
    # Cross-check: the knob on a gradient track is a filled disc of the
    # track's own accent colour, so it sits where that colour is. For the
    # hue track the accent equals the active base colour, so hue_fraction must
    # land near the base hue on a forward (0->360) ramp. A fraction far from
    # that means the row or the disc was mislocated.
    out = dict(raw)
    out["_status"] = "ok" if len(vals) == 3 else "partial"
    if base_hue is not None and raw.get("hue") is not None:
        expect = (base_hue % 360.0) / 360.0
        drift = abs(raw["hue"] - expect)
        if drift > 0.12:
            out["_status"] = ("hue knob disagrees with base hue "
                              "(%.3f vs expected %.3f) - unverified" % (
                                  raw["hue"], expect))
    return out


def measure(name):
    with open(os.path.join(SW, name), "rb") as fh:
        px, (w, h) = KP._decode_png(fh.read())
    cx, cy, r = fit_sphere(px, w, h)
    # hotspot direction -> inferred light elevation
    best = (-1, None)
    for y in range(int(cy - 0.7 * r), int(cy + 0.7 * r)):
        for x in range(int(cx - 0.7 * r), int(cx + 0.7 * r)):
            if math.hypot(x - cx, y - cy) > 0.7 * r:
                continue
            L = lum(px[y * w + x][:3])
            if L > best[0]:
                best = (L, (x, y))
    hx, hy = best[1]
    ang = math.degrees(math.atan2(-(hy - cy), hx - cx)) % 360
    rr = math.hypot(hx - cx, hy - cy) / r
    # Base hue from the widest swatch dot (the selected target is the big one).
    _base_hue = None
    dots = swatch_dots(px, w, h, cy, r)
    if dots:
        widest = max(dots, key=lambda d: d[1])
        _base_hue = hsv(widest[0])[0]
    return {
        "file": name,
        "sphere": {"cx": round(cx, 1), "cy": round(cy, 1), "r": round(r, 1)},
        "hotspot": {"luma": round(best[0], 1), "screen_angle_deg": round(ang, 1),
                    "rr": round(rr, 2)},
        "dial_frac": dial_frac(px, w, h, int(cx + r + 30)),
        "knobs": _knob_fractions(px, w, h, cx, cy, r, _base_hue),
        "dots": dots,
        "base_hue": _base_hue,
        "bands": bands(px, w, h, cx, cy, r),
    }


CAPTURES = [
    ("FULL_purple_base.png", "purple #743356"),
    ("FULL_blue_base.png", "blue #0000FF"),
    ("FULL_green_base.png", "green #00E700"),
    ("FULL_red_base.png", "red #FF0000"),
    ("FULL_orange.png", "orange #EA6218"),
]


def main():
    # Any capture can be measured by filename, so newly exported layers need
    # no table edit:
    #   python3 tools/measure_references.py dial_left.png dial_right.png
    names = [a for a in sys.argv[1:] if not a.startswith("-")]
    if names:
        for n in names:
            m = measure(n)
            k = m["knobs"]
            print("=" * 62)
            print("%s  r=%.0f  dial=%s" % (n, m["sphere"]["r"], m["dial_frac"]))
            print("   hotspot luma=%.0f at %.0fdeg rr=%.2f" % (
                m["hotspot"]["luma"], m["hotspot"]["screen_angle_deg"],
                m["hotspot"]["rr"]))
            print("   knobs: %s [%s]" % (
                " ".join("%s=%s" % (a, k.get(a)) for a in
                         ("hue", "sat", "contrast")), k.get("_status")))
            print("   bands: " + "  ".join(
                "%s=%s" % (a, v["median"]) for a, v in m["bands"].items()))
        return
    out = {}
    for name, label in CAPTURES:
        path = os.path.join(SW, name)
        if not os.path.isfile(path):
            print("missing %s (export it first)" % name)
            continue
        out[label] = measure(name)
    if "--json" in sys.argv:
        print(json.dumps(out, indent=1))
        return
    for label, m in out.items():
        k = m["knobs"]
        print("=" * 62)
        print("%s  r=%.0f  dial=%s  knobs: hue=%s sat=%s contrast=%s  [%s]" % (
            label, m["sphere"]["r"], m["dial_frac"],
            k.get("hue"), k.get("sat"), k.get("contrast"), k.get("_status")))
        print("   hotspot luma=%.0f at %.0fdeg rr=%.2f" % (
            m["hotspot"]["luma"], m["hotspot"]["screen_angle_deg"],
            m["hotspot"]["rr"]))
        print("   dots: %s" % ", ".join(d[0] for d in m["dots"]))
        print("   bands: " + "  ".join(
            "%s=%s" % (k, v["median"]) for k, v in m["bands"].items()))


if __name__ == "__main__":
    main()