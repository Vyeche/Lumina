"""mascot_props.py -- things a helper can wear: a bow, a party hat...

Each prop is one function ``draw(p, skin, color, pose)``. It draws in the
same base space as the skin (see mascot_skins.py), placed by the skin's
anchors (head_top, head_w, eye_y, eye_dx, neck_y), so every prop fits every
helper. Add one with ``register("key", "Name", draw)``.
"""

import math
from typing import Callable, Dict, List, Tuple

from PyQt5.QtCore import QPointF, QRectF, Qt
from PyQt5.QtGui import QColor, QPainter, QPainterPath, QPen

PROPS: Dict[str, Tuple[str, Callable]] = {}

# Accessory colours offered in Settings. "light" follows the Light colour.
COLORS: List[Tuple[str, str]] = [
    ("light", "Light colour"), ("#ff8fb1", "Pink"), ("#7fb2ff", "Blue"),
    ("#ffd166", "Gold"), ("#7fe0b8", "Mint"), ("#c39bff", "Lilac"), ("#ff6b6b", "Red"),
]


def register(key: str, name: str, draw: Callable) -> None:
    PROPS[key] = (name, draw)


def choices() -> List[Tuple[str, str]]:
    return [("none", "None")] + [(k, v[0]) for k, v in PROPS.items()]


def draw(p: QPainter, key: str, skin, color: QColor, pose) -> None:
    entry = PROPS.get(key)
    if entry is None:
        return
    p.save()
    try:
        entry[1](p, skin, QColor(color), pose)
    finally:
        p.restore()


def _edge(color: QColor) -> QPen:
    return QPen(QColor(color).darker(150), 0.7)


def _bow(p, skin, c, pose):
    x, y = skin.head_w * 0.55, skin.head_top + 2.0
    p.translate(x, y)
    p.rotate(18)
    p.setPen(_edge(c))
    p.setBrush(c)
    for s in (-1, 1):
        wing = QPainterPath(QPointF(0, 0))
        wing.cubicTo(QPointF(4.5 * s, -4.2), QPointF(6.5 * s, -1.5), QPointF(5.8 * s, 0.6))
        wing.cubicTo(QPointF(5.2 * s, 3.4), QPointF(2.5 * s, 2.2), QPointF(0, 0))
        p.drawPath(wing)
    p.setBrush(c.lighter(115))
    p.drawEllipse(QPointF(0, 0), 1.5, 1.5)


def _party_hat(p, skin, c, pose):
    p.translate(skin.head_w * 0.25, skin.head_top + 1.5)
    p.rotate(14)
    hat = QPainterPath(QPointF(-4.2, 0))
    hat.lineTo(QPointF(0, -10.5))
    hat.lineTo(QPointF(4.2, 0))
    hat.quadTo(QPointF(0, 1.4), QPointF(-4.2, 0))
    p.setPen(_edge(c))
    p.setBrush(c)
    p.drawPath(hat)
    p.setPen(QPen(QColor(255, 255, 255, 200), 1.0))
    p.drawLine(QPointF(-2.6, -3.2), QPointF(1.8, -4.8))
    p.drawLine(QPointF(-1.2, -6.6), QPointF(1.0, -7.4))
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(255, 255, 255))
    p.drawEllipse(QPointF(0, -10.8), 1.6 + 0.2 * math.sin(pose.now * 6), 1.6)


def _flower(p, skin, c, pose):
    p.translate(-skin.head_w * 0.6, skin.head_top + 2.6)
    p.rotate(pose.now * 8 % 360 if pose.happy > 0.3 else 0)
    p.setPen(_edge(c))
    p.setBrush(c)
    for k in range(5):
        a = k * 2 * math.pi / 5
        p.drawEllipse(QPointF(math.cos(a) * 2.2, math.sin(a) * 2.2), 1.7, 1.7)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(255, 220, 110))
    p.drawEllipse(QPointF(0, 0), 1.4, 1.4)


def _scarf(p, skin, c, pose):
    y = skin.neck_y
    w = skin.head_w * 0.95
    p.setPen(_edge(c))
    p.setBrush(c)
    band = QPainterPath(QPointF(-w, y - 1.2))
    band.quadTo(QPointF(0, y + 2.6), QPointF(w, y - 1.2))
    band.lineTo(QPointF(w, y + 1.4))
    band.quadTo(QPointF(0, y + 5.2), QPointF(-w, y + 1.4))
    band.closeSubpath()
    p.drawPath(band)
    sway = 0.8 * math.sin(pose.now * 2.4)
    # the loose end hangs straight down, whichever way the head is tipped
    # (the local direction that lands straight down on screen, mirrored or not)
    t = p.transform()
    det = t.m11() * t.m22() - t.m12() * t.m21()
    vx, vy = (-t.m21() / det, t.m11() / det) if abs(det) > 1e-9 else (0.0, 1.0)
    p.save()
    p.translate(w * 0.45, y + 2.4)
    p.rotate(math.degrees(math.atan2(-vx, vy)))
    p.translate(-w * 0.45, -(y + 2.4))
    d = getattr(skin, "dangle", 1.0)          # lying down, it can't hang so far
    tail = QPainterPath(QPointF(w * 0.45, y + 2.4))
    tail.lineTo(QPointF(w * 0.45 + 3.0 * d + sway * d, y + 2.4 + 7.1 * d))
    tail.lineTo(QPointF(w * 0.45 + 0.2 + sway * d, y + 2.4 + 7.5 * d))
    tail.lineTo(QPointF(w * 0.45 - 2.2, y + 3.2))
    tail.closeSubpath()
    p.drawPath(tail)
    p.restore()


def _glasses(p, skin, c, pose):
    pen = QPen(QColor(c).darker(130), 0.9)
    p.setPen(pen)
    p.setBrush(QColor(255, 255, 255, 40))
    r = getattr(skin, "eye_r", 2.9)
    for s in (-1, 1):
        p.drawEllipse(QPointF(skin.eye_dx * s, skin.eye_y), r, r)
    p.drawLine(QPointF(-skin.eye_dx + r, skin.eye_y), QPointF(skin.eye_dx - r, skin.eye_y))


def _bow_tie(p, skin, c, pose):
    y = skin.neck_y + 1.2
    p.setPen(_edge(c))
    p.setBrush(c)
    for s in (-1, 1):
        wing = QPainterPath(QPointF(0, y))
        wing.lineTo(QPointF(4.2 * s, y - 2.4))
        wing.lineTo(QPointF(4.2 * s, y + 2.4))
        wing.closeSubpath()
        p.drawPath(wing)
    p.drawEllipse(QPointF(0, y), 1.2, 1.2)


register("bow", "Bow", _bow)
register("party_hat", "Party hat", _party_hat)
register("flower", "Flower", _flower)
register("scarf", "Scarf", _scarf)
register("glasses", "Glasses", _glasses)
register("bow_tie", "Bow tie", _bow_tie)
