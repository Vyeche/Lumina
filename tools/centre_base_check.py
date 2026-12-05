#!/usr/bin/env python3
"""Part B: does the reference centre actually reproduce the base swatch? (#40)

Equal luma is not equal colour. This reports the reference centre patch, the
sampled swatch dots (JPEG-shifted), the nominal layer-label hexes, RGB and
CIEDE2000 differences, and -- for the same image position -- Lumina's
surface normal, light vector, N.L, tonal weights and mixed colour.

Decision rule implemented at the end: if the tonal weights already select the
base endpoint (shadow_to_base == 1 and base_to_light == 0) then interpolation
colour space cannot explain a mismatch at that pixel.

    python3 tools/centre_base_check.py
"""
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "src", "Lumina"))
import ref_native as R
from color_engine import ColorEngine

CAPTURE = "Color_base_Purple_743356.jpeg.png"
NOMINAL = {"shadow": "#2b0850", "base": "#743356", "light": "#c25f42"}
LIGHT_DEG = 57.0


# ------------------------------------------------------------------ colour
def srgb_to_lab(rgb255):
    def lin(c):
        c /= 255.0
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = (lin(v) for v in rgb255[:3])
    X = 0.4124564 * r + 0.3575761 * g + 0.1804375 * b
    Y = 0.2126729 * r + 0.7151522 * g + 0.0721750 * b
    Z = 0.0193339 * r + 0.1191920 * g + 0.9503041 * b
    Xn, Yn, Zn = 0.95047, 1.0, 1.08883

    def f(t):
        return t ** (1.0 / 3.0) if t > 216.0 / 24389.0 else (841.0 / 108.0) * t + 4.0 / 29.0
    fx, fy, fz = f(X / Xn), f(Y / Yn), f(Z / Zn)
    return (116 * fy - 16, 500 * (fx - fy), 200 * (fy - fz))


def ciede2000(lab1, lab2):
    L1, a1, b1 = lab1
    L2, a2, b2 = lab2
    kL = kC = kH = 1.0
    C1 = math.hypot(a1, b1)
    C2 = math.hypot(a2, b2)
    Cb = (C1 + C2) / 2.0
    G = 0.5 * (1 - math.sqrt(Cb ** 7 / (Cb ** 7 + 25.0 ** 7))) if Cb > 0 else 0.5
    a1p, a2p = (1 + G) * a1, (1 + G) * a2
    C1p, C2p = math.hypot(a1p, b1), math.hypot(a2p, b2)
    h1p = math.degrees(math.atan2(b1, a1p)) % 360 if C1p > 0 else 0.0
    h2p = math.degrees(math.atan2(b2, a2p)) % 360 if C2p > 0 else 0.0

    def hp(h, ap, cp):
        if cp == 0:
            return h
        if h < 0:
            h += 360
        if ap < 0 and h > h:
            h -= 360
        return h
    h1p, h2p = hp(h1p, a1p, C1p), hp(h2p, a2p, C2p)
    dLp = L2 - L1
    dCp = C2p - C1p
    if C1p * C2p == 0:
        dhp = 0.0
    elif abs(h2p - h1p) <= 180:
        dhp = h2p - h1p
    elif h2p - h1p > 180:
        dhp = h2p - h1p - 360
    else:
        dhp = h2p - h1p + 360
    dHp = 2 * math.sqrt(C1p * C2p) * math.sin(math.radians(dhp) / 2)
    Lbp = (L1 + L2) / 2.0
    Cbp = (C1p + C2p) / 2.0
    if C1p * C2p == 0:
        hbp = h1p + h2p
    elif abs(h1p - h2p) <= 180:
        hbp = (h1p + h2p) / 2.0
    elif h1p + h2p < 360:
        hbp = (h1p + h2p + 360) / 2.0
    else:
        hbp = (h1p + h2p - 360) / 2.0
    T = (1 - 0.17 * math.cos(math.radians(hbp - 30)) +
         0.24 * math.cos(math.radians(2 * hbp)) +
         0.32 * math.cos(math.radians(3 * hbp + 6)) -
         0.20 * math.cos(math.radians(4 * hbp - 63)))
    dTh = 30 * math.exp(-(((hbp - 275) / 25.0) ** 2))
    Rc = 2 * math.sqrt(Cbp ** 7 / (Cbp ** 7 + 25.0 ** 7)) if Cbp > 0 else 0.0
    Sl = 1 + (0.015 * (Lbp - 50) ** 2) / math.sqrt(20 + (Lbp - 50) ** 2)
    Sc = 1 + 0.045 * Cbp
    Sh = 1 + 0.015 * Cbp * T
    Rt = -math.sin(math.radians(2 * dTh)) * Rc
    return math.sqrt((dLp / (kL * Sl)) ** 2 + (dCp / (kC * Sc)) ** 2 +
                    (dHp / (kH * Sh)) ** 2 + Rt * (dCp / (kC * Sc)) * (dHp / (kH * Sh)))


def rgb_diff(a, b):
    return tuple(int(round(x)) - int(round(y)) for x, y in zip(a[:3], b[:3]))


