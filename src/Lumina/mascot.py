"""mascot.py -- Lumen, the little light sprite that helps out in the Lumina docker.

A glow-bug drawn in code (no image files). Docked in Krita it waits in the
canvas corner nearest the docker and flies into the panel to show a tip beside
the control it is about; with the docker floating it perches in the panel.

Rules that keep it out of the way of drawing (after the helper cat in the
owner's Audra app, and its rules borrowed from the Terminal launcher's Byte):

* **Only empty spots.** In the panel it hovers beside the lamps, under the
  shorter preset column or at the panel's foot, only where no control is
  under it. On the canvas it keeps to a corner.
* **Click-through.** Only a small pad on its body takes the mouse; a stroke
  anywhere else on the canvas reaches Krita.
* **Out of the way while drawing.** A press on the canvas fades it nearly
  out and closes its bubble; it glows back, and may speak again, only after
  the canvas has been still for a while.
* **Never nags.** Each tip shows once, ever. It waits at least
  ``SPEAK_GAP_S`` between remarks. Ideas come only on request, or now and
  then while the pointer rests in the docker without doing anything.
* **Cheap.** The frame timer runs only while something moves; at rest it
  costs nothing. It only *observes* the docker: it never changes a colour,
  a preset or a setting of the docker's.
* **Its own switch.** Settings > "Show helper", or right-click > Hide.

The poses are 0..1 values (blink, flap, lean, happy...). Each move is a
short ``sin(pi * t)`` envelope over the rest pose, so moves overlap freely.
Time comes from an injectable clock so tests never sleep.
"""

import logging
import math
import random
import time
from typing import Callable, Dict, List, Optional

from PyQt5.QtCore import QEvent, QObject, QPoint, QPointF, QRect, QRectF, Qt, QTimer
from PyQt5.QtGui import (QColor, QCursor, QFont, QFontMetrics, QPainter, QPainterPath,
                         QPen, QRadialGradient)
from PyQt5.QtWidgets import (QAbstractButton, QApplication, QLabel, QMenu,
                             QScrollArea, QWidget)

from .lumen_sound import Sounds
from . import mascot_skins
from .mascot_skins import Pose
from . import mascot_props

NAME = "Lumen"
LOG = logging.getLogger("Lumina.mascot")

# --- timing (seconds) -------------------------------------------------------
FRAME_MS = 33
GAZE_MS = 60            # pointer check while the eyes are moving
GAZE_REST_MS = 160      # ... and once they have settled
GAZE_IDLE_S = 3.0       # pointer still this long: look ahead, relaxed
SPEAK_GAP_S = 8.0          # minimum gap between two remarks
SOUND_QUIET_S = 30.0       # unasked sounds wait this long after the last stroke
CANVAS_QUIET_S = 4.0       # the canvas must be still this long before it speaks
TIP_SHOW_S = 14.0
TIP_HOLD_S = 600.0         # a tip stays up until a click, or at most this long
REACTION_SHOW_S = 7.0
DOZE_AFTER_S = 90.0        # nothing from you this long -> it dozes
# Luna sitting: points round her outline (base units about her origin).
# Fainting, she topples about her middle and her lowest point stays on the
# floor, so she lies down inside her frame.
CAT_SIT_OUTLINE = ((21.2, -2.2), (20.5, 9.0), (19.5, 11.8), (12.8, 21.8), (11.2, 22.5),
                   (10.0, 22.8), (-11.5, 22.5), (-12.8, 22.0), (-13.8, 20.8),
                   (-10.8, -17.0), (-10.2, -18.8), (10.0, -18.8), (20.8, -3.5))
CAT_SIT_MID = 2.0         # half way between her ears and her paws
CAT_FLOOR = 22.8          # her paws' underside
AWAY_NAP_S = 5.0           # Krita not the active window this long -> it naps, quietly
AMBIENT_SOUND_GAP_S = 300.0  # what it does unasked makes a sound at most this often
IDEA_IDLE_S = 45.0         # pointer resting in the docker, no clicks
IDEA_GAP_S = 600.0         # at most one unasked idea per ten minutes
FLIGHT_S = 0.9
CROUCH_S = 0.42          # a walker crouches, eyes on the spot, before it pounces
TROT_FROM = 100.0        # a walk longer than this (base units) breaks into a trot
WALK_HZ = 1.6            # step cycles a second: an unhurried little walk (2.8 was a scurry)
TROT_HZ = (2.0, 3.0)     # a trot: brisker, quicker still on a long trip...
BOUNCE_ARC = 30.0        # a cat's bounce: leaps this high (base units)
DASH_HZ = 4.2            # zoomies: a flat-out dash
TURN_S = 0.2             # a cat turning round (a quick narrow-and-widen)
TURN_NARROW = 0.55       # ...this narrow at the start of it
TROT_S = 3.0             # ...so that it takes about this long, if it can
FIDGET_MIN_S, FIDGET_MAX_S = 14.0, 38.0
WANDER_MIN_S, WANDER_MAX_S = 12.0, 30.0   # on the canvas: a little outing now and then
ANTIC_MIN_S, ANTIC_MAX_S = 20.0, 50.0     # a spin, a dance, a sneeze...
CHAT_MIN_S, CHAT_MAX_S = 75.0, 200.0      # a remark or a joke, unasked
CHAT_QUIET_S = 20.0                       # ...only once the canvas has been quiet this long
JOKE_BEAT_S = 3.4                         # the pause before the punchline
WANDER_FLIGHT_S = 1.7                      # outings are slower than tip flights
TOUR_SCALE = 1.2                           # its size while it pops into the panel
TOUCH_S = 1.1                              # how long it lingers on a control
IDLE_FRAME_MS = 80                         # the hover bob on the canvas: ~12 fps
DREAM_FRAME_MS = 160                       # z's drifting: slower still
HOVER_AFTER_S = 15.0    # it bobs this long after anything happens, then rests still:
                        # every repaint over Krita's OpenGL canvas recomposites the
                        # whole window, so a forever-bob costs Krita while you paint
DREAM_AFTER_S = 45.0    # likewise the drifting z's once it has dozed off
BUBBLE_BACK_S = 0.18                       # quick pop when the bubble comes back

# --- tips: each shows once, ever. Every line here is checked against the
# manual (MANUAL.md); keep them true when behaviour changes. ---------------
TIPS: Dict[str, str] = {
    "welcome": "Hi, I'm {name}! I'll sit quietly over here. Right-click me for "
               "a tip or a lighting idea, or to send me away.",
    "sphere": "Click the sphere to paint with that colour. Shift-click gives "
              "it to the selected dot (Shade, Base or Light) instead.",
    "preset": "Click a lit preset again to switch it off: the lighting you "
              "had before comes back.",
    "lamp": "Each lamp moves the form zones. Hover the sphere to read them: "
            "Highlight, Halftone, Terminator, Core shadow...",
    "target": "Shade, Base and Light choose which colour the sliders edit.",
    "eyedropper": "With Base selected the eyedropper builds Light and Shade "
                  "around your pick. With Shade or Light selected it takes "
                  "the colour exactly.",
    "recent": "Double-click a recent pick to give it to the selected dot; "
              "right-click to pin it.",
    "undo": "Undo and Redo step through Shade, Base and Light. They never "
            "touch your brush colour.",
    "typing": "Click a slider's number to type a value.",
    "nudge": "Click the sphere, then nudge the sampler with the arrow keys "
             "(Shift: 5 px). Enter picks.",
    "before": "Click the Before block to step back to your last colour, and "
              "Now to keep the new one. Handy for A/B.",
    "quality": "If the sliders feel slow on a big document, set Quality to "
               "Low in Settings (the gear).",
    "brush": "Slider edits don't change your brush. Settings > \"Use base "
             "colour as brush\" sends the base over.",
}

# Tips offered on request, in this order once the contextual ones are seen.
TIP_ORDER = ("sphere", "target", "lamp", "preset", "eyedropper", "before",
             "recent", "undo", "typing", "nudge", "quality", "brush")

# Lighting ideas (the owner's call: review before release).
IDEAS: List[str] = [
    "Shadows are rarely black. Try a cool, bluish Shade under a warm Light.",
    "Candle on a deep red Base makes a firelit portrait.",
    "Nocturne on a teal Base reads as moonlit water.",
    "Warm light, cool shadow, or flip it for something eerie.",
    "Backlit edges sell a silhouette: open Advanced and raise Rim.",
    "Outdoors? Raise Sky in Advanced so the shadows catch a cool bounce.",
    "Matte for skin and clay, Gloss for metal, glass and wet things.",
    "Neon on a dark Base makes signs and screens glow.",
    "A Spot pulls the eye: aim it at your focal point.",
    "A wide Halftone band feels soft. Area light gives you that gently.",
]

PET_LINES = ("Hehe!", "Bzz!", "*glows happily*", "That tickles!", "Hi again!")

# Jokes and chatter (the owner's call: review before release).
JOKES: List[tuple] = [
    ("Why don't shadows ever win arguments?", "They always fall flat."),
    ("How does a photon pack for a trip?", "It travels light."),
    ("Why was the highlight so popular?", "It always knew how to stand out."),
    ("Why did the painter bring a ladder?", "To reach the high values."),
    ("What did the sphere say to the cube?", "Loosen up a little. Lose some edges."),
    ("Why did the gradient get promoted?", "It handled every transition smoothly."),
    ("Why did the colour wheel go to therapy?", "Too many complementary issues."),
    ("What's the lemon's favourite light?", "Zest-ern sun. ...I'll see myself out."),
    ("Why am I so bright?", "Lumina-ting personality, obviously."),
    ("What do you call a dim firefly?", "Me, before my morning glow."),
]

CHATTER = (
    "*hums a little tune*",
    "Ooh, nice colours today.",
    "Don't mind me. Just glowing.",
    "Fun fact: I'm mostly light. And a bit of attitude.",
    "Bzz... just checking in on you.",
    "Squint at your painting: do the values still read?",
    "Saving often is a superpower. Ctrl+S!",
    "Stretch your wrist! Artists need wrists.",
    "I wonder what the lemon is thinking about.",
    "Remember to blink. I do it all the time.",
    "Step back now and then. Paintings like a bit of distance.",
)

SLEEP_TALK = ("*mumbles about gradients*", "zzz... more rim light...",
              "zzz... five more minutes...")

MENU_QSS = (
    "QMenu { background-color: #23272f; color: #e7eaf2; "
    "border: 1px solid #4a5260; border-radius: 6px; padding: 4px; }"
    "QMenu::item { background: transparent; padding: 5px 14px; border-radius: 4px; }"
    "QMenu::item:selected { background-color: #3a4250; color: #ffffff; }"
    "QMenu::separator { height: 1px; background: #3a414d; margin: 4px 6px; }")

SETTINGS_ON = "helper/on"
SETTINGS_SEEN = "helper/seen"
SETTINGS_SOUND = "helper/sound"
SETTINGS_HOME = "helper/home"
SETTINGS_CHATTY = "helper/chatty"
SETTINGS_IN_PANEL = "helper/in_panel"
SETTINGS_SKIN = "helper/skin"
SETTINGS_SIZE = "helper/size"          # percent of its normal canvas size
SIZE_MIN, SIZE_MAX = 50, 200


def _envelope(t: float) -> float:
    """0 -> 1 -> 0 over t in [0, 1]."""
    if t <= 0.0 or t >= 1.0:
        return 0.0
    return math.sin(math.pi * t)


# A blink: the lid closes smoothly over 7 frames, stays shut for 4, then
# opens gently over 10 (the eye spec's slow blink); shorter blinks keep
# the same shape, faster.
BLINK_FRAMES = (7, 4, 10)
SLOW_BLINK_S = sum(BLINK_FRAMES) * FRAME_MS / 1000.0


def _smooth(x: float) -> float:
    x = max(0.0, min(1.0, x))
    return x * x * (3.0 - 2.0 * x)


def _blink_shape(t: float) -> float:
    """0 open .. 1 shut over t in [0, 1]: close, hold, open."""
    if t <= 0.0 or t >= 1.0:
        return 0.0
    close, hold, opening = BLINK_FRAMES
    n = float(close + hold + opening)
    a, b = close / n, (close + hold) / n
    if t < a:
        return _smooth(t / a)
    if t < b:
        return 1.0
    return 1.0 - _smooth((t - b) / (1.0 - b))


# ---------------------------------------------------------------------------
# Perches
# ---------------------------------------------------------------------------
class Perch:
    """A free spot: where the sprite's centre goes and what it rubs against."""

    __slots__ = ("name", "centre", "neighbour", "side")

    def __init__(self, name: str, centre: QPoint, neighbour: Optional[QRect] = None,
                 side: int = 0):
        self.name = name
        self.centre = centre
        self.neighbour = neighbour   # the control it nuzzles, content coords
        self.side = side             # -1: neighbour on its left, +1: right

    def __repr__(self):  # pragma: no cover - debugging aid
        return "Perch(%s @ %d,%d)" % (self.name, self.centre.x(), self.centre.y())


def _rect_in(widget: QWidget, content: QWidget) -> QRect:
    if not content.isAncestorOf(widget):
        raise ValueError("not under the content")
    top_left = widget.mapTo(content, QPoint(0, 0))
    return QRect(top_left, widget.size())


def _occupied(content: QWidget, skip) -> List[QRect]:
    """Rects of every visible control under ``content``: buttons, sliders,
    dots, captions with text... anything a sprite must not sit on.

    Leaf widgets only (a container's empty area is free), plus buttons and
    labels whatever their children. Empty labels are free (the readout under
    the sphere is empty until you hover the sphere).

    A control can be deleted while this looks (Python may clean up at any
    step): it takes no room any more, so it is passed over.
    """
    rects = []
    for w in content.findChildren(QWidget):
        try:
            # Pop-ups (its own menu) are children too, but separate windows.
            if w in skip or w.isWindow() or not w.isVisibleTo(content):
                continue
            if isinstance(w, QLabel):
                if not w.text().strip():
                    continue
            elif not isinstance(w, QAbstractButton):
                kids = [c for c in w.children()
                        if isinstance(c, QWidget) and c.isVisibleTo(content)]
                if kids:
                    continue
            rects.append(_rect_in(w, content))
        except RuntimeError:
            if not _alive(content):
                raise                   # the whole panel went: the caller decides
    return rects


def find_perches(docker, content: QWidget, size) -> List[Perch]:
    """The docker's free spots that fit a ``size`` (QSize) sprite."""
    w, h = size.width(), size.height()
    skip = set(getattr(docker, "_mascot_widgets", ()))
    # The sphere is round: its square's corners are free, so it is tested
    # as a circle rather than as a rect.
    sphere = getattr(docker, "_sphere", None)
    circle = None
    if sphere is not None and content.isAncestorOf(sphere):
        holder = getattr(docker, "_sphere_holder", None)
        skip.update(x for x in (sphere, holder) if x is not None)
        skip.update(sphere.findChildren(QWidget))
        if sphere.isVisibleTo(content):
            r = _rect_in(sphere, content)
            circle = (QPointF(r.center()), min(r.width(), r.height()) / 2.0)
    taken = _occupied(content, skip)
    bounds = content.rect().adjusted(2, 2, -2, -2)
    perches: List[Perch] = []

    def add(name, cx, cy, neighbour=None, side=0):
        # Nudge inside the panel's side edges (the preset columns sit
        # close to them); the overlap check below still has the last word.
        cx = max(bounds.left() + w / 2, min(cx, bounds.right() + 1 - w / 2))
        box = QRect(int(cx - w / 2), int(cy - h / 2), w, h)
        if not bounds.contains(box):
            return
        if any(box.intersects(r) for r in taken):
            return
        if circle is not None:
            centre, radius = circle
            nx = max(box.left(), min(centre.x(), box.right()))
            ny = max(box.top(), min(centre.y(), box.bottom()))
            if math.hypot(nx - centre.x(), ny - centre.y()) < radius + 2:
                return
        perches.append(Perch(name, QPoint(int(cx), int(cy)), neighbour, side))

    gap = 4
    row = getattr(docker, "light_type_row", None)
    if row is not None and row.isVisibleTo(content):
        cells = [c for c in row.findChildren(QWidget)
                 if c.parent() is row and c.isVisibleTo(content)]
        if cells:
            rects = [_rect_in(c, content) for c in cells]
            left = min(rects, key=lambda r: r.left())
            right = max(rects, key=lambda r: r.right())
            add("lamps_right", right.right() + gap + w / 2, right.center().y(),
                right, -1)
            add("lamps_left", left.left() - gap - w / 2, left.center().y(),
                left, +1)

    cols = getattr(docker, "_preset_cols", None)
    if cols:
        for idx, col in enumerate(cols):
            cells = [c for c in col.findChildren(QWidget)
                     if c.parent() is col and c.isVisibleTo(content)]
            if not cells:
                continue
            last = max((_rect_in(c, content) for c in cells), key=lambda r: r.bottom())
            add("presets_%s" % ("left" if idx == 0 else "right"),
                last.center().x(), last.bottom() + gap + h / 2, last, 0)

    adv = getattr(docker, "advanced", None)
    if adv is not None and adv.isVisibleTo(content):
        r = _rect_in(adv, content)
        add("foot", r.right() - w / 2 - 6, r.bottom() + gap + h / 2, r, 0)
    return perches


