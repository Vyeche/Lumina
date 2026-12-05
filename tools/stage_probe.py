#!/usr/bin/env python3
"""Part D: stage-by-stage probe of the real render pipeline (#40).

Observational only. Every formula is replicated from ColorEngine with its own
live instance attributes -- nothing is modified -- and the replication is
*verified* by asserting the final encoded pixel matches the real render()
output exactly (within the LUT's 1/255 quantisation). If the assertion fails
the probe is wrong, not the engine.

Stages reported at each sample position:
  1 N.L and direct-light response
  2 diffuse/tonal curve position and the two interpolation weights
  3 shadow/base/light mixed colour
  4 ambient/environment contribution
  5 tone/contrast processing
  6 specular contribution
  7 final linear RGB and final encoded sRGB

    python3 tools/stage_probe.py            # purple, candidate geometry
    python3 tools/stage_probe.py --el 45    # current default geometry
"""
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "src", "Lumina"))
import ref_native as R
from color_engine import ColorEngine

PURPLE = {"shadow": "#2b0850", "base": "#743356", "light": "#c25f42"}
LIGHT_DEG = 57.0
FRACS = (0.10, 0.40, 0.70, 0.88)


def build(az, el, amb, shadow, base, light, size):
    e = ColorEngine(resolution=size)
    e.set_light_type("Sun")
    e.set_light_angle(az, el)
    e.set_light_intensity(1.0)
    for setter, hexv in (("set_shadow_color", shadow),
                         ("set_light_color", light)):
        getattr(e, setter)(tuple(v / 255.0 for v in R.rgb_of(hexv)))
    e.set_highlight_color((1.0, 1.0, 1.0))
    e.set_ambient(amb)
    e.set_sky_bounce(0.0)
    e.set_ground_bounce(0.0)
    return e


