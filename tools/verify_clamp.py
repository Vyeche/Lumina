#!/usr/bin/env python3
"""Verify the exact clamp location and display processing order (#40).

Section 1 of the brief: confirm the reported path against the deployed
implementation rather than against my earlier reading of it. Records where
the contrast LUT is indexed, where Reinhard is applied, and whether each step
transforms RGB channels or luminance.

    python3 tools/verify_clamp.py
"""
import inspect
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "src", "Lumina"))
from color_engine import ColorEngine

OUT = os.path.expanduser("~/krita-pilot-swatches")


def show(label, needle, span=520):
    src = inspect.getsource(ColorEngine.render)
    i = src.find(needle)
    print("--- %s" % label)
    if i < 0:
        print("    NOT FOUND in render()")
        return
    body = src[i:i + span]
    for line in body.splitlines()[:14]:
        print("    | %s" % line.rstrip())
    print()


def main():
    print("=" * 72)
    print("1. Contrast LUT CONSTRUCTION  (color_engine._build_contrast_lut)")
    print("=" * 72)
    print(inspect.getsource(ColorEngine._build_contrast_lut))
    print("Scalar form of the same curve (color_engine._contrast_luma):")
    print(inspect.getsource(ColorEngine._contrast_luma))

    print("=" * 72)
    print("2. Contrast LUT LOOKUP  (color_engine._contrast_from_lut)")
    print("=" * 72)
    print(inspect.getsource(ColorEngine._contrast_from_lut))

    print("=" * 72)
    print("3. render() DISPLAY STAGE, in execution order")
    print("=" * 72)
    show("material -> contrast (luminance)", "Contrast via table lookup", 430)
    show("saturation / brightness", "Saturation / brightness", 320)
    show("rim", "Rim accent", 340)
    show("glow", "Glow accent", 300)
    show("Reinhard", "Inline Reinhard", 300)
    show("sRGB encode", "lin = output_linear", 420)

    print("=" * 72)
    print("4. EMPIRICAL confirmation of each step")
    print("=" * 72)
    e = ColorEngine(resolution=32)
    e.set_light_type("Sun")
    e.set_light_angle(302, 27)
    e.set_shadow_color((0.2, 0.1, 0.3))
    e.set_light_color((0.8, 0.4, 0.3))
    e.set_ambient(0.10)
    e.set_sky_bounce(0.0)
    e.set_ground_bounce(0.0)
    e.render((0.45, 0.2, 0.34), 32, 32)

    lut = e._contrast_lut
    last = len(lut) - 1
    print("contrast LUT: %d entries, domain luma [0,1], lut[last] = %.6f"
          % (len(lut), lut[-1]))
    print("lut[last] is 1.0 for every contrast setting, because")
    print("_contrast_luma returns 1.0 for luma >= 1.0 by construction.")
    for c in (0.5, 1.0, 2.0):
        t = ColorEngine(resolution=32)
        t.set_contrast(c)
        print("   contrast=%.1f -> lut[4095] = %.6f" % (c, t._contrast_lut[-1]))

    print()
    print("Inline clamp in render():  cl = luma if luma < 1.0 else 1.0")
    print("Therefore for luma > 1:  scale = lut[1.0] / luma = 1.0 / luma")
    print("so body luma is forced to exactly 1.0. Demonstrated:")
    print("   %-10s %-12s %-12s %-12s" % ("body_luma", "lut[cl]", "scale", "out_luma"))
    for bl in (0.4, 0.9, 1.0, 1.06, 3.62, 6.0):
        cl = min(bl, 1.0)
        idx = int(max(0.0, min(1.0, cl)) * last + 0.5)
        scale = lut[idx] / bl if bl > 1e-8 else 0.0
        print("   %-10.3f %-12.6f %-12.6f %-12.6f" % (bl, lut[idx], scale, bl * scale))

    print()
    print("Then Reinhard is applied PER CHANNEL (c/(1+c)), then sRGB per channel:")
    sl = e._srgb_lut()

    def enc(v):
        return int(sl[int(min(1.0, max(0.0, v)) * (len(sl) - 1) + 0.5)] * 255.0 + 0.5)
    for v in (0.5, 1.0, 1.06, 3.62, 6.0):
        print("   body %-6.3f -> Reinhard %.4f -> sRGB %d" % (v, v / (1 + v), enc(v / (1 + v))))

    print()
    print("CONCLUSION: ceiling is sRGB %d, reached whenever body luma >= 1.0."
          % enc(0.5))
    print("The contrast LUT encodes ONLY the endpoint-preserving power curve;")
    print("Reinhard is a separate, later, per-channel step. They must not be")
    print("conflated -- extending the contrast curve is not a tone mapper swap.")


if __name__ == "__main__":
    main()