# ---------------------------------------------------------------------------
# Speech bubble
# ---------------------------------------------------------------------------
class SpeechBubble(QWidget):
    """A painted bubble (Krita's style ignores tooltip styling, #20).
    Transparent to the mouse, so it never blocks a control under it.

    It pops in: grows from its tail with a little overshoot, its border
    flashes bright and settles to the Light colour, and the words type in.
    Time comes from the owner's clock (``tick`` is driven by the sprite's
    frame timer), so it animates only while the sprite animates.
    """

    PAD = 12
    MAX_W = 300
    POP_S = 0.32
    FLASH_S = 0.7
    TYPE_CPS = 70.0        # characters per second while typing in

    def __init__(self, parent: QWidget, clock: Callable[[], float] = time.monotonic):
        super().__init__(parent)
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self._clock = clock
        self._text = ""
        self._accent = QColor(255, 214, 150)
        self._tail_x = 20
        self._tail_up = False
        self._t0 = -1e9
        self._font = QFont(self.font())
        self._font.setPixelSize(16)
        self.hide()

    @property
    def text(self) -> str:
        return self._text if self.isVisible() else ""

    def animating(self) -> bool:
        if not self.isVisible():
            return False
        age = self._clock() - self._t0
        return age < max(self.POP_S, self.FLASH_S, len(self._text) / self.TYPE_CPS)

    def show_text(self, text: str, anchor: QPoint, accent: QColor,
                  visible: QRect, gap: int = 22, pop: bool = True,
                  gap_below: Optional[int] = None) -> None:
        """Show ``text`` pointing at ``anchor`` (parent coords), ``gap`` px
        above it (or ``gap_below`` px below, if there's no room above),
        kept inside ``visible``. ``pop`` plays the entrance."""
        self._text = text
        self._accent = QColor(accent)
        max_w = max(130, min(self.MAX_W, visible.width() - 12))
        fm = QFontMetrics(self._font)
        box = fm.boundingRect(QRect(0, 0, max_w - 2 * self.PAD, 1000),
                              Qt.TextWordWrap, text)
        bw = box.width() + 2 * self.PAD + 2
        bh = box.height() + 2 * self.PAD + 8          # + tail
        x = anchor.x() - bw // 2
        x = max(visible.left() + 6, min(x, visible.right() - 6 - bw))
        above_y = anchor.y() - gap - bh
        if above_y >= visible.top() + 2:
            y, self._tail_up = above_y, False
        else:
            y, self._tail_up = anchor.y() + (gap if gap_below is None else gap_below), True
            # No room below either: over its feet rather than cut off.
            y = max(visible.top() + 2, min(y, visible.bottom() - 2 - bh))
        self._tail_x = max(14, min(bw - 14, anchor.x() - x))
        self.setGeometry(x, y, bw, bh)
        if pop:
            self._t0 = self._clock()
        self.show()
        self.raise_()
        self.update()

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        age = self._clock() - self._t0
        # Pop: grow from the tail tip with a small overshoot.
        k = min(1.0, max(0.0, age / self.POP_S))
        grow = 1.0 - (1.0 - k) ** 3
        scale = 0.6 + 0.4 * grow + 0.08 * math.sin(math.pi * k) * (1.0 - k * 0.3)
        p.setOpacity(min(1.0, 0.2 + 1.2 * k))
        pivot_y = 0.0 if self._tail_up else float(self.height())
        p.translate(self._tail_x, pivot_y)
        p.scale(scale, scale)
        p.translate(-self._tail_x, -pivot_y)

        top = 8 if self._tail_up else 0
        body = QRectF(1.0, top + 1.0, self.width() - 2, self.height() - 10)
        path = QPainterPath()
        path.addRoundedRect(body, 9, 9)
        tail = QPainterPath()
        tx = self._tail_x
        if self._tail_up:
            tail.moveTo(tx - 7, top + 2)
            tail.lineTo(tx, 1.0)
            tail.lineTo(tx + 7, top + 2)
        else:
            tail.moveTo(tx - 7, body.bottom() - 1)
            tail.lineTo(tx, self.height() - 1.0)
            tail.lineTo(tx + 7, body.bottom() - 1)
        path = path.united(tail)

        # Border flash: bright white, settling to the Light colour.
        f = max(0.0, 1.0 - age / self.FLASH_S)
        edge = QColor(self._accent)
        edge = QColor(int(edge.red() + (255 - edge.red()) * f),
                      int(edge.green() + (255 - edge.green()) * f),
                      int(edge.blue() + (255 - edge.blue()) * f), int(170 + 85 * f))
        if f > 0:
            glow = QColor(self._accent)
            glow.setAlpha(int(110 * f))
            p.setPen(QPen(glow, 5.0))
            p.setBrush(Qt.NoBrush)
            p.drawPath(path)
        p.setPen(QPen(edge, 1.2 + 0.8 * f))
        p.setBrush(QColor(30, 33, 40, 244))
        p.drawPath(path)

        # Words type in.
        shown = self._text
        n = int(max(0.0, age - self.POP_S * 0.5) * self.TYPE_CPS)
        if n < len(shown):
            shown = shown[:n]
        p.setOpacity(1.0)
        p.setPen(QColor(231, 234, 242))
        p.setFont(self._font)
        p.drawText(body.adjusted(self.PAD, self.PAD - 1, -self.PAD, -self.PAD + 1)
                   .toRect(), Qt.TextWordWrap, shown)


class Zap(QWidget):
    """A beam of light from Lumen to the control it is talking about, with a
    glowing ring that pulses round the control. Click-through; sized to the
    beam's bounds only, so it repaints a small area."""

    STRIKE_S = 0.28
    RING_S = 2.6
    MARGIN = 14

    def __init__(self, parent: QWidget, clock: Callable[[], float] = time.monotonic):
        super().__init__(parent)
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self._clock = clock
        self._t0 = -1e9
        self._src = QPointF()
        self._dst = QRectF()
        self._color = QColor(255, 214, 150)
        self.held = False        # once it has struck, stay lit (until stop())
        self.hide()

    def strike(self, src: QPointF, target: QRect, color: QColor,
               hold: bool = False) -> None:
        """Zap from ``src`` to ``target`` (both in parent coordinates).
        ``hold``: after the strike and the pulses, the beam and the ring
        stay, softly and still (nothing to repaint), until ``stop``."""
        self.held = hold
        self._settled_drawn = False
        self._color = QColor(color)
        self._t0 = self._clock()
        area = QRectF(target).adjusted(-5, -5, 5, 5)
        bounds = area.united(QRectF(src - QPointF(4, 4), src + QPointF(4, 4)))
        bounds = bounds.adjusted(-self.MARGIN, -self.MARGIN - 30, self.MARGIN,
                                 self.MARGIN + 30).toAlignedRect()
        bounds = bounds.intersected(self.parent().rect())
        self.setGeometry(bounds)
        off = QPointF(bounds.topLeft())
        self._src = src - off
        self._dst = area.translated(-off)
        self.show()
        self.raise_()
        self.update()

    def done(self) -> bool:
        return self._clock() - self._t0 >= self.STRIKE_S + self.RING_S

    def stop(self) -> None:
        self._t0 = -1e9
        self.held = False
        self.hide()

    HELD_BEAM = 0.55         # held: how strong the beam stays
    HELD_RING = 0.8          # ... and the ring

    def paintEvent(self, _event):
        age = self._clock() - self._t0
        settled = age >= self.STRIKE_S + self.RING_S
        if settled and not self.held:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        c = QColor(self._color)
        end = QPointF(self._dst.center().x(),
                      self._dst.top() if self._src.y() < self._dst.top() else
                      self._dst.bottom() if self._src.y() > self._dst.bottom() else
                      self._dst.center().y())
        if abs(self._src.y() - end.y()) < 1 and self._dst.contains(end):
            # Level with it: aim at the near side instead of the centre.
            end = QPointF(self._dst.left() if self._src.x() < self._dst.left()
                          else self._dst.right(), self._dst.center().y())
        # The beam: a slightly bowed bolt that shoots out, then fades.
        k = min(1.0, age / self.STRIKE_S)
        beam_a = 1.0 if age < self.STRIKE_S else max(0.0, 1.0 - (age - self.STRIKE_S) / 0.5)
        if self.held:            # the beam eases down to a steady glow, and stays
            beam_a = max(beam_a, self.HELD_BEAM)
        if beam_a > 0:
            mid = (self._src + end) / 2.0
            d = end - self._src
            n = math.hypot(d.x(), d.y()) or 1.0
            bow = QPointF(-d.y() / n, d.x() / n) * min(26.0, n * 0.15)
            tip = self._src + (end - self._src) * k
            path = QPainterPath(self._src)
            path.quadTo(mid + bow * k, tip)
            wide = QColor(c)
            wide.setAlpha(int(90 * beam_a))
            p.setPen(QPen(wide, 7.0, Qt.SolidLine, Qt.RoundCap))
            p.setBrush(Qt.NoBrush)
            p.drawPath(path)
            core = QColor(255, 252, 240, int(235 * beam_a))
            p.setPen(QPen(core, 2.0, Qt.SolidLine, Qt.RoundCap))
            p.drawPath(path)
            # sparkles riding the beam
            p.setPen(Qt.NoPen)
            for i in range(0 if settled else 4):
                t = (age * 2.4 + i / 4.0) % 1.0 * k
                pt = path.pointAtPercent(min(1.0, t))
                spark = QColor(c).lighter(150)
                spark.setAlpha(int(220 * beam_a))
                p.setBrush(spark)
                p.drawEllipse(pt, 2.0, 2.0)
        # The ring round the control: pulses three times once the beam lands.
        if age >= self.STRIKE_S * 0.8:
            r_age = age - self.STRIKE_S * 0.8
            fade = max(0.0, 1.0 - r_age / self.RING_S)
            pulse = 0.5 + 0.5 * math.cos(r_age * 2 * math.pi * 3 / self.RING_S)
            if self.held:        # ...and the ring settles to a steady outline
                fade = max(fade, self.HELD_RING)
                if settled:
                    pulse = 1.0
            ring = QColor(c)
            ring.setAlpha(int(200 * fade * (0.45 + 0.55 * pulse)))
            grow = 3.0 * (1.0 - pulse)
            rect = self._dst.adjusted(-grow, -grow, grow, grow)
            p.setBrush(Qt.NoBrush)
            halo = QColor(c)
            halo.setAlpha(int(70 * fade * pulse))
            p.setPen(QPen(halo, 6.0))
            p.drawRoundedRect(rect, 8, 8)
            p.setPen(QPen(ring, 2.0))
            p.drawRoundedRect(rect, 8, 8)


class _ClickWatch(QObject):
    """Watches the whole app for a click, a pen touch or a tap: a tip
    stays up until then. Never eats the event."""

    PRESSES = (QEvent.MouseButtonPress, QEvent.TabletPress, QEvent.TouchBegin)

    def __init__(self, on_press: Callable[[], None], parent: QObject):
        # parented, so it goes with the helper and never outlives it on
        # the app's filter list (a Python filter left there at shutdown
        # can crash the interpreter on its way out)
        super().__init__(parent)
        self._on_press = on_press

    def eventFilter(self, obj, event):
        if event.type() in self.PRESSES:
            self._on_press()
        return False


class _HitPad(QWidget):
    """The only part of Lumen that catches the mouse: a small invisible pad
    over its body. Everything else about it is click-through, so on the
    canvas a stroke anywhere but on its body reaches Krita."""

    SIZE = 22

    def __init__(self, owner, parent: QWidget):
        super().__init__(parent)
        self._owner = owner
        self.setFixedSize(self.SIZE, self.SIZE)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WA_NoSystemBackground, True)
        self.setCursor(Qt.PointingHandCursor)

    def set_scale(self, scale: float) -> None:
        """Sized to the skin's body (a cat is taller than a firefly)."""
        x0, y0, x1, y1 = self._owner.skin.hit
        self.setFixedSize(int(round((x1 - x0) * scale)), int(round((y1 - y0) * scale)))
        self.hide()

    def mousePressEvent(self, event):
        self._owner._press(event)

    def mouseMoveEvent(self, event):
        self._owner._drag(event)

    def mouseReleaseEvent(self, event):
        self._owner._release(event)

    def contextMenuEvent(self, event):
        event.accept()          # Lumen's own menu; never the panel's as well

    def hideEvent(self, event):
        # Hidden (or moved to another parent) mid-drag, it has lost the
        # mouse: the release will never come, so let go here.
        if self._owner is not None and self._owner._drag_from is not None:
            QTimer.singleShot(0, self._owner._grab_lost)
        super().hideEvent(event)


def _alive(obj) -> bool:
    if obj is None:
        return False
    try:
        from PyQt5 import sip
        return not sip.isdeleted(obj)
    except Exception:  # pragma: no cover - no sip: assume alive
        return True



def _krita_is_active() -> bool:
    """Is one of Krita's windows the active one (not another program's)?"""
    try:
        app = QApplication.instance()
        return app is None or app.applicationState() == Qt.ApplicationActive
    except Exception:  # pragma: no cover - never let the probe break anything
        return True

