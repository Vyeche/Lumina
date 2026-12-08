"""mascot_skins.py -- what the helper sprite looks like.

Lumen's *behaviour* (flying, tips, tricks, sounds) lives in mascot.py; its
*look* lives here, as a skin. A new mascot is one small class:

    class Ember(Skin):
        key = "ember"                 # stored in Lumina.ini, never change it
        name = "Ember"                # shown in Settings and its menu
        blurb = "A little candle flame"

        def draw(self, p, pose):
            ...                       # paint the body with QPainter ``p``

    register(Ember())

The contract for ``draw``:

* The painter is already moved, scaled, tilted, squashed and spun for the
  current move (hops, flights, the faint, the barrel roll...). Draw the body
  upright, centred near (0, 0), inside a box of about 54 x 50 base units
  (x -27..27, y -24..26). Antennae, ears or a flame tip may reach y -20.
* ``pose`` says how to draw it this frame (see Pose): the Light colour,
  how much it glows, wing flap, where it looks, blinking, a happy face,
  X eyes while fainted, an open mouth while talking, asleep.
* Effects around the body (sparkles, the alert star, z's, juggling lights,
  the self-destruct burst, bubbles, the zap) are drawn by mascot.py for
  every skin, so a skin only draws the character itself.
* Keep it soft and friendly, in the spirit of Lumina; no image files are
  needed (everything is drawn), but a skin may load its own if it ships
  them next to this file.
"""

import math
from dataclasses import dataclass
from typing import Dict, List

from PyQt5.QtCore import QPointF, QRectF, Qt
from PyQt5.QtGui import (QColor, QLinearGradient, QPainter, QPainterPath, QPen,
                         QRadialGradient)


@dataclass
class Pose:
    """One frame's worth of how the mascot should look."""
    now: float = 0.0          # seconds, for anything that sways or shimmers
    light: QColor = None      # the Light target's colour: its glow
    glow: float = 1.0         # 0.5 asleep .. 1 normal .. 1.75 excited
    flap: float = 0.0         # -1..1 wing (or ear, or flicker) beat
    spread: float = 0.0       # 0..1 stretching: wings out
    look_x: float = 0.0       # eyes' offset, base units
    look_y: float = 0.0
    blink: float = 0.0        # 0 open .. 1 shut
    happy: float = 0.0        # 0..1 smiling eyes
    x_eyes: bool = False      # fainted: x x
    talking: bool = False     # mouth opening and closing
    asleep: bool = False
    sad: float = 0.0          # 0..1 teary (carried about too long)
    walk: float = 0.0         # walking: step phase (radians), 0 standing
    stir: float = 0.0         # 0..1 how lively the idle motion is (eases to 0 at rest)
    swish: float = 0.0        # 0..1 a tail swish (cats), envelope
    twitch: float = 0.0       # 0..1 a single ear flick, envelope
    carried: float = 0.0      # 0..1 held up by the pointer: hang limp
    swing: float = 0.0        # -1..1 sideways speed while carried; limbs lag it
    facing: float = 1.0       # walking: +1 heading right, -1 left
    head_x: float = 0.0       # -1..1 the head's turn toward the pointer
    head_y: float = 0.0       # (eased after the eyes; skins use ~12% of it)
    ear_x: float = 0.0        # the ear tips' turn, trailing head_x
    perk: float = 0.0         # 0..1 ears forward: curious
    # A whole-body move (a skin draws the ones it knows, and ignores the
    # rest): its name and how far through it is, 0..1. Names: "bow" (a
    # stretch), "yawn", "groom", "knead", "flop", "crouch", "air", "land".
    act: str = ""
    act_p: float = 0.0
    trot: float = 0.0         # 0..1 a long trip: trot rather than walk
    purr: float = 0.0         # 0..1 contented: half-closed eyes, a soft rumble
    # The face (set by the skin while acting, or by mascot.py):
    mouth: float = 0.0        # 0..1 open wide (a yawn)
    tongue: float = 0.0       # 0..1 the tongue out (a lick)
    squint: float = 0.0       # 0..1 eyes squeezed shut
    lids: float = 0.0         # 0..1 heavy, half-closed eyelids (contented)
    ear_flat: float = 0.0     # 0..1 ears out and down

    def but(self, **kw) -> "Pose":
        """A copy with some fields changed."""
        q = Pose(**{f: getattr(self, f) for f in self.__dataclass_fields__})
        for k, v in kw.items():
            setattr(q, k, v)
        return q


class Skin:
    key = "skin"
    name = "Skin"
    blurb = ""
    flies = True     # False: it walks along the ground and leaps up, never hovers
    gender = "they"  # the default; people can change it in Settings
    # Where props sit (base units, the same space as draw):
    head_top = -12.0     # the top of the head
    head_w = 9.0         # half the head's width
    eye_y = -3.5         # eye line
    eye_dx = 3.4         # each eye's distance from the middle
    neck_y = 4.0         # where a collar or scarf goes

    def draw(self, p: QPainter, pose: Pose) -> None:   # pragma: no cover
        raise NotImplementedError

    def place_prop(self, p: QPainter, pose: Pose) -> None:
        """Move the painter to where the head is this frame, for the
        accessory. Only a skin whose head moves about needs this."""


class LumenSkin(Skin):
    """Lumen: a little firefly with a glowing lantern."""
    key = "lumen"
    name = "Lumen"
    blurb = "A little firefly of light"
    gender = "they"
    head_top, head_w, eye_y, eye_dx, neck_y = -11.5, 9.0, -3.5, 3.4, 4.0

    def draw(self, p: QPainter, pose: Pose) -> None:
        light, glow, flap, spread, now = pose.light, pose.glow, pose.flap, pose.spread, pose.now
        blink, happy, talking, asleep = pose.blink, pose.happy, pose.talking, pose.asleep
        # halo in the Light colour
        halo = QRadialGradient(QPointF(0, 4), 20)
        c0 = QColor(light)
        c0.setAlpha(int(min(255, 110 * glow)))
        c1 = QColor(light)
        c1.setAlpha(0)
        halo.setColorAt(0.0, c0)
        halo.setColorAt(1.0, c1)
        p.setPen(Qt.NoPen)
        p.setBrush(halo)
        p.drawEllipse(QPointF(0, 4), 20, 18)

        # wings behind the body
        for s in (-1, 1):
            p.save()
            p.translate(4 * s, -5)
            p.rotate(s * (28 + 30 * flap + 30 * spread))
            p.setBrush(QColor(225, 235, 255, 80))
            p.setPen(QPen(QColor(235, 242, 255, 150), 0.8))
            p.drawEllipse(QPointF(7 * s, -5), 8, 5)
            p.restore()

        # glowing lantern (the abdomen)
        lantern = QRadialGradient(QPointF(0, 6), 9)
        core = QColor(255, 252, 240)
        core.setAlpha(int(min(255, 200 + 55 * (glow - 1.0))) if glow >= 1.0
                      else int(200 * glow))
        lantern.setColorAt(0.0, core)
        lantern.setColorAt(0.55, light)
        lantern.setColorAt(1.0, light.darker(160))
        p.setBrush(lantern)
        p.drawEllipse(QPointF(0, 6), 8.5, 7.5)

        # head
        head = QRadialGradient(QPointF(-2, -6), 11)
        head.setColorAt(0.0, QColor(92, 84, 122))
        head.setColorAt(1.0, QColor(52, 47, 72))
        p.setBrush(head)
        p.drawEllipse(QPointF(0, -3), 9, 8.5)

        # antennae with glowing tips
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(70, 64, 96), 1.2))
        tip_glow = QColor(light).lighter(130)
        for s in (-1, 1):
            path = QPainterPath(QPointF(3 * s, -10))
            sway = 1.5 * math.sin(now * 2.0 + s) * (1.0 if not asleep else 0.2)
            path.quadTo(QPointF(5 * s, -16), QPointF(7 * s + sway, -18))
            p.drawPath(path)
        p.setPen(Qt.NoPen)
        for s in (-1, 1):
            sway = 1.5 * math.sin(now * 2.0 + s) * (1.0 if not asleep else 0.2)
            p.setBrush(tip_glow)
            p.drawEllipse(QPointF(7 * s + sway, -18), 1.7, 1.7)

        # face
        lx, ly = pose.look_x, pose.look_y
        for s in (-1, 1):
            ex, ey = 3.4 * s + lx, -3.5 + ly
            if pose.x_eyes:                                     # x x
                p.setPen(QPen(QColor(235, 238, 248), 1.1, Qt.SolidLine, Qt.RoundCap))
                p.drawLine(QPointF(ex - 1.5, ey - 1.5), QPointF(ex + 1.5, ey + 1.5))
                p.drawLine(QPointF(ex - 1.5, ey + 1.5), QPointF(ex + 1.5, ey - 1.5))
                p.setPen(Qt.NoPen)
            elif pose.sad > 0.3:
                p.setPen(QPen(QColor(235, 238, 248), 1.1, Qt.SolidLine, Qt.RoundCap))
                arc = QPainterPath(QPointF(ex - 1.8, ey + 0.8))
                arc.quadTo(QPointF(ex, ey - 0.6), QPointF(ex + 1.8, ey - 0.2 * s))
                p.drawPath(arc)
                p.setPen(Qt.NoPen)
            elif asleep or blink > 0.6:
                p.setPen(QPen(QColor(235, 238, 248), 1.1, Qt.SolidLine, Qt.RoundCap))
                p.drawLine(QPointF(ex - 1.7, ey), QPointF(ex + 1.7, ey))
                p.setPen(Qt.NoPen)
            elif happy > 0.3:
                p.setPen(QPen(QColor(235, 238, 248), 1.2, Qt.SolidLine, Qt.RoundCap))
                arc = QPainterPath(QPointF(ex - 1.8, ey + 0.6))
                arc.quadTo(QPointF(ex, ey - 1.8), QPointF(ex + 1.8, ey + 0.6))
                p.drawPath(arc)
                p.setPen(Qt.NoPen)
            else:
                h = 2.8 * (1.0 - blink)
                p.setBrush(QColor(20, 18, 30))
                p.drawEllipse(QPointF(ex, ey), 2.1, max(0.3, h))
                p.setBrush(QColor(255, 255, 255, 230))
                p.drawEllipse(QPointF(ex + 0.7, ey - 0.9), 0.7, 0.7)
        # cheeks
        p.setBrush(QColor(255, 150, 170, 90))
        p.drawEllipse(QPointF(-5.6, 0.2), 1.6, 1.0)
        p.drawEllipse(QPointF(5.6, 0.2), 1.6, 1.0)
        # mouth: a small smile, opening while it talks
        if talking and not asleep:
            open_ = 0.6 + 0.6 * abs(math.sin(now * 14.0))
            p.setBrush(QColor(30, 22, 40))
            p.drawEllipse(QPointF(0, 1.4), 1.3, open_)
        elif not asleep:
            p.setPen(QPen(QColor(235, 238, 248, 200), 0.9, Qt.SolidLine, Qt.RoundCap))
            smile = QPainterPath(QPointF(-1.4, 1.0))
            smile.quadTo(QPointF(0, 2.2 + happy), QPointF(1.4, 1.0))
            p.drawPath(smile)
            p.setPen(Qt.NoPen)


