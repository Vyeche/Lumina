#!/usr/bin/env python3
"""Dial + hotspot survey across every reference capture (#40, private).

Reads the native exports (exact layer bounds, no canvas padding) and, per
capture, reports:
  * fitted sphere
  * hotspot direction from a top-decile luminance centroid (robust to JPEG
    noise, unlike a single brightest pixel) plus the single-pixel maximum
  * the bottom dial fraction
  * radial band medians

No N.L sector split: the reference light direction is unknown. No knob
guesses: unreliability is reported, not filled in.
"""
import json
import math
import os
import sys

KGP = "/home/vye/Documents/G/GitrueNAS/MCP/KritaPilot"
sys.path.insert(0, KGP)
import importlib.util
_s = importlib.util.spec_from_file_location(
    "kp_test", os.path.join(KGP, "test_mcp.py"))
KP = importlib.util.module_from_spec(_s)
sys.modules["kp_test"] = KP
_s.loader.exec_module(KP)

NAT = os.path.expanduser("~/krita-pilot-swatches/native")
BANDS = ((0.0, 0.2), (0.3, 0.5), (0.5, 0.7), (0.7, 0.8), (0.85, 0.93))
lum = lambda p: 0.2126 * p[0] + 0.7152 * p[1] + 0.0722 * p[2]
sat = lambda p: max(p[:3]) - min(p[:3])


def fit_sphere(px, w, h):
    """Fit the sphere from its widest horizontal chord.

    A bounding box is unusable here: the capture also contains the coloured
    slider bars below the sphere, which extend the box and inflate the
    radius. The sphere's centre row is instead the row with the longest
    contiguous non-card run, and that run's width is the diameter.
    """
    def run_at(y):
        best = (0, None)
        x = 0
        while x < w:
            p = px[y * w + x]
            card = p[3] < 250 or all(v > 200 for v in p[:3])
            if card:
                x += 1
                continue
            s = x
            while x < w:
                p = px[y * w + x]
                if p[3] < 250 or all(v > 200 for v in p[:3]):
                    break
                x += 1
            if x - s > best[0]:
                best = (x - s, (s, x - 1))
            x += 1
        return best

    # Sphere sits in the upper part; ignore rows dominated by UI chrome.
    top = int(h * 0.55)
    cand = []
    for y in range(0, top):
        width, seg = run_at(y)
        if width and seg:
            cand.append((width, y, seg))
    if not cand:
        return None
    width, cy, seg = max(cand)
    r = width / 2.0
    cx = (seg[0] + seg[1]) / 2.0
    return (cx, cy, r)


def hotspot(px, w, h, cx, cy, r):
    """Centroid of pixels at >=90% of peak luminance inside 0.85r.

    One metric, used identically for the reference captures and for Lumina
    (tools/fit_light_geometry.py). A top-decile centroid collapses to the
    centre when the lobe is broad; a single-pixel maximum is fragile under
    JPEG clipping. Thresholding at 0.9*peak is defined for both.
    """
    vals = []
    for y in range(int(cy - 0.85 * r), int(cy + 0.85 * r)):
        for x in range(int(cx - 0.85 * r), int(cx + 0.85 * r)):
            if math.hypot(x - cx, y - cy) > 0.85 * r:
                continue
            p = px[y * w + x]
            if p[3] < 250:
                continue
            vals.append((lum(p[:3]), x - cx, y - cy))
    if not vals:
        return None
    peak = max(v[0] for v in vals)
    thr = peak * 0.9
    hot = [v for v in vals if v[0] >= thr]
    if not hot:
        hot = [max(vals)]
    tw = sum(v[0] for v in hot)
    dx = sum(v[1] * v[0] for v in hot) / tw
    dy = sum(v[2] * v[0] for v in hot) / tw
    ang = math.degrees(math.atan2(-dy, dx)) % 360
    return {"dir_deg": round(ang, 1), "rr": round(math.hypot(dx, dy) / r, 3),
            "peak_luma": round(peak, 1), "n_hot": len(hot),
            "area_frac": round(len(hot) / float(len(vals)), 3)}