class Lumen(QWidget):
    """The light sprite.

    **Canvas mode** (the docker is docked in a main window): Lumen and its
    bubble are children of the main window. It waits in the canvas corner
    nearest the docker, flies into the panel to show a tip beside the
    control it is about, then flies home.

    **Panel mode** (the docker floats, or no main window, as in tests): it
    perches in the panel's empty spots, as before.

    The sprite itself never takes the mouse; only the small hit pad over
    its body does.
    """

    BASE_W, BASE_H = 54, 60    # tall enough for the star above its head on a hop
    BODY_DY = 6                # the body sits this far below the frame's centre
    W, H = BASE_W, BASE_H  # the current size; see _set_scale
    CANVAS_SCALE = 2.0     # out on the canvas it is about the size of Audra's cat
    HOME_INSET = 26        # px from the canvas edge (clear of its scrollbar)
    TOP_INSET = 34         # px from the canvas top (clear of the document tabs)
    ATTENTION_S = 0.45     # the "I have something" flash before it flies or zaps
    FADE_S = 0.25
    UNFADE_S = 0.8
    FADED = 0.06

    def __init__(self, docker, content: QWidget,
                 settings: Optional[Callable] = None,
                 clock: Callable[[], float] = time.monotonic,
                 rng: Optional[random.Random] = None):
        super().__init__(content)
        self._docker = docker
        self._content = content
        self._settings = settings
        self._clock = clock
        self._rng = rng or random.Random()
        self.S = 1.0
        self.setFixedSize(self.W, self.H)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self.bubble = SpeechBubble(content, clock=clock)
        self.zap = Zap(content, clock=clock)
        self.hit = _HitPad(self, content)
        self.sounds = Sounds(clock=clock)
        self._later = None           # (due time, callable): the next step of a tip
        self._bubble_text = ""       # what it is saying (the bubble hides while it moves)
        self._home_frac = None       # (fx, fy) in the canvas, once dragged somewhere
        self._grab = None            # cursor minus centre, while dragging
        docker._mascot_widgets = (self, self.bubble, self.hit, self.zap)
        self._host: Optional[QWidget] = None      # main window in canvas mode
        self._watched = []

        # state
        self.enabled = True
        self.perch: Optional[Perch] = None
        self.at_home = False
        self.visiting = False
        self.pos_f = QPointF(0, 0)
        self._flight = None          # (start QPointF, end QPointF, t0, dur)
        self._restarts = 0           # trips cut off and begun again (logged)
        self._lift_refused = False   # logged once per drag
        self._moves: Dict[str, tuple] = {}   # name -> (t0, dur, strength)
        self._look = QPointF(0, 0)
        self.asleep = False
        self._nap = "loaf"           # how a cat sleeps this time: loaf, curl or sprawl
        self.drawing = False         # a canvas press is held
        self.alpha = 1.0
        self._fade = None            # (from, to, t0, dur)
        self._scale_anim = None      # (from, to, t0, dur)
        self._touring = False        # popped into the panel to touch a control
        self._last_canvas = -1e9
        self._last_spoke = -1e9
        self._last_activity = clock()
        self._last_idea = -1e9
        # Unasked acts (antics, chatter, outings, fidgets, dozing off) are
        # numbered against what you last did: a sound inside one only plays
        # if that act was given a voice when it began (one per
        # AMBIENT_SOUND_GAP_S), however long after (a punchline) it comes.
        self._seq = 0
        self._user_seq = 0
        self._act_seq = 0
        self._act_voiced = False
        self._ambient_sound_at = -1e9
        # Is Krita the active window? Replaced by tests.
        self.krita_active = _krita_is_active
        self._bubble_until = 0.0
        self._talk_until = 0.0
        self._pending: Optional[tuple] = None
        self._seen = set()
        self._drag_from: Optional[QPoint] = None
        self._lifted: Optional[QWidget] = None   # carried out of the panel: over this window
        self._holding = False        # a tip up until the next click
        self._click_watch = _ClickWatch(self._clicked_while_holding, self)
        self._dragged = False
        self._idea_bag: List[str] = []

        self._frame = QTimer(self)
        self._frame.setInterval(FRAME_MS)
        self._frame.timeout.connect(self._tick)
        self._fidget = QTimer(self)
        self._fidget.setSingleShot(True)
        self._fidget.timeout.connect(self._on_fidget)
        self._wander = QTimer(self)
        self._wander.setSingleShot(True)
        self._wander.timeout.connect(self._on_wander)
        self._doze = QTimer(self)
        self._doze.setSingleShot(True)
        self._doze.timeout.connect(self._check_doze)
        self._away = QTimer(self)
        self._away.setSingleShot(True)
        self._away.timeout.connect(self._on_away)
        self._app = QApplication.instance()
        if self._app is not None:
            self._app.applicationStateChanged.connect(self._app_state_changed)
        self._bubble_timer = QTimer(self)
        self._bubble_timer.setSingleShot(True)
        self._bubble_timer.timeout.connect(self._bubble_done)
        # Coarse timers may fire early; the bubble re-arms if so (below).
        self._bubble_timer.setTimerType(Qt.PreciseTimer)
        self._retry = QTimer(self)
        self._retry.setSingleShot(True)
        self._retry.timeout.connect(self._retry_pending)
        self._relayout = QTimer(self)
        self._relayout.setSingleShot(True)
        self._relayout.setInterval(120)
        self._relayout.timeout.connect(self.reperch)
        self._idle_timer = QTimer(self)
        self._idle_timer.setSingleShot(True)
        self._idle_timer.timeout.connect(self.note_pointer_idle)
        self._unfade_timer = QTimer(self)
        self._unfade_timer.setSingleShot(True)
        self._unfade_timer.timeout.connect(self._come_back)
        # Child timers die with the sprite; a bare singleShot lambda would
        # fire on a deleted one after the docker closed.
        self._welcome = QTimer(self)
        self._welcome.setSingleShot(True)
        self._welcome.timeout.connect(lambda: self.tip("welcome"))
        self._antic_timer = QTimer(self)
        self._antic_timer.setSingleShot(True)
        self._antic_timer.timeout.connect(self._on_antic)
        self._chat = QTimer(self)
        self._chat.setSingleShot(True)
        self._chat.timeout.connect(self._on_chat)
        self.chatty = True
        self._joke_bag: List[tuple] = []
        self.skin = mascot_skins.get("lumen")
        self.size_pct = 100
        # Each helper's own accessory, its colour, and gender.
        self._looks: Dict[str, Dict[str, str]] = {
            sk.key: self._default_look(sk) for sk in mascot_skins.choices()}
        # Its eyes follow the pointer: a light poll, repainting only when
        # the eyes actually move.
        self._gaze = QPointF(0, 0)       # where the pupils look (eased)
        self._head = QPointF(0, 0)       # the head's small turn after them
        self._ears = QPointF(0, 0)       # the ear tips, a beat behind the head
        self._perk = 0.0                 # ears forward: the pointer darted about
        self._cursor_at = None           # (pos, time) of the last pointer move
        self._gaze_timer = QTimer(self)
        self._gaze_timer.setInterval(GAZE_MS)
        self._gaze_timer.timeout.connect(self._follow_pointer)
        # Dropped onto the docker: it lives in the panel even when docked.
        self._panel_home = False
        self._last_stir = -1e9       # last move, flight or word: idle bob follows it
        self._arc = 26.0             # how high a flight arcs (0: straight, a bounce)
        self._walking = False        # a walker on its way along the ground
        self._trot = False           # ... at a trot (a long way to go)
        self._facing = 1.0           # which way a walker last went (it keeps facing it)
        self._view = None            # side-on or facing you (and which way): turns ease
        self._view_t = -1e9
        self._leap_due = None        # when a crouching walker springs, for its chirp
        self._drag_t0 = 0.0          # when the current carry began
        self._carry_mood = None      # "happy" or "sad" once carried too long
        self._carried = 0.0          # 0..1, eases in while held up (a ragdoll flop)
        self._swing = 0.0            # -1..1, how fast it is being swung sideways
        self._swing_from = None      # (x, t) of the last drag step
        # A tip between its chime and its bubble: it only counts as seen
        # once the words are up.
        self._tip_key: Optional[str] = None

        self._load()
        self.hide()

    # -- persistence --------------------------------------------------------
    def _store(self):
        return self._settings() if self._settings is not None else None

    def _load(self) -> None:
        s = self._store()
        if s is None:
            return
        try:
            self.enabled = str(s.value(SETTINGS_ON, "true")).lower() not in ("false", "0")
            raw = str(s.value(SETTINGS_SEEN, "") or "")
            self._seen = {t for t in raw.split(",") if t}
            self.sounds.enabled = str(s.value(SETTINGS_SOUND, "true")).lower() \
                not in ("false", "0")
            self.chatty = str(s.value(SETTINGS_CHATTY, "true")).lower() \
                not in ("false", "0")
            self.skin = mascot_skins.get(str(s.value(SETTINGS_SKIN, "lumen") or "lumen"))
            try:
                size = int(float(s.value(SETTINGS_SIZE, 100)))
            except (TypeError, ValueError):
                size = 100
            self.size_pct = max(SIZE_MIN, min(SIZE_MAX, size))
            for skin in mascot_skins.choices():
                look = self._looks.setdefault(skin.key, self._default_look(skin))
                for field in ("prop", "color", "gender"):
                    value = s.value("helper/%s/%s" % (skin.key, field), None)
                    if value:
                        look[field] = str(value)
            self._panel_home = str(s.value(SETTINGS_IN_PANEL, "false")).lower() \
                in ("true", "1")
            raw = str(s.value(SETTINGS_HOME, "") or "")
            if raw:
                fx, fy = (float(v) for v in raw.split(","))
                if 0.0 <= fx <= 1.0 and 0.0 <= fy <= 1.0:
                    self._home_frac = (fx, fy)
        except Exception:  # pragma: no cover - a bad file must not break the docker
            pass

    def _save(self) -> None:
        s = self._store()
        if s is None:
            return
        try:
            s.setValue(SETTINGS_ON, bool(self.enabled))
            s.setValue(SETTINGS_SEEN, ",".join(sorted(self._seen)))
            s.setValue(SETTINGS_SOUND, bool(self.sounds.enabled))
            s.setValue(SETTINGS_CHATTY, bool(self.chatty))
            s.setValue(SETTINGS_IN_PANEL, bool(self._panel_home))
            s.setValue(SETTINGS_SKIN, self.skin.key)
            s.setValue(SETTINGS_SIZE, int(self.size_pct))
            for key, look in self._looks.items():
                for field, value in look.items():
                    s.setValue("helper/%s/%s" % (key, field), value)
            if self._home_frac is None:
                s.remove(SETTINGS_HOME)
            else:
                s.setValue(SETTINGS_HOME, "%.4f,%.4f" % self._home_frac)
            s.sync()
        except Exception:  # pragma: no cover
            pass

    # -- where it lives -------------------------------------------------------
    @property
    def canvas_mode(self) -> bool:
        return self._host is not None

    def _find_host(self) -> Optional[QWidget]:
        """Where it lives: Krita's main window when the docker is docked in
        one, unless it was dropped into the panel to live there."""
        if self._panel_home:
            return None
        return self._dock_host()

    def _dock_host(self) -> Optional[QWidget]:
        """Krita's main window, when the docker is docked in one."""
        d = self._docker
        if not _alive(d):
            return None
        if hasattr(d, "isFloating") and d.isFloating():
            return None
        win = d.window()
        if win is d or not hasattr(win, "centralWidget"):
            return None
        central = win.centralWidget()
        if central is None or not central.isVisible():
            return None
        return win

    def _attach(self) -> None:
        """Move into the main window (canvas mode) or the panel (panel
        mode), whichever fits where the docker is now."""
        host = self._find_host()
        parent = host if host is not None else self._content
        elsewhere = [w for w in (self, self.bubble, self.zap, self.hit) if w.parent() is not parent]
        if elsewhere:
            # (only those: re-setting a widget's parent hides it, and the
            # hit pad would lose the mouse)
            LOG.info("helper moves into the %s (%d widget(s); dragging=%s)",
                     "window" if host is not None else "panel", len(elsewhere),
                     self._drag_from is not None)
            for w in elsewhere:
                w.setParent(parent)
            self.perch = None
            self.at_home = False
            self.visiting = False
            self._touring = False
            self._scale_anim = None
            self._flight = None
        self._host = host
        if not self._touring:          # small while it is in the panel
            self._set_scale(self.canvas_scale() if host is not None else 1.0)
        for obj in self._watched:
            if _alive(obj):
                obj.removeEventFilter(self)
        # The canvas too: another docker opening takes space from it while the
        # window and our own docker stay as they are.
        canvas = host.centralWidget() if host is not None else None
        self._watched = [o for o in (host, canvas, self._docker) if o is not None]
        for obj in self._watched:
            obj.installEventFilter(self)

    def _set_scale(self, scale: float) -> None:
        """Big on the canvas, small when it has to fit the panel."""
        if abs(scale - self.S) < 1e-6:
            return
        self.S = scale
        self.W = int(round(self.BASE_W * scale))
        self.H = int(round(self.BASE_H * scale))
        self.setFixedSize(self.W, self.H)
        self.hit.set_scale(scale)

    def canvas_scale(self) -> float:
        """Its size on the canvas, with the Settings size applied."""
        return self.CANVAS_SCALE * self.size_pct / 100.0

    def set_size(self, pct: int) -> None:
        """Settings > helper size (percent). Only the canvas size changes:
        in the panel it has to fit the gaps between controls."""
        pct = max(SIZE_MIN, min(SIZE_MAX, int(pct)))
        if pct == self.size_pct:
            return
        self.size_pct = pct
        self._save()
        if self.canvas_mode and not self._touring:
            self._scale_anim = None
            self._set_scale(self.canvas_scale())
            if self.at_home:
                self.pos_f = self.home_point()
            else:
                self.pos_f = self._clamp_to_canvas(self.pos_f)
            self._place()
            self._wake_frame()

    @staticmethod
    def _default_look(skin) -> Dict[str, str]:
        return {"prop": "none", "color": "light", "gender": skin.gender}

    def look(self) -> Dict[str, str]:
        """The chosen helper's accessory, its colour and gender."""
        return self._looks.setdefault(self.skin.key, self._default_look(self.skin))

    def set_look(self, prop: Optional[str] = None, color: Optional[str] = None,
                 gender: Optional[str] = None) -> None:
        look = self.look()
        changed = False
        for field, value in (("prop", prop), ("color", color), ("gender", gender)):
            if value is not None and look.get(field) != value:
                look[field] = str(value)
                changed = True
        if changed:
            self._save()
            if prop is not None:
                self._play("happy", 0.9)      # showing it off
                self._play("hop", 0.5)
            self.update()

    PRONOUNS = {"she": "she/her", "he": "he/him", "they": "they/them"}

    def pronouns(self) -> str:
        return self.PRONOUNS.get(self.look().get("gender", "they"), "they/them")

    def _prop_color(self) -> QColor:
        c = self.look().get("color", "light")
        return QColor(self.light_color()) if c == "light" else QColor(c)

    # Three tiers, each a little behind the one before: the pupils go at
    # once, the head turns 2-3 frames after them (at most ~25 degrees),
    # and the ear tips and cheek ruff trail the head by 3-5 frames. With
    # the pointer still, eyes and head ease back to a relaxed forward
    # gaze over about 1.5 s. Rates are per GAZE_MS tick.
    GAZE_RX, GAZE_RY = 1.6, 1.1          # pupil travel, base units
    GAZE_REST = QPointF(0.0, 0.35)       # relaxed: ahead and a little down
    EYE_RATE = 0.7           # tier 1: about a frame
    HEAD_RATE = 0.45         # tier 2: 2-3 frames behind the eyes
    HEAD_MAX = 0.72          # ~25 degrees of the head's ~35 degree full turn
    EAR_RATE = 0.35          # tier 3: 3-5 frames behind the head
    REST_RATE = 0.13         # back to rest over ~1.5 s (25 ticks; the head eases after the eyes)

    HEAD_DEADZONE = 0.28     # ~10 degrees of the head's ~35: eyes only, below it
    PURR_HEAD_REACH = 0.4    # purring: the head turns 60% less far...
    PURR_HEAD_RATE = 0.4     # ...and 60% more slowly

    def _follow_pointer(self) -> None:
        """Eyes, then head, then ears on the pointer."""
        if not self.enabled or not self.isVisible() or self.drawing:
            return
        if self.alpha < 0.5:
            return              # faded between strokes: nobody sees its eyes
        now = self._clock()
        try:
            cur = QCursor.pos()
            me = self.mapToGlobal(QPoint(int(self.W / 2),
                                         int(self.H / 2 + (self.BODY_DY - 4) * self.S)))
        except Exception:  # pragma: no cover
            return
        moved = 0.0
        if self._cursor_at is None or cur != self._cursor_at[0]:
            if self._cursor_at is not None:
                dt = max(1e-3, now - self._cursor_at[1])
                moved = math.hypot(cur.x() - self._cursor_at[0].x(),
                                   cur.y() - self._cursor_at[0].y()) / dt
            self._cursor_at = (cur, now)
        idle = now - self._cursor_at[1] > GAZE_IDLE_S
        if self.asleep:
            target = QPointF(0, 0)                          # eyes shut: no tracking
        elif idle:
            target = QPointF(self.GAZE_REST)
        else:
            d = cur - me
            dist = math.hypot(d.x(), d.y())
            reach = min(1.0, dist / (140.0 * self.S))       # near: barely turns
            ux, uy = d.x() / max(dist, 1.0), d.y() / max(dist, 1.0)
            target = QPointF(ux * reach * self.GAZE_RX, uy * reach * self.GAZE_RY)
        # a blink freezes the pupils where they are
        resting = self.asleep or idle
        if self._env("blink") < 0.6:
            self._gaze += (target - self._gaze) * (self.REST_RATE if resting else self.EYE_RATE)
        # the head turns only once the eyes have gone past a small dead
        # zone (a glance moves just the eyes; a look turns the head)
        def past(v: float) -> float:
            k = max(0.0, abs(v) - self.HEAD_DEADZONE) / (1.0 - self.HEAD_DEADZONE)
            return math.copysign(k, v)
        nx = past(self._gaze.x() / self.GAZE_RX)
        ny = past(self._gaze.y() / self.GAZE_RY)
        # purring, a cat is too content to look about much: the head turns
        # less far, and more slowly
        purring = not self.skin.flies and "knead" in self._moves
        reach, rate = (self.PURR_HEAD_REACH, self.HEAD_RATE * self.PURR_HEAD_RATE) if purring \
            else (1.0, self.HEAD_RATE)
        if resting:
            rate = min(rate, self.REST_RATE)
        reach *= self.HEAD_MAX
        self._head += (QPointF(nx * reach, ny * reach) - self._head) * rate
        self._ears += (self._head - self._ears) * self.EAR_RATE
        self._perk = max(self._perk * 0.8, 1.0 if moved > 1500.0 * self.S else 0.0)
        if self._perk < 0.02:
            self._perk = 0.0
        # repaint only for a visible change; slow the check once settled
        key = (round(self._gaze.x() * 8), round(self._gaze.y() * 8),
               round(self._head.x() * 20), round(self._head.y() * 20),
               round(self._ears.x() * 20), round(self._perk * 10))
        if key != getattr(self, "_gaze_key", None):
            self._gaze_key = key
            self.update()
            self._gaze_timer.setInterval(GAZE_MS)
        else:
            self._gaze_timer.setInterval(GAZE_REST_MS)

    def set_skin(self, key: str) -> None:
        skin = mascot_skins.get(key)
        if skin is self.skin:
            return
        self.skin = skin
        self.hit.set_scale(self.S)       # a cat's body is bigger than a firefly's
        self._sync_hit()
        self._save()
        self._play("spin", 0.9)          # a little twirl into its new look
        self.update()

    def set_sound(self, on: bool) -> None:
        if bool(on) == self.sounds.enabled:
            return      # Settings emits on every slider move: don't rewrite the ini
        self.sounds.enabled = bool(on)
        self._save()

    def _sound(self, name: str) -> None:
        if not (self.enabled and not self.drawing and self.isVisible()
                and self.krita_active()):
            return              # never while you're in another window
        if self._act_seq > self._user_seq:          # inside something it does unasked
            if not self._act_voiced:
                return
            if self._clock() - self._last_canvas < SOUND_QUIET_S:
                return          # you're drawing: a pause between strokes isn't a break
            self._ambient_sound_at = self._clock()
        self.sounds.play(name)

    def _you_did_something(self) -> None:
        """You clicked, painted, used the panel: its next sounds answer you."""
        self._seq += 1
        self._user_seq = self._seq

    def _unasked(self) -> None:
        """It starts something on its own: a sound only now and then.
        Something already under way (a tip you asked for, mid-flight) keeps
        its own say."""
        if self._later is not None or self._flight is not None or self._bubble_text:
            return
        self._seq += 1
        self._act_seq = self._seq
        self._act_voiced = self._clock() - self._ambient_sound_at >= AMBIENT_SOUND_GAP_S

    # -- Krita in the background: it naps -----------------------------------
    def _app_state_changed(self, state) -> None:
        try:
            if not self.enabled or not _alive(self._docker):
                return
            if state == Qt.ApplicationActive:
                self._away.stop()
            else:
                self._away.start(int(AWAY_NAP_S * 1000))
        except Exception:  # pragma: no cover - focus changes must never break Krita
            pass

    def _on_away(self) -> None:
        """Krita has been in the background a while: curl up and nap,
        quietly. Coming back doesn't wake it; the next thing you do does."""
        if not self.enabled or self.asleep or self.krita_active():
            return
        LOG.info("helper naps: Krita in the background (flight=%s moves=%s)",
                 self._flight is not None, sorted(self._moves))
        cut = self._drop_tip_in_flight()
        if cut is not None:
            self._pending = ("tip", cut)        # said when you're back
        self._end_tour_now()
        self._later = None
        self._moves.clear()
        self._talk_until = 0.0
        self._bubble_until = 0.0
        self._bubble_text = ""
        self.bubble.hide()
        self.zap.stop()
        if self.visiting or self._flight is not None or \
                (self.canvas_mode and not self.at_home):
            self._flight = None
            self.visiting = False
            self._go_home(fly=False)
        self._fall_asleep()

    def _fall_asleep(self) -> None:
        if self.canvas_mode and self.at_home and self._flight is None:
            # she sleeps on her spot, wherever she was left: clear of the
            # canvas's scrollbars and status bar
            self.pos_f = self.home_point()
            self._place()
        self.asleep = True
        self._nap = self._rng.choice(self.NAPS)
        self._last_stir = self._clock()
        self.update()
        if self.dreaming() and not self._frame.isActive():
            self._frame.setInterval(IDLE_FRAME_MS)
            self._frame.start()

    def eventFilter(self, obj, event):
        try:
            if not _alive(self._docker):
                self.dispose()
                return False
            et = event.type()
            if obj is self._docker:
                if et in (QEvent.Hide, QEvent.Show, QEvent.ParentChange):
                    self.layout_changed()
                elif et in (QEvent.Move, QEvent.Resize) and self.canvas_mode:
                    self.layout_changed()
            elif et == QEvent.Resize or (et == QEvent.Move and obj is not self._host):
                if obj is self._host and (self.visiting or self._bubble_text):
                    self._break_off()      # what it points at has moved
                self.layout_changed()
        except Exception:  # pragma: no cover - observing must never break Krita
            pass
        return False

    def dispose(self) -> None:
        """The docker is going away: take the sprite with it (in canvas
        mode it lives in the main window, which outlives the docker)."""
        self._stop_holding()
        # Closed while it is being dragged: hiding the hit pad below would
        # ask for it to be set down, in a panel that is gone by then.
        self._drag_from = None
        for t in (self._frame, self._fidget, self._doze, self._bubble_timer,
                  self._retry, self._relayout, self._idle_timer, self._unfade_timer,
                  self._welcome, self._wander, self._antic_timer, self._chat,
                  self._gaze_timer, self._away):
            try:
                t.stop()
            except Exception:  # pragma: no cover
                pass
        if self._app is not None:
            try:
                self._app.applicationStateChanged.disconnect(self._app_state_changed)
            except Exception:  # pragma: no cover - already gone
                pass
            self._app = None
        for obj in self._watched:
            if _alive(obj):
                try:
                    obj.removeEventFilter(self)
                except Exception:  # pragma: no cover
                    pass
        self._watched = []
        for w in (self.bubble, self.zap, self.hit, self):
            if _alive(w):
                w.hide()
                w.deleteLater()
        # Let go of the panel. PyQt5 5.15.13 doesn't free a removed helper
        # that is still linked with it, and the whole panel stayed in memory.
        self.hit._owner = None
        self._docker = self._content = self._host = None

    def _canvas_rect(self) -> QRect:
        central = self._host.centralWidget()
        return QRect(central.mapTo(self._host, QPoint(0, 0)), central.size())

    def _docker_rect(self) -> QRect:
        d = self._docker
        return QRect(d.mapTo(self._host, QPoint(0, 0)), d.size())

    def _docker_on_right(self) -> bool:
        return self._docker_rect().center().x() > self._canvas_rect().center().x()

    def _rest_wh(self):
        """Its size once settled. On the canvas that is full size, even while
        it is still growing back from a panel visit: a spot worked out for
        the small size left it hanging over the scrollbars once it grew."""
        if self.canvas_mode and not self._touring:
            s = self.canvas_scale()
            return int(round(self.BASE_W * s)), int(round(self.BASE_H * s))
        return self.W, self.H

    def home_point(self) -> QPointF:
        """The canvas corner nearest the docker, low down and clear of the
        canvas's scrollbars."""
        cr = self._canvas_rect()
        w, h = self._rest_wh()
        if self._home_frac is not None:
            return self._clamp_to_canvas(QPointF(cr.left() + self._home_frac[0] * cr.width(),
                                                 cr.top() + self._home_frac[1] * cr.height()))
        inset = self.HOME_INSET
        if self._docker_on_right():
            x = cr.right() - inset - w / 2
        else:
            x = cr.left() + inset + w / 2
        y = cr.bottom() - inset - h / 2
        return QPointF(x, y)

    def _clamp_to_window(self, pt: QPointF) -> QPointF:
        """Anywhere over the canvas or the docker (while it is carried)."""
        r = self._canvas_rect().united(self._docker_rect())
        x = max(r.left() + self.W / 2, min(pt.x(), r.right() - self.W / 2))
        y = max(r.top() + self.H / 2, min(pt.y(), r.bottom() - self.H / 2))
        return QPointF(x, y)

    def _clamp_to_canvas(self, pt: QPointF) -> QPointF:
        # clear of the canvas's scrollbars (right and bottom), with room
        # under her paws
        # (the top: clear of the document tabs, a little room over her ears)
        cr = self._canvas_rect().adjusted(8, self.TOP_INSET, -self.HOME_INSET, -self.HOME_INSET)
        w, h = self._rest_wh()
        x = max(cr.left() + w / 2, min(pt.x(), cr.right() - w / 2))
        y = max(cr.top() + h / 2, min(pt.y(), cr.bottom() - h / 2))
        return QPointF(x, y)

    def _to_parent(self, p_content: QPoint) -> QPoint:
        if self.canvas_mode:
            return self._content.mapTo(self._host, p_content)
        return p_content

    # -- public API (the docker calls these) ---------------------------------
    def start(self) -> None:
        """Called once the docker's layout exists."""
        if not self.enabled or not _alive(self._docker):
            return
        self.reperch(first=True)
        if "welcome" not in self._seen:
            self._welcome.start(2500)
        self._schedule_fidget()
        self._schedule_wander()
        self._schedule_antic()
        self._schedule_chat()
        self._gaze_timer.start()
        self._doze.start(int(DOZE_AFTER_S * 1000))
        self._wake_frame()

    def set_enabled(self, on: bool) -> None:
        on = bool(on)
        if on == self.enabled:
            return
        self.enabled = on
        self._save()
        if on:
            self.perch = None
            self.at_home = False
            # Strokes made while it was off must not leave it faded.
            self.alpha, self._fade, self.drawing = 1.0, None, False
            self.start()
        else:
            for t in (self._frame, self._fidget, self._doze, self._unfade_timer,
                      self._wander, self._welcome, self._retry, self._bubble_timer,
                      self._idle_timer, self._antic_timer, self._chat,
                      self._gaze_timer, self._away):
                t.stop()
            self._drop_tip_in_flight()
            self._end_tour_now()
            self._pending = None
            self._flight = None
            self.visiting = False
            self._bubble_text = ""
            self.bubble.hide()
            self.zap.stop()
            self.hit.hide()
            self._later = None
            self.hide()

    def layout_changed(self) -> None:
        """The panel or window resized, moved, scrolled or changed."""
        if self.enabled:
            self._relayout.start()

    TIP_CHAINS = {"sphere": ("sphere", "nudge"), "recent": ("recent",),
                  "undo": ("undo",), "before": ("before",),
                  "slider": ("typing", "brush"), "settings": ("quality",)}

    def note(self, event: str, detail: str = "") -> None:
        """A docker event: 'preset', 'lamp', 'target', 'eyedropper',
        'sphere', 'recent', 'undo'. Observation only."""
        if not self.enabled:
            return
        now = self._clock()
        self._last_activity = now
        self._you_did_something()
        if self._idle_timer.isActive():
            self._idle_timer.start(int(IDEA_IDLE_S * 1000))
        if self.asleep:
            self._wake()
        if event == "preset":
            self._play("happy", 0.9)
            self._play("hop", 0.5)
            self._glance_at_presets()
            self.tip("preset")
        elif event == "lamp":
            self._glance_at(getattr(self._docker, "light_type_row", None))
            self.tip("lamp")
        elif event == "target":
            self._play("brighten", 0.6)
            self.tip("target")
        elif event == "eyedropper":
            self.tip("eyedropper")
        elif event in self.TIP_CHAINS:
            # The first of its tips not seen yet (a second sphere click
            # teaches nudging; slider work leads to typing, then the brush).
            key = next((k for k in self.TIP_CHAINS[event] if k not in self._seen), None)
            if key is not None:
                self.tip(key)
        self._wake_frame()

    def note_canvas(self, pressed: bool) -> None:
        """A press or release on Krita's canvas."""
        self._last_canvas = self._clock()
        self.drawing = bool(pressed)
        if pressed:
            self._you_did_something()
            cut_short = self._drop_tip_in_flight()
            # Out of the way at once: fade, close the bubble, stop moving.
            self._moves.clear()
            self._pending = None
            self._talk_until = 0.0
            self._bubble_until = 0.0
            self._later = None
            self._bubble_text = ""
            self._unfade_timer.stop()
            self.bubble.hide()
            self.zap.stop()
            self.hit.hide()
            self._rubbing_edge = False
            self._end_tour_now()
            if self.visiting or self._flight is not None or \
                    (self.canvas_mode and not self.at_home):
                # Back to its corner: an outing cut short must not leave
                # it stranded (wandering only starts from home).
                self._flight = None
                self.visiting = False
                self._go_home(fly=False)
            if cut_short is not None:
                self._pending = ("tip", cut_short)     # said later instead
                self._retry.start(5000)
            self._fade_to(self.FADED, self.FADE_S)
        else:
            self._unfade_timer.start(int(CANVAS_QUIET_S * 1000))

    def _come_back(self) -> None:
        if self.drawing or not self.enabled:
            return
        if self._clock() - self._last_canvas < CANVAS_QUIET_S:
            self._unfade_timer.start(500)
            return
        self._fade_to(1.0, self.UNFADE_S)

    def pointer_in(self, inside: bool) -> None:
        """The pointer entered or left the panel."""
        if not self.enabled:
            return
        if inside:
            if self._touring:
                self._leave_panel()            # the user wants the panel back
            if self.drawing and QApplication.mouseButtons() == Qt.NoButton:
                # The canvas release went elsewhere (Alt+Tab, a popup's
                # grab): no stroke is on, so stop treating it as one.
                self.note_canvas(False)
            self._you_did_something()
            if self.asleep:
                self._last_activity = self._clock()
                self._wake()
            self._idle_timer.start(int(IDEA_IDLE_S * 1000))
        else:
            self._idle_timer.stop()

    def note_pointer_idle(self) -> None:
        """The pointer has rested in the docker for a while without clicks:
        a good moment for an idea, now and then."""
        now = self._clock()
        if now - self._last_idea >= IDEA_GAP_S and \
                now - self._last_activity >= IDEA_IDLE_S - 1.0:   # timers fire a little early
            self._unasked()
            self.idea()

    def tip(self, key: str, force: bool = False) -> bool:
        """Say tip ``key`` once, ever. Returns True when shown now."""
        if key in self._seen and not force:
            return False
        if not self._can_speak(force):
            self._pending = ("tip", key)
            self._retry.start(5000)
            return False
        target = None if key == "welcome" else self._tip_target(key)
        text = TIPS[key].replace("{name}", self.skin.name)
        # "I have something": a flash and a chime first, then it flies (on
        # the canvas) or zaps straight away (in the panel), then speaks.
        self._attention("chime")
        self._seen.add(key)                    # no repeat while it's on its way
        self._tip_key = key
        if target is None or not _alive(target):
            self._then(self.ATTENTION_S, lambda: self._say(text, TIP_SHOW_S, hold=True))
        elif self.canvas_mode:
            self.visiting = True
            self._then(self.ATTENTION_S, lambda: self._visit(target, text))
        else:
            self._then(self.ATTENTION_S, lambda: self._zap_and_say(target, text))
        return True

    def _drop_tip_in_flight(self) -> Optional[str]:
        """Forget a tip that never reached its bubble, so it can come
        again. Returns its key."""
        key, self._tip_key = self._tip_key, None
        if key is not None:
            self._seen.discard(key)
        return key

    def _attention(self, sound: str) -> None:
        # A new remark replaces whatever it was saying (a pet's "Hehe!"
        # waiting out a hop must not pop up at the tip's spot).
        self._drop_tip_in_flight()
        self._end_tour_now()
        self.hide_bubble()
        self.zap.stop()
        self._talk_until = 0.0
        self._last_spoke = self._clock()       # it has the floor from now
        self._play("alert", self.ATTENTION_S + 0.2)
        self._play("brighten", self.ATTENTION_S + 0.3)
        self._play("hop", 0.4)
        self._sound(sound)

    def _then(self, seconds: float, fn) -> None:
        """Run ``fn`` after ``seconds`` of the sprite's own clock (driven by
        the frame timer, so tests can step it)."""
        self._later = (self._clock() + seconds, fn)
        self._wake_frame()

    def _zap_and_say(self, target: QWidget, text: str) -> None:
        if not _alive(target):
            self._say(text, TIP_SHOW_S, hold=True)
            return
        self._glance_at(target)
        try:
            rect = _rect_in(target, self._content)
            rect = QRect(self._to_parent(rect.topLeft()), rect.size())
            # From the tips of its antennae.
            src = QPointF(self.pos_f.x(), self.pos_f.y() + (self.BODY_DY - 18) * self.S)
            self.zap.strike(src, rect, self.light_color(), hold=True)
            self.zap.raise_()
            self.raise_()
            self._sound("zap")
        except Exception:  # pragma: no cover - the words matter more than the zap
            pass
        self._then(Zap.STRIKE_S, lambda: self._say(text, TIP_SHOW_S, hold=True))

    def next_tip(self) -> None:
        for key in TIP_ORDER:
            if key not in self._seen:
                self.tip(key, force=True)
                return
        self.tip(self._rng.choice(TIP_ORDER), force=True)

    def idea(self, force: bool = False) -> bool:
        if not self._can_speak(force):
            return False
        if not self._idea_bag:
            self._idea_bag = list(IDEAS)
            self._rng.shuffle(self._idea_bag)
        self._last_idea = self._clock()
        text = self._idea_bag.pop()
        self._attention("idea")
        self._then(self.ATTENTION_S, lambda: self._say(text, TIP_SHOW_S, hold=True))
        return True

    # -- speaking -------------------------------------------------------------
    def _can_speak(self, force: bool = False) -> bool:
        if not self.enabled or not self.isVisible() or self.drawing \
                or not self.krita_active():
            return False
        if self._drag_from is not None:
            return False                # being carried: don't fly out of the hand
        if not force and not self.canvas_mode and \
                not self._visible_rect_content().contains(self.pos_f.toPoint()):
            return False                # scrolled away: nobody would see it
        now = self._clock()
        if now - self._last_canvas < CANVAS_QUIET_S:
            return False
        if not force and now - self._last_spoke < SPEAK_GAP_S:
            return False
        return True

    def _retry_pending(self) -> None:
        pending, self._pending = self._pending, None
        if pending and pending[0] == "tip":
            self.tip(pending[1])

    def _say(self, text: str, seconds: float, hold: bool = False) -> None:
        """Speak ``text`` for ``seconds``; ``hold``: until the next click
        anywhere (at most ``TIP_HOLD_S``), the zap staying lit with it."""
        self._stop_holding()
        if hold:
            self._holding = True
            self.zap.held = True
            seconds_shown = seconds
            seconds = TIP_HOLD_S
            app = QApplication.instance()
            if app is not None:
                app.installEventFilter(self._click_watch)
        else:
            seconds_shown = seconds
        if self._tip_key is not None:
            self._tip_key = None               # the tip is out: now it counts
            self._save()
        now = self._clock()
        self._last_spoke = now
        self._last_stir = max(self._last_stir, now + seconds_shown)
        self._talk_len = min(1.6, 0.05 * len(text))
        self._talk_until = 0.0
        self._bubble_until = now + seconds
        self._bubble_text = text
        if not self.moving():
            self._show_bubble(text, pop=True)
            self._talk_until = now + self._talk_len
        self._bubble_timer.start(int(seconds * 1000))
        self._wake_frame()

    BUBBLE_GAP = 5          # px between the bubble's tail and the helper

    def _show_bubble(self, text: str, pop: bool = False) -> None:
        anchor = QPoint(int(self.pos_f.x()), int(self.pos_f.y()))
        # just clear of its ears or antennae (or its feet, when it shows below)
        above = int(-(self.BODY_DY + self.skin.top) * self.S) + self.BUBBLE_GAP
        below = int((self.BODY_DY + self.skin.bottom) * self.S) + self.BUBBLE_GAP
        self.bubble.show_text(text, anchor, self.light_color(), self._visible_rect(),
                              gap=above, gap_below=below, pop=pop)

    def _bubble_done(self) -> None:
        left = self._bubble_until - self._clock()
        if self._bubble_text and left > 0:
            # The timer fired early (or the words were said again): wait out
            # the rest, or the bubble would stay up and Lumen stay parked.
            self._bubble_timer.start(int(left * 1000) + 30)
            return
        if left <= 0:
            self._stop_holding()
            self.bubble.hide()
            self._bubble_text = ""
            self.zap.stop()
            if self.visiting:
                self.visiting = False
                self._go_home(fly=True)

    def hide_bubble(self) -> None:
        self._stop_holding()
        self.zap.stop()          # the beam goes with its words, never left lit alone
        self.bubble.hide()
        self._bubble_until = 0.0
        self._bubble_text = ""

    def _stop_holding(self) -> None:
        if self._holding:
            self._holding = False
            app = QApplication.instance()
            if app is not None:
                app.removeEventFilter(self._click_watch)

    def _clicked_while_holding(self) -> None:
        """A click anywhere: the held tip has been read. Let the click land
        first (one click reaches several widgets: act once)."""
        if self._holding:
            self._stop_holding()
            QTimer.singleShot(0, self._tip_read)

    def _tip_read(self) -> None:
        if not _alive(self):
            return
        if not self._bubble_text:
            self.zap.stop()
            return
        self._bubble_until = self._clock()
        self._bubble_timer.stop()
        self._bubble_done()

    # -- flying to a control and back ---------------------------------------
    def _tip_target(self, key: str) -> Optional[QWidget]:
        d = self._docker
        if key == "preset":
            cols = getattr(d, "_preset_cols", None) or ()
            return cols[-1] if cols else None
        return {
            "sphere": getattr(d, "_sphere", None),
            "lamp": getattr(d, "light_type_row", None),
            "target": getattr(d, "_target_dots", {}).get("base"),
            "eyedropper": getattr(d, "_eyedropper_btn", None),
            "before": getattr(d, "_sw_prev", None),
            "recent": getattr(d, "_recent", None),
            "undo": getattr(d, "_undo_btn", None),
            "typing": getattr(d, "hue_row", None),
            "nudge": getattr(d, "_sphere", None),
            "quality": getattr(d, "_gear_btn", None),
            "brush": getattr(d, "_gear_btn", None),
        }.get(key)

    def visit_point(self, target: QWidget) -> QPointF:
        """Where to hover to talk about ``target``: the free spot in the
        panel nearest it, or else just outside the panel's canvas-side
        edge, level with it."""
        tr = _rect_in(target, self._content)
        # Out on the canvas it is too big for the panel's gaps: it hovers
        # just outside the panel, level with the control, and zaps across.
        self.perch = None
        dr = self._docker_rect()
        y = self._to_parent(tr.center()).y()
        y = max(dr.top() + self.H / 2, min(y, dr.bottom() - self.H / 2))
        if self._docker_on_right():
            x = dr.left() - self.W / 2 - 6
        else:
            x = dr.right() + self.W / 2 + 6
        if not self.skin.flies:
            # On the ground by the panel's edge; the zap reaches up.
            y = self._clamp_to_canvas(QPointF(x, self._canvas_rect().bottom())).y()
        return QPointF(x, y)

    def _visit(self, target: QWidget, text: str) -> None:
        try:
            point = self.visit_point(target)
        except Exception:  # pragma: no cover - fall back to talking at home
            self._say(text, TIP_SHOW_S, hold=True)
            return
        self.visiting = True
        self.at_home = False
        self._fly_to(point, then=lambda: self._arrive_and_say(target, text))

    def _arrive_and_say(self, target: QWidget, text: str) -> None:
        if not self.visiting:
            return
        self._zap_and_say(target, text)

    def _go_home(self, fly: bool, seconds: float = FLIGHT_S) -> None:
        if not self.canvas_mode:
            self.reperch()
            return
        self.perch = None
        self.at_home = True
        point = self.home_point()
        if fly:
            self._fly_to(point, then=self._rub, seconds=seconds)
        else:
            self.pos_f = point
            self._place()

    # -- where things are -----------------------------------------------------
    def _visible_rect_content(self) -> QRect:
        """The part of the panel content that is on screen."""
        scroll = self._content.parent()
        while scroll is not None and not isinstance(scroll, QScrollArea):
            scroll = scroll.parent()
        if scroll is None:
            return self._content.rect()
        vp = scroll.viewport()
        # The viewport is the content's parent, so map *from* it.
        top_left = self._content.mapFrom(vp, QPoint(0, 0))
        return QRect(top_left, vp.size()).intersected(self._content.rect())

    def _visible_rect(self) -> QRect:
        """Where a bubble may go, in the sprite's parent's coordinates."""
        if self.canvas_mode:
            return self._host.rect()
        return self._visible_rect_content()

    def _break_off(self) -> None:
        """Stop an outing or a remark where it is (the panel is hidden, the
        window resized). A tip it hadn't said yet comes again later."""
        unsaid = self._drop_tip_in_flight()
        self._later = None
        self._flight = None
        self._rubbing_edge = False
        self.visiting = False
        self._end_tour_now()
        self.hide_bubble()
        if unsaid is not None:
            self._pending = ("tip", unsaid)
            self._retry.start(5000)

    def reperch(self, first: bool = False) -> None:
        """Re-check where it lives; stay, move or hide."""
        if not self.enabled or not _alive(self._docker):
            return
        if self._drag_from is not None:
            # Mid-carry (lifting it out of the panel itself makes the panel
            # relayout): moving its widgets now would take the mouse from
            # the hit pad and strand the drag. Look again once it's let go.
            self._relayout.start()
            return
        self._attach()
        docker_shown = self._docker.isVisible() or not self.canvas_mode
        if not docker_shown:
            self._break_off()
            self.hide()
            self.hit.hide()
            return
        if self.canvas_mode:
            if self._touring:
                return                 # its own way out takes it home
            if not self.visiting:
                self.at_home = True
                self.perch = None
                point = self.home_point()
                fly = not first and self.isVisible() and \
                    (point - self.pos_f).manhattanLength() > 2
                if fly and self._heading_to(point):
                    pass                       # already on its way there
                elif fly:
                    self._fly_to(point)
                else:
                    self._flight = None        # an old path is in the old parent's coordinates
                    self.pos_f = point
                    self._place()
            self._show_all()
            return
        try:
            spots = find_perches(self._docker, self._content, self.size())
        except RuntimeError:
            if _alive(self) and _alive(self._content):
                raise
            return                      # the panel was deleted while it looked
        vis = self._visible_rect_content()
        on_screen = [p for p in spots if vis.contains(p.centre)]
        choices = on_screen or spots
        if not choices:
            self.perch = None
            self.hide()
            self.hit.hide()
            self.bubble.hide()
            return
        if self.perch is not None:
            for p in choices:
                if p.name == self.perch.name:
                    self._land(p, fly=not first and self.isVisible())
                    return
        self._land(self._prefer(choices), fly=not first and self.isVisible())

    @staticmethod
    def _prefer(choices: List[Perch]) -> Perch:
        order = ("lamps_right", "presets_right", "presets_left", "lamps_left", "foot")
        rank = {n: i for i, n in enumerate(order)}
        return min(choices, key=lambda p: rank.get(p.name, 99))

    def _land(self, perch: Perch, fly: bool) -> None:
        """Panel mode: settle on a perch."""
        self.perch = perch
        target = QPointF(perch.centre)
        if fly and self._heading_to(target):
            pass                    # already on its way: a relayout mustn't restart the trip
        elif fly and (target - self.pos_f).manhattanLength() > 2:
            self._fly_to(target, then=self._rub)
        else:
            self.pos_f = target
            self._flight = None
            self._place()
        self._show_all()

    def _heading_to(self, point: QPointF) -> bool:
        return self._flight is not None and \
            (self._flight[1] - point).manhattanLength() <= 2

    def _show_all(self) -> None:
        self.show()
        self.raise_()
        self.bubble.raise_()
        self._sync_hit()

    def _fly_to(self, point: QPointF, then=None, seconds: float = FLIGHT_S,
                arc: float = 26.0, pounce: bool = False,
                crouch: float = CROUCH_S, dash: bool = False) -> None:
        self._walking = False
        self._trot = False
        self._leap_due = None
        delay = 0.0
        if not self.skin.flies:
            # A walker walks along level ground (trots if it is far), and
            # pounces when it has to go up or down: a crouch with its eyes
            # on the spot first, then the leap.
            if point.x() != self.pos_f.x():
                self._facing = 1.0 if point.x() > self.pos_f.x() else -1.0
            # a new trip ends whatever she was doing where she sat
            for name in ("bow", "yawn", "groom", "chest", "knead", "flop", "touch"):
                self._moves.pop(name, None)
            if not pounce and abs(point.y() - self.pos_f.y()) < 24 * self.S:
                arc = 0.0
                self._walking = True
                # paced by her legs, not the clock: a steady step cadence,
                # so her feet keep up with the ground
                far = math.hypot(point.x() - self.pos_f.x(),
                                 point.y() - self.pos_f.y()) / max(0.01, self.S)
                self._trot = far > TROT_FROM or dash
                cycle = getattr(self.skin, "step_cycle", lambda _t: 10.0)(self._trot)
                if dash:
                    hz = DASH_HZ           # zoomies: flat out
                elif self._trot:
                    hz = min(TROT_HZ[1], max(TROT_HZ[0], far / cycle / TROT_S))
                else:
                    hz = WALK_HZ
                seconds = max(0.25 if dash else 0.5, far / (cycle * hz))
            else:
                arc = max(arc, 34.0)
                delay = crouch
                if delay > 0.0:
                    self._play("crouch", delay)
                    self._leap_due = self._clock() + delay if delay >= 0.3 else None
        if self._flight is not None:
            self._restarts += 1
            if self._restarts in (3, 10, 50) or self._restarts % 200 == 0:
                LOG.info("helper trip restarted mid-way %d times (canvas=%s, to %d,%d)",
                         self._restarts, self.canvas_mode, point.x(), point.y())
        else:
            self._restarts = 0
        self._flight = (QPointF(self.pos_f), QPointF(point), self._clock() + delay, seconds, then)
        self._arc = arc
        self._last_stir = max(self._last_stir, self._clock() + delay + seconds)
        self.hit.hide()
        self._wake_frame()

    def _place(self) -> None:
        self.move(int(self.pos_f.x() - self.W / 2), int(self.pos_f.y() - self.H / 2))
        self._sync_hit()
        if self.bubble.isVisible():
            self._show_bubble(self.bubble._text)

    def _sync_hit(self) -> None:
        """The hit pad sits on the body while it rests and is visible."""
        if self._lifted is not None:
            return          # carried out of the panel: the pad keeps the mouse where it is
        resting = (self._flight is None and self.isVisible()
                   and self.alpha > 0.5 and not self.drawing and not self._touring)
        if resting:
            self.hit.move(self._hit_at())
            self.hit.show()
            self.hit.raise_()
        else:
            self.hit.hide()

    def _hit_at(self) -> QPoint:
        """Where the hit pad goes: over the skin's body, as drawn."""
        x0, y0 = self.skin.hit[0], self.skin.hit[1]
        return QPoint(int(round(self.pos_f.x() + x0 * self.S)),
                      int(round(self.pos_f.y() + (self.BODY_DY + y0) * self.S)))

    def hop_somewhere(self) -> None:
        if self.canvas_mode:
            # Out on the canvas: a little loop, then home again.
            self._play("hop", 0.6)
            self._play("flap", 0.9)
            return
        spots = [p for p in find_perches(self._docker, self._content, self.size())
                 if self._visible_rect_content().contains(p.centre)
                 and (self.perch is None or p.name != self.perch.name)]
        if spots:
            self._land(self._rng.choice(spots), fly=True)

    # -- glances ----------------------------------------------------------------
    def _glance_at(self, widget: Optional[QWidget]) -> None:
        if widget is None or not _alive(widget):
            return
        try:
            c = self._to_parent(_rect_in(widget, self._content).center())
        except Exception:  # pragma: no cover
            return
        d = QPointF(c) - self.pos_f
        n = math.hypot(d.x(), d.y()) or 1.0
        self._look = QPointF(d.x() / n, d.y() / n)
        self._play("look", 2.2)

    def _glance_at_presets(self) -> None:
        cols = getattr(self._docker, "_preset_cols", None) or ()
        if cols:
            near = min(cols, key=lambda c: abs(
                self._to_parent(_rect_in(c, self._content).center()).x() - self.pos_f.x()))
            self._glance_at(near)

    # -- animation --------------------------------------------------------------
    def _play(self, name: str, dur: float, strength: float = 1.0) -> None:
        if self.drawing:
            return
        self._moves[name] = (self._clock(), dur, strength)
        self._last_stir = max(self._last_stir, self._clock() + dur)
        self._wake_frame()

    def _env(self, name: str) -> float:
        m = self._moves.get(name)
        if m is None:
            return 0.0
        t0, dur, strength = m
        t = (self._clock() - t0) / dur
        if name == "blink":
            return _blink_shape(t) * strength
        return _envelope(t) * strength

    def _fade_to(self, value: float, seconds: float) -> None:
        if not self.enabled or not self.isVisible():
            # Nothing would run the fade, and it would play when shown again.
            self.alpha, self._fade = float(value), None
            return
        self._fade = (self.alpha, float(value), self._clock(), seconds)
        if not self._frame.isActive():
            self._frame.start()

    def _wake_frame(self) -> None:
        if self.enabled and self.isVisible() and not self.drawing:
            self._frame.setInterval(FRAME_MS)
            if not self._frame.isActive():
                self._frame.start()

    def moving(self) -> bool:
        """Hopping, flying, rubbing or flashing: the bubble waits."""
        if self._flight is not None or (self._drag_from is not None and self._dragged):
            return True
        return any(self._env(n) > 0.02 for n in ("hop", "rub", "alert"))

    def hovering(self) -> bool:
        """On the canvas it bobs gently while awake (the 'alive' motion),
        for a while after anything happens; then it rests still."""
        return (self.canvas_mode and self.enabled and not self.drawing
                and not self.asleep and self.alpha > 0.5 and self.isVisible()
                and self._clock() - self._last_stir < HOVER_AFTER_S)

    def _bob_amount(self) -> float:
        """1 while bobbing, easing to 0 over its last two seconds."""
        if not self.hovering():
            return 0.0
        return max(0.0, min(1.0, (HOVER_AFTER_S - (self._clock() - self._last_stir)) / 2.0))

    def dreaming(self) -> bool:
        """Asleep on the canvas: it breathes and z's drift up, slowly."""
        return (self.canvas_mode and self.enabled and self.asleep and not self.drawing
                and self.alpha > 0.5 and self.isVisible()
                and self._clock() - self._last_stir < DREAM_AFTER_S)

    def animating(self) -> bool:
        return bool(self._moves or self._flight or self._fade or self._later
                    or self._carry_mood is not None
                    or self._carried > 0.01 or abs(self._swing) > 0.02
                    or self._clock() < self._talk_until
                    or self.bubble.animating()
                    or (self.zap.isVisible() and not self.zap.done()))

    def _tick(self) -> None:
        if not _alive(self._docker):
            self.dispose()
            return
        now = self._clock()
        for name, (t0, dur, _s) in list(self._moves.items()):
            if now - t0 >= dur:
                del self._moves[name]
        if self._later is not None and now >= self._later[0]:
            fn = self._later[1]
            self._later = None
            fn()
        if self._dragged and self._drag_from is not None:
            self._check_carry_mood()
        if self._bubble_text and now > self._bubble_until + 1.0 \
                and not self._bubble_timer.isActive():
            self._bubble_done()                # never left stuck
        # The bubble hides while it moves and pops back once it is steady.
        if self._bubble_text and now < self._bubble_until:
            if self.moving():
                if self.bubble.isVisible():
                    self.bubble.hide()
                if self.zap.isVisible() and self.zap.done():
                    self.zap.stop()        # it started from where it stood
            elif not self.bubble.isVisible():
                self._show_bubble(self._bubble_text, pop=True)
                if self._talk_until < now and getattr(self, "_talk_len", 0.0):
                    self._talk_until = now + self._talk_len
                    self._talk_len = 0.0
                self.bubble._t0 = now - (self.bubble.POP_S - BUBBLE_BACK_S) \
                    - len(self._bubble_text) / self.bubble.TYPE_CPS
        if self.bubble.isVisible() and self.bubble.animating():
            self.bubble.update()
        if self.zap.isVisible():
            if not self.zap.done():
                self.zap.update()
            elif not self.zap.held:
                self.zap.hide()
            elif not getattr(self.zap, "_settled_drawn", False):
                self.zap._settled_drawn = True       # one repaint: the steady glow
                self.zap.update()
        if self._fade is not None:
            a0, a1, t0, dur = self._fade
            t = min(1.0, (now - t0) / dur) if dur > 0 else 1.0
            self.alpha = a0 + (a1 - a0) * t
            if t >= 1.0:
                self._fade = None
                self._sync_hit()
        if self._scale_anim is not None:
            s0, s1, t0, dur = self._scale_anim
            t = min(1.0, (now - t0) / dur) if dur > 0 else 1.0
            self._set_scale(s0 + (s1 - s0) * t * t * (3 - 2 * t))
            if t >= 1.0:
                self._scale_anim = None
            if self._flight is None:
                self._place()
        if self._flight is not None:
            start, end, t0, dur, then = self._flight
            t = max(0.0, min(1.0, (now - t0) / dur))
            if self._leap_due is not None and now >= self._leap_due:
                self._leap_due = None
                self._sound("mrrp")
            e = t * t * (3 - 2 * t)
            arc = -self._arc * math.sin(math.pi * t)
            self.pos_f = QPointF(start.x() + (end.x() - start.x()) * e,
                                 start.y() + (end.y() - start.y()) * e + arc)
            if t >= 1.0:
                self._flight = None
                self.pos_f = end
                if not self.skin.flies and not self._walking:
                    self._play("touch", 0.42)    # front paws first, then she settles
                else:
                    self._play("land", 0.32)
                    self._play("hop", 0.4, 0.3)  # and a little settling bounce
                if not self.skin.flies:
                    self._play("swish", 1.2)     # a tail flick to settle
            self._place()
            if t >= 1.0 and then is not None:
                then()
        held = 1.0 if (self._dragged and self._drag_from is not None) else 0.0
        self._carried += (held - self._carried) * 0.22
        if abs(held - self._carried) < 0.01:
            self._carried = held
        self._swing *= 0.82 if held else 0.7      # swings settle like a pendulum
        if abs(self._swing) < 0.02:
            self._swing = 0.0
        self.update()
        busy = self.animating()
        if busy:
            self._frame.setInterval(FRAME_MS)
        elif self.hovering():
            self._frame.setInterval(IDLE_FRAME_MS)
        elif self.dreaming():
            self._frame.setInterval(DREAM_FRAME_MS)
        else:
            self._frame.stop()

    def _turn(self, p: QPainter, pose, now: float) -> None:
        """A cat turning (sideways to facing you, or round the other way)
        narrows and widens again, quickly, instead of snapping to the new
        view in one frame."""
        side_on = getattr(self.skin, "side_on", None)
        if side_on is None:
            return
        side = side_on(pose)
        view = (side, pose.facing if side else 0.0)
        if view != self._view:
            if self._view is not None:
                self._view_t = now
            self._view = view
        k = (now - self._view_t) / TURN_S
        if 0.0 <= k < 1.0:
            e = k * k * (3 - 2 * k)
            p.scale(TURN_NARROW + (1.0 - TURN_NARROW) * e, 1.0)

    def _rub(self) -> None:
        """Nuzzle the neighbouring control (or the panel's edge), like a cat."""
        if self.at_home or (self.perch is not None and self.perch.neighbour is not None):
            self._play("rub", 1.4)

    def _rub_side(self) -> int:
        if self.canvas_mode and (self.at_home or getattr(self, "_rubbing_edge", False)):
            return 1 if self._docker_on_right() else -1
        if self.perch is not None and self.perch.side:
            return self.perch.side
        return 1

    # -- antics, chatter and jokes --------------------------------------------
    ANTICS = ("spin", "dance", "sneeze", "stretch", "scan", "juggle", "faint")
    # a cat's own: the stretch (a play bow), a yawn, a wash, kneading, a flop
    CAT_ANTICS = ("stretch", "yawn", "groom", "knead", "flop", "stretch", "yawn",
                  "groom", "chest", "sneeze", "scan")   # (no dance: it rocks)
    CAT_TRICKS = (("Walk", "walk"), ("Jump", "jump"), ("Stretch", "stretch"), ("Yawn", "yawn"),
                  ("Wash", "groom"), ("Chest wash", "chest"), ("Knead", "knead"),
                  ("Flop over", "flop"))
    # Big ones cross the canvas or make a scene: canvas only, rarer, and only
    # once the canvas has been quiet a good while.
    STUNTS = ("bounce", "zoomies", "destruct")
    TRICKS = (("Spin", "spin"), ("Dance", "dance"), ("Sneeze", "sneeze"),
              ("Juggle", "juggle"), ("Faint", "faint"), ("Zoomies", "zoomies"),
              ("Bounce off the corners", "bounce"), ("Self-destruct", "destruct"))

    def _idle_and_free(self) -> bool:
        """Awake, seen, not busy with anything: free for a bit of fun."""
        return (self.enabled and self.isVisible() and not self.drawing
                and self.krita_active()
                and not self.asleep and self.alpha > 0.9 and self._flight is None
                and self._later is None and not self.visiting and not self._touring
                and not self._bubble_text and self._drag_from is None
                and not self._doing_a_trick())

    def _doing_a_trick(self) -> bool:
        """In the middle of a trick: nothing unasked cuts in (a wander walked
        her off mid-stretch, and the trick you picked seemed to do nothing)."""
        return any(m in self._moves for m in self.TRICK_MOVES)

    def _schedule_antic(self) -> None:
        self._antic_timer.start(int(self._rng.uniform(ANTIC_MIN_S, ANTIC_MAX_S) * 1000))

    def _on_antic(self) -> None:
        try:
            if self._idle_and_free():
                self._unasked()
                quiet = self._clock() - self._last_canvas >= CHAT_QUIET_S
                if self.canvas_mode and quiet and self._rng.random() < 0.25:
                    self.antic(self._rng.choice(("bounce", "bounce", "zoomies",
                                                 "zoomies", "destruct")))
                else:
                    self.antic()
        finally:
            self._schedule_antic()

    def antic(self, name: Optional[str] = None) -> str:
        """A little bit of silliness. Returns what it did."""
        cat = not self.skin.flies
        name = name or self._rng.choice(self.CAT_ANTICS if cat else self.ANTICS)
        LOG.info("trick %s (canvas=%s asleep=%s drawing=%s flight=%s later=%s touring=%s "
                 "alpha=%.2f visible=%s)", name, self.canvas_mode, self.asleep, self.drawing,
                 self._flight is not None, self._later is not None, self._touring,
                 self.alpha, self.isVisible())
        if self.asleep:
            # asked for a trick while napping: she wakes up first (it played
            # on top of her nap: a faint with her eyes shut, still curled up)
            self._last_activity = self._clock()
            self._wake(stretch=False)
        if self._touring and self.canvas_mode:
            # picked while it was off in the panel touching a control: the
            # visit is over. Home first, full size again on the way, then
            # the trick. (Started there, the trick dropped the visit's way
            # out, and it stayed small.)
            self._touring = False
            self._later = None
            self._scale_anim = (self.S, self.canvas_scale(), self._clock(),
                                WANDER_FLIGHT_S * 0.8)
            self.perch = None
            self.at_home = True
            self._fly_to(self.home_point(), then=lambda: self.antic(name),
                         seconds=WANDER_FLIGHT_S)
            return name
        if self._flight is not None and not self._walking:
            # mid-leap: she lands first, then does it (stopped, she hung in the air)
            start, end, t0, dur, _then = self._flight
            self._flight = (start, end, t0, dur, lambda: self.antic(name))
            self._later = None
            return name
        # a new trick takes over from whatever she was doing: a walk's next
        # step, or the last trick's follow-up, used the same slot and cut it
        # off (a countdown that stopped at "2...", and she walked on)
        self._later = None
        if self._flight is not None:
            self._flight = None            # walking: she stops where she is
            self._walking = self._trot = False
            self._place()
        for move in self.TRICK_MOVES:
            self._moves.pop(move, None)     # and no two tricks drawn at once
        if cat and name in ("stretch", "yawn", "groom", "chest", "knead", "flop"):
            self._cat_move(name)
        elif cat and name == "walk":
            self._walk_about()
        elif cat and name == "jump":
            self._jump()
        elif name == "spin":
            self._play("spin", 0.9)
            self._play("hop", 0.7)
            self._play("happy", 1.0)
        elif name == "dance":
            self._play("dance", 2.2)
            self._play("happy", 2.2)
            self._sound("chatter")
        elif name == "sneeze":
            self._play("sneeze", 1.0)
            self._then(0.55, lambda: self._sound("achoo"))
        elif name == "stretch":
            self._play("stretch", 1.5)
            self._play("blink", 0.5)
        elif name == "juggle":
            self._play("juggle", 3.2)
            self._play("happy", 3.2)
            self._sound("pet")
        elif name == "faint":
            self._play("faint", 2.8)
            self._then(0.7, lambda: self._sound("doze"))
        elif name == "zoomies" and self.canvas_mode:
            self._zoomies()
        elif name == "bounce" and self.canvas_mode:
            self._bounce()
        elif name == "destruct":
            self._self_destruct()
        else:
            self._play("scan", 1.8)
            name = "scan"
        return name

    CAT_MOVE_S = dict(bow=2.6, yawn=1.8, groom=3.2, chest=2.6, knead=2.4, flop=3.6)
    # what a trick plays, cleared when another trick starts
    TRICK_MOVES = ("spin", "dance", "sneeze", "stretch", "juggle", "faint", "destruct",
                   "scan", "bow", "yawn", "groom", "chest", "knead", "flop")
    # moves the skin draws (move name -> what the skin calls it), first wins
    CAT_ACTS = (("touch", "land"), ("crouch", "crouch"), ("flop", "flop"),
                ("bow", "bow"), ("yawn", "yawn"), ("groom", "groom"),
                ("chest", "chest"), ("knead", "knead"))

    def _purr(self, left: int = 3) -> None:
        """Purr through a knead: the purr is a short sound, so it repeats
        (only if nothing else is waiting on the follow-up slot)."""
        if "knead" not in self._moves and left < 3:
            return
        self._sound("purr")
        if left > 1 and self._later is None:
            self._then(0.56, lambda: self._purr(left - 1))

    def _cat_move(self, name: str) -> None:
        """A walker's own moves (drawn by the skin from the move's name)."""
        if name == "stretch":
            self._play("bow", self.CAT_MOVE_S["bow"])     # front down, tail up...
            self._then(0.85, lambda: self._sound("yawn"))   # ...and a yawn in it
        elif name == "yawn":
            self._play("yawn", self.CAT_MOVE_S["yawn"])
            self._then(0.15, lambda: self._sound("yawn"))
        elif name == "knead":
            self._play("knead", self.CAT_MOVE_S["knead"])
            self._purr()
        elif name == "flop":
            self._play("flop", self.CAT_MOVE_S["flop"])
            self._then(0.2, lambda: self._sound("mrrp"))
        else:
            self._play(name, self.CAT_MOVE_S[name])

    def _chain(self, points: List[QPointF], seconds, arc: float, each=None,
               dash: bool = False, crouch: float = 0.22) -> None:
        """Fly through ``points`` one after another, then home."""
        def leg(i):
            if i > 0 and each is not None:
                each(i - 1)
            if i >= len(points) or self.drawing:
                if i < len(points):
                    LOG.info("helper trip cut short at leg %d of %d: drawing", i, len(points))
                self._wander_home()
                return
            dur = seconds(points[i]) if callable(seconds) else seconds
            self._fly_to(points[i], then=lambda: leg(i + 1), seconds=dur, arc=arc,
                         pounce=arc >= 40.0, crouch=crouch,   # a pounce, even on level ground
                         dash=dash)
        self.at_home = False
        leg(0)

    def _walk_about(self) -> None:
        """A walker's stroll: out along the floor, a look round, then back
        (in the panel: off to another spot)."""
        if not self.canvas_mode:
            self.hop_somewhere()
            return
        home = self.home_point()
        side = -1 if self._docker_on_right() else 1
        out = self._clamp_to_canvas(home + QPointF(side * self._rng.uniform(90.0, 150.0)
                                                   * self.S, 0))
        self.at_home = False
        self._fly_to(out, then=lambda: (self._play("scan", 1.8),
                                        self._then(2.0, self._wander_home)),
                     seconds=FLIGHT_S, arc=0.0)

    def _jump(self) -> None:
        """A walker's pounce: a crouch, a leap along the floor, and a leap
        back (in the panel: a hop to another spot)."""
        if not self.canvas_mode:
            self.hop_somewhere()
            return
        home = self.home_point()
        side = -1 if self._docker_on_right() else 1
        out = self._clamp_to_canvas(home + QPointF(side * self._rng.uniform(60.0, 90.0)
                                                   * self.S, 0))
        self._chain([out, home], seconds=0.55, arc=46.0)

    def _zoomies(self) -> None:
        """A few fast laps round its home spot."""
        home = self.home_point()
        r = 46.0 * self.S
        start = self._rng.uniform(0, 2 * math.pi)
        if self.skin.flies:
            pts = [self._clamp_to_canvas(home + QPointF(math.cos(start + k * 1.05) * r,
                                                        math.sin(start + k * 1.05) * r * 0.6))
                   for k in range(12)]
            seconds = 0.17
        else:   # a cat's zoomies: dashing flat out back and forth along the floor,
            # a skid and a little hop at each turn
            side = -1 if self._docker_on_right() else 1
            pts = [self._clamp_to_canvas(home + QPointF(side * d * r, 0))
                   for d in (3.4, 0.4, 4.2, 1.2, 3.0, 0.0)]
            self._sound("wake")
            self._play("happy", 4.0)
            self._chain(pts, 0.26, arc=4.0, dash=True,
                        each=lambda i: (self._play("hop", 0.3), self._play("land", 0.22)))
            return
        self._sound("wake")
        self._play("happy", 3.5)
        self._chain(pts, seconds, arc=4.0)

    def _bounce(self) -> None:
        """Ping off the canvas's walls like an old screensaver, hitting a
        corner on the way (the best part), then home."""
        cr = self._canvas_rect().adjusted(8, 8, -8, -8)
        left, right = cr.left() + self.W / 2, cr.right() - self.W / 2
        top, bottom = cr.top() + self.H / 2, cr.bottom() - self.H / 2
        far_x = left if self._docker_on_right() else right
        near_x = right if self._docker_on_right() else left
        pts = [QPointF(far_x, top),                                    # the corner!
               QPointF((left + right) / 2.0, bottom),
               QPointF(near_x, top + (bottom - top) * 0.35)]
        if not self.skin.flies:
            # a walker bounds from wall to wall instead: big springy leaps,
            # a squash as she lands at each wall and straight off again
            far, near = (0.0, 1.0) if self._docker_on_right() else (1.0, 0.0)
            pts = [self._clamp_to_canvas(QPointF(left + (right - left) * f, bottom))
                   for f in (far, near, far * 0.75 + near * 0.25, near)]
            self._chain(pts, 0.6, arc=BOUNCE_ARC * self.S, crouch=0.12,
                        each=lambda i: (self._play("land", 0.25), self._sound("tick")))
            return
        speed = 900.0 * max(1.0, self.S / 1.5)

        def leg_time(pt):
            return max(0.3, min(1.4, (pt - self.pos_f).manhattanLength() / speed))

        def hit(i):
            self._play("land", 0.25)
            if i == 0:
                self._play("happy", 1.2)
                self._play("brighten", 0.8)
                self._sound("giggle")             # a corner hit
            else:
                self._sound("tick")
        self._chain(pts, leg_time, arc=0.0, each=hit)

    def _self_destruct(self) -> None:
        """3... 2... 1... *poof* ...just kidding. Reassembles from sparkles."""
        self._play("destruct", 4.4)
        self._sound("chime")

        def boom():
            self.hide_bubble()
            self._sound("boom")
            self._then(1.9, kidding)

        def kidding():
            self._sound("giggle")
            self._play("happy", 1.5)
            self._play("hop", 0.5)
            self._say("...just kidding!", 3.0)

        self._say("Self-destruct in 3...", 1.0)
        self._then(0.8, lambda: (self._say("2...", 1.0), self._then(
            0.8, lambda: (self._say("1...", 1.0), self._then(0.82, boom)))))

    def _schedule_chat(self) -> None:
        self._chat.start(int(self._rng.uniform(CHAT_MIN_S, CHAT_MAX_S) * 1000))

    def _on_chat(self) -> None:
        """Now and then, unasked: a remark or a joke. Never while you draw,
        and only once the canvas has been quiet a while."""
        try:
            if not self.chatty or not self.enabled or self.drawing \
                    or not self.krita_active():
                return
            now = self._clock()
            if now - self._last_canvas < CHAT_QUIET_S or self._bubble_text:
                return
            if self.asleep:
                if self.dreaming() and self._rng.random() < 0.5:
                    self._say(self._rng.choice(SLEEP_TALK), 3.0)   # talks in its sleep
                return
            if not self._idle_and_free():
                return
            self._unasked()
            roll = self._rng.random()
            if roll < 0.25 and self.offer_tip():
                pass
            elif roll < 0.6:
                self.joke()
            else:
                self.chat()
        finally:
            self._schedule_chat()

    def offer_tip(self) -> bool:
        """Unasked: a tip not seen yet, or, once all are, an old one as a
        reminder. Same manners as chatter (quiet canvas, gaps)."""
        unseen = [k for k in TIP_ORDER if k not in self._seen]
        if unseen:
            return self.tip(unseen[0])
        return self.tip(self._rng.choice(TIP_ORDER), force=True)

    def chat(self, force: bool = False) -> bool:
        if not self._can_speak(force):
            return False
        self._sound("chatter")
        self._play("flap", 0.8)
        self._play("happy", 0.9)
        self._say(self._rng.choice(CHATTER), 4.5)
        return True

    def joke(self, force: bool = False) -> bool:
        """A setup, a beat, the punchline and a giggle."""
        if not self._can_speak(force):
            return False
        if not self._joke_bag:
            self._joke_bag = list(JOKES)
            self._rng.shuffle(self._joke_bag)
        setup, punch = self._joke_bag.pop()
        self._attention("chatter")

        def punchline():
            self._play("happy", 1.6)
            self._play("spin", 0.9)
            self._sound("giggle")
            self._say(punch, 5.0)

        def tell():
            self._say(setup, JOKE_BEAT_S + 1.0)
            self._then(JOKE_BEAT_S, punchline)
        self._then(self.ATTENTION_S, tell)
        return True

    def _docker_on_right_safe(self) -> bool:
        try:
            return self.canvas_mode and self._docker_on_right()
        except Exception:  # pragma: no cover
            return True

    def _paint_burst(self, p: QPainter, light: QColor, k: float, outward: bool) -> None:
        """Self-destruct: a flash and a ring of sparkles flying out (k 0->1),
        or rushing back in. Drawn at the base size, from the body's middle."""
        p.save()
        p.resetTransform()
        p.translate(self.W / 2.0, self.H / 2.0 + self.BODY_DY * self.S)
        p.scale(self.S, self.S)
        p.setPen(Qt.NoPen)
        ease = 1.0 - (1.0 - k) ** 2
        if outward:
            flash = QColor(255, 250, 235, int(230 * (1.0 - k)))
            p.setBrush(flash)
            p.drawEllipse(QPointF(0, 0), 5 + 14 * ease, 5 + 14 * ease)
        radius = 3 + 20 * ease
        for i in range(12):
            a = i * math.pi / 6 + 0.3
            col = QColor(light).lighter(140 if i % 2 else 115)
            col.setAlpha(int(255 * (1.0 - k) if outward else 255 * (1.0 - 0.6 * k)))
            p.setBrush(col)
            size = 2.2 * (1.0 - 0.5 * k)
            p.drawEllipse(QPointF(math.cos(a) * radius, math.sin(a) * radius * 0.85),
                          size, size)
        p.restore()

    def _prog(self, name: str) -> Optional[float]:
        """How far through move ``name`` it is (0..1), or None."""
        m = self._moves.get(name)
        if m is None:
            return None
        t0, dur, _s = m
        return min(1.0, max(0.0, (self._clock() - t0) / dur))

    def _schedule_wander(self) -> None:
        self._wander.start(int(self._rng.uniform(WANDER_MIN_S, WANDER_MAX_S) * 1000))

    def _on_wander(self) -> None:
        """Out on the canvas: a short outing near home, a rub against the
        panel's edge, or a loop in place, then home again. Never while
        drawing, asleep, visiting or talking."""
        try:
            if (self.canvas_mode and self.enabled and self.isVisible()
                    and self.at_home and not self.visiting
                    and not self.drawing and not self.asleep and self.alpha > 0.9
                    and not self._bubble_text and self._flight is None
                    and self._later is None and self._drag_from is None
                    and not self._doing_a_trick() and self.krita_active()):
                self._unasked()
                home = self.home_point()
                roll = self._rng.random()
                if roll < 0.4:
                    self.at_home = False
                    self._patrol(self._rng.randint(1, 2))
                elif roll < 0.65 and self._tour():
                    pass
                elif roll < 0.85:
                    dr = self._docker_rect()
                    x = dr.left() - self.W / 2 + 4 if self._docker_on_right() \
                        else dr.right() + self.W / 2 - 4
                    y = home.y() + self._rng.uniform(-120, 0)
                    edge = self._clamp_to_canvas(QPointF(x, y))
                    edge.setX(x)
                    self.at_home = False
                    self._rubbing_edge = True
                    self._fly_to(edge, then=self._rub_edge, seconds=WANDER_FLIGHT_S)
                else:
                    self._play("flap", 1.2)
                    self._play("hop", 0.7)
                    self._play("happy", 1.0)
        finally:
            self._schedule_wander()

    def _edge_point(self) -> QPointF:
        """A spot on the canvas's edges near the docker: up the side by the
        panel, or along the bottom towards the middle."""
        home = self.home_point()
        cr = self._canvas_rect()
        if self.skin.flies and self._rng.random() < 0.6:
            y = self._rng.uniform(cr.top() + cr.height() * 0.3, home.y())
            pt = QPointF(home.x(), y)
        else:
            reach = min(320.0, cr.width() * 0.35)
            dx = self._rng.uniform(60, reach)
            pt = QPointF(home.x() - dx if self._docker_on_right() else home.x() + dx,
                         home.y())
        return self._clamp_to_canvas(pt)

    def _patrol(self, hops: int) -> None:
        """Drift along the edges near the docker, resting between hops."""
        if self.drawing or self.visiting or not self.canvas_mode:
            return
        if hops <= 0:
            self._wander_home()
            return
        self._fly_to(self._edge_point(), then=lambda: self._then(
            self._rng.uniform(1.8, 4.0), lambda: self._patrol(hops - 1)),
            seconds=WANDER_FLIGHT_S)

    def _touch_targets(self) -> List[QWidget]:
        """Buttons in the panel that are on screen right now."""
        vis = self._visible_rect_content()
        out = []
        for w in self._content.findChildren(QAbstractButton):
            try:
                if w.isVisibleTo(self._content) and w.isEnabled() \
                        and vis.contains(_rect_in(w, self._content).center()):
                    out.append(w)
            except ValueError:
                continue
        return out

    def _tour(self) -> bool:
        """Pop into the panel, touch a control for a moment, and fly back
        out to the canvas's edge. False when there's nothing to touch."""
        targets = self._touch_targets()
        if not targets:
            return False
        target = self._rng.choice(targets)
        r = _rect_in(target, self._content)
        c = self._to_parent(r.center())
        dr = self._docker_rect()
        w = self.BASE_W * TOUR_SCALE
        h = self.BASE_H * TOUR_SCALE
        # Body just above the control, so its antennae brush it.
        x = max(dr.left() + w / 2, min(c.x(), dr.right() - w / 2))
        y = max(dr.top() + h / 2, min(c.y() - r.height() / 2 - h * 0.25,
                                      dr.bottom() - h / 2))
        self.at_home = False
        self._touring = True
        self.hit.hide()
        self.raise_()
        self._scale_anim = (self.S, TOUR_SCALE, self._clock(), WANDER_FLIGHT_S * 0.8)
        self._fly_to(QPointF(x, y), then=lambda: self._touch(target),
                     seconds=WANDER_FLIGHT_S)
        return True

    def _touch(self, target: QWidget) -> None:
        if not self._touring:
            return
        self._glance_at(target)
        self._play("rub", 0.8)
        self._play("brighten", 0.6)
        self._then(TOUCH_S, self._leave_panel)

    def _leave_panel(self) -> None:
        """Out of the panel to a spot on the canvas's edge, full size again."""
        if not self._touring:
            return
        self._touring = False
        self._later = None
        self._scale_anim = (self.S, self.canvas_scale(), self._clock(), WANDER_FLIGHT_S * 0.8)
        self._fly_to(self._edge_point(), then=lambda: self._then(
            self._rng.uniform(1.5, 3.0), self._wander_home), seconds=WANDER_FLIGHT_S)

    def _end_tour_now(self) -> None:
        """No time for the way out: full size at once (the caller moves it)."""
        if self._touring or self._scale_anim is not None:
            self._touring = False
            self._scale_anim = None
            if self.canvas_mode:
                self._set_scale(self.canvas_scale())
                if self._flight is None:      # grown in place: still clear of the edges
                    self.pos_f = (self.home_point() if self.at_home
                                  else self._clamp_to_canvas(self.pos_f))
                    self._place()

    def _rub_edge(self) -> None:
        self._play("rub", 1.6)
        self._then(2.2, self._wander_home)

    def _wander_home(self) -> None:
        self._rubbing_edge = False
        if self.visiting or self.drawing:
            return
        self._go_home(fly=True, seconds=WANDER_FLIGHT_S)

    def _schedule_fidget(self) -> None:
        self._fidget.start(int(self._rng.uniform(FIDGET_MIN_S, FIDGET_MAX_S) * 1000))

    def _on_fidget(self) -> None:
        if self.enabled and not self.drawing and not self.asleep and self.isVisible() \
                and self.alpha > 0.9 and self.krita_active():
            self._unasked()
            roll = self._rng.random()
            if not self.skin.flies and roll < 0.4:
                # a cat's tail is never still for long: a swish, an ear flick
                self._play("swish", 1.6)
                if self._rng.random() < 0.5:
                    self._play("twitch", 0.5)
            elif roll < 0.45:
                # a cat's slow blink (a quick one for the firefly)
                self._play("blink", 0.25 if self.skin.flies else SLOW_BLINK_S)
            elif roll < 0.75:
                self._play("flap", 0.7)
            elif roll < 0.92:
                self._rub()
            else:
                self._play("blink", 0.25)
                self._play("brighten", 1.0)
        self._schedule_fidget()

    # a cat's ways to sleep: mostly a loaf, sometimes a crescent, now and
    # then belly-up
    NAPS = ("loaf", "loaf", "curl", "curl", "sprawl")

    def _check_doze(self) -> None:
        if not self.enabled:
            return
        idle = self._clock() - max(self._last_activity, self._last_canvas)
        if idle >= DOZE_AFTER_S and not self.asleep and not self.skin.flies \
                and self._later is None and "yawn" not in self._moves and not self.drawing:
            # a big yawn first, then she curls into a loaf
            self._unasked()
            self._play("yawn", self.CAT_MOVE_S["yawn"])
            self._sound("yawn")
            self._then(self.CAT_MOVE_S["yawn"] * 0.9, self._check_doze)
            self._doze.start(int(DOZE_AFTER_S * 1000))
            return
        if idle >= DOZE_AFTER_S and not self.asleep and not self.drawing:
            if "yawn" not in self._moves:
                self._unasked()             # (after a yawn: the same act)
            self._sound("doze")
            self._fall_asleep()
        # Check again when it could next be time (not a whole period late).
        left = DOZE_AFTER_S - idle if idle < DOZE_AFTER_S else DOZE_AFTER_S
        self._doze.start(int(max(1.0, left) * 1000))

    def _wake(self, stretch: bool = True) -> None:
        self.asleep = False
        # A chirp on waking, but only now and then: it naps often now.
        # (not when your drawing woke it: you're back at work)
        if self._clock() - self._ambient_sound_at >= AMBIENT_SOUND_GAP_S \
                and self._clock() - self._last_canvas >= SOUND_QUIET_S:
            self._ambient_sound_at = self._clock()
            self._sound("wake")
        self._play("blink", 0.3)
        self._play("flap", 0.6)
        if stretch and not self.skin.flies:
            self._play("bow", self.CAT_MOVE_S["bow"])     # a good stretch

    # -- colour ----------------------------------------------------------------
    def light_color(self) -> QColor:
        """Its glow: the Light dot's colour, warmed or cooled halfway toward
        the preset's highlight colour (Candle's amber, Nocturne's blue)."""
        try:
            c = QColor(self._docker._targets.get("light"))
            if not c.isValid():
                raise ValueError
            hl = self._docker.processor.engine.highlight_color
            r, g, b = (max(0.0, min(1.0, float(v))) for v in hl)
            return QColor(int((c.red() + r * 255) / 2), int((c.green() + g * 255) / 2),
                          int((c.blue() + b * 255) / 2))
        except Exception:  # pragma: no cover - fall back to a warm glow
            return QColor(255, 214, 150)

    # -- mouse (through the hit pad) -------------------------------------------
    def _press(self, event):
        self._you_did_something()
        if event.button() == Qt.LeftButton:
            self._drag_from = event.pos()
            self._dragged = False
            self._grab = QPointF(self.hit.mapTo(self.parent(), event.pos())) - self.pos_f
            LOG.info("helper pressed: canvas=%s docked_in=%s flight=%s",
                     self.canvas_mode, type(self._dock_host()).__name__,
                     self._flight is not None)
        elif event.button() == Qt.RightButton:
            self._menu(event.globalPos())

    def _drag(self, event):
        if self._drag_from is None:
            return
        if self._dragged or (event.pos() - self._drag_from).manhattanLength() > 4:
            if not self._dragged:
                self._dragged = True
                self._drag_t0 = self._clock()
                self._carry_mood = None
                self.hide_bubble()
                self.zap.stop()
                self._flight = None
                self._later = None
                self.visiting = False
            self._check_carry_mood()
            host = self._lifted
            if host is None and not self.canvas_mode:
                host = self._lift()
            if host is not None:
                # carried over the whole window (the hit pad, which has the
                # mouse, stays in the panel: map from it)
                p = QPointF(self.hit.mapTo(host, event.pos())) - (self._grab or QPointF())
                self._note_swing(p.x())
                self.pos_f = p
                self.move(int(p.x() - self.W / 2), int(p.y() - self.H / 2))
                self.update()
                return
            p = QPointF(self.hit.mapTo(self.parent(), event.pos())) - (self._grab or QPointF())
            self._note_swing(p.x())
            self.pos_f = self._clamp_to_window(p) if self.canvas_mode else p
            self.move(int(self.pos_f.x() - self.W / 2), int(self.pos_f.y() - self.H / 2))
            self.hit.move(self._hit_at())
            self.update()

    def _lift(self) -> Optional[QWidget]:
        """Picked up in the panel (docked): carry it over the whole window,
        so it can't vanish behind the panel's edge on its way out. Only
        the sprite moves up; the hit pad keeps the mouse until it's let
        go (moving the widget that has the mouse would lose it)."""
        host = self._dock_host()
        if host is None:
            if not self._lift_refused:
                self._lift_refused = True
                d = self._docker
                LOG.info("helper not lifted: floating=%s window=%s",
                         bool(getattr(d, "isFloating", lambda: None)()),
                         type(d.window()).__name__ if _alive(d) else None)
            return None
        LOG.info("helper lifted out of the panel")
        self.perch = None
        self.setParent(host)
        self._lifted = host
        self.show()
        self.raise_()
        return host

    def _set_down(self) -> None:
        """Let go after a lift: back into the panel's coordinates, so the
        usual drop rules (a spot in the panel, or out to the canvas) apply."""
        host, self._lifted = self._lifted, None
        at = self._content.mapFrom(host, self.pos_f.toPoint())
        LOG.info("helper set down at %d,%d (panel coords)", at.x(), at.y())
        self.setParent(self._content)
        self.pos_f = QPointF(at)
        self.move(int(at.x() - self.W / 2), int(at.y() - self.H / 2))
        self.show()

    CARRY_MOOD_S = 2.5     # carried about longer than this, it has feelings

    def _note_swing(self, x: float) -> None:
        """Sideways speed while carried, so dangling limbs and a tail can lag
        behind the body (-1..1, smoothed)."""
        now = self._clock()
        if self._swing_from is not None:
            x0, t0 = self._swing_from
            dt = now - t0
            if dt > 1e-3:
                v = max(-1.0, min(1.0, (x - x0) / dt / 400.0))
                self._swing = 0.6 * self._swing + 0.4 * v
        self._swing_from = (x, now)
        self._wake_frame()

    def _check_carry_mood(self) -> None:
        """Carried too long: it starts to enjoy the ride... or to cry."""
        if self._carry_mood is not None or not self._dragged:
            return
        if self._clock() - self._drag_t0 < self.CARRY_MOOD_S:
            return
        self._carry_mood = self._rng.choice(("happy", "sad"))
        # drawn straight from the mood (paintEvent) for as long as it lasts
        self._sound("giggle" if self._carry_mood == "happy" else "sniff")
        self._wake_frame()

    def _end_carry_mood(self) -> None:
        mood, self._carry_mood = self._carry_mood, None
        if mood is None:
            return
        if mood == "happy":
            self._play("happy", 1.5)
            self._say(self._rng.choice(("Wheee! Again!", "That was fun!")), 2.5)
        else:
            self._play("cry", 1.6)
            self._say(self._rng.choice(("*sniff* ...too high!", "Put me down gently...")), 2.5)

    def _grab_lost(self) -> None:
        """The hit pad lost the mouse mid-drag: set it down where it is
        (otherwise it would think it is carried for ever, and fret)."""
        if not _alive(self) or self._drag_from is None:
            return
        LOG.info("helper lost the mouse mid-drag (dragged=%s)", self._dragged)
        if self._dragged:
            self._end_drag()
        else:
            self._drag_from = None              # just a press: no pet for it

    def _release(self, event):
        if event.button() != Qt.LeftButton or self._drag_from is None:
            return
        self._end_drag()

    def _end_drag(self) -> None:
        self._drag_from = None
        self._lift_refused = False
        if self._dragged:
            self._dragged = False
            self._swing_from = None
            if self._lifted is not None:
                self._set_down()
            self._last_activity = self._clock()
            self._wake_frame()                   # limbs settle back down
            self._end_carry_mood()
            if self.canvas_mode and self._docker_rect().contains(self.pos_f.toPoint()):
                self._live_in_panel(self.pos_f)
                return
            if not self.canvas_mode and self._dock_host() is not None and \
                    not self._visible_rect_content().contains(self.pos_f.toPoint()):
                self._live_on_canvas(self._content.mapTo(self._dock_host(),
                                                         self.pos_f.toPoint()))
                return
            if self.canvas_mode:
                self.pos_f = self._clamp_to_canvas(self.pos_f)
                # Its new home: remembered relative to the canvas.
                cr = self._canvas_rect()
                self._home_frac = (
                    max(0.0, min(1.0, (self.pos_f.x() - cr.left()) / max(1, cr.width()))),
                    max(0.0, min(1.0, (self.pos_f.y() - cr.top()) / max(1, cr.height()))))
                self._save()
                self.at_home = True
                self._play("happy", 0.9)
                self._sound("wake")
                self._place()
                return
            spots = find_perches(self._docker, self._content, self.size())
            if spots:
                near = min(spots, key=lambda p: (QPointF(p.centre) - self.pos_f)
                           .manhattanLength())
                self._land(near, fly=True)
            return
        self.pet()

    def pet(self) -> None:
        self._last_activity = self._clock()
        self._you_did_something()
        if self.asleep:
            self._wake(stretch=False)
        self._play("happy", 1.2)
        if self.skin.flies:
            self._play("hop", 0.5)
            self._sound("pet")
        else:                                   # a cat kneads and purrs
            self._play("knead", self.CAT_MOVE_S["knead"])
            self._purr()
        if self.bubble.isVisible():
            self.hide_bubble()
            if self.visiting:
                self.visiting = False
                self._go_home(fly=True)
        elif self._rng.random() < 0.35:
            self._say(self._rng.choice(PET_LINES), 2.5)

    def _menu(self, pos) -> None:
        # Opaque on purpose: the panel's scroll content sets
        # "background: transparent", and a menu parented under it inherited
        # that and opened see-through over the sphere.
        menu = QMenu(self.hit)
        menu.setStyleSheet(MENU_QSS)
        title = menu.addAction("%s (%s)" % (self.skin.name, self.pronouns()))
        title.setEnabled(False)
        menu.addSeparator()
        menu.addAction("A tip, please", self.next_tip)
        menu.addAction("A lighting idea", lambda: self.idea(force=True))
        menu.addAction("Tell me a joke", lambda: self.joke(force=True))
        tricks = menu.addMenu("Do a trick")
        tricks.setStyleSheet(MENU_QSS)
        for label, name in (self.CAT_TRICKS if not self.skin.flies else ()) + self.TRICKS:
            if name in ("bounce", "zoomies") and not self.canvas_mode:
                continue
            tricks.addAction(label, lambda n=name: self.antic(n))
        if not self.canvas_mode:
            menu.addAction("Fly somewhere else" if self.skin.flies else "Go somewhere else",
                           self.hop_somewhere)
            if self._panel_home and self._dock_host() is not None:
                menu.addAction("Out to the canvas", self._live_on_canvas)
        else:
            menu.addAction("Move into the panel", lambda: self._live_in_panel(
                QPointF(self._docker_rect().center())))
            if self._home_frac is not None:
                menu.addAction("Back to the corner", self._back_to_corner)
        helpers = menu.addMenu("Change helper")
        helpers.setStyleSheet(MENU_QSS)
        for sk in mascot_skins.choices():
            label = sk.name + (": " + sk.blurb[0].lower() + sk.blurb[1:] if sk.blurb else "")
            act = helpers.addAction(label, lambda k=sk.key: self._skin_from_menu(k))
            act.setCheckable(True)
            act.setChecked(sk.key == self.skin.key)
        menu.addSeparator()
        chat = menu.addAction("Chatty")
        chat.setCheckable(True)
        chat.setChecked(self.chatty)
        chat.toggled.connect(self._chatty_from_menu)
        snd = menu.addAction("Sounds")
        snd.setCheckable(True)
        snd.setChecked(self.sounds.enabled)
        snd.toggled.connect(self._sound_from_menu)
        menu.addAction("Hide %s" % self.skin.name, self._hide_from_menu)
        # Timers keep running while the menu is open, so a wander can start
        # an unasked act meanwhile. Qt hides the menu before it runs the item
        # you picked: mark that moment as yours, so your pick keeps its sound.
        menu.aboutToHide.connect(self._you_did_something)
        menu.exec_(pos)
        menu.deleteLater()

    def _skin_from_menu(self, key: str) -> None:
        self.set_skin(key)
        # the Settings panel shows the helper's look: bring it up to date
        sync = getattr(self._docker, "_sync_settings_panel", None)
        if callable(sync):
            QTimer.singleShot(0, sync)

    def _live_in_panel(self, drop: QPointF) -> bool:
        """Dropped on the docker: move in, panel-sized, on the free spot
        nearest the drop. No room at all: back out to the canvas."""
        host = self._host
        at = self._content.mapFrom(host, drop.toPoint()) if host is not None \
            else drop.toPoint()
        self._panel_home = True
        self._attach()
        spots = find_perches(self._docker, self._content, self.size())
        vis = self._visible_rect_content()
        spots = [p for p in spots if vis.contains(p.centre)] or spots
        if not spots:
            self._panel_home = False
            self._attach()
            self._play("hop", 0.5)             # no room in there
            self._go_home(fly=True)
            return False
        self._save()
        self.at_home = False
        self.pos_f = QPointF(at)
        near = min(spots, key=lambda p: (QPointF(p.centre) - QPointF(at)).manhattanLength())
        self._land(near, fly=True)
        self._play("happy", 0.9)
        self._sound("wake")
        return True

    def _live_on_canvas(self, at: Optional[QPoint] = None) -> None:
        """Back out to the canvas: where it was dropped, or its home."""
        self._panel_home = False
        self._attach()
        if self._host is None:                 # not docked: the panel it is
            return
        if at is not None:
            pt = self._clamp_to_canvas(QPointF(at))
            cr = self._canvas_rect()
            self._home_frac = ((pt.x() - cr.left()) / max(1, cr.width()),
                               (pt.y() - cr.top()) / max(1, cr.height()))
        self._save()
        self.at_home = True
        self.pos_f = self.home_point()
        self._flight = None
        self._place()
        self._show_all()
        self._play("happy", 0.9)
        self._sound("wake")

    def _back_to_corner(self) -> None:
        self._home_frac = None
        self._save()
        self._go_home(fly=True)

    def _chatty_from_menu(self, on: bool) -> None:
        """Off: no unasked remarks or jokes. Tips and asked-for things stay."""
        self.chatty = bool(on)
        self._save()

    def _sound_from_menu(self, on: bool) -> None:
        self.set_sound(on)
        hook = getattr(self._docker, "_on_mascot_hidden", None)
        if hook is not None:
            hook()                 # re-syncs the Settings checkboxes

    def _hide_from_menu(self) -> None:
        self.set_enabled(False)
        hook = getattr(self._docker, "_on_mascot_hidden", None)
        if hook is not None:
            hook()


    # -- painting -----------------------------------------------------------------
    def paintEvent(self, _event):
        if self.alpha <= 0.01:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setOpacity(self.alpha)
        now = self._clock()
        light = self.light_color()
        flying = self._flight is not None
        dp = self._prog("destruct")
        if dp is not None and dp < 0.55:          # counting down: going red
            k = dp / 0.55
            light = QColor(int(light.red() + (255 - light.red()) * k * 0.8),
                           int(light.green() * (1 - 0.7 * k)),
                           int(light.blue() * (1 - 0.7 * k)))
        if dp is not None and 0.55 <= dp < 0.75:  # *poof*
            self._paint_burst(p, light, (dp - 0.55) / 0.2, outward=True)
            p.end()
            return

        blink = max(self._env("blink"), 1.0 if self.asleep else 0.0)
        happy = max(self._env("happy"), 1.0 if self._carry_mood == "happy" else 0.0)
        hop = self._env("hop")
        rub = self._env("rub")
        look = self._env("look")
        bright = self._env("brighten")
        carried = self._drag_from is not None and self._dragged
        flap_env = 1.0 if (flying or carried) else max(
            self._env("flap"), 0.3 * self._bob_amount())
        side = self._rub_side()
        # a nuzzle: the sprite rocks into its neighbour; a cat doesn't rock
        # side to side (Vye), so for her it's only the soft squash below
        lean = (rub * math.sin(now * 9.0) * 0.5 * side - rub * 0.5 * side
                if self.skin.flies else 0.0)
        flap = math.sin(now * 38.0) * flap_env
        breath = 0.12 * math.sin(now * 1.3) if self.asleep else 0.0
        glow = (0.55 + breath if self.asleep else 1.0) + 0.5 * bright + 0.25 * happy
        talking = now < self._talk_until and self.bubble.isVisible()
        land = self._env("land")
        bank = 0.0
        walk = 0.0
        facing = 1.0
        zoom = 0.0                                # flight speed, 0..1 (a flier)
        heading = 0.0                             # ... and its direction, radians
        act, act_p = "", 0.0
        if not self.skin.flies:
            facing = self._facing
        if self._flight is not None and self._walking:
            # the step cycle follows the distance walked, so feet never skate
            start = self._flight[0]
            gone = math.hypot(self.pos_f.x() - start.x(), self.pos_f.y() - start.y())
            cycle = getattr(self.skin, "step_cycle", lambda _t: 10.0)(self._trot)
            walk = 2 * math.pi * (gone / max(0.01, self.S)) / cycle + 1e-3
        elif self._flight is not None and not self.skin.flies:
            start, end, t0, dur, _then = self._flight
            if now >= t0:                         # airborne (before: the crouch)
                act, act_p = "air", min(1.0, (now - t0) / dur)
        if self._flight is not None and self.skin.flies:
            start, end, t0, dur, _then = self._flight
            k = min(1.0, max(0.0, (now - t0) / dur))
            bank = max(-1.0, min(1.0, (end.x() - start.x()) / 220.0)) * math.sin(math.pi * k)
            far = math.hypot(end.x() - start.x(), end.y() - start.y())
            zoom = min(1.0, far / (90.0 * self.S)) * math.sin(math.pi * k)
            heading = math.atan2(end.y() - start.y(), end.x() - start.x())
        if not self.skin.flies and not act and not walk:     # the walk wins
            for name, as_act in self.CAT_ACTS:
                pr = self._prog(name)
                if pr is not None:
                    act, act_p = as_act, pr
                    break

        alert = self._env("alert")
        faint_p = self._prog("faint")
        juggle = self._env("juggle")
        dance = max(self._env("dance"), 0.6 if self._carry_mood == "happy" else 0.0)
        stretch = self._env("stretch")
        spin_p = self._prog("spin")
        sneeze_p = self._prog("sneeze")
        scan_p = self._prog("scan")
        if sneeze_p is not None:
            # breathe in (eyes squeeze shut)... then the burst
            blink = max(blink, min(1.0, sneeze_p / 0.55) if sneeze_p < 0.75 else 0.0)
        # Everything below is drawn at the 54x46 base size, scaled up.
        p.translate(self.W / 2.0, self.H / 2.0)
        p.scale(self.S, self.S)
        if dp is not None and dp < 0.55:          # shaking harder and harder
            k = dp / 0.55
            p.translate(math.sin(now * 70.0) * 1.8 * k, math.cos(now * 53.0) * 1.2 * k)
        if dp is not None and dp >= 0.75:         # sparkles rushing back together
            r = (dp - 0.75) / 0.25
            self._paint_burst(p, light, 1.0 - r, outward=False)
            grow = r * (1.0 + 0.25 * math.sin(math.pi * r))
            p.translate(0, self.BODY_DY)
            p.scale(max(0.01, grow), max(0.01, grow))
            p.translate(0, -self.BODY_DY)
        bob = 1.6 * math.sin(now * 2.6) * self._bob_amount() if self.skin.flies else 0.0
        bob += 2.2 * math.sin(now * 9.0) * zoom       # a happy wobble along the way
        cx, cy = 0.0, self.BODY_DY - 5 * hop + bob - 3.0 * dance * abs(math.sin(now * 11.0))
        p.translate(cx, cy + 8)
        p.rotate(lean * 16.0 + bank * 14.0      # leans into a turn in flight
                 + dance * 13.0 * math.sin(now * 11.0))
        p.translate(lean * -3.0, -8)
        if faint_p is not None:                  # wobble... topple... lie there... up!
            if faint_p < 0.2:
                tilt = 8.0 * math.sin(faint_p * 60.0) * faint_p / 0.2
            elif faint_p < 0.35:
                tilt = 90.0 * (faint_p - 0.2) / 0.15
            elif faint_p < 0.8:
                tilt = 90.0
            else:
                tilt = 90.0 * (1.0 - (faint_p - 0.8) / 0.2)
            turn = -tilt if self._docker_on_right_safe() else tilt
            if self.skin.flies:
                p.translate(0, 8)
                p.rotate(turn)
                p.translate(0, -8)
            else:
                # a cat is tall and wide: toppled about her feet she swung out
                # past the sprite's edge (paws and tail cut off). She goes
                # over about her middle and comes down onto the floor.
                mid = CAT_SIT_MID
                c, s_ = math.cos(math.radians(turn)), math.sin(math.radians(turn))
                low = max(x * s_ + (y - mid) * c + mid for x, y in CAT_SIT_OUTLINE)
                p.translate(0, CAT_FLOOR - low)
                p.translate(0, mid)
                p.rotate(turn)
                p.translate(0, -mid)
        if spin_p is not None:                   # a barrel roll about its middle
            p.rotate(360.0 * spin_p * spin_p * (3 - 2 * spin_p))
        if zoom > 0.02:
            # squash and stretch along the way it flies: long and thin at
            # full speed, round again as it slows to land
            p.translate(0, 6)
            p.rotate(math.degrees(heading))
            p.scale(1.0 + 0.13 * zoom, 1.0 - 0.1 * zoom)
            p.rotate(-math.degrees(heading))
            p.translate(0, -6)
        if stretch and self.skin.flies:
            p.translate(0, 8)
            p.scale(1.0 - 0.07 * stretch, 1.0 + 0.16 * stretch)
            p.translate(0, -8)
        if sneeze_p is not None:
            if sneeze_p < 0.55:                  # winding up: tall and tipped back
                k = sneeze_p / 0.55
                p.translate(0, 8)
                p.rotate(-8.0 * k)
                p.scale(1.0 - 0.05 * k, 1.0 + 0.12 * k)
                p.translate(0, -8)
            else:                                # ACHOO: squashed and lurching forward
                k = 1.0 - (sneeze_p - 0.55) / 0.45
                p.translate(0, 8)
                p.rotate(10.0 * k)
                p.scale(1.0 + 0.16 * k, 1.0 - 0.14 * k)
                p.translate(0, -8)
        if rub:
            p.scale(1.0 + 0.06 * rub, 1.0 - 0.05 * rub)
        if land and act != "land":
            # a soft squash as it lands, from its feet
            p.translate(0, 12)
            p.scale(1.0 + 0.1 * land, 1.0 - 0.12 * land)
            p.translate(0, -12)

        lx = self._look.x() * 1.4 * look + self._gaze.x() * (1.0 - look)
        ly = self._look.y() * 1.0 * look + self._gaze.y() * (1.0 - look)
        if scan_p is not None:                   # a slow look left... and right
            lx += 1.9 * math.sin(2 * math.pi * scan_p)
        if zoom > 0.02:                          # in flight: eyes on where it's going
            lx += (1.6 * math.cos(heading) - lx) * zoom
            ly += (1.1 * math.sin(heading) - ly) * zoom
        pose = Pose(
            now=now, light=light, glow=glow, flap=flap, spread=stretch,
            look_x=lx, look_y=ly,
            blink=blink, happy=happy,
            x_eyes=faint_p is not None and 0.3 < faint_p < 0.85,
            talking=talking, asleep=self.asleep, sad=1.0 if (self._env("cry") > 0.0 or self._carry_mood == "sad") else 0.0,
            walk=walk,
            stir=max(self._bob_amount(), 1.0 if self.animating() else 0.0),
            swish=self._env("swish"), twitch=self._env("twitch"),
            carried=self._carried, swing=self._swing, facing=facing,
            head_x=self._head.x(), head_y=self._head.y(),
            ear_x=self._ears.x(), perk=self._perk,
            act=act, act_p=act_p, trot=1.0 if (walk and self._trot) else 0.0,
            nap=self._nap)
        self._turn(p, pose, now)
        self.skin.draw(p, pose)
        prop = self.look().get("prop", "none")
        if prop != "none":
            p.save()
            self.skin.place_prop(p, pose)
            mascot_props.draw(p, prop, self.skin, self._prop_color(),
                              Pose(now=now, light=light, happy=happy))
            p.restore()
        p.setPen(Qt.NoPen)
        # The extras below are drawn upright, at the base size, scaled.
        p.resetTransform()
        p.translate(self.W / 2.0, self.H / 2.0)
        p.scale(self.S, self.S)
        p.setPen(Qt.NoPen)
        # a trail of sparkles behind it in flight, twinkling as they fade
        if zoom > 0.05:
            dx_, dy_ = math.cos(heading), math.sin(heading)
            for i in range(5):
                d_ = 7.0 + 3.2 * i
                wig = 2.0 * math.sin(now * 13.0 + i * 1.7)
                sx = cx - dx_ * d_ - dy_ * wig
                sy = cy + 4 - dy_ * d_ + dx_ * wig
                star = QColor(light).lighter(135)
                star.setAlpha(int(210 * zoom * (1.0 - i / 5.0)
                                  * (0.6 + 0.4 * math.sin(now * 20.0 + i))))
                p.setBrush(star)
                r_ = 1.5 - 0.2 * i
                p.drawEllipse(QPointF(sx, sy), r_, r_)
        # a few sparkles while it rubs a control
        if rub > 0.1:
            for i in range(3):
                a = now * 3.0 + i * 2.1
                sx = cx - side * (16 + 4 * math.sin(a))
                sy = cy + 4 + 8 * math.cos(a)
                star = QColor(light).lighter(140)
                star.setAlpha(int(200 * rub))
                p.setBrush(star)
                p.drawEllipse(QPointF(sx, sy), 1.3, 1.3)
        # "I have something": a four-point star flashes above its head
        if alert > 0.05:
            size = 3.0 + 3.5 * alert
            star = QPainterPath(QPointF(0.0, -size))
            w = size * 0.3
            for x, y, ex, ey in ((w, -w, size, 0.0), (w, w, 0.0, size),
                                 (-w, w, -size, 0.0), (-w, -w, 0.0, -size)):
                star.quadTo(QPointF(x, y), QPointF(ex, ey))
            col = QColor(255, 252, 235)
            col.setAlpha(int(255 * min(1.0, alert * 1.6)))
            halo = QColor(light)
            halo.setAlpha(int(120 * alert))
            p.save()
            p.translate(cx + 9, cy - 19)
            p.rotate(now * 120.0 % 360)
            p.setBrush(halo)
            p.drawEllipse(QPointF(0, 0), size * 1.1, size * 1.1)
            p.setBrush(col)
            p.drawPath(star)
            p.restore()
        # tears while it cries
        cry = self._env("cry")
        if cry > 0.05 or self._carry_mood == "sad":
            for s_ in (-1, 1):
                ph = (now * 1.6 + (0.5 if s_ > 0 else 0.0)) % 1.0
                col = QColor(150, 205, 255, int(220 * (1.0 - ph)))
                p.setBrush(col)
                p.drawEllipse(QPointF(cx + 4.0 * s_, cy - 1.5 + 9.0 * ph), 0.9, 1.3)
        # juggling three little lights over its head
        if juggle > 0.05:
            for i in range(3):
                ph = now * 4.2 + i * 2.094
                jx = cx + 11.0 * math.cos(ph)
                jy = cy - 15.0 - 5.0 * abs(math.sin(ph))
                col = QColor(light).lighter(130 + 20 * i)
                col.setAlpha(int(255 * min(1.0, juggle * 2)))
                p.setBrush(col)
                p.drawEllipse(QPointF(jx, jy), 1.8, 1.8)
        # the sneeze's spray of sparkles
        if sneeze_p is not None and sneeze_p > 0.55:
            k = (sneeze_p - 0.55) / 0.45
            col = QColor(light).lighter(150)
            col.setAlpha(int(230 * (1.0 - k)))
            p.setBrush(col)
            for i in range(6):
                a = math.radians(-70 + i * 28)
                r = 8 + 22 * k
                p.drawEllipse(QPointF(cx + math.sin(a) * r, cy - 2 + -math.cos(a) * r * 0.6),
                              1.4 * (1 - k) + 0.4, 1.4 * (1 - k) + 0.4)
        # z's while asleep: they drift up and fade, one after another
        if self.asleep:
            f = QFont(self.font())
            for i in range(3):
                ph = (now * 0.33 + i / 3.0) % 1.0 if self.dreaming() else 0.15 + i * 0.3
                f.setPixelSize(int(6 + 4 * ph))
                p.setFont(f)
                p.setPen(QColor(200, 206, 222, int(170 * math.sin(math.pi * ph))))
                p.drawText(QPointF(cx + 9 + 7 * ph, cy - 11 - 16 * ph), "z")