class LunaSkin(Skin):
    """Luna: a little ragdoll kitten -- creamy and fluffy, with seal-brown
    points (ears, a soft face mask, the tail), white mittens, a white ruff
    and big blue eyes. She walks rather than flies, and wears a glowing moon
    charm in the Light colour."""
    key = "luna"
    name = "Luna"
    blurb = "A little ragdoll moon cat"
    flies = False    # cats walk (and pounce)
    gender = "she"
    head_top, head_w, eye_y, eye_dx, neck_y = -14.4, 12.2, -4.6, 4.6, 5.6

    CREAM = QColor(250, 244, 234)
    CREAM_LO = QColor(226, 212, 196)
    POINT = QColor(126, 98, 86)          # seal point
    POINT_LO = QColor(92, 70, 62)
    LINE = QColor(120, 98, 90, 150)      # a soft outline so she reads on light paper
    INK = QColor(74, 56, 52)             # eyes shut, mouth, whiskers
    EYE = QColor(92, 150, 222)           # ragdoll blue

    def walking(self, pose: Pose) -> bool:
        return bool(pose.walk) and pose.carried < 0.5 and not pose.asleep

    SIDE_ACTS = ("bow", "crouch", "air", "land")

    def side_on(self, pose: Pose) -> bool:
        return (self.walking(pose) or pose.act in self.SIDE_ACTS) and not pose.asleep

    # -- easing helpers -------------------------------------------------------
    @staticmethod
    def _ramp(p: float, a: float, b: float) -> float:
        k = min(1.0, max(0.0, (p - a) / (b - a)))
        return k * k * (3 - 2 * k)

    @staticmethod
    def _bump(p: float, a: float, b: float) -> float:
        if p <= a or p >= b:
            return 0.0
        return math.sin(math.pi * (p - a) / (b - a))

    def _eased(self, key: str, target: float, now: float, tau: float) -> float:
        """A value easing toward ``target`` over time (state kept per skin,
        like the tail): a soft settle into the loaf and back out."""
        st = getattr(self, "_ease", None)
        if st is None:
            st = self._ease = {}
        v, t0 = st.get(key, (target, now))
        dt = now - t0
        if dt < 0 or dt > 0.6:
            v = target
        else:
            v += (target - v) * (1.0 - math.exp(-dt / tau))
        st[key] = (v, now)
        return v

    # -- the front-on rig -----------------------------------------------------
    FLOP = dict(rot=-75.0, px=-2.0, tx=8.0, ty=-7.0, head=52.0, sc=0.88)

    def _front_rig(self, pose: Pose) -> dict:
        """Where everything goes this frame, sitting facing us: the default
        sit, the loaf when she sleeps, and the front-on moves."""
        now, p, act = pose.now, pose.act_p, pose.act
        live = max(pose.stir, 0.7 if pose.asleep else 0.0)
        # a slow breath; asleep, one every ~3.5 s
        breath = (0.55 * math.sin(2 * math.pi * now / 3.5) if pose.asleep
                  else 0.35 * math.sin(now * 1.9) * live)
        loaf = self._eased("loaf", 1.0 if pose.asleep else 0.0, now, 0.35)
        rig = dict(rot=0.0, pivot=(0.0, 21.0), tx=0.0, ty=0.0, sx=1.0, sy=1.0,
                   body=(0.0, 10.0 + 3.5 * loaf, 13.2 + 1.5 * pose.spread + 2.0 * loaf,
                         10.6 + breath - 2.6 * loaf),
                   paws=[[-4.8, 19.4 + 1.0 * loaf, 0.0], [4.8, 19.4 + 1.0 * loaf, 0.0]],
                   hide_paws=loaf, raised=None, head=[0.0, 5.5 * loaf, 0.0, 1.0 - 0.03 * loaf],
                   face={}, jitter=0.0, breath=breath, loaf=loaf, tail=None)
        if pose.asleep:
            return rig
        if act == "yawn":
            o = self._ramp(p, 0.06, 0.32) * (1 - self._ramp(p, 0.66, 0.82))
            lick = self._bump(p, 0.82, 0.97)
            rig["head"][1] -= 1.6 * o
            rig["head"][2] = -4.0 * o
            rig["sy"] = 1.0 + 0.04 * o
            rig["face"] = dict(mouth=o, squint=1.0 if o > 0.35 else 0.0,
                               ear_flat=0.75 * o, tongue=lick, look_x=0.0, look_y=0.0)
        elif act == "groom":
            up = self._ramp(p, 0.0, 0.14) * (1 - self._ramp(p, 0.86, 1.0))
            lick = 0.15 < p < 0.5
            wash = self._ramp(p, 0.44, 0.56) * (1 - self._ramp(p, 0.84, 0.9))
            mouth_at = (2.6, 6.0)
            th = 2 * math.pi * 1.5 * max(0.0, p - 0.5) / 0.36
            circle = (6.2 + 3.0 * math.cos(th + 2.4), -2.0 + 2.6 * math.sin(th + 2.4))
            tx_ = mouth_at[0] + (circle[0] - mouth_at[0]) * wash
            ty_ = mouth_at[1] + (circle[1] - mouth_at[1]) * wash
            gx, gy = 4.8, 19.4
            if up > 0.08:
                rig["raised"] = (5.0, 9.0, gx + (tx_ - gx) * up, gy + (ty_ - gy) * up, up)
                rig["paws"] = [rig["paws"][0]]
            rig["head"][1] += 1.2 * up * (1 - wash)
            rig["head"][2] = (5.0 * (1 - wash) + 13.0 * wash) * up
            licks = max(0.0, math.sin(2 * math.pi * 3 * (p - 0.15) / 0.35)) if lick else 0.0
            rig["face"] = dict(tongue=licks * up, blink=1.0 if up > 0.5 else pose.blink,
                               ear_flat=0.45 * wash * max(0.0, math.sin(th + 2.4)),
                               look_x=0.0, look_y=0.0)
        elif act in ("knead", "purr"):
            w = self._ramp(p, 0.0, 0.1) * (1 - self._ramp(p, 0.9, 1.0))
            kn = w if act == "knead" else 0.0
            beat = math.sin(2 * math.pi * 1.6 * now)
            for i, ph in enumerate((0.0, math.pi)):
                lift = 3.2 * kn * max(0.0, math.sin(2 * math.pi * 1.6 * now + ph))
                rig["paws"][i][1] -= lift
                rig["paws"][i][2] = 1.0 if lift < 0.4 * kn + 0.05 and kn > 0.1 else -0.6 * kn
            rig["rot"] = 2.6 * kn * beat
            rig["head"][2] = -1.6 * kn * beat
            rig["jitter"] = 0.18 * w
            # content: eyes squeezed into happy arcs, with a slow blink
            # open now and then (a cat's "I love you")
            slow = self._bump(p, 0.42, 0.62)
            rig["face"] = dict(happy=1.0 if w > 0.3 and slow < 0.5 else 0.0,
                               lids=0.4 * w * slow)
        elif act == "flop":
            fall = self._ramp(p, 0.04, 0.26) ** 1.6
            up = self._ramp(p, 0.8, 1.0)
            k = fall * (1 - up)
            bounce = self._bump(p, 0.24, 0.38)
            f = self.FLOP
            rig["rot"] = f["rot"] * k
            rig["pivot"] = (f["px"], 21.0)
            rig["tx"] = f["tx"] * k
            rig["ty"] = f["ty"] * k
            rig["sx"] = 1.0 + 0.08 * bounce - (1 - f["sc"]) * k
            rig["sy"] = 1.0 - 0.1 * bounce - (1.04 - f["sc"]) * k
            rig["head"][2] = f["head"] * k               # face turned back toward us
            rig["head"][0] = -1.5 * k
            dangle = 1.6 * k * math.sin(now * 2.2)
            rig["paws"][1][0] += 1.0 * k + dangle * 0.3
            rig["paws"][1][1] -= 2.0 * k - dangle
            rig["face"] = dict(lids=0.55 * self._ramp(p, 0.35, 0.5) * (1 - up),
                               happy=0.0)
            rig["tail"] = None
        return rig

    def draw(self, p: QPainter, pose: Pose) -> None:
        light, glow, now = pose.light, pose.glow, pose.now
        asleep = pose.asleep
        p.setPen(Qt.NoPen)
        self._head_rel = None
        if self.side_on(pose):
            self._draw_side(p, pose)
            return
        self._base_xf = p.transform()
        rig = self._front_rig(pose)

        # glow behind her, in the Light colour
        halo = QRadialGradient(QPointF(0, 4), 23)
        c0 = QColor(light)
        c0.setAlpha(int(min(255, 100 * glow)))
        c1 = QColor(light)
        c1.setAlpha(0)
        halo.setColorAt(0.0, c0)
        halo.setColorAt(1.0, c1)
        p.setBrush(halo)
        p.drawEllipse(QPointF(0, 4), 23, 20)

        fur = QRadialGradient(QPointF(-3, 2), 24)
        fur.setColorAt(0.0, self.CREAM)
        fur.setColorAt(1.0, self.CREAM_LO)
        outline = QPen(self.LINE, 0.8)
        carried, swing = pose.carried, pose.swing
        breath, loaf = rig["breath"], rig["loaf"]

        p.save()
        px, py = rig["pivot"]
        p.translate(px + rig["tx"], py + rig["ty"])
        p.rotate(rig["rot"])
        p.scale(rig["sx"], rig["sy"])
        p.translate(-px, -py)

        tail_pose = pose.but(asleep=True) if rig["tail"] == "drape" else pose
        self._draw_tail(p, tail_pose)

        # body: heavy and plush, low and soft; held up, she goes limp and long
        stretch = 2.4 * carried
        bx, by, brx, bry = rig["body"]
        p.setPen(outline)
        p.setBrush(fur)
        p.drawEllipse(QPointF(bx - 0.6 * swing * carried, by + stretch * 0.5),
                      brx - 1.2 * carried, bry + stretch * 0.4)
        p.setPen(Qt.NoPen)
        # cool, muted shadow under the belly; dense fur, not a flat fill
        under = QRadialGradient(QPointF(0, 19 + stretch), 12)
        under.setColorAt(0.0, QColor(150, 140, 160, 80))
        under.setColorAt(1.0, QColor(150, 140, 160, 0))
        p.setBrush(under)
        p.drawEllipse(QPointF(0, 16 + stretch * 0.4), 11.5, 5.2)
        # white chest ruff (the bib), with a warm cream highlight; it
        # trembles a little while she purrs
        jx = rig["jitter"] * math.sin(now * 157.0)
        jy = rig["jitter"] * math.sin(now * 131.0 + 1.0)
        low = 18 + breath + stretch - 3.0 * loaf
        ruff = QPainterPath(QPointF(-7 + jx, 3.5))
        ruff.cubicTo(QPointF(-6.5 + jx, 12 - loaf), QPointF(-2.5 + jx, low + 0.5 + jy),
                     QPointF(jx, low + jy))
        ruff.cubicTo(QPointF(2.5 + jx, low + 0.5 + jy), QPointF(6.5 + jx, 12 - loaf),
                     QPointF(7 + jx, 3.5))
        ruff.closeSubpath()
        bib = QRadialGradient(QPointF(-1.0, 8.0), 9)
        bib.setColorAt(0.0, QColor(255, 252, 240))
        bib.setColorAt(1.0, QColor(246, 240, 232))
        p.setBrush(bib)
        p.drawPath(ruff)
        # a few fur tufts at the bottom of the bib
        p.setBrush(QColor(250, 246, 238))
        for k in (-1, 0, 1):
            tuft = QPainterPath(QPointF(-1.6 + 2.6 * k + jx, low - 1.5 + jy))
            tuft.quadTo(QPointF(-0.2 + 2.6 * k + jx, low + 1.8 + jy),
                        QPointF(1.0 + 2.6 * k + jx, low - 1.5 + jy))
            p.drawPath(tuft)

        # white mittens: broad cushioned paws with toe tufts. Held up they
        # dangle and swing, lagging the body a little; in a loaf they're
        # tucked under the bib, just the tips peeking out.
        lag = -2.4 * swing * carried
        paws = [tuple(q) for q in rig["paws"]]
        if carried > 0.05:
            for sx in (-1, 1):
                self._mitten(p, outline, QPointF(6.2 * sx + lag * 1.4,
                                                 17.5 + 3.0 * carried), carried)
            paws = [(-3.4 + lag + 0.5 * math.sin(now * 5.0 + 0.6), 16.0 + 2.5 * carried, 0.0),
                    (3.4 + lag + 0.5 * math.sin(now * 5.0), 16.0 + 2.2 * carried, 0.0)]
        self._draw_tail_front(p, tail_pose)          # curled round in front
        tuck = rig["hide_paws"]
        for x, y, spread in paws:
            if tuck > 0.5:
                p.save()
                p.translate(x * 0.8, y)
                p.scale(0.8, 0.6)
                self._mitten(p, outline, QPointF(0, 0), 0.6)
                p.restore()
            else:
                self._mitten(p, outline, QPointF(x, y), 1.0, spread)
        # the head settles after the body: it lags the swing the other way
        hdx, hdy, hrot, hsc = rig["head"]
        face = pose.but(**rig["face"]) if rig["face"] else pose
        p.save()
        p.translate(0.9 * swing * carried + hdx, hdy)
        if hrot or hsc != 1.0:
            p.translate(0, 5.0)
            p.rotate(hrot)
            p.scale(hsc, hsc)
            p.translate(0, -5.0)
        self._head_rel = p.transform() * self._base_xf.inverted()[0]
        self._draw_head(p, face, outline, fur)
        p.restore()
        # a paw raised to the face (grooming) goes over it
        if rig["raised"] is not None:
            sx_, sy_, fx, fy, up = rig["raised"]
            leg = QPainterPath(QPointF(sx_, sy_))
            leg.quadTo(QPointF((sx_ + fx) / 2 + 2.5 * up, (sy_ + fy) / 2 + 1.0), QPointF(fx, fy))
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(self.LINE, 6.0, Qt.SolidLine, Qt.RoundCap))
            p.drawPath(leg)
            p.setPen(QPen(QColor(250, 246, 240), 4.6, Qt.SolidLine, Qt.RoundCap))
            p.drawPath(leg)
            p.setPen(Qt.NoPen)
            self._mitten(p, outline, QPointF(fx, fy), 1.0, -0.6 * up)
        p.restore()

    def _draw_head(self, p: QPainter, pose: Pose, outline: QPen, fur) -> None:
        """Ears, the round bicolor face, collar and moon charm, eyes, nose,
        mouth and whiskers, around (0, -4)."""
        light, glow, now = pose.light, pose.glow, pose.now
        asleep = pose.asleep
        carried, swing = pose.carried, pose.swing
        # 2.5D turn toward the pointer: the nose moves most, the eyes and
        # mask a little less, the outline less still; the near ear comes
        # forward, the far one back, and their tips trail the head.
        # yaw: up to about 35 degrees each way; pitch: up a little more
        # than down (the chin tucks)
        hx = 2.6 * pose.head_x
        hy = (1.9 if pose.head_y < 0 else 1.5) * pose.head_y
        trail = 1.6 * (pose.ear_x - pose.head_x)
        # ears: seal points with pink insides (they twitch when happy)
        twitch = 2.0 * pose.happy * math.sin(now * 14.0)
        flick = 4.0 * pose.twitch * math.sin(now * 30.0)
        droop = 2.0 * carried                      # held up: ears relax back
        for s in (-1, 1):
            tw = (twitch if s > 0 else flick) + droop - 1.4 * pose.perk
            p.save()
            p.translate(hx * (0.3 if s * hx > 0 else -0.2) + 0.4 * hx, 0.4 * hy)
            fl = pose.ear_flat
            tw += 5.0 * fl
            ear = QPainterPath(QPointF(3.5 * s, -10.5))
            ear.quadTo(QPointF(8.5 * s + trail * 0.5 + 2.5 * s * fl, -19 + tw),
                       QPointF(10 * s + trail - 0.6 * s * pose.perk + 4.0 * s * fl, -18.5 + tw))
            ear.quadTo(QPointF(11.5 * s + 1.5 * s * fl, -12), QPointF(11 * s, -6))
            ear.closeSubpath()
            p.setPen(outline)
            p.setBrush(self.POINT)
            p.drawPath(ear)
            p.setPen(Qt.NoPen)
            inner = QPainterPath(QPointF(5.2 * s, -10.2))
            inner.quadTo(QPointF(8.6 * s + 2.2 * s * fl, -16.4 + tw),
                         QPointF(9.4 * s + 3.4 * s * fl, -15.8 + tw))
            inner.quadTo(QPointF(10 * s, -11.5), QPointF(9.6 * s, -8.2))
            inner.closeSubpath()
            p.setBrush(QColor(255, 182, 196, 170))
            p.drawPath(inner)
            p.restore()

        # head: round and fluffy, cheek tufts
        p.setPen(outline)
        p.setBrush(fur)
        p.drawEllipse(QPointF(0.4 * hx, -4 + 0.4 * hy), 12.2, 10.4)
        p.save()
        p.translate(0.85 * hx, 0.85 * hy)
        # bicolor face: a seal-point mask over the eyes, split by a white
        # upside-down V that opens onto a white muzzle
        p.setPen(Qt.NoPen)
        mask = QRadialGradient(QPointF(0, -6.5), 11)
        m0 = QColor(self.POINT)
        m0.setAlpha(200)
        m1 = QColor(self.POINT)
        m1.setAlpha(0)
        mask.setColorAt(0.0, m0)
        mask.setColorAt(0.6, QColor(self.POINT.red(), self.POINT.green(),
                                    self.POINT.blue(), 150))
        mask.setColorAt(1.0, m1)
        p.setBrush(mask)
        p.drawEllipse(QPointF(0, -6.2), 10.6, 6.4)
        p.setBrush(QColor(255, 253, 248))
        vee = QPainterPath(QPointF(0, -11.5))
        vee.cubicTo(QPointF(1.2, -6), QPointF(6.5, -2), QPointF(7.5, 2.5))
        vee.quadTo(QPointF(0, 6.5), QPointF(-7.5, 2.5))
        vee.cubicTo(QPointF(-6.5, -2), QPointF(-1.2, -6), QPointF(0, -11.5))
        p.drawPath(vee)
        p.restore()

        # the moon charm on her collar, glowing in the Light colour
        p.setPen(QPen(QColor(236, 120, 150, 200), 1.2))
        p.setBrush(Qt.NoBrush)
        p.drawArc(-7, 2, 14, 6, 200 * 16, 140 * 16)
        p.setPen(Qt.NoPen)
        charm = QColor(light).lighter(110)
        charm.setAlpha(int(min(255, 200 + 50 * (glow - 0.5))))
        p.setPen(QPen(QColor(200, 160, 90, 220), 0.7))
        p.setBrush(charm)
        p.drawEllipse(QPointF(0, 8.4), 2.6, 2.6)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(255, 253, 248))
        p.drawEllipse(QPointF(1.1, 7.8), 2.1, 2.1)          # bite: a crescent

        # eyes: the sockets sit still in the face; the iris and pupil move
        # inside them (clamped to an ellipse, clipped to the socket) and the
        # catchlights, lit from one place, move only a fifth as far
        lx, ly = pose.look_x, pose.look_y
        e = math.hypot(lx / 1.6, ly / 1.1)
        if e > 1.0:
            lx, ly = lx / e, ly / e
        p.save()
        p.translate(0.85 * hx, 0.85 * hy)
        ink = QPen(self.INK, 1.1, Qt.SolidLine, Qt.RoundCap)
        for s in (-1, 1):
            ex, ey = 4.6 * s, -4.6
            # turned away, the far eye foreshortens: narrower, nearer the middle
            far = max(0.0, -s * pose.head_x)
            p.save()
            p.translate(ex + 0.9 * s * -far, ey)
            p.scale(1.0 - 0.2 * far, 1.0)
            p.translate(-ex, -ey)
            if pose.x_eyes:
                p.setPen(ink)
                p.drawLine(QPointF(ex - 1.5, ey - 1.5), QPointF(ex + 1.5, ey + 1.5))
                p.drawLine(QPointF(ex - 1.5, ey + 1.5), QPointF(ex + 1.5, ey - 1.5))
                p.setPen(Qt.NoPen)
            elif pose.sad > 0.3:                                # teary, upturned
                p.setPen(ink)
                arc = QPainterPath(QPointF(ex - 1.9, ey + 0.8))
                arc.quadTo(QPointF(ex, ey - 0.6), QPointF(ex + 1.9, ey - 0.2 * s))
                p.drawPath(arc)
                p.setPen(Qt.NoPen)
            elif pose.squint > 0.45:                            # scrunched: > <
                p.setPen(QPen(self.INK, 1.0, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
                sq = QPainterPath(QPointF(ex - 1.8 * s, ey - 1.3))
                sq.lineTo(QPointF(ex + 1.4 * s, ey))
                sq.lineTo(QPointF(ex - 1.8 * s, ey + 1.3))
                p.drawPath(sq)
                p.setPen(Qt.NoPen)
            elif asleep or pose.blink > 0.6 or pose.lids > 0.92:
                p.setPen(ink)
                arc = QPainterPath(QPointF(ex - 1.9, ey))
                arc.quadTo(QPointF(ex, ey + 1.4), QPointF(ex + 1.9, ey))
                p.drawPath(arc)
                p.setPen(Qt.NoPen)
            elif pose.happy > 0.3:
                p.setPen(ink)
                arc = QPainterPath(QPointF(ex - 1.9, ey + 0.6))
                arc.quadTo(QPointF(ex, ey - 1.8), QPointF(ex + 1.9, ey + 0.6))
                p.drawPath(arc)
                p.setPen(Qt.NoPen)
            else:
                # big round blue kitten eyes with two sparkles
                h = 3.0 * (1.0 - pose.blink)
                outer = QPainterPath()
                outer.addEllipse(QPointF(ex, ey), 2.8, max(0.3, h))
                socket = QPainterPath()
                socket.addEllipse(QPointF(ex, ey), 2.75, max(0.3, h) - 0.05)
                if pose.lids > 0.02:                      # heavy lids: the top is covered
                    lid_y = ey - h + 2 * h * pose.lids * 0.85
                    cut = QPainterPath()
                    cut.addRect(QRectF(ex - 3.5, lid_y, 7.0, 8.0))
                    socket = socket.intersected(cut)
                    outer = outer.intersected(cut)
                p.setBrush(QColor(40, 34, 48))
                p.drawPath(outer)
                p.save()
                p.setClipPath(socket, Qt.IntersectClip)
                ix, iy = ex + 0.55 * lx, ey + 0.5 * (1 - pose.blink) + 0.5 * ly
                p.setBrush(self.EYE)
                p.drawEllipse(QPointF(ix, iy), 2.2, max(0.25, h * 0.72))
                p.setBrush(QColor(30, 26, 40))
                p.drawEllipse(QPointF(ix + 0.1 * lx, iy + 0.1 * ly), 1.3,
                              max(0.2, h * 0.5))
                p.restore()
                p.setBrush(QColor(255, 255, 255, 245))
                cx_, cy_ = ex + 0.11 * lx, ey + 0.1 * ly
                if pose.lids < 0.45:
                    p.drawEllipse(QPointF(cx_ + 0.9, cy_ - 1.1), 0.9, 0.9)
                p.drawEllipse(QPointF(cx_ - 0.9, cy_ + 1.0), 0.4, 0.4)
                if pose.lids > 0.02:                      # the lid's soft edge
                    lid_y = ey - h + 2 * h * pose.lids * 0.85
                    hw = 2.75 * math.sqrt(max(0.0, 1 - ((lid_y - ey) / max(0.3, h)) ** 2))
                    p.setPen(QPen(self.INK, 0.9, Qt.SolidLine, Qt.RoundCap))
                    lid = QPainterPath(QPointF(ex - hw - 0.2, lid_y + 0.2))
                    lid.quadTo(QPointF(ex, lid_y - 0.5), QPointF(ex + hw + 0.2, lid_y + 0.2))
                    p.drawPath(lid)
                    p.setPen(Qt.NoPen)
            p.restore()

        p.restore()

        # nose, mouth and whiskers: the front of the face, turning most
        p.save()
        p.translate(hx, hy)
        p.setBrush(QColor(236, 140, 160))
        nose = QPainterPath(QPointF(-1.2, -0.5))
        nose.lineTo(QPointF(1.2, -0.5))
        nose.lineTo(QPointF(0, 0.7))
        nose.closeSubpath()
        p.drawPath(nose)
        if pose.mouth > 0.05:
            # a big yawn: a round dark mouth, two little fangs, the tongue
            # curled up at the tip
            m = pose.mouth
            mw, mh = 1.4 + 1.7 * m, 0.5 + 4.0 * m
            cy_m = 1.2 + mh * 0.55
            p.setPen(QPen(self.INK, 0.7))
            p.setBrush(QColor(110, 52, 64))
            mouth = QPainterPath(QPointF(-mw, 1.1))
            mouth.cubicTo(QPointF(-mw * 1.05, cy_m + mh * 0.6), QPointF(mw * 1.05, cy_m + mh * 0.6),
                          QPointF(mw, 1.1))
            mouth.quadTo(QPointF(0, 0.6), QPointF(-mw, 1.1))
            p.drawPath(mouth)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(255, 150, 168))
            tg = QPainterPath(QPointF(-mw * 0.7, cy_m + mh * 0.45))
            tg.quadTo(QPointF(0, cy_m - mh * 0.05), QPointF(mw * 0.7, cy_m + mh * 0.45))
            tg.quadTo(QPointF(mw * 0.9, cy_m + mh * 0.05), QPointF(mw * 0.55, cy_m - mh * 0.1))
            tg.quadTo(QPointF(0, cy_m + mh * 0.62), QPointF(-mw * 0.7, cy_m + mh * 0.45))
            p.drawPath(tg)
            p.setBrush(QColor(255, 255, 255))
            for s_ in (-1, 1):
                fang = QPainterPath(QPointF(s_ * mw * 0.55, 1.15))
                fang.lineTo(QPointF(s_ * mw * 0.42, 1.15 + 0.7 * m))
                fang.lineTo(QPointF(s_ * mw * 0.3, 1.0))
                p.drawPath(fang)
        elif pose.tongue > 0.05 and not asleep:
            # a lick: the little mouth, and a pink tongue tip peeking out
            p.setPen(QPen(self.INK, 0.8, Qt.SolidLine, Qt.RoundCap))
            mouth = QPainterPath(QPointF(-1.8, 1.3))
            mouth.quadTo(QPointF(-0.9, 2.3), QPointF(0, 1.1))
            mouth.quadTo(QPointF(0.9, 2.3), QPointF(1.8, 1.3))
            p.drawPath(mouth)
            p.setPen(QPen(QColor(200, 90, 110), 0.5))
            p.setBrush(QColor(255, 140, 160))
            p.drawEllipse(QPointF(0.3, 1.9 + 0.9 * pose.tongue), 0.9, 0.6 + 0.9 * pose.tongue)
            p.setPen(Qt.NoPen)
        elif pose.talking and not asleep:
            open_ = 0.5 + 0.6 * abs(math.sin(now * 14.0))
            p.setBrush(QColor(90, 50, 60))
            p.drawEllipse(QPointF(0, 2.1), 1.2, open_)
        elif not asleep:
            p.setPen(QPen(self.INK, 0.8, Qt.SolidLine, Qt.RoundCap))
            mouth = QPainterPath(QPointF(-1.8, 1.3))
            mouth.quadTo(QPointF(-0.9, 2.3), QPointF(0, 1.1))
            mouth.quadTo(QPointF(0.9, 2.3), QPointF(1.8, 1.3))
            p.drawPath(mouth)
        p.setPen(QPen(QColor(150, 128, 118, 150), 0.6))
        wl = -1.4 * swing                          # whisker tips trail the swing
        for s in (-1, 1):
            for k in (-1, 1):
                p.drawLine(QPointF(5.8 * s, 0.6 + 0.6 * k),
                           QPointF(12.8 * s + wl, -0.2 + 1.8 * k + abs(wl) * 0.3))
        p.setPen(Qt.NoPen)
        # rosy cheeks
        p.setBrush(QColor(255, 150, 170, 90))
        p.drawEllipse(QPointF(-7.0, 1.0), 1.7, 1.0)
        p.drawEllipse(QPointF(7.0, 1.0), 1.7, 1.0)
        p.restore()


    # -- side-on: walking, trotting, the stretch and the jump ------------------
    # Side-on, facing where she goes. A walk puts the legs down in a cat's
    # order (left hind, left fore, right hind, right fore, a quarter cycle
    # apart); a trot moves diagonal pairs together. Each planted foot slides
    # back exactly as fast as the body goes forward, so feet never skate;
    # pose.walk is the cycle's phase in radians, driven by distance.
    WALK_STRIDE = 4.5                        # half a foot's travel, base units
    TROT_STRIDE = 5.5
    WALK_LEGS = ((-7.5, 0.0, False), (6.5, 0.25, False),   # (hip x, phase, near?)
                 (-7.5, 0.5, True), (6.5, 0.75, True))
    TROT_LEGS = ((-7.5, 0.0, False), (6.5, 0.5, False),
                 (-7.5, 0.5, True), (6.5, 0.0, True))
    GROUND = 21.0
    HIP_Y = 13.2
    WALK_HEAD = (10.0, -5.0, 0.9)            # where the head sits, and its scale

    def step_cycle(self, trot: bool) -> float:
        """Base units walked per full step cycle: a planted foot slides back
        two strides while its stance lasts, exactly as far as she goes."""
        return 2 * self.TROT_STRIDE / 0.45 if trot else 2 * self.WALK_STRIDE / 0.6

    def _walk_feet(self, pose: Pose):
        c = (pose.walk / (2 * math.pi)) % 1.0
        trot = pose.trot > 0.5
        legs = self.TROT_LEGS if trot else self.WALK_LEGS
        stance = 0.45 if trot else 0.6
        s_ = self.TROT_STRIDE if trot else self.WALK_STRIDE
        lift_h = 3.4 if trot else 3.0
        feet = []
        for hx, off, near in legs:
            ph = (c + off) % 1.0
            if ph < stance:                                # planted: slides back
                fx, lift = s_ - 2 * s_ * ph / stance, 0.0
            else:                                          # swinging forward, a
                u = (ph - stance) / (1 - stance)           # little prance
                fx = -s_ + 2 * s_ * u * u * (3 - 2 * u)
                lift = lift_h * math.sin(math.pi * u) ** 0.8
            feet.append((hx, fx, lift, near))
        return c, feet

    def _side_rig(self, pose: Pose) -> dict:
        """Body, legs, head and tail for this frame, side-on, facing +x."""
        now, p, act = pose.now, pose.act_p, pose.act
        g = self.GROUND
        rig = dict(body=[-0.5, 9.0, 12.6, 9.2, 0.0], sq=1.0, legs=[],
                   head=[self.WALK_HEAD[0], self.WALK_HEAD[1], 0.0, self.WALK_HEAD[2]],
                   face=dict(look_x=min(2.0, pose.look_x * 0.4 + 1.4)),
                   tail_rest=None, tail_y=0.0)
        if self.walking(pose) and act not in self.SIDE_ACTS:
            c, feet = self._walk_feet(pose)
            trot = pose.trot > 0.5
            bob = (1.2 if trot else 1.05) * math.cos(4 * math.pi * c)   # a bouncy little step
            rig["body"][1] += bob
            rig["body"][4] = 2.0 * math.sin(2 * math.pi * c) * 0.5
            rig["sq"] = 1.0 - 0.035 * math.cos(4 * math.pi * c)       # squash on each step
            if trot:                                     # the spine gathers and stretches
                rig["body"][2] += 1.1 * math.cos(4 * math.pi * c)
                rig["head"][0] += 1.2
                rig["head"][1] += 1.5
                rig["face"]["ear_flat"] = 0.2
                rig["tail_rest"] = (0.05, -0.35, -0.85, -1.25)   # low, tip lifted
                rig["tail_scale"] = 0.9
            hb = 0.95 * math.cos(4 * math.pi * c - 0.9)  # the head a beat behind
            rig["head"][1] += hb
            rig["head"][2] = -3.0 * math.sin(2 * math.pi * c)        # a happy head-sway
            # floppy ears: they bounce a beat after the head
            rig["face"]["ear_x"] = 0.35 + 0.3 * math.sin(4 * math.pi * c - 1.8)
            for hx, fx, lift, near in feet:
                rig["legs"].append(((hx, self.HIP_Y + bob * 0.7),
                                    (hx + fx, g - 1.2 - lift), near, -0.5 if lift else 0.4))
            rig["tail_y"] = bob * 0.6
            return rig
        legs = {k: [hx, self.HIP_Y, hx, g - 1.2, near, 0.0]
                for k, (hx, near) in dict(bf=(-7.5, False), ff=(6.5, False),
                                          bn=(-7.5, True), fn=(6.5, True)).items()}
        if act == "bow":
            k = self._ramp(p, 0.0, 0.28) * (1 - self._ramp(p, 0.58, 0.72))
            shake = (math.sin(2 * math.pi * 6 * (p - 0.72) / 0.28) * (1 - (p - 0.72) / 0.28)
                     if p > 0.72 else 0.0)
            hold = self._bump(p, 0.3, 0.6)
            for key in ("ff", "fn"):
                legs[key][1] += 3.5 * k
                legs[key][2] += 9.0 * k + (0.8 if key == "fn" else 0.0) * k
            for key in ("bf", "bn"):
                legs[key][1] -= 3.4 * k
            rig["body"][4] = 13.0 * k + 6.0 * shake
            rig["body"][1] += 1.2 * k
            rig["head"][0] += 3.5 * k
            rig["head"][1] += 8.0 * k
            rig["head"][2] = 8.0 * k + 14.0 * shake
            rig["face"].update(squint=1.0 if k > 0.5 else 0.0, ear_flat=0.4 * k,
                               mouth=0.85 * self._bump(p, 0.32, 0.58))
            rig["tail_rest"] = (-0.9 * k - 0.6 * (1 - k), -1.45 * k - 1.1 * (1 - k),
                                -1.75 * k - 1.5 * (1 - k), -2.1 * k - 1.6 * (1 - k))
            rig["jitter"] = 0.25 * hold
        elif act == "crouch":
            k = self._ramp(p, 0.0, 0.45)
            wig = 0.9 * math.sin(now * 24.0) * self._ramp(p, 0.4, 0.7)
            rig["body"][1] += 3.4 * k
            rig["body"][0] += wig * 0.5
            rig["body"][4] = -3.0 * k
            for key in ("bf", "bn"):
                legs[key][1] += 2.6 * k
                legs[key][0] += wig
                legs[key][2] += 2.5 * k + wig
            for key in ("ff", "fn"):
                legs[key][1] += 3.2 * k
            rig["head"][0] += 1.8 * k
            rig["head"][1] += 4.5 * k
            rig["face"].update(perk=k, look_x=1.8, look_y=-0.6 * k)
            rig["tail_rest"] = (0.6, 0.35, 0.0, -0.5 + 0.6 * math.sin(now * 12.0) * k)
            rig["tail_scale"] = 1.0 - 0.2 * k
        elif act == "air":
            up = math.sin(math.pi * p)
            rig["body"][2] += 2.0
            rig["body"][3] -= 1.0
            rig["body"][4] = -16.0 + 30.0 * p
            for key in ("ff", "fn"):                    # tucked, then reaching down
                reach = self._ramp(p, 0.55, 0.9)
                legs[key][2] = legs[key][0] + 2.5 - 0.5 * reach
                legs[key][3] = self.HIP_Y + 3.0 + 3.0 * reach
            for key in ("bf", "bn"):                    # pushed out behind
                legs[key][2] = legs[key][0] - 6.5 * (1 - p) - 1.0
                legs[key][3] = self.HIP_Y + 5.5 - 2.0 * p
            rig["head"][1] += 1.0 - 2.0 * p
            rig["face"].update(look_x=1.8, look_y=-1.1 + 2.2 * p, perk=1.0 - p)
            rig["tail_rest"] = (0.6 - 1.55 * up, 0.35 - 1.8 * up, 0.0 - 1.85 * up,
                                -0.5 - 1.45 * up)
            rig["tail_scale"] = 0.8 + 0.2 * up
        elif act == "land":
            first = 1 - self._ramp(p, 0.0, 0.35)
            squash = self._bump(p, 0.2, 0.8)
            for key in ("bf", "bn"):                    # hind feet come down last
                legs[key][3] -= 3.0 * first
                legs[key][1] -= 1.0 * first
            rig["body"][4] = 8.0 * first
            rig["body"][1] += 2.4 * squash
            rig["sq"] = 1.0 - 0.1 * squash
            rig["head"][1] += 2.0 * squash
            rig["face"].update(squint=1.0 if squash > 0.6 else 0.0)
        for key in ("bf", "ff", "bn", "fn"):
            hx, hy, fx, fy, near, _ = legs[key]
            rig["legs"].append(((hx, hy), (fx, fy), near, 0.4))
        return rig

    def _draw_side(self, p: QPainter, pose: Pose) -> None:
        self._base_xf = p.transform()
        p.save()
        if pose.facing < 0:
            p.scale(-1, 1)
        rig = self._side_rig(pose)
        outline = QPen(self.LINE, 0.8)
        fur = QRadialGradient(QPointF(-2, 3), 22)
        fur.setColorAt(0.0, self.CREAM)
        fur.setColorAt(1.0, self.CREAM_LO)

        # glow, low and long, and a soft shadow under her
        halo = QRadialGradient(QPointF(0, 6), 24)
        c0 = QColor(pose.light)
        c0.setAlpha(int(min(255, 90 * pose.glow)))
        c1 = QColor(pose.light)
        c1.setAlpha(0)
        halo.setColorAt(0.0, c0)
        halo.setColorAt(1.0, c1)
        p.setPen(Qt.NoPen)
        p.setBrush(halo)
        p.drawEllipse(QPointF(0, 6), 25, 18)
        airy = 0.4 if pose.act == "air" else 1.0
        p.setBrush(QColor(120, 100, 90, int(40 * airy)))
        p.drawEllipse(QPointF(0, self.GROUND + 1.2), 13 * airy, 1.8)

        bx, by, brx, bry, brot = rig["body"]
        # the plume, held up over her back (drawn mirrored so it leans back)
        p.save()
        p.translate(bx + 1.2, by - 18.5 + rig["tail_y"])
        p.scale(-1, 1)
        # held low (crouching, trotting) it is a touch smaller, so it sweeps
        # out behind her without running into the sprite's edge
        low = rig.get("tail_scale", 1.0)
        if low != 1.0:
            p.translate(8.5, 14.5)
            p.scale(low, low)
            p.translate(-8.5, -14.5)
        tpose = pose.but(walk=pose.walk or 1e-3)
        self._draw_tail(p, tpose, rest=rig["tail_rest"])
        p.restore()

        def leg(hip, foot, near, bend):
            hip, foot = QPointF(*hip), QPointF(*foot)
            mid = QPointF((hip.x() + foot.x()) / 2 + (1.2 if hip.x() > 0 else -1.2) * bend,
                          (hip.y() + foot.y()) / 2)
            path = QPainterPath(hip)
            path.quadTo(mid, foot)
            shade = QColor(248, 243, 236) if near else QColor(222, 210, 200)
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(self.LINE, 7.4, Qt.SolidLine, Qt.RoundCap))
            p.drawPath(path)
            p.setPen(QPen(shade, 6.0, Qt.SolidLine, Qt.RoundCap))
            p.drawPath(path)
            p.setPen(Qt.NoPen)
            self._mitten(p, outline, QPointF(foot.x() + 0.9, foot.y() + 0.5),
                         1.0 if near else 0.6)

        for hip, foot, near, bend in rig["legs"]:          # far side first
            if not near:
                leg(hip, foot, near, bend)
        # body: round, plush and low, rolling and squashing with each step
        p.save()
        p.translate(bx, by + bry)
        p.rotate(brot)
        p.scale(2.0 - rig["sq"], rig["sq"])
        p.translate(0, -bry)
        p.setPen(outline)
        p.setBrush(fur)
        p.drawEllipse(QPointF(0, 0), brx, bry)
        p.setPen(Qt.NoPen)
        under = QRadialGradient(QPointF(0, bry * 0.8), 12)
        under.setColorAt(0.0, QColor(150, 140, 160, 70))
        under.setColorAt(1.0, QColor(150, 140, 160, 0))
        p.setBrush(under)
        p.drawEllipse(QPointF(0, bry * 0.55), brx - 1.5, 3.6)
        # a warm highlight along the back
        top = QRadialGradient(QPointF(-2, -bry * 0.6), 9)
        top.setColorAt(0.0, QColor(255, 252, 244, 150))
        top.setColorAt(1.0, QColor(255, 252, 244, 0))
        p.setBrush(top)
        p.drawEllipse(QPointF(-2, -bry * 0.45), brx * 0.7, bry * 0.45)
        # the white bib, at the front
        j = rig.get("jitter", 0.0) * math.sin(pose.now * 150.0)
        bib = QPainterPath(QPointF(brx - 7.0, -bry + 2.5))
        bib.cubicTo(QPointF(brx + 1.6 + j, -bry + 3.5), QPointF(brx + 2.2 + j, bry * 0.45),
                    QPointF(brx - 4.0, bry * 0.85))
        bib.cubicTo(QPointF(brx - 5.0, 2), QPointF(brx - 6.5, -2), QPointF(brx - 7.0, -bry + 2.5))
        p.setBrush(QColor(255, 252, 244))
        p.drawPath(bib)
        p.restore()
        for hip, foot, near, bend in rig["legs"]:
            if near:
                leg(hip, foot, near, bend)

        # the head: big and round (she's a kitten), bobbing a beat after the body
        hx, hy, hrot, k = rig["head"]
        p.save()
        p.translate(hx, hy)
        p.rotate(hrot)
        p.scale(k, k)
        p.translate(0, 4)
        look = pose.but(**dict(dict(carried=0.0, head_x=0.35, head_y=0.0, ear_x=0.35),
                               **rig["face"]))
        self._head_rel = p.transform() * self._base_xf.inverted()[0]
        self._draw_head(p, look, outline, fur)
        p.restore()
        p.restore()

    def place_prop(self, p: QPainter, pose: Pose) -> None:
        """Wherever her head went this frame, the accessory goes too."""
        rel = getattr(self, "_head_rel", None)
        if rel is not None:
            p.setTransform(rel, True)

    @classmethod
    def _mitten(cls, p: QPainter, outline: QPen, at: QPointF, k: float,
                spread: float = 0.0) -> None:
        """A broad white paw with three little toe tufts. ``spread`` > 0
        fans the toes out (pressing down), < 0 curls them in."""
        w = 3.7 + 0.5 * spread
        p.setPen(outline)
        p.setBrush(QColor(255, 253, 248))
        p.drawEllipse(at, w, 2.5 - 0.3 * max(0.0, -spread))
        p.setPen(QPen(QColor(200, 186, 176, int(170 * k)), 0.5, Qt.SolidLine,
                      Qt.RoundCap))
        gap = 1.2 + 0.45 * spread
        for dx in (-gap, 0.0, gap):
            p.drawLine(QPointF(at.x() + dx, at.y() + 0.9),
                       QPointF(at.x() + dx * (1.1 + 0.3 * spread), at.y() + 2.3))
        p.setPen(Qt.NoPen)

    # -- the tail ---------------------------------------------------------
    # A 5-node spine (root, base, lower-mid, upper-mid, tip): four segments,
    # each with a resting angle. Motion enters at the root and each segment
    # follows the one before it a couple of frames late (a damped chase), so
    # it travels down the tail as an S-wave and the tip finishes last.
    TAIL_LEN = (4.0, 5.2, 5.2, 4.6)
    TAIL_GAIN = (0.15, 0.5, 0.8, 1.0)        # root stays put, the tip moves most
    TAIL_UP = (-0.1, -0.6, -1.1, -1.4)       # sitting: a soft J rising beside her (never curled over)
    TAIL_WALK = (-0.7, -1.3, -1.6, -1.75)    # walking: held up like a feather duster
    TAIL_DRAPE = (1.0, 2.3, 2.95, 3.15)      # asleep: wrapped round her paws
    TAIL_HANG = (0.9, 1.2, 1.3, 1.25)        # held up: hangs down
    TAIL_LAG_S = 0.07                        # ~2 frames per node
    TAIL_FLOOR = 16.8                        # its centreline lies no lower (the floor)
    TAIL_MAX_X = 19.5                        # ... and reaches no further out
    TAIL_SETTLE_S = 0.16                     # heavy, cushioned settling

    def _tail_step(self, pose: Pose, rest_override=None):
        """Advance the tail's chain to ``pose.now``; returns the segments'
        angles and the per-node lag (for the fur tufts)."""
        now = pose.now
        drape = 1.0 if pose.asleep else 0.0
        hang = pose.carried
        up = self.TAIL_WALK if pose.walk else self.TAIL_UP
        rest = [u + (d - u) * drape for u, d in zip(up, self.TAIL_DRAPE)]
        rest = [r + (h - r) * hang for r, h in zip(rest, self.TAIL_HANG)]
        if rest_override is not None:
            rest = list(rest_override)
        live = max(pose.stir, 0.5 if pose.asleep else 0.0)
        w = 3.4 * (0.5 if pose.asleep else 1.0)
        # what the hips do: a lazy idle sway, a swish, the walk's
        # counter-sway, and the drag when she is swung about
        drive = (0.16 * live * math.sin(now * w)
                 + 0.55 * pose.swish * math.sin(now * 7.0)
                 - 0.22 * math.sin(pose.walk) * (1.0 if pose.walk else 0.0)
                 - 0.9 * pose.swing * pose.carried)
        st = getattr(self, "_tail", None)
        dt = None if st is None else now - st["t"]
        if st is None or dt is None or dt < 0 or dt > 0.6:
            st = self._tail = {"t": now, "o": [drive] * 4, "rest": list(rest)}
            dt = 0.0
        st["t"] = now
        o, r = st["o"], st["rest"]
        lag = 1.0 - math.exp(-dt / self.TAIL_LAG_S) if dt else 0.0
        settle = 1.0 - math.exp(-dt / self.TAIL_SETTLE_S) if dt else 0.0
        prev = drive
        for k in range(4):
            o[k] += (prev - o[k]) * lag
            prev = o[k]
            # the tip settles last: heavier drag toward the end
            r[k] += (rest[k] - r[k]) * settle / (1.0 + 0.2 * k)
        # tip: a lazy figure-eight (vertical at twice the sway) and a soft
        # hook into the turn when the wave reverses
        eight = 0.16 * live * math.sin(2.0 * now * w + 0.8)
        hook = 0.8 * (o[3] - o[2])
        angles = [r[k] + self.TAIL_GAIN[k] * o[k] for k in range(4)]
        # the vertical half of the eight bends the middle (its sideways
        # direction differs from the tip's, so the tip traces a loop)
        angles[1] += 0.8 * eight
        angles[2] += 0.5 * eight + 0.4 * hook
        angles[3] += hook
        st["front"] = r[2] > 1.4          # wrapped round in front of her paws
        return angles, [o[k] - (o[k - 1] if k else drive) for k in range(4)]

    def _draw_tail(self, p: QPainter, pose: Pose, rest=None) -> None:
        """A long plush plume: pinched at the root, full through the middle,
        a soft rounded feathered tip; cream at the rump darkening to seal
        along the shaft, fur scallops on the underside."""
        angles, lags = self._tail_step(pose, rest)
        self._tail_geom = (angles, lags)
        if not self._tail["front"]:
            self._paint_tail(p, pose, angles, lags)

    def _draw_tail_front(self, p: QPainter, pose: Pose) -> None:
        """Wrapped round her paws (asleep): drawn over the body."""
        if getattr(self, "_tail", None) and self._tail.get("front"):
            self._paint_tail(p, pose, *self._tail_geom)

    @staticmethod
    def _soft_cap(v: float, lim: float, knee: float = 3.5) -> float:
        """``v``, eased so it never passes ``lim``: the tail bends along
        the edge rather than bunching against it."""
        k = lim - knee
        return v if v <= k else k + knee * math.tanh((v - k) / knee)

    def _paint_tail(self, p: QPainter, pose: Pose, angles, lags) -> None:
        """A bushy feather-duster plume: slim at the root, widening toward
        the end, its whole edge made of soft fur locks that flow toward the
        tip; cream at the rump into seal point. No stripes, no curl."""
        flat = 1.0 - 0.15 * (1.0 if pose.asleep else 0.0)
        x, y = 8.5, 14.5 + 1.5 * pose.carried
        short = 1.0 - 0.3 * pose.carried
        nodes = [QPointF(x, y)]
        for a, ln in zip(angles, [ln * short for ln in self.TAIL_LEN]):
            x += ln * math.cos(a)
            y += ln * math.sin(a)
            # the floor and the sprite's edge: it drapes along them rather
            # than poking out of the frame
            nodes.append(QPointF(self._soft_cap(x, self.TAIL_MAX_X),
                                 self._soft_cap(y, self.TAIL_FLOOR - 1.2 * pose.carried)))
        # a smooth centreline through the nodes (Catmull-Rom)
        pts = []
        ext = [nodes[0]] + nodes + [nodes[-1]]
        per = 4
        for i in range(1, len(ext) - 2):
            p0, p1, p2, p3 = ext[i - 1], ext[i], ext[i + 1], ext[i + 2]
            for j in range(per):
                t = j / float(per)
                t2, t3 = t * t, t * t * t
                pts.append(QPointF(
                    0.5 * (2 * p1.x() + (-p0.x() + p2.x()) * t
                           + (2 * p0.x() - 5 * p1.x() + 4 * p2.x() - p3.x()) * t2
                           + (-p0.x() + 3 * p1.x() - 3 * p2.x() + p3.x()) * t3),
                    0.5 * (2 * p1.y() + (-p0.y() + p2.y()) * t
                           + (2 * p0.y() - 5 * p1.y() + 4 * p2.y() - p3.y()) * t2
                           + (-p0.y() + 3 * p1.y() - 3 * p2.y() + p3.y()) * t3)))
        pts.append(nodes[-1])
        n = len(pts)

        def radius(t: float) -> float:
            # slim root, full and bushy toward the end
            k = min(1.0, t / 0.7)
            return (2.4 + 3.3 * k * k * (3 - 2 * k)) * flat

        frame = []
        for i in range(n):
            a_ = pts[max(0, i - 1)]
            b_ = pts[min(n - 1, i + 1)]
            dx, dy = b_.x() - a_.x(), b_.y() - a_.y()
            ln = math.hypot(dx, dy) or 1.0
            frame.append((-dy / ln, dx / ln, dx / ln, dy / ln, radius(i / float(n - 1))))

        # the edge: a fur lock between every pair of samples, pointing a
        # little toward the tip; the locks sway a beat behind the bone
        wob = [0.5 * math.sin(pose.now * 3.0 - i * 0.7) * max(pose.stir, pose.swish)
               for i in range(n)]

        def edge(side: float):
            out = []
            for i in range(n - 1):
                nx, ny, tx, ty, r = frame[i]
                q = QPointF(pts[i].x() + nx * r * side, pts[i].y() + ny * r * side)
                nx2, ny2, tx2, ty2, r2 = frame[i + 1]
                rm = 0.5 * (r + r2) * 1.16 + 0.35
                mx = 0.5 * (pts[i].x() + pts[i + 1].x())
                my = 0.5 * (pts[i].y() + pts[i + 1].y())
                k = i / float(n - 1)
                lock = QPointF(mx + nx * rm * side + tx * (0.8 + 0.8 * k + wob[i] * k),
                               my + ny * rm * side + ty * (0.8 + 0.8 * k + wob[i] * k))
                out.append((q, lock))
            return out

        left, right = edge(1.0), edge(-1.0)
        nx, ny, tx, ty, r_tip = frame[-1]
        tip = pts[-1]
        env = QPainterPath(left[0][0])
        for i, (q, lock) in enumerate(left):
            nxt = left[i + 1][0] if i + 1 < len(left) else \
                QPointF(tip.x() + nx * r_tip, tip.y() + ny * r_tip)
            env.quadTo(lock, nxt)
        # the end: a soft rounded fan of locks (a feather duster, not a point)
        fan = 9
        for f in range(fan + 1):
            ang = math.pi * f / fan                       # from the left side round to the right
            ca, sa = math.cos(ang), math.sin(ang)
            ox, oy = nx * ca + tx * sa, ny * ca + ty * sa
            q = QPointF(tip.x() + ox * r_tip * 1.05, tip.y() + oy * r_tip * 1.05)
            if f:
                mid = math.pi * (f - 0.5) / fan
                cm, sm = math.cos(mid), math.sin(mid)
                lx = tip.x() + (nx * cm + tx * sm) * (r_tip * 1.17 + 0.2) + tx * 0.3
                ly = tip.y() + (ny * cm + ty * sm) * (r_tip * 1.17 + 0.2) + ty * 0.3
                env.quadTo(QPointF(lx, ly), q)
        for i in range(len(right) - 1, -1, -1):
            q, lock = right[i]
            env.quadTo(lock, q)
        env.closeSubpath()

        def colour(t: float) -> QColor:
            stops = ((0.0, (246, 238, 226)), (0.3, (214, 192, 174)),
                     (0.7, (156, 124, 108)), (1.0, (128, 100, 88)))
            for (t0, c0), (t1, c1) in zip(stops, stops[1:]):
                if t <= t1:
                    k = (t - t0) / (t1 - t0)
                    return QColor(*[int(u + (v - u) * k) for u, v in zip(c0, c1)])
            return QColor(*stops[-1][1])

        grad = QLinearGradient(nodes[0], QPointF(tip.x() + tx * r_tip, tip.y() + ty * r_tip))
        for t in (0.0, 0.3, 0.7, 1.0):
            grad.setColorAt(t, colour(t))
        p.setPen(QPen(self.LINE, 0.8, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.setBrush(grad)
        p.drawPath(env)
        # soft light on the fur's top side, and a few short fur flicks
        p.setPen(Qt.NoPen)
        mid = pts[n // 2]
        mnx, mny, _a, _b, mr = frame[n // 2]
        glow = QRadialGradient(QPointF(mid.x() + mnx * mr * 0.35 - 1, mid.y() + mny * mr * 0.35 - 1),
                               mr * 1.4)
        glow.setColorAt(0.0, QColor(255, 248, 238, 90))
        glow.setColorAt(1.0, QColor(255, 248, 238, 0))
        p.setBrush(glow)
        p.drawPath(env)
        p.setPen(Qt.NoPen)


SKINS: Dict[str, Skin] = {}


def register(skin: Skin) -> None:
    """Add a skin to the choices in Settings."""
    SKINS[skin.key] = skin


def get(key: str) -> Skin:
    return SKINS.get(key) or SKINS["lumen"]


def choices() -> List[Skin]:
    return list(SKINS.values())


register(LumenSkin())
register(LunaSkin())