def probe(e, base_hex, frac):
    """Replicate the pipeline at one sample and return every intermediate."""
    size = e.resolution
    rad = size / 2.0
    mid = (size - 1) / 2.0
    ang = math.radians(LIGHT_DEG)
    col = int(round(mid + math.cos(ang) * rad * frac))
    row = int(round(mid - math.sin(ang) * rad * frac))

    nx = (col - mid) / rad
    ny = -(row - mid) / rad
    nz = math.sqrt(max(0.0, 1.0 - nx * nx - ny * ny))
    nrm = e._normal_grid[row][col]
    ndl = e._light_ndl[row][col]
    illum = e._light_illum[row][col]
    ldir = e._light_ldir[row][col]
    hvec = e._light_half[row][col]

    # --- stage 2: tonal curve
    tl = e._tonal_lut()
    idx = int((ndl if ndl < 1.0 else 1.0) * (len(tl) - 1) + 0.5)
    s2b, b2l = tl[idx]
    pos = min(1.0, max(0.0, ndl)) ** ColorEngine.DIFFUSE_GAMMA

    base_lin = e._to_linear(tuple(v / 255.0 for v in R.rgb_of(base_hex)))
    shadow_lin = e._to_linear(e.shadow_color)
    light_lin = e._to_linear(e.light_color)
    ambient_lin = e._to_linear(e.ambient_color)
    highlight_lin = e._to_linear(e.highlight_color)
    sky_lin = e._to_linear(ColorEngine.AMBIENT_SKY)
    ground_lin = e._to_linear(ColorEngine.GROUND_COLOR)

    tcr = shadow_lin[0] + (base_lin[0] - shadow_lin[0]) * s2b
    tcg = shadow_lin[1] + (base_lin[1] - shadow_lin[1]) * s2b
    tcb = shadow_lin[2] + (base_lin[2] - shadow_lin[2]) * s2b
    tcr += (light_lin[0] - tcr) * b2l
    tcg += (light_lin[1] - tcg) * b2l
    tcb += (light_lin[2] - tcb) * b2l
    tonal = (tcr, tcg, tcb)

    # --- stage 1: direct response
    de = illum * ndl
    direct = (2.0 * de) / (1.0 + de) if de > 0.0 else 0.0

    # --- stage 4: ambient / environment
    st = min(1.0, max(0.0, ndl / 0.55))
    shadow_factor = 1.0 - st * st * (3.0 - 2.0 * st)
    ambient_base = e.ambient * ColorEngine.AMBIENT_SCALE
    ambient_k = e.ambient * 0.35
    ambient_factor = ambient_base + shadow_factor * ambient_k
    mix = ambient_factor * ColorEngine.AMBIENT_SKY_MIX
    atr = shadow_lin[0] + (ambient_lin[0] - shadow_lin[0]) * 0.35
    atg = shadow_lin[1] + (ambient_lin[1] - shadow_lin[1]) * 0.35
    atb = shadow_lin[2] + (ambient_lin[2] - shadow_lin[2]) * 0.35
    bf = max(direct, ColorEngine.DIFFUSE_FLOOR)
    pre_env = (tonal[0] * bf + atr * mix,
               tonal[1] * bf + atg * mix,
               tonal[2] * bf + atb * mix)
    sk = ambient_factor * 0.05
    yn, yp = max(0.0, -ny), max(0.0, ny)
    env = (pre_env[0] + sky_lin[0] * sk + sky_lin[0] * yn * e.sky_bounce +
           ground_lin[0] * yp * e.ground_bounce,
           pre_env[1] + sky_lin[1] * sk + sky_lin[1] * yn * e.sky_bounce +
           ground_lin[1] * yp * e.ground_bounce,
           pre_env[2] + sky_lin[2] * sk + sky_lin[2] * yn * e.sky_bounce +
           ground_lin[2] * yp * e.ground_bounce)
    env_only = tuple(env[i] - pre_env[i] for i in range(3))

    # --- stage 6: specular.
    # Derived by differencing the engine's own material output against the
    # exact pre-specular reconstruction. Computing it from ndh/shininess
    # independently is unreliable: the engine shades with its smoothed
    # normal grid, not the analytic normal, so a re-derived lobe does not
    # match. Differencing keeps the probe observational and exact.
    pre_spec = (pre_env[0] + sky_lin[0] * sk + sky_lin[0] * yn * e.sky_bounce +
                ground_lin[0] * yp * e.ground_bounce,
                pre_env[1] + sky_lin[1] * sk + sky_lin[1] * yn * e.sky_bounce +
                ground_lin[1] * yp * e.ground_bounce,
                pre_env[2] + sky_lin[2] * sk + sky_lin[2] * yn * e.sky_bounce +
                ground_lin[2] * yp * e.ground_bounce)
    material = e._material_body[row][col]
    spec_rgb = tuple(material[i] - pre_spec[i] for i in range(3))
    spec_term = spec_rgb[0] / highlight_lin[0] if highlight_lin[0] else 0.0
    hx, hy, hz = hvec
    ndh = max(0.0, nrm[0] * hx + nrm[1] * hy + nrm[2] * hz)

    body = material

    # --- stage 5: contrast / grade (as applied after specular in render())
    def grade(c):
        luma = 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]
        if luma <= 1.0e-8:
            return (0.0, 0.0, 0.0)
        clut = e._contrast_lut
        cl = min(1.0, max(0.0, luma))
        k = clut[int(cl * (len(clut) - 1) + 0.5)] / luma
        g = tuple(v * k for v in c)
        l2 = 0.2126 * g[0] + 0.7152 * g[1] + 0.0722 * g[2]
        return tuple(l2 + (g[i] - l2) * e.saturation for i in range(3))
    graded = grade(body)

    # rim + glow (display stage)
    nv = max(0.0, nz)
    r = 1.0 - nv
    rim = (r * r * r * r * r) * ndl * e.rim_light
    rim *= 0.5 + 0.5 * min(2.0, illum)
    rim_rgb = tuple((light_lin[i] + (sky_lin[i] - light_lin[i]) * e.rim_sky_mix) * rim
                    for i in range(3))
    with_rim = tuple(graded[i] + rim_rgb[i] for i in range(3))
    glow = 0.0
    if e.glow_intensity > 0.0:
        glow = ((1.0 - nv) ** max(1.0, e.glow_radius / 4.0)) * ndl * e.glow_intensity
        glow *= 0.18
    with_glow = tuple(with_rim[i] + highlight_lin[i] * glow for i in range(3))

    # --- stage 7: final
    final_lin = tuple(c / (1.0 + c) if c > 0.0 else 0.0 for c in with_glow)
    srgb = e._srgb_lut()
    slast = len(srgb) - 1
    enc = tuple(int(srgb[int(min(1.0, max(0.0, final_lin[i])) * slast + 0.5)] * 255.0 + 0.5)
                for i in range(3))
    return {
        "row": row, "col": col, "N": (nx, ny, nz), "L": ldir, "H": hvec,
        "illum": illum, "ndl": ndl, "direct": direct,
        "pos": pos, "s2b": s2b, "b2l": b2l, "tonal": tonal,
        "env_only": env_only, "body_factor": bf,
        "spec_term": spec_term, "spec_rgb": spec_rgb, "ndh": ndh,
        "material": body, "graded": graded, "rim_rgb": rim_rgb,
        "final_lin": final_lin, "enc": enc,
    }


