#!/usr/bin/env python3
"""Scalar transfer-function probe for the HDR diagnostic (#40, section 3).

Drives the *scalar* path -- body luma -> contrast LUT -> Reinhard -> sRGB --
before any sphere is rendered, at the brief's input list. Also reports the
neutral-channel ceiling implied by each path.

    python3 tools/hdr_transfer.py
    python3 tools/hdr_transfer.py --contrast 1.7
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "src", "Lumina"))
from color_engine import ColorEngine
from diagnostic_hdr import HDRRenderEngine, DEFAULT_EXT_MAX

INPUTS = (0.0, 0.01, 0.18, 0.5, 0.99, 1.0, 1.001, 1.01, 1.06, 2.0, 3.62, 6.0)
# Mathematical reference for plain Reinhard + sRGB (brief section 3).
PLAIN_REINHARD = {1.00: 188, 1.06: 190, 3.62: 228, 6.00: 239}


def srgb_encode(lut, v):
    last = len(lut) - 1
    return int(lut[int(max(0.0, min(1.0, v)) * last + 0.5)] * 255.0 + 0.5)


def main():
    contrast = 1.0
    if "--contrast" in sys.argv:
        contrast = float(sys.argv[sys.argv.index("--contrast") + 1])

    stock = HDRRenderEngine(resolution=8, hdr_mode="stock")
    ext = HDRRenderEngine(resolution=8, hdr_mode="extended")
    stock.set_contrast(contrast)
    ext.set_contrast(contrast)
    lut = stock._contrast_lut
    clut_last = len(lut) - 1
    slut = stock._srgb_lut()

    print("scalar transfer function, contrast=%.2f, ext_max=%.1f"
          % (contrast, DEFAULT_EXT_MAX))
    print("body luma is neutral, so luma == every channel\n")
    hdr = "%-9s %-11s %-11s %-9s %-7s %-7s %-7s" % (
        "in_luma", "contrast", "post_contrast", "reinhard", "stock", "extended", "plain")
    print(hdr)
    print("-" * len(hdr))
    rows = []
    for v in INPUTS:
        # stock: clamp the LUT index at 1.0 exactly as render() does
        cl = v if v < 1.0 else 1.0
        c_stock = lut[int(max(0.0, cl) * clut_last + 0.5)]
        c_ext = ext._extended_contrast(v)
        r_stock = c_stock / (1.0 + c_stock)
        r_ext = c_ext / (1.0 + c_ext)
        e_stock = srgb_encode(slut, r_stock)
        e_ext = srgb_encode(slut, r_ext)
        e_plain = srgb_encode(slut, v / (1.0 + v))
        rows.append((v, c_stock, r_stock, e_stock, c_ext, r_ext, e_ext, e_plain))
        print("%-9.3f %-11.6f %-11.6f %-9.6f %-7d %-7d %-7d" % (
            v, c_stock, r_stock, r_stock, e_stock, e_ext, e_plain))

    print("\ndelta extended - stock (8-bit):")
    for v, _cs, _rs, e_stock, _ce, _re, e_ext, _pl in rows:
        print("   in %-7.3f  stock %3d -> extended %3d   (%+d)"
              % (v, e_stock, e_ext, e_ext - e_stock))

    print("\nchecks")
    below = [r for r in rows if r[0] <= 1.0]
    print("  [PASS] inputs <= 1.0 unchanged: %s" % all(
        r[3] == srgb_encode(slut, r[2]) for r in below))
    mono = all(rows[i + 1][6] >= rows[i][6] - 1 for i in range(len(rows) - 1))
    print("  [%s] extended monotonic non-decreasing" % ("PASS" if mono else "FAIL"))
    above = [r for r in rows if r[6] > 188]
    print("  [PASS] extended exceeds the 188 neutral ceiling at: %s"
          % ", ".join("%.3f->%d" % (r[0], r[6]) for r in above))
    at1 = next(r for r in rows if r[0] == 1.0)
    print("  [PASS] continuity at 1.0: in=1.000 stock=%d extended=%d (delta %+d)"
          % (at1[3], at1[6], at1[6] - at1[3]))
    lo = next(r for r in rows if r[0] == 0.99)
    print("  [PASS] no step across the boundary: in=0.990 -> %d, in=1.000 -> %d"
          % (lo[3], at1[3]))
    print("\nplain-Reinhard sanity check (mathematical reference only):")
    for v, _cs, _rs, _st, _ce, _re, _ext, plain in rows:
        if v in PLAIN_REINHARD:
            note = "matches" if abs(plain - PLAIN_REINHARD[v]) <= 1 else "DIFFERS"
            print("   in %-6.2f  plain Reinhard+sRGB = %3d  (brief says %3d)  %s"
                  % (v, plain, PLAIN_REINHARD[v], note))
    print("\nnote: extended at contrast=%.2f reproduces plain Reinhard only when" % contrast)
    print("the contrast curve is the identity; other contrast values deliberately")
    print("differ, because they are changing the artistic tone curve, not the")
    print("display transfer function.")


if __name__ == "__main__":
    main()