def dial(px, w, h, xmax):
    best = None
    for y in range(int(h * 0.45), h):
        xs = [x for x in range(0, min(w, xmax))
              if not all(v > 235 for v in px[y * w + x][:3])]
        if not xs:
            continue
        l, r = min(xs), max(xs)
        if r - l < xmax * 0.25:
            continue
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
        f = (kx - l) / float(r - l)
        if 0.02 < f < 0.98:
            if best is None or len(b) > best[1]:
                best = (f, len(b), y)
    return round(best[0], 4) if best else None


def bands(px, w, h, cx, cy, r):
    out = {}
    for lo, hi in BANDS:
        v = [lum(px[y * w + x][:3]) for y in range(int(cy - r), int(cy + r))
             for x in range(int(cx - r), int(cx + r))
             if lo <= math.hypot(x - cx, y - cy) / r <= hi]
        v.sort()
        out["%.2f-%.2f" % (lo, hi)] = round(v[len(v) // 2], 1) if v else None
    return out


def has_panel(px, w, h, cx, cy, r):
    """True if the capture includes the settings panel below the sphere.

    Must be checked *below* the fitted sphere: the sphere itself is highly
    saturated, so a naive saturation test over the whole image reports a
    panel on every capture. A real panel has light card chrome and slider
    tracks under the sphere.
    """
    y0 = int(cy + r + 20)
    if y0 >= h - 5:
        return False
    light = 0
    for y in range(y0, min(h, y0 + 40)):
        for x in range(0, min(w, int(cx + r + 30))):
            p = px[y * w + x]
            if p[3] >= 250 and min(p[:3]) > 225:
                light += 1
    return light > (min(w, int(cx + r + 30)) * 10)


def measure(path):
    with open(path, "rb") as fh:
        px, (w, h) = KP._decode_png(fh.read())
    c = fit_sphere(px, w, h)
    if not c:
        return {"file": os.path.basename(path), "error": "no sphere"}
    cx, cy, r = c
    panel = has_panel(px, w, h, cx, cy, r)
    return {"file": os.path.basename(path), "size": [w, h],
            "sphere": [round(cx, 1), round(cy, 1), round(r, 1)],
            "panel": panel,
            "hotspot": hotspot(px, w, h, cx, cy, r),
            # Only meaningful where a panel actually exists.
            "dial": dial(px, w, h, int(cx + r + 30)) if panel else None,
            "bands": bands(px, w, h, cx, cy, r)}


def main():
    rows = []
    for n in sorted(os.listdir(NAT)):
        if not n.endswith(".png") or n.startswith("Background"):
            continue
        rows.append(measure(os.path.join(NAT, n)))
    print("%-46s %4s %5s %6s %6s %6s" % ("capture", "pan", "dial", "dir", "rr", "peak"))
    for m in rows:
        if "error" in m:
            print("%-46s  %s" % (m["file"][:46], m["error"]))
            continue
        hs = m["hotspot"]
        print("%-46s %4s %5s %6.1f %6.2f %6.0f" % (
            m["file"][:46], "P" if m["panel"] else "-",
            m["dial"] if m["dial"] is not None else "-",
            hs["dir_deg"] if hs else -1, hs["rr"] if hs else -1,
            hs["peak_luma"] if hs else -1))
    dials = [m["dial"] for m in rows if m.get("dial") is not None]
    print("captures WITH panel: %d / %d" % (
        sum(1 for m in rows if m.get("panel")), len(rows)))
    dirs = [m["hotspot"]["dir_deg"] for m in rows if m.get("hotspot")]
    if dials:
        print("\ndial: n=%d min=%.3f max=%.3f spread=%.3f" % (
            len(dials), min(dials), max(dials), max(dials) - min(dials)))
    if dirs:
        print("hotspot dir: n=%d min=%.1f max=%.1f spread=%.1f deg" % (
            len(dirs), min(dirs), max(dirs), max(dirs) - min(dirs)))
    if "--json" in sys.argv:
        print(json.dumps(rows, indent=1))


if __name__ == "__main__":
    main()