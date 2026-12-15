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
from typing import Dict, List, Optional

from PyQt5.QtCore import QPointF, QRectF, Qt
from PyQt5.QtGui import (QBrush, QColor, QImage, QLinearGradient, QPainter, QPainterPath, QPen,
                         QRadialGradient, QTransform)

# how far her body rolls with the flop's tail as it swings (degrees)
FLOP_HEAVE_DEG = -5.0
# walking, how far her hips sit up inside her body from HIP_Y (base units)
# her stretch: how much further each front paw reaches (base units), how far
# in the far hind leg stands, how far forward under her rump the hind legs
# stand, and how much their hocks bend back (a straight leg there cut her
# rump off flat)
BOW_NEAR_REACH = 0.0
BOW_FAR_REACH = 4.0
BOW_FAR_HIND_IN = 1.2
BOW_HIND_UNDER = 2.0
BOW_HOCK = 1.5
BOW_WRIST_IN = 1.1
CROUCH_HIND_IN = 2.2
BOW_RUFF_UP = 0.5
# how far the tail's root runs on in under her body (base units)
TAIL_ROOT_IN = 4.0
# a paw raised this far over its elbow has its leg below it (base units)
RAISED_ARM_MIN = 3.5
WALK_HIP_IN = 1.8
# the round top of a walking leg, drawn over her side (thigh, shoulder): as
# wide as the leg's top, and how far in (0..1 of her) it melts into her
JOINT_HIND_R = 5.2
JOINT_FRONT_R = 3.8
JOINT_MELT = 0.72
JOINT_LINE = 0.55                        # its outline's weight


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
    # stretch), "yawn", "groom" (a face wash), "chest" (a chest wash),
    # "knead", "flop", "crouch", "air", "land".
    act: str = ""
    act_p: float = 0.0
    trot: float = 0.0         # 0..1 a long trip: trot rather than walk
    purr: float = 0.0         # 0..1 contented: half-closed eyes, a soft rumble
    nap: str = ""             # how it sleeps: "" or "loaf", "curl" (a crescent), "sprawl"
    whisker: float = 0.0      # -1..1 a whisker twitch (in its sleep)
    # The face (set by the skin while acting, or by mascot.py):
    mouth: float = 0.0        # 0..1 open wide (a yawn)
    tongue: float = 0.0       # 0..1 the tongue out (a lick)
    squint: float = 0.0       # 0..1 eyes squeezed shut
    lids: float = 0.0         # 0..1 heavy, half-closed eyelids (contented)
    ear_flat: float = 0.0     # 0..1 ears out and down
    soft_mouth: float = 0.0   # 0..1 a relaxed, sleepy mouth (just a tiny soft line)
    three_q: float = 0.0      # 0..1 the head turned three-quarters toward +x (side-on poses)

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
    # How far it reaches, sitting (antennae or ears to feet): the speech
    # bubble sits just above (or below) this
    top, bottom = -20.0, 14.0
    # The part that catches the mouse: (left, top, right, bottom)
    hit = (-11.0, -12.0, 11.0, 10.0)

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
    head_top, head_w, neck_y = -14.4, 12.2, 5.6
    top, bottom = -19.5, 23.0
    hit = (-14.0, -16.0, 14.0, 23.0)      # her head, body and paws (not the tail)

    CREAM = QColor(250, 244, 234)
    CREAM_LO = QColor(226, 212, 196)
    POINT = QColor(140, 126, 122)        # soft blue-grey taupe point
    POINT_LO = QColor(104, 93, 92)
    LINE = QColor(138, 126, 120, 200)   # #8a7e78: a soft warm taupe      # a soft outline so she reads on light paper
    INK = QColor(74, 56, 52)             # eyes shut
    MOUTH = (112, 76, 66)                # a warm dark brown, never black

    # Her eyes (the owner's eye spec, revised for youth): big, round,
    # wide-eyed kitten eyes set below the middle of her head (a tall,
    # round forehead, a short muzzle bridge). The iris fills the whole
    # opening (no white showing, only a soft cream glint at the inner
    # corner), a smooth gradient from soft royal blue to pastel sky-cyan;
    # a big velvety navy pupil (70 % of the eye's width) glides toward
    # the pointer; one large soft catchlight and a small one opposite.
    # No creases or lines above or under the eye: the lids blend into the
    # fur. The lids still carry the expressions: a slow blink, eyes that
    # lift into happy arcs, a wider, rounder look when curious.
    EYE_LOOK = dict(
        rx=2.9, ry=2.95,                 # the opening: half width, half height
        round=0.9,                       # 0 an almond .. 1 round: a big, soft oval
        iris=1.1,                        # the iris overfills it: the lids always frame it,
                                         # even looking aside (never a white, blank stare)
        lid_clip=0.09,                   # the lid rests softly on the iris's top
        pupil=0.68,                      # a large, soft pupil: its height, of the iris's
        pupil_aspect=0.86,               # a soft oval (not a slit)
        travel=0.25,                     # pupil travel, of the opening (at most 25 %)
        glint_follow=0.18,               # catchlights follow the pupil this much
        glint=0.45,                      # the big catchlight's radius, of the pupil's
        iris_top=(70, 104, 206), iris_low=(156, 224, 248),
        pupil_col=(24, 28, 58), pupil_edge=(50, 62, 112),
        rim=(96, 112, 150, 70), tear=(255, 246, 232, 170),
        sclera=(250, 248, 244),          # only a sliver shows, at the corners
        lash=(112, 86, 82),              # a soft, simple lid curve (no liner, no wings)
    )
    eye_y, eye_dx = -3.4, 4.4
    NOSE_DY = 0.8                        # nose, mouth and whiskers sit this much lower
    eye_r = 3.5                         # glasses: a lens round each eye

    def _lid_curves(self, rx: float, h: float, close: float, smile: float,
                    wide: float, rnd: float = 0.0, dome: float = 0.0):
        """The two lids as cubic Béziers in eye-local units (u toward the
        outer corner, v down): (corner_in, c1, c2, corner_out) for the upper
        lid and (corner_out, c1, c2, corner_in) for the lower one."""
        def mix(a: float, b: float) -> float:            # almond -> round
            return a + (b - a) * rnd
        q = 4.0 / 3.0                                     # a cubic half-ellipse
        inner, outer = QPointF(-rx, mix(0.3, 0.0)), QPointF(rx, mix(-0.25, 0.0))
        # the lower lid: a soft curve under the eye; smiling, it rises into
        # an upward curve
        lo = [QPointF(mix(0.6, 1.0) * rx, h * (mix(1.15, q) - 1.8 * smile)),
              QPointF(mix(-0.55, -1.0) * rx, h * (mix(1.2, q) - 1.85 * smile))]
        # the upper lid: arched (wider when curious); closing, it comes
        # down onto the lower lid, its middle relaxing lower than its
        # corners on the way (a flat lid would look bored)
        # closing, the lower lid flattens into the shut eye's shallow curve
        # (so a blink never shows a deep U)
        shut = [QPointF(0.55 * rx, 0.75 * h), QPointF(-0.55 * rx, 0.75 * h)]
        lo = [QPointF(a.x() + (b.x() - a.x()) * close, a.y() + (b.y() - a.y()) * close)
              for a, b in zip(lo, shut)]
        inner = QPointF(inner.x(), inner.y() + (0.2 * h - inner.y()) * close)
        outer = QPointF(outer.x(), outer.y() + (0.2 * h - outer.y()) * close)
        up = [QPointF(mix(-0.55, -1.0) * rx, -mix(1.32, q) * h * wide),
              QPointF(mix(0.6, 1.0) * rx, -mix(1.36, q) * h * wide)]
        # a blink's lid relaxes lower in the middle on the way; a drowsy
        # lid (dome) keeps a soft rounded arch all the way down, so it never
        # goes flat (stern) and lands right on the shut crease
        sag = (0.5 - 1.5 * dome) * h * math.sin(math.pi * close)
        up = [QPointF(u.x() + (l.x() - u.x()) * close, u.y() + (l.y() - u.y()) * close + sag)
              for u, l in zip(up, reversed(lo))]
        return (inner, up[0], up[1], outer), (outer, lo[0], lo[1], inner)

    def _open_eye(self, p: QPainter, ex: float, ey: float, s: int, lx: float, ly: float,
                  pose: Pose) -> None:
        k = self.EYE_LOOK
        rx, h = k["rx"], k["ry"]
        smile = max(pose.happy, pose.purr)
        ink = QPen(self.INK, 0.85, Qt.SolidLine, Qt.RoundCap)

        def at(q: QPointF) -> QPointF:                  # eye-local -> face
            return QPointF(ex + s * q.x(), ey + q.y())
        if smile > 0.75 and not pose.asleep:
            # beaming: eyes lifted into happy arches
            p.setPen(ink)
            p.setBrush(Qt.NoBrush)
            arc = QPainterPath(at(QPointF(-0.85 * rx, 0.45 * h)))
            arc.quadTo(at(QPointF(0.0, -0.75 * h)), at(QPointF(0.85 * rx, 0.45 * h)))
            p.drawPath(arc)
            p.setPen(Qt.NoPen)
            return
        # happy, the lower lid lifts while the eye stays wide open; heavy
        # lids come only part way down (a young cat doesn't look weary)
        # drowsy: one smooth movement from open to the shut crease, the lid
        # a soft dome all the way and the lower lid lifting a touch (cozy)
        drowsy = 0.0 if pose.asleep else min(1.0, 1.1 * pose.lids)
        dome = 1.0 if drowsy >= pose.blink else 0.0
        close = 1.0 if pose.asleep else max(pose.blink, drowsy)
        lift = 0.55 * smile / 0.75 + 0.6 * drowsy
        wide = 1.0 + 0.08 * pose.perk
        (u0, u1, u2, u3), (l0, l1, l2, l3) = self._lid_curves(rx, h, close, lift, wide,
                                                              k["round"], dome)
        if close > 0.96:
            # shut: just the lid's line, a soft, shallow downward curve (a
            # peaceful sleepy crease)
            p.setPen(QPen(QColor(*self.MOUTH, 230), 0.8, Qt.SolidLine, Qt.RoundCap))
            p.setBrush(Qt.NoBrush)
            shut = QPainterPath(at(l3))
            shut.cubicTo(at(l2), at(l1), at(l0))
            p.drawPath(shut)
            p.setPen(Qt.NoPen)
            return
        opening = QPainterPath(at(u0))
        opening.cubicTo(at(u1), at(u2), at(u3))
        opening.cubicTo(at(l1), at(l2), at(l3))
        opening.closeSubpath()
        # a big, soft oval: the iris fills it (a little white shows only
        # when she looks aside), its very top tucked under a soft lid
        p.setPen(QPen(QColor(150, 136, 140, 90), 0.45))           # a soft rim, not a stark one
        p.setBrush(QColor(*k["sclera"]))
        p.drawPath(opening)
        p.setPen(Qt.NoPen)
        p.save()
        p.setClipPath(opening, Qt.IntersectClip)
        ri = k["iris"] * rx
        lid_top = -h * wide                                  # the upper lid's crest (open)
        cy = lid_top + (1.0 - 2.0 * k["lid_clip"]) * ri      # so the lid covers lid_clip
        tx = k["travel"] * rx * max(-1.0, min(1.0, lx / 1.6))
        ty = k["travel"] * h * max(-1.0, min(1.0, ly / 1.1))
        ic = QPointF(ex + tx, ey + cy + ty)
        # the lid's soft shadow on the white
        shade = QLinearGradient(QPointF(ex, ey + lid_top), QPointF(ex, ey))
        shade.setColorAt(0.0, QColor(120, 128, 160, 70))
        shade.setColorAt(1.0, QColor(120, 128, 160, 0))
        p.setBrush(QBrush(shade))
        p.drawRect(QRectF(ex - rx - 1, ey + lid_top - 1, 2 * rx + 2, -lid_top + 1))
        # the iris: deep sapphire to clear azure, top to bottom
        grad = QLinearGradient(QPointF(ic.x(), ic.y() - ri), QPointF(ic.x(), ic.y() + ri))
        grad.setColorAt(0.0, QColor(*k["iris_top"]))
        grad.setColorAt(1.0, QColor(*k["iris_low"]))
        p.setBrush(QBrush(grad))
        p.drawEllipse(ic, ri, ri)
        # a soft, deeper blue round the edge of the opening, so it sits
        # nestled in the face rather than cut out of it
        edge_soft = QRadialGradient(QPointF(ex, ey), max(rx, h) * 1.05)
        edge_soft.setColorAt(0.0, QColor(30, 50, 120, 0))
        edge_soft.setColorAt(0.72, QColor(30, 50, 120, 0))
        edge_soft.setColorAt(1.0, QColor(30, 50, 120, 70))
        p.setBrush(QBrush(edge_soft))
        p.drawEllipse(QPointF(ex, ey), rx * 1.1, h * 1.1)
        # the pupil: a soft, velvety vertical oval (curious: a little wider)
        dil = 1.0 + 0.1 * pose.perk
        rpy = k["pupil"] * ri * dil
        rpx = k["pupil_aspect"] * rpy
        pc = QPointF(ic.x(), ic.y() + 0.05 * ri)
        velvet = QRadialGradient(QPointF(pc.x(), pc.y() + 0.2 * rpy), rpy)
        velvet.setColorAt(0.0, QColor(*k["pupil_col"]))
        velvet.setColorAt(0.75, QColor(*k["pupil_col"]))
        velvet.setColorAt(1.0, QColor(*k["pupil_edge"]))
        p.setBrush(QBrush(velvet))
        p.drawEllipse(pc, rpx, rpy)
        # the upper lid's shadow across the top of the iris (watery depth)
        top = QLinearGradient(QPointF(ex, ey + lid_top), QPointF(ex, ey + lid_top + 0.9 * ri))
        top.setColorAt(0.0, QColor(20, 28, 70, 95))
        top.setColorAt(1.0, QColor(20, 28, 70, 0))
        p.setBrush(QBrush(top))
        p.drawRect(QRectF(ex - rx - 1, ey + lid_top - 1, 2 * rx + 2, 0.9 * ri + 1))
        # catchlights, fixed to the light (they follow the iris only a
        # little): a soft oval near the top-left, a tiny twinkle opposite
        f = k["glint_follow"]
        gc = QPointF(ex + f * tx, ey + cy + f * ty)
        r1 = k["glint"] * ri * 0.72
        c1 = QPointF(gc.x() - 0.3 * ri, gc.y() - 0.22 * ri)
        soft = QRadialGradient(c1, r1)
        soft.setColorAt(0.0, QColor(255, 255, 255, 250))
        soft.setColorAt(0.65, QColor(255, 255, 255, 225))
        soft.setColorAt(1.0, QColor(255, 255, 255, 0))
        p.setBrush(QBrush(soft))
        p.drawEllipse(c1, r1, r1 * 0.8)
        p.setBrush(QColor(255, 255, 255, 225))
        p.drawEllipse(QPointF(gc.x() + 0.38 * ri, gc.y() + 0.36 * ri), 0.11 * ri, 0.11 * ri)
        p.restore()
        # a soft, simple lid curve, fading out at both corners
        lash = QColor(*k["lash"])
        lash.setAlpha(int(150 * (1.0 - 0.6 * min(1.0, close * 1.6))))
        line = QLinearGradient(at(QPointF(-rx, 0)), at(QPointF(rx, 0)))
        clear = QColor(lash)
        clear.setAlpha(0)
        line.setColorAt(0.0, clear)
        line.setColorAt(0.3, lash)
        line.setColorAt(0.7, lash)
        line.setColorAt(1.0, clear)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QBrush(line), 0.5, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        arch = QPainterPath(at(u0))
        arch.cubicTo(at(u1), at(u2), at(u3))
        p.drawPath(arch)
        if close > 0.75:
            # nearly shut: the lid's edge warms into the shut eye's soft line
            c = QColor(*self.MOUTH)
            c.setAlpha(int(230 * min(1.0, (close - 0.75) / 0.21) ** 1.5))
            p.setPen(QPen(c, 0.75, Qt.SolidLine, Qt.RoundCap))
            edge = QPainterPath(at(u0))
            edge.cubicTo(at(u1), at(u2), at(u3))
            p.drawPath(edge)
        p.setPen(Qt.NoPen)

    def walking(self, pose: Pose) -> bool:
        return bool(pose.walk) and pose.carried < 0.5 and not pose.asleep

    SIDE_ACTS = ("bow", "crouch", "air", "land")

    # the flop: a lean from the sit, then (side-on) a heavy sideways
    # collapse onto the floor, a limp lie, and back up to the sit
    FLOP_SIDE = (0.1, 0.86)

    def flopped(self, pose: Pose) -> bool:
        a, b = self.FLOP_SIDE
        return (pose.act == "flop" and a <= pose.act_p < b and pose.carried < 0.5
                and not pose.nap)

    def side_on(self, pose: Pose) -> bool:
        return (self.walking(pose) or pose.act in self.SIDE_ACTS
                or self.flopped(pose)) and not pose.asleep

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
        if act == "flop" and not pose.asleep:
            loaf = 0.0          # the flop falls from the sit (low, it would leave the frame)
        loaf *= 1.0 - min(1.0, pose.carried)     # picked up, she hangs long, not curled
        rig = dict(rot=0.0, pivot=(0.0, 21.0), tx=0.0, ty=0.0, sx=1.0, sy=1.0,
                   body=(0.0, 10.0 + 3.5 * loaf, 13.2 + 1.5 * pose.spread + 2.0 * loaf,
                         10.6 + breath - 2.6 * loaf),
                   paws=[[-4.8, 19.4 + 1.0 * loaf, 0.0], [4.8, 19.4 + 1.0 * loaf, 0.0]],
                   hide_paws=loaf, raised=None, head=[0.0, 5.5 * loaf, 0.0, 1.0 - 0.03 * loaf],
                   face={}, jitter=0.0, breath=breath, loaf=loaf, tail=None,
                   tail_rest=None, tail_over=False, tail_at=None, beans=0.0)
        # the other ways she sleeps, eased in and out with the loaf; woken
        # into a move (or picked up), she starts it from the plain sit
        nap = pose.nap if loaf > 0.01 and (pose.asleep or (not act and pose.carried < 0.05)) \
            else ""
        if nap == "curl":
            self._curl(rig, loaf)
        elif nap == "sprawl":
            self._sprawl(rig, loaf, now)
        if pose.asleep:
            self._dream(rig, now)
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
                rig["raised"] = (5.0, 15.0, gx + (tx_ - gx) * up, gy + (ty_ - gy) * up, up)
                rig["paws"] = [rig["paws"][0]]
            rig["head"][1] += 1.2 * up * (1 - wash)
            rig["head"][2] = (5.0 * (1 - wash) + 13.0 * wash) * up
            licks = max(0.0, math.sin(2 * math.pi * 3 * (p - 0.15) / 0.35)) if lick else 0.0
            rig["face"] = dict(tongue=licks * up, blink=1.0 if up > 0.5 else pose.blink,
                               ear_flat=0.45 * wash * max(0.0, math.sin(th + 2.4)),
                               look_x=0.0, look_y=0.0)
        elif act == "chest":
            # head down into the bib, licking it in little nods, eyes shut;
            # the fur ruffles with each stroke
            w = self._ramp(p, 0.0, 0.15) * (1 - self._ramp(p, 0.85, 1.0))
            nod = max(0.0, math.sin(2 * math.pi * 6.0 * p)) * self._ramp(p, 0.12, 0.2)
            rig["head"][1] += (2.8 + 1.2 * nod) * w
            rig["head"][2] = (-6.0 + 2.5 * nod) * w
            rig["head"][3] = 1.0 - 0.05 * w
            rig["jitter"] = 0.45 * nod * w
            rig["face"] = dict(blink=1.0 if w > 0.4 else pose.blink, tongue=nod * w,
                               head_x=-0.3 * w, head_y=(0.8 + 0.2 * nod) * w,
                               ear_flat=0.25 * w, look_x=0.0, look_y=0.0)
        elif act in ("knead", "purr"):
            w = self._ramp(p, 0.0, 0.1) * (1 - self._ramp(p, 0.9, 1.0))
            kn = w if act == "knead" else 0.0
            beat = math.sin(2 * math.pi * 1.6 * now)
            for i, ph in enumerate((0.0, math.pi)):
                lift = 3.2 * kn * max(0.0, math.sin(2 * math.pi * 1.6 * now + ph))
                rig["paws"][i][1] -= lift
                rig["paws"][i][2] = 1.0 if lift < 0.4 * kn + 0.05 and kn > 0.1 else -0.6 * kn
            rig["rot"] = 1.6 * kn * beat
            rig["head"][2] = -0.8 * kn * beat
            rig["jitter"] = 0.18 * w
            # content: eyes squeezed into happy arcs, with a slow blink
            # open now and then (a cat's "I love you")
            slow = self._bump(p, 0.42, 0.62)
            rig["face"] = dict(happy=w * (1.0 - slow), lids=0.4 * w * slow)
        elif act == "flop":
            # either side of the side-on lie: leaning over into it, and
            # settling back from it; (from a nap, the old roll-over)
            a_, b_ = self.FLOP_SIDE
            if pose.nap or pose.carried >= 0.5:
                k = self._ramp(p, 0.04, 0.26) * (1 - self._ramp(p, 0.8, 1.0))
            else:
                k = self._ramp(p, 0.0, a_) if p < a_ else 1.0 - self._ramp(p, b_, 1.0)
                k *= 0.25
            f = self.FLOP
            rig["rot"] = f["rot"] * k
            rig["pivot"] = (f["px"], 21.0)
            rig["tx"] = f["tx"] * k
            rig["ty"] = f["ty"] * k
            rig["sx"] = 1.0 - (1 - f["sc"]) * k
            rig["sy"] = 1.0 - (1.04 - f["sc"]) * k
            rig["head"][2] = f["head"] * k               # face turned back toward us
            rig["head"][0] = -1.5 * k
            rig["face"] = dict(happy=min(1.0, 2.0 * k), lids=0.0)
            rig["tail"] = None
        return rig

    # a crescent: curled up low and round, head tucked down, the tail
    # wrapped round so its tip covers her nose
    CURL_TAIL = (2.2, 2.95, 3.45, 3.75)   # (a gentle turn at the root: no notch)

    def _curl(self, rig: dict, k: float) -> None:
        bx, by, brx, bry = rig["body"]
        rig["body"] = (bx - 0.6 * k, by + 0.8 * k, brx + 1.0 * k, bry - 0.6 * k)
        h = rig["head"]
        rig["head"] = [h[0] - 1.5 * k, h[1] + 4.5 * k, h[2] - 18.0 * k, h[3] - 0.04 * k]
        rig["paws"] = [[-9.5, 20.2, 0.0]]         # one mitten tip peeking out
        if k > 0.5:
            rig["tail_rest"] = self.CURL_TAIL
            rig["tail_over"] = True

    # belly-up: rolled onto her back, front paws curled to her chest, back
    # paws up, toe beans to the sky, the head tipped back
    # (her body is drawn turned a quarter, so here +x is up and +y is to
    # the right: the body is laid long, head end to hind end)
    SPRAWL = dict(rot=-90.0, px=-2.0, tx=10.5, ty=-6.5, head=25.0, sc=0.84,
                  body=(0.0, 12.5, 8.8, 13.0), tail_at=(1.0, 22.0))
    SPRAWL_PAWS = ((9.5, 6.5, -0.6), (10.5, 11.0, -0.6), (10.5, 18.5, 0.2), (8.5, 22.5, 0.2))
    SPRAWL_TAIL = (0.9, 2.2, 2.9, 3.1)

    def _sprawl(self, rig: dict, k: float, now: float) -> None:
        f = self.SPRAWL
        # she tucks in small as she rolls over, so the roll never swings
        # her head out past the sprite's edge
        tuck = 0.16 * math.sin(math.pi * k)
        rig["rot"] = f["rot"] * k
        rig["pivot"] = (f["px"], 21.0)
        rig["tx"], rig["ty"] = f["tx"] * k, f["ty"] * k
        rig["sx"] = rig["sy"] = 1.0 - (1.0 - f["sc"]) * k - tuck
        bx, by, brx, bry = rig["body"]
        fb = f["body"]
        rig["body"] = (bx + (fb[0] - bx) * k, by + (fb[1] - by) * k,
                       brx + (fb[2] - brx) * k, bry + (fb[3] - bry) * k + rig["breath"])
        rig["head"][1] -= 4.0 * k
        rig["head"][2] = f["head"] * k
        rig["paws"] = [[4.8 + (x - 4.8) * k, 19.4 + (y - 19.4) * k, s * k]
                       for x, y, s in self.SPRAWL_PAWS]
        rig["hide_paws"] = 0.0
        rig["beans"] = k
        if k > 0.5:
            rig["tail_rest"] = self.SPRAWL_TAIL
            rig["tail_at"] = f["tail_at"]

    # Little twitches in her sleep, every few seconds: a whisker, the toe
    # beans, or an ear. Seen only while she dreams (the frames keep coming
    # for a while after she dozes off), so they cost nothing later.
    DREAM_S = 4.6

    def _dream(self, rig: dict, now: float) -> None:
        n = math.floor(now / self.DREAM_S)
        at = n * self.DREAM_S + 0.8 + 2.6 * ((n * 0.618) % 1.0)
        k = self._bump(now, at, at + 0.6)
        if k <= 0.0:
            return
        flick = k * math.sin((now - at) * 26.0)
        which = n % 3
        if which == 0:
            rig["face"]["whisker"] = flick
        elif which == 1:
            for paw in rig["paws"]:
                paw[2] += 0.9 * flick
        else:
            rig["face"]["twitch"] = 0.55 * k      # a small flick: she's asleep

    dangle = 1.0          # how far a prop's loose end can hang (lying down: less)

    def draw(self, p: QPainter, pose: Pose) -> None:
        light, glow, now = pose.light, pose.glow, pose.now
        asleep = pose.asleep
        p.setPen(Qt.NoPen)
        self._head_rel = None
        self.dangle = 1.0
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
        outline = QPen(self.LINE, 0.7)
        carried, swing = pose.carried, pose.swing
        breath, loaf = rig["breath"], rig["loaf"]

        p.save()
        px, py = rig["pivot"]
        p.translate(px + rig["tx"], py + rig["ty"])
        p.rotate(rig["rot"])
        p.scale(rig["sx"], rig["sy"])
        p.translate(-px, -py)

        tail_pose = pose.but(asleep=True) if rig["tail"] == "drape" else pose
        if rig["tail_at"] is not None:
            # from her hind end, lying along the floor (not turned with her)
            p.save()
            p.translate(*rig["tail_at"])
            p.rotate(-rig["rot"])
            p.scale(-1, 1)
            p.translate(-8.5, -14.5)
            self._draw_tail(p, tail_pose, rest=rig["tail_rest"])
            self._draw_tail_front(p, tail_pose)
            p.restore()
        else:
            self._tail_into = QPointF(*rig["body"][:2])
            self._draw_tail(p, tail_pose, rest=rig["tail_rest"])
            self._tail_into = None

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
        # sitting up: hind paws peeking out at her sides under round
        # haunches, and two front legs coming down from under the ruff
        legs = rig["rot"] == 0.0 and carried < 0.05 and loaf < 0.3
        if legs:
            for sx in (-1, 1):
                # (the fold of her haunch; it fades as she lifts that front leg
                # to wash: out in the open beside it, it was a stray line)
                up = rig["raised"][4] if rig["raised"] is not None and sx > 0 else 0.0
                p.setPen(QPen(QColor(self.LINE.red(), self.LINE.green(), self.LINE.blue(),
                                     int(90 * max(0.0, 1.0 - 1.6 * up))),
                              0.6, Qt.SolidLine, Qt.RoundCap))
                p.setBrush(Qt.NoBrush)
                hip = QPainterPath(QPointF(12.0 * sx, 11.5))
                hip.cubicTo(QPointF(9.0 * sx, 12.5), QPointF(7.6 * sx, 16.0), QPointF(8.2 * sx, 19.4))
                p.drawPath(hip)
                # (the paw goes over the fold of her haunch: under it, the fold
                # ran on down across the paw)
                self._mitten(p, outline, QPointF(10.0 * sx, 20.2), 0.8, -0.3)
            p.setPen(outline)
            p.setBrush(fur)
            for x, y, _sp in rig["paws"]:
                sx = 1.0 if x > 0 else -1.0
                leg = QPainterPath(QPointF(x - 2.6 * sx, 8.0))
                leg.cubicTo(QPointF(x - 2.9 * sx, 12.0), QPointF(x - 3.1 * sx, 15.5),
                            QPointF(x - 3.0 * sx, y))
                leg.lineTo(QPointF(x + 2.6 * sx, y))
                leg.cubicTo(QPointF(x + 2.8 * sx, 15.0), QPointF(x + 2.5 * sx, 11.0),
                            QPointF(x + 2.2 * sx, 7.0))
                leg.closeSubpath()
                p.drawPath(leg)
            p.setPen(Qt.NoPen)
        # the chest ruff: a full, fluffy cream-white bib of pointed fur
        # tufts that drapes down the chest and flounces out round the neck,
        # breaking up the join of head and body. It trembles a little while
        # she purrs.
        jx = 0.6 * rig["jitter"] * math.sin(2 * math.pi * 2.2 * now)
        jy = rig["jitter"] * math.sin(2 * math.pi * 3.1 * now + 1.0)
        low = 15.5 + breath + stretch - 2.0 * loaf
        k_ = 1.0 - 0.4 * loaf
        side = [(8.0, 3.2), (9.6, 6.4), (8.2, 7.0), (9.0, 9.6), (7.0, 10.2), (7.0, 12.6),
                (5.2, 12.6)]
        bottom = [(4.2, low - 0.6), (3.0, low - 1.5), (1.5, low), (0.0, low - 1.2)]
        right = [(x * k_, y if y < 10 else y - (1.0 - k_) * 3.0) for x, y in side] + bottom
        outline_pts = right + [(-x, y) for x, y in reversed(right[:-1])]
        ruff = QPainterPath(QPointF(jx, 2.0 + jy))
        ruff.lineTo(QPointF(outline_pts[0][0] + jx, outline_pts[0][1] + jy))
        for i in range(1, len(outline_pts)):
            x0, y0 = outline_pts[i - 1]
            x1, y1 = outline_pts[i]
            mx, my = 0.5 * (x0 + x1), 0.5 * (y0 + y1)
            dx, dy = x1 - x0, y1 - y0
            dl = math.hypot(dx, dy) or 1.0
            bx_, by_ = dy / dl, -dx / dl                       # bow the lock outward
            if bx_ * mx + by_ * (my - 8.0) < 0:
                bx_, by_ = -bx_, -by_
            ruff.quadTo(QPointF(mx + 0.45 * bx_ + jx, my + 0.45 * by_ + 0.25 + jy),
                        QPointF(x1 + jx, y1 + jy))
        ruff.lineTo(QPointF(jx, 2.0 + jy))
        ruff.closeSubpath()
        bib = QRadialGradient(QPointF(-1.0, 7.0), 10)
        bib.setColorAt(0.0, QColor(255, 253, 246))
        bib.setColorAt(1.0, QColor(244, 238, 230))
        p.setPen(QPen(QColor(190, 176, 168, 150), 0.45, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.setBrush(bib)
        p.drawPath(ruff)
        # soft V-shaped locks of fur down the chest
        p.setPen(QPen(QColor(206, 192, 184, 120), 0.4, Qt.SolidLine, Qt.RoundCap))
        p.setBrush(Qt.NoBrush)
        for x0, y0 in ((-4.4, 8.8), (0.0, 10.4), (4.4, 8.8), (-2.2, 12.6), (2.2, 12.6)):
            if y0 + 1.6 > low - 0.5:
                continue
            v = QPainterPath(QPointF(x0 - 0.9 + jx, y0 + jy))
            v.quadTo(QPointF(x0 - 0.3 + jx, y0 + 1.1 + jy), QPointF(x0 + jx, y0 + 1.7 + jy))
            v.quadTo(QPointF(x0 + 0.3 + jx, y0 + 1.1 + jy), QPointF(x0 + 0.9 + jx, y0 + jy))
            p.drawPath(v)
        p.setPen(Qt.NoPen)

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
        if not rig["tail_over"] and rig["tail_at"] is None:
            self._draw_tail_front(p, tail_pose)      # curled round in front
        tuck = rig["hide_paws"]
        for x, y, spread in paws:
            if tuck > 0.5:
                p.save()
                p.translate(x * 0.8, y)
                p.scale(0.8, 0.6)
                self._mitten(p, outline, QPointF(0, 0), 0.6, spread)
                p.restore()
            else:
                self._mitten(p, outline, QPointF(x, y), 1.0, spread, beans=rig["beans"])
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
        if rig["tail_over"]:                      # the tip over her nose
            self._draw_tail_front(p, tail_pose)
        # a paw raised to the face (grooming) goes over it
        if rig["raised"] is not None:
            sx_, sy_, fx, fy, up = rig["raised"]
            # lifting off the floor the leg still hangs down to the paw; up at
            # her face it comes from below. (Always from below, the stub of a
            # leg stuck out round a low paw, and the paw seemed to float)
            arm = None
            if fy < sy_ - RAISED_ARM_MIN:
                arm = self._limb(p, QPointF(sx_ + 0.3, sy_ + 2.0), QPointF(fx, fy), bend=2.0 * up,
                                 w0=3.3, w1=2.5, near=True)
            elif fy > sy_ - 2.0:
                arm = self._limb(p, QPointF(sx_, sy_ - 4.5), QPointF(fx, fy), bend=0.0,
                                 w0=2.7, w1=2.5, near=True)
            self._mitten(p, outline, QPointF(fx, fy), 1.0, -0.6 * up, join=arm)
        p.restore()

    @staticmethod
    def _head_shape(cx: float, cy: float, lag: float) -> QPainterPath:
        """Her head's outline: a rounded crown, jowls a little wider than
        the crown, and soft fur tufts flouncing out at the lower cheeks.
        ``lag`` (the ears' lag behind a turn) bunches the tufts on the
        side she turns toward and draws them out on the trailing side."""
        n = 40
        pts = []
        for i in range(n):
            th = 2 * math.pi * i / n - math.pi / 2               # from the top, clockwise
            c, sn = math.cos(th), math.sin(th)
            low = max(0.0, sn)
            rx = 12.2 + 1.0 * low * (1.0 - 0.6 * low)            # fuller jowls
            ry = 10.4 - 0.5 * low
            pts.append(QPointF(cx + rx * c, cy + ry * sn))
        tufts = {6: 0.8, 8: 1.0, 10: 0.85, 12: 0.55}             # right cheek (index: size)
        tufts.update({n - k: v for k, v in list(tufts.items())})  # and the left

        def mid(a: QPointF, b: QPointF) -> QPointF:
            return QPointF(0.5 * (a.x() + b.x()), 0.5 * (a.y() + b.y()))
        path = QPainterPath(mid(pts[-1], pts[0]))
        for i in range(n):
            q, nxt = pts[i], pts[(i + 1) % n]
            if i in tufts:
                side = 1.0 if q.x() > cx else -1.0
                k = tufts[i] * (1.0 - 0.35 * lag * side)       # compress / stretch on a turn
                ox, oy = q.x() - cx, (q.y() - cy) * 1.15
                d = math.hypot(ox, oy) or 1.0
                ox, oy = ox / d, oy / d + 0.55                    # out, and down a little
                tip = QPointF(q.x() + 1.3 * k * ox, q.y() + 1.3 * k * oy)
                path.quadTo(tip, mid(q, nxt))
            else:
                path.quadTo(q, mid(q, nxt))
        path.closeSubpath()
        return path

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
        # three-quarter view (side-on poses, facing +x): the muzzle, nose
        # and blaze shift toward +x, the far eye narrows near the face's
        # edge, the ears sit back, the far one narrower
        tq = pose.three_q
        hx = 3.8 * pose.head_x * (1.0 - tq)       # (a look aside turns the face well round)
        hy = (1.9 if pose.head_y < 0 else 1.5) * pose.head_y
        trail = 1.6 * (pose.ear_x - pose.head_x)
        # ears: seal points with pink insides (they twitch when happy)
        twitch = 2.0 * pose.happy * math.sin(now * 14.0)
        flick = 4.0 * pose.twitch * math.sin(now * 30.0)
        droop = 2.0 * carried                      # held up: ears relax back
        for s in (-1, 1):
            tw = (twitch if s > 0 else flick) + droop - 1.4 * pose.perk
            p.save()
            p.translate(hx * (0.3 if s * hx > 0 else -0.2) + 0.4 * hx
                        - (1.6 if s < 0 else 2.4) * tq, 0.4 * hy)
            if s > 0 and tq > 0.0:                   # the far ear: narrower
                p.translate(11.0, 0)
                p.scale(1.0 - 0.22 * tq, 1.0)
                p.translate(-11.0, 0)
            fl = max(pose.ear_flat, 0.3 * pose.lids)     # drowsy: the ears relax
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
            # soft cream tufts inside the ear
            p.setPen(QPen(QColor(255, 250, 242, 150), 0.35, Qt.SolidLine, Qt.RoundCap))
            p.setBrush(Qt.NoBrush)
            for bx, by, ex_, ey_ in ((5.8, -9.4, 7.4, -13.4), (6.9, -9.0, 8.6, -12.9),
                                     (8.2, -8.6, 9.5, -11.6)):
                tuft = QPainterPath(QPointF(bx * s, by))
                tuft.quadTo(QPointF((bx + 0.1) * s, 0.5 * (by + ey_)),
                            QPointF(ex_ * s + 0.3 * s * fl, ey_ + 0.4 * tw))
                p.drawPath(tuft)
            p.setPen(Qt.NoPen)
            p.restore()

        # her collar goes round her neck: drawn before the head, so the chin
        # and jowls tuck over it and only its lower edge shows (no line
        # floating across the chest)
        cxo = 0.4 * hx + 1.2 * tq
        p.save()
        p.translate(cxo, 0.4 * hy)
        band = QPainterPath(QPointF(-9.0, 2.4))
        band.quadTo(QPointF(0, 9.6), QPointF(9.0 - 3.2 * tq, 2.4 - 0.4 * tq))
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(150, 70, 96, 90), 2.6, Qt.SolidLine, Qt.FlatCap))
        p.drawPath(band.translated(0, 0.4))                      # its soft shadow
        p.setPen(QPen(QColor(236, 120, 150), 2.0, Qt.SolidLine, Qt.FlatCap))
        p.drawPath(band)
        p.setPen(QPen(QColor(255, 196, 212, 170), 0.4, Qt.SolidLine, Qt.FlatCap))
        p.drawPath(band.translated(0, -0.55))                    # a sheen along it
        # ...and the ruff fluffs up over its ends, so it goes round behind
        p.setPen(QPen(QColor(190, 176, 168, 150), 0.4, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.setBrush(QColor(255, 252, 244))
        for s in (-1, 1):
            if s > 0 and tq > 0.5:
                continue                     # three-quarter: the far end is out of sight
            ex = 8.2 * s - (1.0 * tq if s > 0 else 0.0)
            lock = QPainterPath(QPointF(ex - 1.6 * s, 1.4))
            lock.quadTo(QPointF(ex + 0.4 * s, 2.0), QPointF(ex + 1.5 * s, 2.6))
            lock.quadTo(QPointF(ex + 0.2 * s, 3.1), QPointF(ex + 1.0 * s, 4.6))
            lock.quadTo(QPointF(ex - 0.6 * s, 4.2), QPointF(ex - 1.3 * s, 5.0))
            lock.quadTo(QPointF(ex - 1.5 * s, 3.4), QPointF(ex - 1.6 * s, 1.4))
            p.drawPath(lock)
        p.setBrush(Qt.NoBrush)
        p.restore()

        # head: soft, not a circle -- a rounded crown, fuller jowls and fur
        # tufts flouncing out at the lower cheeks
        p.setPen(outline)
        p.setBrush(fur)
        p.drawPath(self._head_shape(0.4 * hx, -4 + 0.4 * hy, pose.head_x - pose.ear_x))
        p.save()
        p.translate(0.85 * hx + 2.6 * tq, 0.85 * hy)
        # bicolor face: soft blue-grey taupe over the crown and round each
        # eye, reaching up to the ears, opened by a white inverted-V blaze
        # from the forehead down between the eyes onto a white muzzle and
        # cheeks. Its edge blends inward, with a few soft fur flecks.
        head = self._head_shape(-0.45 * hx - 2.6 * tq, -4 - 0.45 * hy, 0.0)   # (in the mask's frame)
        p.setClipPath(head, Qt.IntersectClip)
        p.setPen(Qt.NoPen)
        pt = (self.POINT.red(), self.POINT.green(), self.POINT.blue())
        crown = QLinearGradient(QPointF(0, -14.5), QPointF(0, -4.0))
        crown.setColorAt(0.0, QColor(*pt, 150))
        crown.setColorAt(1.0, QColor(*pt, 0))
        p.setBrush(crown)
        p.drawRect(QRectF(-15, -16, 30, 12))
        for s in (-1, 1):
            patch = QRadialGradient(QPointF(5.4 * s, -5.4), 6.8)
            patch.setColorAt(0.0, QColor(*pt, 180))
            patch.setColorAt(0.55, QColor(*pt, 145))
            patch.setColorAt(1.0, QColor(*pt, 0))
            p.setBrush(patch)
            p.drawEllipse(QPointF(5.4 * s, -5.4), 6.8, 6.2)
        blaze = QPainterPath(QPointF(-0.7, -11.6))
        blaze.quadTo(QPointF(0, -12.4), QPointF(0.7, -11.6))
        blaze.cubicTo(QPointF(1.3, -8.2), QPointF(1.9, -5.4), QPointF(3.2, -1.8))
        blaze.cubicTo(QPointF(5.4, 0.0), QPointF(8.6, 0.8), QPointF(9.8, 3.4))
        blaze.quadTo(QPointF(0, 9.5), QPointF(-9.8, 3.4))
        blaze.cubicTo(QPointF(-8.6, 0.8), QPointF(-5.4, 0.0), QPointF(-3.2, -1.8))
        blaze.cubicTo(QPointF(-1.9, -5.4), QPointF(-1.3, -8.2), QPointF(-0.7, -11.6))
        white = (255, 253, 248)
        p.setBrush(QColor(*white))
        p.drawPath(blaze)
        # the transition stays inside the white: the fur's colour fades in
        # toward the edge (nothing white spills outward) ...
        p.save()
        p.setClipPath(blaze, Qt.IntersectClip)
        p.setBrush(Qt.NoBrush)
        for i in range(12):
            p.setPen(QPen(QColor(*pt, 12), 3.0 - 0.24 * i, Qt.SolidLine, Qt.RoundCap,
                          Qt.RoundJoin))
            p.drawPath(blaze)
        p.restore()
        # ... and tiny soft flecks of white fur reach across it
        p.setPen(QPen(QColor(*white, 70), 0.3, Qt.SolidLine, Qt.RoundCap))
        for i, t in enumerate((0.07, 0.13, 0.2, 0.26, 0.33, 0.67, 0.74, 0.8, 0.87, 0.93)):
            q = blaze.pointAtPercent(t)
            sx = 1.0 if q.x() > 0 else -1.0
            ln = 0.45 + 0.15 * (i % 3)
            # fur on the forehead grows up and out
            p.drawLine(QPointF(q.x() - 0.2 * sx, q.y() + 0.1),
                       QPointF(q.x() + 0.8 * ln * sx, q.y() - 0.6 * ln))
        p.setPen(Qt.NoPen)
        p.restore()

        # a little bell hanging from her collar, glowing in the Light colour
        p.save()
        p.translate(cxo, 0.4 * hy - 0.3)
        p.setPen(Qt.NoPen)
        charm = QColor(light).lighter(110)
        charm.setAlpha(int(min(255, 200 + 50 * (glow - 0.5))))
        p.setPen(QPen(QColor(200, 160, 90, 220), 0.7))
        p.setBrush(charm)
        p.drawEllipse(QPointF(0, 8.6), 2.3, 2.2)
        p.setPen(QPen(QColor(150, 112, 62, 200), 0.45, Qt.SolidLine, Qt.RoundCap))
        p.drawLine(QPointF(-1.7, 8.9), QPointF(1.7, 8.9))     # the bell's band
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(120, 86, 50, 210))
        p.drawEllipse(QPointF(0, 9.9), 0.5, 0.35)            # its slot
        p.setBrush(QColor(255, 255, 255, 200))
        p.drawEllipse(QPointF(-0.8, 7.7), 0.7, 0.45)         # a shine
        p.restore()
        p.setPen(Qt.NoPen)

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
            ex, ey = self.eye_dx * s, self.eye_y
            # turned away, the far eye foreshortens: narrower, nearer the middle
            far = max(0.0, -s * pose.head_x) * (1.0 - tq)
            p.save()
            p.translate(ex + 1.3 * s * -far, ey)
            p.scale(1.0 - 0.34 * far, 1.0)
            p.translate(-ex, -ey)
            if tq > 0.0:
                # three-quarters: both eyes come round toward +x; the far
                # one (+x) narrows, toward the edge of her face
                p.translate((2.2 if s < 0 else 2.6) * tq, 0)
                if s > 0:
                    p.translate(ex, ey)
                    p.scale(1.0 - 0.3 * tq, 1.0)
                    p.translate(-ex, -ey)
            if pose.x_eyes or pose.sad > 0.3 or pose.squint > 0.45:
                # the drawn-line eyes, sized to her big eyes
                z = self.EYE_LOOK["rx"] / 2.6
                p.translate(ex, ey)
                p.scale(z, z)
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
            elif pose.squint > 0.45:
                # squeezed shut (a big, cozy yawn): soft, gently arched lids
                p.setPen(QPen(QColor(*self.MOUTH, 235), 0.85, Qt.SolidLine, Qt.RoundCap))
                p.setBrush(Qt.NoBrush)
                sq = QPainterPath(QPointF(ex - 1.9, ey + 0.5))
                sq.quadTo(QPointF(ex, ey - 0.7), QPointF(ex + 1.9, ey + 0.5))
                p.drawPath(sq)
                p.setPen(Qt.NoPen)
            else:
                self._open_eye(p, ex, ey, s, lx, ly, pose)
            p.restore()

        p.restore()

        # nose, mouth and whiskers: the front of the face, turning most;
        # set a little lower, so eyes, nose and chin are evenly spaced
        p.save()
        p.translate(hx + 4.6 * tq, hy + self.NOSE_DY)
        bridge = QRadialGradient(QPointF(0, -1.4), 1.7)          # a soft pink shadow above
        bridge.setColorAt(0.0, QColor(226, 150, 160, 70))
        bridge.setColorAt(1.0, QColor(226, 150, 160, 0))
        p.setBrush(bridge)
        p.drawEllipse(QPointF(0, -1.4), 1.3, 1.7)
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
            p.setPen(QPen(QColor(*self.MOUTH), 0.6))
            p.setBrush(QColor(110, 52, 64))
            mouth = QPainterPath(QPointF(-mw, 1.1))
            mouth.cubicTo(QPointF(-mw * 1.05, cy_m + mh * 0.6), QPointF(mw * 1.05, cy_m + mh * 0.6),
                          QPointF(mw, 1.1))
            mouth.quadTo(QPointF(0, 0.6), QPointF(-mw, 1.1))
            p.drawPath(mouth)
            # the tongue lies neatly along the bottom of the mouth (kept
            # inside it), a soft mound with a little dip in the middle
            p.setPen(Qt.NoPen)
            p.save()
            p.setClipPath(mouth, Qt.IntersectClip)
            p.setBrush(QColor(255, 150, 168))
            floor = 0.25 * 1.1 + 0.75 * (cy_m + mh * 0.6)       # the mouth's lowest point
            tg = QPainterPath(QPointF(-mw * 0.85, floor + 0.4))
            tg.quadTo(QPointF(-mw * 0.55, floor - mh * 0.42), QPointF(0, floor - mh * 0.3))
            tg.quadTo(QPointF(mw * 0.55, floor - mh * 0.42), QPointF(mw * 0.85, floor + 0.4))
            tg.closeSubpath()
            p.drawPath(tg)
            p.setPen(QPen(QColor(220, 110, 130, 160), 0.3, Qt.SolidLine, Qt.RoundCap))
            p.drawLine(QPointF(0, floor - mh * 0.28), QPointF(0, floor - mh * 0.12))
            p.restore()
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(255, 255, 255))
            for s_ in (-1, 1):
                fang = QPainterPath(QPointF(s_ * mw * 0.55, 1.15))
                fang.lineTo(QPointF(s_ * mw * 0.42, 1.15 + 0.7 * m))
                fang.lineTo(QPointF(s_ * mw * 0.3, 1.0))
                p.drawPath(fang)
        elif pose.tongue > 0.05 and not asleep:
            # a lick: the little mouth, and a pink tongue tip peeking out
            p.setPen(QPen(QColor(*self.MOUTH, 220), 0.42, Qt.SolidLine, Qt.RoundCap))
            p.setBrush(Qt.NoBrush)
            mouth = QPainterPath(QPointF(-1.15, 1.25))
            mouth.quadTo(QPointF(-0.55, 1.95), QPointF(0, 1.3))
            mouth.quadTo(QPointF(0.55, 1.95), QPointF(1.15, 1.25))
            p.drawPath(mouth)
            p.setPen(QPen(QColor(200, 90, 110), 0.5))
            p.setBrush(QColor(255, 140, 160))
            p.drawEllipse(QPointF(0.3, 1.9 + 0.9 * pose.tongue), 0.9, 0.6 + 0.9 * pose.tongue)
            p.setPen(Qt.NoPen)
        elif pose.talking and not asleep:
            open_ = 0.5 + 0.6 * abs(math.sin(now * 14.0))
            p.setBrush(QColor(90, 50, 60))
            p.drawEllipse(QPointF(0, 2.1), 1.2, open_)
        elif pose.soft_mouth > 0.5 and not asleep:
            # relaxed: just a tiny soft line
            p.setPen(QPen(QColor(*self.MOUTH, 150), 0.45, Qt.SolidLine, Qt.RoundCap))
            p.setBrush(Qt.NoBrush)
            mouth = QPainterPath(QPointF(-0.7, 1.7))
            mouth.quadTo(QPointF(0, 2.0), QPointF(0.7, 1.7))
            p.drawPath(mouth)
        elif not asleep:
            # a small, simple, soft kitten w
            p.setPen(QPen(QColor(*self.MOUTH, 220), 0.42, Qt.SolidLine, Qt.RoundCap,
                          Qt.RoundJoin))
            p.setBrush(Qt.NoBrush)
            mouth = QPainterPath(QPointF(-1.15, 1.25))
            mouth.quadTo(QPointF(-0.55, 1.95), QPointF(0, 1.3))
            mouth.quadTo(QPointF(0.55, 1.95), QPointF(1.15, 1.25))
            p.drawPath(mouth)
        # rosy cheeks, under the whiskers
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(255, 150, 170, 90))
        p.drawEllipse(QPointF(-7.0, 1.0), 1.7, 1.0)
        p.drawEllipse(QPointF(7.0 * (1.0 - 0.5 * tq), 1.0), 1.7 * (1.0 - 0.4 * tq), 1.0)
        # whiskers on top: soft light cream with a thin warm taupe edge, so
        # they read on her white cheeks and on a light or dark canvas
        wl = -1.4 * swing + 1.3 * pose.whisker     # whisker tips trail the swing
        for pen in (QPen(QColor(128, 102, 90, 120), 0.78, Qt.SolidLine, Qt.RoundCap),
                    QPen(QColor(255, 250, 238, 240), 0.42, Qt.SolidLine, Qt.RoundCap)):
            p.setPen(pen)
            for s in (-1, 1):
                # shorter on the side she turns toward (and, a beat behind,
                # the trailing side drawn out)
                sq = 1.0 - s * (0.12 * pose.head_x + 0.35 * (pose.head_x - pose.ear_x)
                                + 0.35 * tq)
                root = 5.8 * (1.0 - 0.5 * tq) if s > 0 else 5.8
                if s > 0 and tq > 1.0:
                    # the walk's fuller turn: the far whiskers end nearer the cheek
                    sq *= 1.0 - 0.8 * (tq - 1.0)
                for k in (-1, 0, 1):
                    ln = 5.4 if k else 5.8               # the middle one a touch longer
                    p.drawLine(QPointF(root * s, 0.6 + 0.6 * k),
                               QPointF(root * s + ln * sq * s + wl,
                                       -0.2 + 1.8 * k + abs(wl) * 0.3))
        p.setPen(Qt.NoPen)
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
    WALK_LIFT = 2.6                          # walking, she stands this much taller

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
            # she walks tall: body, hips and head up, longer legs showing
            lift = self.WALK_LIFT
            rig["body"][1] -= lift
            rig["body"][3] -= 0.6
            rig["head"][1] -= lift
            bob = (1.2 if trot else 1.05) * math.cos(4 * math.pi * c)   # a bouncy little step
            rig["body"][1] += bob
            # (no roll: a cat's back stays level as it walks)
            rig["sq"] = 1.0 - 0.035 * math.cos(4 * math.pi * c)       # squash on each step
            if trot:                                     # the spine gathers and stretches
                rig["body"][2] += 1.1 * math.cos(4 * math.pi * c)
                rig["head"][0] += 1.2
                rig["head"][1] += 1.5
                rig["face"]["ear_flat"] = 0.2
                rig["tail_rest"] = (0.05, -0.35, -0.85, -1.25)   # low, tip lifted
                rig["tail_scale"] = 0.9
            # the head turns further into the way she goes (a fuller 3/4)
            rig["face"].update(three_q=1.3, head_x=0.55)
            hb = 0.95 * math.cos(4 * math.pi * c - 0.9)  # the head a beat behind
            rig["head"][1] += hb
            # (no head tilt: rocked with each step, the big head read as
            # a rocking-horse sway; the bob a beat behind is enough)
            # floppy ears: they bounce a beat after the head
            rig["face"]["ear_x"] = 0.35 + 0.3 * math.sin(4 * math.pi * c - 1.8)
            lift_h = 3.4 if trot else 3.0
            for hx, fx, lift, near in feet:
                # the hip rides with the body; only the paw lifts, and the
                # knee (or hock) folds as it does, smoothly, keeping the
                # leg its length (it used to slide up into her, springily)
                # (inside her body and riding with it all the way: at HIP_Y,
                # on her outline, the legs hung off the bottom of her)
                hip = (hx, self.HIP_Y - WALK_HIP_IN + bob)
                foot = (hx + fx, g - 1.2 - lift)
                fold = lift / lift_h
                rig["legs"].append((hip, foot, near, 0.4 + 0.9 * fold))
            # (not "- lift": that was the last paw's lift, left over from the
            # loop above, and jerked her tail up off her back as it rose)
            rig["tail_y"] = bob * 0.6
            return rig
        legs = {k: [hx, self.HIP_Y, hx, g - 1.2, near, 0.0]
                for k, (hx, near) in dict(bf=(-7.5, False), ff=(6.5, False),
                                          bn=(-7.5, True), fn=(6.5, True)).items()}
        if act == "bow":
            # one slow stretch: down, hold, and up once. (It ended in a quick
            # shake, her body rocking to and fro: that read as humping)
            k = self._ramp(p, 0.0, 0.28) * (1 - self._ramp(p, 0.58, 0.92))
            rig["bow_k"] = k
            hold = self._bump(p, 0.3, 0.6)
            for key in ("ff", "fn"):
                legs[key][1] += 2.5 * k
                # (the far paw reaches a little past the near one: level, one
                # hid the other and she seemed one leg short; with the near
                # one ahead, only a sliver of the far one showed under it)
                legs[key][2] += 9.5 * k + (BOW_NEAR_REACH if key == "fn" else BOW_FAR_REACH) * k
            for key in ("bf", "bn"):
                legs[key][1] -= 3.8 * k
                # under her rump: just behind it, the leg's straight back
                # edge cut her rump off flat
                legs[key][0] += BOW_HIND_UNDER * k
                legs[key][2] += BOW_HIND_UNDER * k
                legs[key][5] = BOW_HOCK * k
            # the far hind leg stands just inside the near one: right behind
            # it, its edge showed as a second line down her back leg
            legs["bf"][0] += BOW_FAR_HIND_IN
            legs["bf"][2] += BOW_FAR_HIND_IN
            rig["body"][4] = 16.0 * k
            rig["body"][1] += 1.4 * k
            rig["head"][0] += 3.5 * k
            rig["head"][1] += 9.5 * k
            rig["head"][2] = 8.0 * k
            rig["face"].update(squint=1.0 if k > 0.5 else 0.0, ear_flat=0.4 * k,
                               mouth=0.85 * self._bump(p, 0.32, 0.58))
            rig["tail_rest"] = (-0.9 * k - 0.6 * (1 - k), -1.45 * k - 1.1 * (1 - k),
                                -1.75 * k - 1.5 * (1 - k), -2.1 * k - 1.6 * (1 - k))
            rig["jitter"] = 0.25 * hold
        elif act == "flop":
            # the signature ragdoll flop: down onto her side all at once,
            # heavy and limp on the floor (paws dangling, the tail lying
            # out behind her, eyes squeezed content), then back up
            a_, b_ = self.FLOP_SIDE
            fall = self._ramp(p, a_, a_ + 0.12)
            rise = self._ramp(p, b_ - 0.1, b_)
            k = fall * (1 - rise)
            bounce = self._bump(p, a_ + 0.1, a_ + 0.22)
            breath = 0.3 * math.sin(now * 1.8) * k
            b = rig["body"]
            b[0] -= 4.0 * k
            b[2] += 2.2 * k
            b[3] -= 2.6 * k - breath
            b[1] += (g - 0.4 - b[3] - b[1]) * k + 0.5 * bounce
            b[4] = -3.0 * k
            rig["sq"] = 1.0 - 0.06 * bounce
            dangle = 0.5 * math.sin(now * 2.2) * k
            for key in ("ff", "fn"):
                legs[key][0] -= 3.0 * k
                legs[key][1] += 3.5 * k
                legs[key][2] += (5.5 if key == "fn" else 3.5) * k + dangle
                legs[key][3] += (0.0 if key == "fn" else -1.2) * k
            for key in ("bf", "bn"):
                legs[key][0] -= 4.5 * k
                # (the near one from high on her haunch: from low down, under
                # the tail's curl, only its turned-up paw showed, loose)
                legs[key][1] += (1.0 if key == "bn" else 3.5) * k
                legs[key][2] += (-4.0 if key == "bn" else -3.0) * k
                legs[key][3] += (0.0 if key == "bn" else -1.2) * k
            # the head tips over sideways, one cheek flat on the floor
            rig["head"][0] -= 2.2 * k
            rig["head"][1] += 13.6 * k - 0.4 * bounce      # (it lags the thump)
            rig["head"][2] = 44.0 * k
            rig["face"].update(happy=k, ear_flat=0.35 * k, look_x=1.0, soft_mouth=k,
                               three_q=1.0 - 0.6 * k)
            # the tail flows out behind her, then (settled) rises from her
            # rump, arcs up over her back and comes down to rest along her
            # hip and flank. Every segment only ever turns one way (up and
            # over), so the plume never folds or crosses itself, and it
            # never meets the floor or her paws.
            curl = self._ramp(p, a_ + 0.2, a_ + 0.42) * (1 - self._ramp(p, b_ - 0.24, b_ - 0.12))
            out = (0.5 * k - 0.7 * (1 - k), 0.0 * k - 1.2 * (1 - k),
                   -0.5 * k - 1.6 * (1 - k), -1.1 * k - 1.75 * (1 - k))
            wrap = (-2.75, -3.1, -3.45, -3.8)
            rig["tail_rest"] = tuple(o_ + (w_ - o_) * curl for o_, w_ in zip(out, wrap))
            # its root moves to the top of her rump as it rises, and the
            # plume, lying along her, is a little smaller
            up = curl * curl
            rig["tail_x"] = (9.5 - b[2]) * up
            rig["tail_y"] = rig.get("tail_y", 0.0) + 1.5 * up
            rig["tail_scale"] = 1.0 - 0.22 * up
            # her rump drives the tail: it rolls up a little just ahead of
            # each swing (up and over, and back down) and settles after, so
            # the tail isn't swinging from a body that stays still
            heave = (self._bump(p, a_ + 0.16, a_ + 0.40)
                     + self._bump(p, b_ - 0.28, b_ - 0.10)) * k
            b[4] += FLOP_HEAVE_DEG * heave
            b[1] -= 0.5 * heave
            for key in ("bf", "bn"):                # her hind paw goes with it
                legs[key][3] -= 0.8 * heave
            rig["beans"] = self._ramp(p, a_ + 0.25, a_ + 0.4) * (1 - self._ramp(p, b_ - 0.24, b_ - 0.14))
            rig["flop_bend"] = 0.4 + 0.8 * k
            rig["dangle"] = 1.0 - 0.6 * k
        elif act == "crouch":
            k = self._ramp(p, 0.0, 0.45)
            # (low and still: a wiggle of her rear here read as humping)
            rig["body"][1] += 3.4 * k
            rig["body"][4] = -3.0 * k
            for key in ("bf", "bn"):
                legs[key][1] += 2.6 * k
                legs[key][2] += 2.5 * k
                # (folded this short, their thick tops stuck out under her rump)
                legs[key][0] += CROUCH_HIND_IN * k
            legs["bf"][0] += 0.6 * k
            legs["bf"][2] += 0.6 * k
            for key in ("ff", "fn"):
                legs[key][1] += 3.2 * k
            rig["head"][0] += 1.8 * k
            rig["head"][1] += 4.5 * k
            rig["face"].update(perk=k, look_x=1.8, look_y=-0.6 * k)
            # (low behind her there's no room for it: it bunched into a ball)
            rig["tail_rest"] = (-0.4, -0.95, -1.5, -1.5)
            rig["tail_scale"] = 1.0 - 0.12 * k
        elif act == "air":
            up = math.sin(math.pi * p)
            rig["body"][2] += 2.0
            rig["body"][3] -= 1.0
            rig["body"][4] = -16.0 + 30.0 * p
            # full-length legs at full stretch: the front ones reach out ahead
            # and the hind ones push out behind, then the front ones reach
            # down for the floor. (Folded short they were stubs: only the
            # paws showed below her body, as if they'd come off.)
            out = self._ramp(p, 0.0, 0.3)
            down = self._ramp(p, 0.55, 0.9)
            for key, length, sign, spread in (("ff", 7.0, 1, 0.3), ("fn", 7.0, 1, 0.0),
                                              ("bf", 7.4, -1, 0.3), ("bn", 7.4, -1, 0.0)):
                # radians from straight down: about 45 degrees at full stretch
                ang = (0.3 + 0.5 * out - 0.6 * down if sign > 0
                       else 0.35 + 0.5 * out - 0.55 * down) + spread * (1 - down)
                legs[key][2] = legs[key][0] + sign * length * math.sin(ang)
                legs[key][3] = legs[key][1] + length * math.cos(ang)
            rig["flop_bend"] = 0.4 - 0.25 * out + 0.25 * down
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
            # she gives at the knees: her hips come down with her and her
            # legs fold under the weight. (Her body used to sink 2.4 over
            # still legs, past her paws, so the legs vanished under her.)
            rig["body"][1] += 1.0 * squash
            rig["sq"] = 1.0 - 0.06 * squash
            rig["head"][1] += 1.0 * squash
            for key in legs:
                legs[key][1] += 0.9 * squash
            rig["flop_bend"] = 0.4 + 0.9 * squash
            rig["face"].update(squint=1.0 if squash > 0.6 else 0.0)
        if act in ("air", "land"):
            # up on her legs as she is when she walks: the leap comes out of
            # a walk and goes back into one, and with her body low her legs
            # vanished under it (only the paws poked out), so they seemed
            # to collapse as she landed. Out of the crouch it comes in over the
            # first moments of the leap, so she springs up rather than pops.
            up = self._ramp(p, 0.0, 0.25) if act == "air" else 1.0
            rig["body"][1] -= self.WALK_LIFT * up
            rig["body"][3] -= 0.6 * up
            rig["head"][1] -= self.WALK_LIFT * up
        for key in ("bf", "ff", "bn", "fn"):
            hx, hy, fx, fy, near, bend = legs[key]
            rig["legs"].append(((hx, hy), (fx, fy), near, bend or rig.get("flop_bend", 0.4)))
        return rig

    def _draw_side(self, p: QPainter, pose: Pose) -> None:
        self._base_xf = p.transform()
        p.save()
        if pose.facing < 0:
            p.scale(-1, 1)
        rig = self._side_rig(pose)
        self.dangle = rig.get("dangle", 1.0)
        outline = QPen(self.LINE, 0.7)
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
        walking = self.walking(pose) and pose.act not in self.SIDE_ACTS
        # walking, leaping and landing, her near legs come out from under her
        # body with the haunch drawn over the hind one (drawn over her side,
        # fading in from the hip, they looked short and loose)
        tucked = walking or pose.act in ("air", "land", "bow", "crouch")

        def tucks(hip) -> bool:
            return tucked
        # lying on her side, her hind legs stay under her and only the near
        # paw peeks out (as in her naps): a leg drawn over her side, or
        # reaching back past her rump, left doubled and broken lines there
        lying = self.flopped(pose)
        # the plume, held up over her back (drawn mirrored so it leans back)
        here = p.transform()
        p.save()
        p.translate(bx + 1.2 + rig.get("tail_x", 0.0), by - 18.5 + rig["tail_y"])
        p.scale(-1, 1)
        # held low (crouching, trotting) it is a touch smaller, so it sweeps
        # out behind her without running into the sprite's edge
        low = rig.get("tail_scale", 1.0)
        if low != 1.0:
            p.translate(8.5, 14.5)
            p.scale(low, low)
            p.translate(-8.5, -14.5)
        tpose = pose.but(walk=pose.walk or 1e-3)
        self._tail_dx = rig.get("tail_x", 0.0)       # (its root moved back: the edge is nearer)
        tail_xf = p.transform()
        self._tail_into = (tail_xf * here.inverted()[0]).inverted()[0].map(QPointF(bx, by))
        self._draw_tail(p, tpose, rest=rig["tail_rest"])
        self._tail_into = None
        p.restore()

        def leg(hip, foot, near, bend, paw=True, slim=False):
            hind = hip[0] < 0
            tuck = tucks(hip)
            hip, foot = QPointF(*hip), QPointF(*foot)
            if walking:
                # each step reads: a soft shadow under a planted paw,
                # fading as the paw lifts
                down = max(0.0, 1.0 - (self.GROUND - 1.2 - foot.y()) / 2.5)
                if down > 0.02:
                    p.setPen(Qt.NoPen)
                    p.setBrush(QColor(90, 72, 66, int((70 if near else 50) * down)))
                    p.drawEllipse(QPointF(foot.x() + 0.9, self.GROUND + 0.9),
                                  3.9 * (0.7 + 0.3 * down), 0.95)
            # the hind leg's hock juts back; the foreleg's elbow sits under her
            haunch = tuck and near and hind
            # reaching flat along the floor, a wrist as thick as the paw is
            # tall stuck out over it in a square corner
            flat = abs(foot.x() - hip.x()) / max(1e-3, math.hypot(foot.x() - hip.x(), foot.y() - hip.y()))
            wrist = 2.9 - (BOW_WRIST_IN * flat if pose.act == "bow" and not hind else 0.0)
            shape = self._limb(p, hip, foot,
                               bend=(-1.2 if hind else 1.2) * bend - (0.9 if hind else 0.0),
                               w0=3.3 if slim else ((5.2 if near else 4.4) if hind else 3.8),
                               w1=wrist, near=near,
                               hock=hind and not haunch and not self.flopped(pose),
                               fade=not (tuck and near))
            if paw:
                at = QPointF(foot.x() + 0.9, foot.y() + 0.5)
                beans = rig.get("beans", 0.0) if (near and hind) else 0.0
                # turned up (pads showing) the paw is seen from below: keep its rim
                self._mitten(p, outline, at, 1.0 if near else 0.6, beans=beans,
                             join=None if beans > 0.3 else shape)
                if walking and not near:
                    # the far paws sit back in the shade, apart from the near ones
                    p.setPen(Qt.NoPen)
                    p.setBrush(QColor(128, 116, 126, 95))
                    p.drawEllipse(at, 3.7, 2.5)
            return shape


        body_xf = QTransform()
        body_xf.translate(bx, by + bry)
        body_xf.rotate(brot)
        body_xf.scale(2.0 - rig["sq"], rig["sq"])
        body_xf.translate(0, -bry)
        body_path = QPainterPath()
        body_path.addEllipse(QPointF(0, 0), brx, bry)
        body_path = body_xf.map(body_path)

        def joint_over(hip, foot, front, limb):
            """The round top of a walking leg (a thigh, or a shoulder), as wide
            as the leg, drawn over her side: where the leg leaves her it turns
            with the leg, and the leg's flat top, which stuck out behind her
            as it swung, is rounded off. Solid wherever it stands out past
            her, melting into her well inside her outline; outlined, finely,
            only where it stands out past both her and the leg. (A disc fixed
            at the hip read as a bottom; an oval down the leg, part clear,
            let the background through and made the leg a pale club.)"""
            r = JOINT_FRONT_R if front else JOINT_HIND_R
            top = QPainterPath()
            top.addEllipse(QPointF(*hip), r, r)
            fill = QRadialGradient(QPointF(0, 0), brx)
            fill.setColorAt(0.0, QColor(245, 238, 229, 0))
            fill.setColorAt(JOINT_MELT, QColor(245, 238, 229, 0))
            fill.setColorAt(0.94, QColor(245, 238, 229, 255))
            fill.setColorAt(1.0, QColor(245, 238, 229, 255))
            brush = QBrush(fill)
            brush.setTransform(QTransform().scale(1.0, bry / brx) * body_xf)
            p.save()
            if front and pose.act == "bow":
                # (low in the stretch, its underside showed as a sliver
                # below her belly)
                p.setClipPath(body_path.united(limb))
            p.setPen(Qt.NoPen)
            p.setBrush(brush)
            p.drawPath(top)
            p.restore()
            if front and pose.act == "bow":
                return
            outside = QPainterPath()
            outside.addRect(QRectF(-60, -60, 120, 120))
            p.save()
            p.setClipPath(outside.subtracted(body_path).subtracted(limb))
            p.setPen(QPen(self.LINE, JOINT_LINE, Qt.SolidLine, Qt.RoundCap))
            p.setBrush(Qt.NoBrush)
            p.drawPath(top)
            p.restore()

        limbs = {}
        # the far legs tuck under the body (its outline makes the join)
        self._far_shade = walking
        for hip, foot, near, bend in rig["legs"]:
            if not near and not (lying and hip[0] < 0):
                leg(hip, foot, near, bend)
        if lying:
            for hip, foot, near, bend in rig["legs"]:
                if near and hip[0] < 0:
                    # straight down from under her to the paw, slim
                    leg((foot[0] + 0.6, hip[1]), foot, near, 0.0, paw=False, slim=True)
        self._far_shade = False
        if tucked:
            # walking, the near legs come out from under her too: the body's
            # outline makes a clean join, where a leg drawn over her side,
            # fading in from the hip, showed a gap as it swung
            for hip, foot, near, bend in rig["legs"]:
                if near and tucks(hip):
                    limbs[tuple(hip)] = leg(hip, foot, near, bend)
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
        under.setColorAt(0.0, QColor(140, 126, 140, 105 if walking else 70))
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
        j = rig.get("jitter", 0.0) * math.sin(2 * math.pi * 3.0 * pose.now)
        # the white chest ruff, fluffing out at the front in soft pointed
        # locks that bounce a little with each step
        # (stretched out, it ends higher: her forearm runs right under her
        # chest, and the ruff's tips hung over it in a hard square notch)
        up = BOW_RUFF_UP * rig.get("bow_k", 0.0)
        edge = QPainterPath(QPointF(brx - 7.0, -bry + 2.5))
        edge.cubicTo(QPointF(brx + 1.6 + j, -bry + 3.5), QPointF(brx + 2.2 + j, bry * (0.45 - up)),
                     QPointF(brx - 4.0, bry * (0.85 - up)))
        bounce = 0.3 * math.sin(4 * math.pi * ((pose.walk / (2 * math.pi)) % 1.0)) \
            if self.walking(pose) else 0.0
        bib = QPainterPath(edge.pointAtPercent(0.0))
        n_ = 7
        for i in range(1, n_ + 1):
            t0, t1 = (i - 1) / n_, i / n_
            q0, q1 = edge.pointAtPercent(t0), edge.pointAtPercent(t1)
            tm = 0.5 * (t0 + t1)
            qm = edge.pointAtPercent(tm)
            out = 1.3 + 0.5 * math.sin(i * 2.1) + bounce
            tip = QPointF(qm.x() + out * (0.8 - 0.3 * tm), qm.y() + out * (0.25 + 0.6 * tm))
            bib.quadTo(tip, q1)
        locks = QPainterPath(bib)
        bib.cubicTo(QPointF(brx - 5.0, 2), QPointF(brx - 6.5, -2), QPointF(brx - 7.0, -bry + 2.5))
        # it melts into her chest from behind: filled solid and outlined all
        # round, its straight back edge cut across her belly like a panel
        soft = QLinearGradient(QPointF(brx - 7.5, 0), QPointF(brx - 2.5, 0))
        soft.setColorAt(0.0, QColor(255, 252, 244, 0))
        soft.setColorAt(1.0, QColor(255, 252, 244))
        p.setPen(Qt.NoPen)
        p.setBrush(soft)
        p.drawPath(bib)
        p.setPen(QPen(QColor(190, 176, 168, 140), 0.45, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.setBrush(Qt.NoBrush)
        p.drawPath(locks)
        p.setPen(Qt.NoPen)
        p.restore()
        # the near legs come over it: a haunch and a shoulder on her side
        # (walking: under it, with the haunch over her side)
        for hip, foot, near, bend in rig["legs"]:
            if near and lying and hip[0] < 0:
                self._mitten(p, outline, QPointF(foot[0] + 0.9, foot[1] + 0.5), 1.0,
                             beans=rig.get("beans", 0.0))
            elif near and not tucks(hip):
                leg(hip, foot, near, bend)
            elif near:
                joint_over(hip, foot, hip[0] >= 0, limbs[tuple(hip)])
                if pose.act == "crouch":
                    # crouched low, her body comes down over her paws: they
                    # stay on top, tucked in at the front of her
                    self._mitten(p, outline, QPointF(foot[0] + 0.9, foot[1] + 0.5), 1.0,
                                 join=limbs[tuple(hip)])
        # the flop's curl, lying along her hip and flank: drawn over her
        # (and her near legs), all but its root, so the seam falls on her
        # outline; it comes in as it arcs down over her back
        round_ = min(1.0, max(0.0, (-self._tail["rest"][1] - 2.3) / 0.5)) \
            if pose.act == "flop" and not self._tail.get("front") else 0.0
        if round_ > 0.0:
            # (its root fades in, painted apart and masked: cut off at one
            # circle, the curl's end showed as a hard notch on her back)
            dev = p.device()
            dpr = dev.devicePixelRatioF() if hasattr(dev, "devicePixelRatioF") else 1.0
            img = QImage(max(1, int(dev.width() * dpr)), max(1, int(dev.height() * dpr)),
                         QImage.Format_ARGB32_Premultiplied)
            img.setDevicePixelRatio(dpr)
            img.fill(Qt.transparent)
            q = QPainter(img)
            q.setRenderHint(QPainter.Antialiasing)
            q.setTransform(tail_xf)
            self._paint_tail(q, tpose, *self._tail_geom)
            q.setCompositionMode(QPainter.CompositionMode_DestinationIn)
            mask = QRadialGradient(QPointF(8.5, 14.5), 6.4)
            mask.setColorAt(0.0, QColor(0, 0, 0, 0))
            mask.setColorAt(3.2 / 6.4, QColor(0, 0, 0, 0))
            mask.setColorAt(1.0, QColor(0, 0, 0, 255))
            q.setPen(Qt.NoPen)
            q.setBrush(mask)
            q.drawRect(QRectF(-60, -60, 120, 120))
            q.end()
            p.save()
            p.resetTransform()
            p.setOpacity(round_)
            p.drawImage(QPointF(0, 0), img)
            p.restore()
        self._tail_dx = 0.0

        # the head: big and round (she's a kitten), bobbing a beat after the body
        hx, hy, hrot, k = rig["head"]
        p.save()
        p.translate(hx, hy)
        p.rotate(hrot)
        p.scale(k, k)
        p.translate(0, 4)
        look = pose.but(**dict(dict(carried=0.0, head_x=0.35, head_y=0.0, ear_x=0.35,
                                    three_q=1.0),
                               **rig["face"]))
        self._head_rel = p.transform() * self._base_xf.inverted()[0]
        self._draw_head(p, look, outline, fur)
        p.restore()
        p.restore()

    def _limb(self, p: QPainter, hip: QPointF, foot: QPointF, bend: float,
              w0: float, w1: float, near: bool, hock: bool = False,
              fade: bool = True) -> QPainterPath:
        """A plush leg: full at the shoulder or thigh, a soft swell at the
        knee, slimming to the wrist, cream going to the white of the mitten.
        A far leg is drawn under the body and outlined all round; a near
        one over it, outlined only down its sides, fading in from the hip
        (no cap across the top). ``bend`` bows the middle forward (+) or
        back (-); ``hock``: a rounded haunch and a fur tuft at the hock."""
        dx, dy = foot.x() - hip.x(), foot.y() - hip.y()
        ln = max(1e-3, math.hypot(dx, dy))
        nx, ny = -dy / ln, dx / ln
        if nx > 0:                                    # "back" is behind her (-x)
            nx, ny = -nx, -ny
        mid = QPointF((hip.x() + foot.x()) / 2 - nx * bend, (hip.y() + foot.y()) / 2 - ny * bend)
        n = 10
        back, front = [], []
        for i in range(n + 1):
            t = i / n
            a, b, c = (1 - t) ** 2, 2 * (1 - t) * t, t * t
            x = a * hip.x() + b * mid.x() + c * foot.x()
            y = a * hip.y() + b * mid.y() + c * foot.y()
            w = w0 + (w1 - w0) * t ** 0.8 + 0.3 * math.sin(math.pi * t)
            tuft = (1.1 * self._bump(t, 0.5, 0.8) ** 2 + 0.8 * self._bump(t, 0.0, 0.45)
                    if hock else 0.0)
            back.append(QPointF(x + nx * (w + tuft), y + ny * (w + tuft)))
            front.append(QPointF(x - nx * w, y - ny * w))
        def smooth(pts, path=None):
            """A smooth curve through ``pts`` (via their midpoints)."""
            if path is None:
                path = QPainterPath(pts[0])
            else:
                path.lineTo(pts[0])
            for i in range(1, len(pts)):
                path.quadTo(pts[i - 1], QPointF((pts[i - 1].x() + pts[i].x()) / 2,
                                                (pts[i - 1].y() + pts[i].y()) / 2))
            path.lineTo(pts[-1])
            return path
        shape = smooth(back)
        smooth(front[::-1], shape)
        shape.closeSubpath()
        top = QColor(245, 238, 229) if near else QColor(210, 197, 186)
        low = QColor(255, 252, 247) if near else QColor(228, 219, 210)
        if not near and getattr(self, "_far_shade", False):
            top, low = QColor(196, 184, 180), QColor(214, 205, 202)   # cooler, in her shadow
        grad = QLinearGradient(hip, foot)
        line = QColor(self.LINE)
        if not near:
            grad.setColorAt(0.0, top)
            grad.setColorAt(0.5, top)
            grad.setColorAt(1.0, low)
            # (walking, softer still, so they don't tangle with the near legs)
            line.setAlpha(int(line.alpha() * (0.5 if getattr(self, "_far_shade", False) else 0.8)))
            p.setPen(QPen(line, 0.8, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            p.setBrush(grad)
            p.drawPath(shape)
            p.setPen(Qt.NoPen)
            return shape
        clear = QColor(top)
        clear.setAlpha(0)
        # melts into her side (one drawn behind her body doesn't: its clear
        # top showed as a gap between her and the leg)
        grad.setColorAt(0.0, clear if fade else top)
        grad.setColorAt(0.18, top)
        grad.setColorAt(0.5, top)
        grad.setColorAt(1.0, low)
        p.setPen(Qt.NoPen)
        p.setBrush(grad)
        p.drawPath(shape)
        # roundness: a soft shade just inside the back edge
        shade = QLinearGradient(hip, foot)
        sh0, sh1 = QColor(196, 180, 168, 0), QColor(196, 180, 168, 110)
        shade.setColorAt(0.0, sh0)
        shade.setColorAt(0.3, sh1)
        shade.setColorAt(0.85, QColor(196, 180, 168, 40))
        inner = [QPointF(q.x() - nx * 0.9, q.y() - ny * 0.9) for q in back]
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QBrush(shade), 1.4, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.drawPath(smooth(inner))
        # the sides' outline: one smooth stroke each, fading in from the hip
        ink = QLinearGradient(hip, foot)
        clear_line = QColor(line)
        clear_line.setAlpha(0)
        ink.setColorAt(0.0, clear_line)
        ink.setColorAt(0.3, line)
        ink.setColorAt(1.0, line)
        for edge, width in ((back, 0.85), (front, 0.75)):
            if fade:
                p.setPen(QPen(QBrush(ink), width, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
                p.drawPath(smooth(edge))
                continue
            # walking (drawn behind her), the line thins as it goes down to
            # the paw: at one weight all the way it read heavy beside her body
            for (i0, i1), k_ in zip(((0, 4), (3, 8), (7, n + 1)), (0.8, 0.65, 0.5)):
                p.setPen(QPen(QBrush(ink), width * k_, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
                p.drawPath(smooth(edge[i0:i1]))
        p.setPen(Qt.NoPen)
        return shape

    def place_prop(self, p: QPainter, pose: Pose) -> None:
        """Wherever her head went this frame, the accessory goes too."""
        rel = getattr(self, "_head_rel", None)
        if rel is not None:
            p.setTransform(rel, True)

    @classmethod
    def _mitten(cls, p: QPainter, outline: QPen, at: QPointF, k: float,
                spread: float = 0.0, beans: float = 0.0,
                join: Optional[QPainterPath] = None) -> None:
        """A broad white paw with three little toe tufts. ``spread`` > 0
        fans the toes out (pressing down), < 0 curls them in. ``beans``:
        turned up, the pink pads show. ``join``: the leg it ends; the paw's
        outline isn't drawn across it, so leg and paw are one shape (a full
        ring cut across the wrist and the paw read as a shoe stuck on)."""
        w = 3.7 + 0.5 * spread
        h = 2.5 - 0.3 * max(0.0, -spread)
        p.setPen(Qt.NoPen if join is not None else outline)
        p.setBrush(QColor(255, 253, 248))
        p.drawEllipse(at, w, h)
        if join is not None:
            p.save()
            room = QPainterPath()
            room.addRect(QRectF(at.x() - 2 * w, at.y() - 2 * h - 12, 4 * w, 4 * h + 12))
            p.setClipPath(room.subtracted(join), Qt.IntersectClip)
            p.setPen(outline)
            p.setBrush(Qt.NoBrush)
            p.drawEllipse(at, w, h)
            p.restore()
        if beans > 0.3:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(246, 150, 168, int(220 * min(1.0, beans))))
            p.drawEllipse(QPointF(at.x(), at.y() + 0.5), 1.3, 0.9)      # the big pad
            gap = 1.35 + 0.4 * spread
            for i, dx in enumerate((-gap, 0.0, gap)):
                p.drawEllipse(QPointF(at.x() + dx, at.y() - 1.0 - (0.25 if i == 1 else 0.0)),
                              0.55, 0.5)
            return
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
    TAIL_LEN = (4.4, 5.8, 5.8, 5.2)
    TAIL_GAIN = (0.15, 0.5, 0.8, 1.0)        # root stays put, the tip moves most
    TAIL_UP = (-0.05, -1.0, -1.75, -1.3)     # sitting: a flowing S beside her (never curled over;
                                             # a bend no tighter than the plume is thick)
    TAIL_WALK = (-0.6, -1.25, -1.75, -1.0)   # walking: up in an S, the tip curling back
    TAIL_DRAPE = (2.2, 2.6, 3.0, 3.15)       # asleep: wrapped round her paws (a gentle
                                             # turn at the root: a sharp one notched it)
    TAIL_HANG = (0.9, 1.2, 1.3, 1.25)        # held up: hangs down
    TAIL_LAG_S = 0.07                        # ~2 frames per node
    TAIL_FLOOR = 16.8                        # its centreline lies no lower (the floor)
    TAIL_MAX_X = 18.6                        # ... and reaches no further out (room for the wisps)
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
            nodes.append(QPointF(self._soft_cap(x, self.TAIL_MAX_X + getattr(self, "_tail_dx", 0.0)),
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
            return (1.9 + 2.0 * k * k * (3 - 2 * k)) * flat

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
                rm = 0.5 * (r + r2) * 1.08 + 0.15
                mx = 0.5 * (pts[i].x() + pts[i + 1].x())
                my = 0.5 * (pts[i].y() + pts[i + 1].y())
                k = i / float(n - 1)
                lock = QPointF(mx + nx * rm * side + tx * (0.8 + 0.8 * k + wob[i] * k),
                               my + ny * rm * side + ty * (0.8 + 0.8 * k + wob[i] * k))
                # on the inside of a bend the edge can fold back over itself
                # (a dark hook in the outline): skip a sample that would
                if out and ((q.x() - out[-1][0].x()) * tx + (q.y() - out[-1][0].y()) * ty) < 0.3:
                    continue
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
                lx = tip.x() + (nx * cm + tx * sm) * (r_tip * 1.1 + 0.1) + tx * 0.2
                ly = tip.y() + (ny * cm + ty * sm) * (r_tip * 1.1 + 0.1) + ty * 0.2
                env.quadTo(QPointF(lx, ly), q)
        for i in range(len(right) - 1, -1, -1):
            q, lock = right[i]
            env.quadTo(lock, q)
        rim = QPainterPath(env)          # the outline, open at the root: it
        env.closeSubpath()               # grows out of her, no cut across it

        def colour(t: float) -> QColor:
            stops = ((0.0, (246, 240, 232)), (0.3, (208, 198, 192)),
                     (0.7, (156, 142, 138)), (1.0, (126, 114, 112)))
            for (t0, c0), (t1, c1) in zip(stops, stops[1:]):
                if t <= t1:
                    k = (t - t0) / (t1 - t0)
                    return QColor(*[int(u + (v - u) * k) for u, v in zip(c0, c1)])
            return QColor(*stops[-1][1])

        grad = QLinearGradient(nodes[0], QPointF(tip.x() + tx * r_tip, tip.y() + ty * r_tip))
        for t in (0.3, 0.7, 1.0):
            grad.setColorAt(t, colour(t))
        root = colour(0.0)
        into = getattr(self, "_tail_into", None)
        if into is None:
            root.setAlpha(0)              # lying over her, its root melts into her fur
        else:
            # behind her, it stays solid and runs on in under her: fading, it
            # let the background through, and she seemed to have lost it
            dx, dy = into.x() - nodes[0].x(), into.y() - nodes[0].y()
            ln = math.hypot(dx, dy) or 1.0
            inner = QPointF(nodes[0].x() + dx / ln * TAIL_ROOT_IN, nodes[0].y() + dy / ln * TAIL_ROOT_IN)
            wide = 2.0 * radius(0.0)
            p.setBrush(Qt.NoBrush)
            for pen in (QPen(self.LINE, wide + 0.8, Qt.SolidLine, Qt.RoundCap), QPen(root, wide, Qt.SolidLine, Qt.RoundCap)):
                p.setPen(pen)
                p.drawLine(nodes[0], inner)
        grad.setColorAt(0.0, root)
        grad.setColorAt(0.12, colour(0.12))
        p.setPen(Qt.NoPen)
        p.setBrush(grad)
        p.drawPath(env)
        # the outline fades out toward the root, so where the tail lies over
        # her (the curled nap) it melts into her fur instead of stopping short
        q = pts[min(n - 1, max(1, n // 3))]
        ink = QLinearGradient(nodes[0], q)
        clear = QColor(self.LINE)
        if into is None:
            clear.setAlpha(0)
        ink.setColorAt(0.0, clear)
        ink.setColorAt(1.0, self.LINE)
        p.setPen(QPen(QBrush(ink), 0.8, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.setBrush(Qt.NoBrush)
        p.drawPath(rim)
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