def report(label, measured, nominal_hex):
    nom = R.rgb_of(nominal_hex)
    print("  %-14s sampled=%s luma=%5.1f | nominal=%s luma=%5.1f" % (
        label, R.hex_of(measured), R.LUMA(measured), nominal_hex, R.LUMA(nom)))
    print("  %-14s dRGB=%s  dE00=%.2f" % (
        "", rgb_diff(measured, nom),
        ciede2000(srgb_to_lab(measured), srgb_to_lab(nom))))


def main():
    path = os.path.join(R.NAT, CAPTURE)
    px, (W, H) = R.load(path)
    cx, cy, r = R.fit_sphere(px, W, H)
    print("source: %s  (%dx%d)  sphere cx=%.1f cy=%.1f r=%.1f" % (CAPTURE, W, H, cx, cy, r))

    # --- reference centre patch
    print("\n[A] reference sphere centre patch (7x7 median)")
    ctr = R.patch(px, W, H, cx, cy, 3)
    print("  centre RGB=%s luma=%.1f" % (R.hex_of(ctr), R.LUMA(ctr)))

    # --- sampled swatch dots (located from the zoomed panel crop)
    print("\n[B] sampled swatch dots vs nominal layer-label hexes")
    for label, (dx, dy) in (("shadow", (78, 380)), ("base", (169, 380)),
                            ("light", (263, 380))):
        got = R.patch(px, W, H, dx, dy, 2)
        report(label, got, NOMINAL[label])

    print("\n[C] reference centre vs each swatch")
    for label in ("shadow", "base", "light"):
        got = R.patch(px, W, H, {"shadow": 78, "base": 169, "light": 263}[label],
                      380, 2)
        print("  centre vs %-7s dRGB=%s dE00=%.2f" % (
            label, rgb_diff(ctr, got),
            ciede2000(srgb_to_lab(ctr), srgb_to_lab(got))))

    # --- Lumina at the matching sample
    print("\n[D] Lumina at the same image position (az302/el27, amb0.10)")
    S = 240
    e = ColorEngine(resolution=S)
    e.set_light_type("Sun")
    e.set_light_angle(302, 27)
    e.set_light_intensity(1.0)
    for setter, hexv in (("set_shadow_color", NOMINAL["shadow"]),
                         ("set_light_color", NOMINAL["light"])):
        getattr(e, setter)(tuple(v / 255.0 for v in R.rgb_of(hexv)))
    e.set_highlight_color((1.0, 1.0, 1.0))
    e.set_ambient(0.10)
    e.set_sky_bounce(0.0)
    e.set_ground_bounce(0.0)
    base_srgb = tuple(v / 255.0 for v in R.rgb_of(NOMINAL["base"]))
    rows = e.render(base_srgb, S, S)

    # position in render coords matching the reference ray start (r=0.10 at 57deg)
    frac = 0.10
    ang = math.radians(LIGHT_DEG)
    Rr = S / 2.0
    px_ = (S - 1) / 2.0 + math.cos(ang) * Rr * frac
    py_ = (S - 1) / 2.0 - math.sin(ang) * Rr * frac
    col, row = int(round(px_)), int(round(py_))
    nx = (col - (S - 1) / 2.0) / Rr
    ny = -(row - (S - 1) / 2.0) / Rr
    nz = math.sqrt(max(0.0, 1.0 - nx * nx - ny * ny))
    ldir, illum = e._light_for_surface(nx * Rr, ny * Rr, nz * Rr)
    ndl = max(0.0, nx * ldir[0] + ny * ldir[1] + nz * ldir[2])
    pos = min(1.0, max(0.0, ndl)) ** ColorEngine.DIFFUSE_GAMMA
    s2b, b2l = e._smoothstep(0.0, 0.62, pos), e._smoothstep(0.62, 1.0, pos)
    print("  sample r=%.2f at %.0f deg -> row=%d col=%d" % (frac, LIGHT_DEG, row, col))
    print("  normal N = (%.4f, %.4f, %.4f)" % (nx, ny, nz))
    print("  light L = (%.4f, %.4f, %.4f)  illuminance=%.4f" % (ldir + (illum,)))
    print("  N.L     = %.4f   tonal_position=%.4f" % (ndl, pos))
    print("  weights shadow->base=%.4f  base->light=%.4f" % (s2b, b2l))
    base_endpoint = (s2b >= 0.9999 and b2l <= 0.0001)
    print("  at exact base endpoint? %s" % base_endpoint)
    print("  output RGB=%s luma=%.1f" % (
        R.hex_of(rows[row][col]), R.LUMA(rows[row][col])))

    print("\n[DECISION RULE]")
    if base_endpoint:
        print("  weights sit exactly on the base endpoint -> interpolation colour")
        print("  space CANNOT explain any difference at this pixel. Investigate the")
        print("  later stages (direct response, ambient compositing, specular, tone).")
    else:
        print("  blend is between swatches -> both interpolation spaces must be")
        print("  tested (Part C).")


if __name__ == "__main__":
    main()