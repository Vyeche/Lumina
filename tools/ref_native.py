#!/usr/bin/env python3
"""Shared helpers for native-reference measurement (#40, private).

Loads a layer PNG exported at its true native bounds (no canvas padding) and
provides sphere fitting, patch sampling, and a PNG writer so the tools never
need Pillow.
"""
import math
import os
import sys
import zlib
import struct

sys.path.insert(0, "/home/vye/Documents/G/GitrueNAS/MCP/KritaPilot")
import importlib.util

_spec = importlib.util.spec_from_file_location(
    "kp_test", "/home/vye/Documents/G/GitrueNAS/MCP/KritaPilot/test_mcp.py")
KP = importlib.util.module_from_spec(_spec)
sys.modules["kp_test"] = KP
_spec.loader.exec_module(KP)

NAT = os.path.expanduser("~/krita-pilot-swatches/native")
SW = os.path.expanduser("~/krita-pilot-swatches")

LUMA = lambda p: 0.2126 * p[0] + 0.7152 * p[1] + 0.0722 * p[2]
BAND_MID = tuple(range(11, 20))  # sRGB 0-255 midpoint for CIEDE-style use


# ---------------------------------------------------------------- image io
def load(path):
    """-> (flat [(r,g,b,a)], (w, h))."""
    with open(path, "rb") as fh:
        return KP._decode_png(fh.read())


def write_png(path, rows, scale=1):
    """rows: list of flat [r,g,b,...] pixel byte lists."""
    h = len(rows)
    w = len(rows[0]) // 3
    raw = b"".join(b"\x00" + bytes(r) for r in rows)

    def chunk(tag, data):
        blob = tag + data
        return (struct.pack(">I", len(data)) + blob +
                struct.pack(">I", zlib.crc32(blob) & 0xFFFFFFFF))

    out = (b"\x89PNG\r\n\x1a\n" +
           chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)) +
           chunk(b"IDAT", zlib.compress(raw)) +
           chunk(b"IEND", b""))
    with open(path, "wb") as fh:
        fh.write(out)
    return path


def crop_zoom(px, W, H, x0, y0, x1, y1, scale=4):
    rows = []
    for y in range(y0, y1):
        row = []
        for x in range(x0, x1):
            row += list(px[y * W + x][:3]) * scale
        for _ in range(scale):
            rows.append(row)
    return rows


# ---------------------------------------------------------------- geometry
def fit_sphere(px, W, H):
    """Fit from the widest horizontal chord.

    A bounding box is unusable: the coloured slider bars below the sphere
    extend it and inflate the radius, which contaminates every radial
    statistic derived from it.
    """
    def run_at(y):
        best = (0, None)
        x = 0
        while x < W:
            p = px[y * W + x]
            if p[3] < 250 or all(v > 200 for v in p[:3]):
                x += 1
                continue
            s = x
            while x < W:
                p = px[y * W + x]
                if p[3] < 250 or all(v > 200 for v in p[:3]):
                    break
                x += 1
            if x - s > best[0]:
                best = (x - s, (s, x - 1))
            x += 1
        return best

    cands = []
    for y in range(int(H * 0.55)):
        w, seg = run_at(y)
        if w and seg:
            cands.append((w, y, seg))
    if not cands:
        return None
    w, cy, seg = max(cands)
    return ((seg[0] + seg[1]) / 2.0, cy, w / 2.0)


def patch(px, W, H, cx, cy, half):
    """Median RGB(A) of a square patch; skips low-alpha pixels."""
    vals = []
    for y in range(int(cy - half), int(cy + half) + 1):
        for x in range(int(cx - half), int(cx + half) + 1):
            if 0 <= x < W and 0 <= y < H:
                p = px[y * W + x]
                if p[3] >= 250:
                    vals.append(tuple(p[:4]))
    if not vals:
        return None
    return tuple(sorted(v[i] for v in vals)[len(vals) // 2] for i in range(4))


def ray_luma(px, W, H, cx, cy, r, deg, fracs, half=3):
    """Median luma at radii `fracs` along screen direction `deg` (y up)."""
    la = math.radians(deg)
    out = []
    for f in fracs:
        x = cx + math.cos(la) * r * f
        y = cy - math.sin(la) * r * f
        box = []
        for dy in range(-half, half + 1):
            for dx in range(-half, half + 1):
                xi, yi = int(round(x)) + dx, int(round(y)) + dy
                if 0 <= xi < W and 0 <= yi < H:
                    p = px[yi * W + xi]
                    if p[3] >= 250:
                        box.append(tuple(p[:3]))
        if not box:
            out.append(None)
            continue
        box.sort(key=LUMA)
        out.append(box[len(box) // 2])
    return out


def rgb_of(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def hex_of(rgb):
    return "#%02x%02x%02x" % tuple(int(round(max(0, min(255, c)))) for c in rgb[:3])