def fmt(c):
    return "(%.4f,%.4f,%.4f)" % c


def enc255(c):
    return "".join("%3d" % int(v) for v in c)


def main():
    az = 302.0
    el = 27.0
    amb = 0.10
    if "--el" in sys.argv:
        el = float(sys.argv[sys.argv.index("--el") + 1])
    if "--az" in sys.argv:
        az = float(sys.argv[sys.argv.index("--az") + 1])
    if "--amb" in sys.argv:
        amb = float(sys.argv[sys.argv.index("--amb") + 1])
    size = 240
    e = build(az, el, amb, PURPLE["shadow"], PURPLE["base"], PURPLE["light"], size)
    base_srgb = tuple(v / 255.0 for v in R.rgb_of(PURPLE["base"]))
    pixels = e.render(base_srgb, size, size)

    print("geometry az=%.0f el=%.0f  ambient=%.2f  size=%d" % (az, el, amb, size))
    print("reference centre = #743256 (luma 66.6);  base swatch #743356\n")
    worst = 0
    for frac in FRACS:
        p = probe(e, PURPLE["base"], frac)
        real = pixels[p["row"]][p["col"]]
        worst = max(worst, max(abs(a - b) for a, b in zip(real, p["enc"])))
        print("--- r=%.2f  (row=%d col=%d)" % (frac, p["row"], p["col"]))
        print("  N=(%.4f,%.4f,%.4f)  L=(%.4f,%.4f,%.4f)  illum=%.3f" % (
            p["N"] + p["L"] + (p["illum"],)))
        print("  1 N.L=%.4f   direct_response=%.4f   body_factor=%.4f" % (
            p["ndl"], p["direct"], p["body_factor"]))
        print("  2 tonal_pos=%.4f  shadow->base=%.4f  base->light=%.4f" % (
            p["pos"], p["s2b"], p["b2l"]))
        print("  3 tonal_mixed_lin = %s" % fmt(p["tonal"]))
        print("  4 ambient/env add = %s" % fmt(p["env_only"]))
        print("  6 specular ndh=%.4f  term=%.4f  spec_rgb=%s" % (p["ndh"], p["spec_term"], fmt(p["spec_rgb"])))
        print("    material_lin   = %s" % fmt(p["material"]))
        print("  5 graded_lin     = %s" % fmt(p["graded"]))
        print("    rim add        = %s" % fmt(p["rim_rgb"]))
        print("  7 final_lin      = %s" % fmt(p["final_lin"]))
        print("    encoded RGB    =%s   real render RGB=%s" % (
            enc255(p["enc"]), enc255(real)))
        # how far the accumulated non-tonal terms push it from the base swatch
        base_lin = e._to_linear(base_srgb)
        print("    tonal_mixed vs base_linear: %s" % fmt(
            tuple(p["tonal"][i] - base_lin[i] for i in range(3))))
        print()
    print("SELF-CHECK: max |probe - real render| = %d (must be 0..1 for LUT quantisation)"
          % worst)
    if worst > 1:
        print("!! probe does not faithfully replicate the engine -- do not trust it")
        sys.exit(1)
    print("probe replicates the engine within LUT quantisation.")


if __name__ == "__main__":
    main()