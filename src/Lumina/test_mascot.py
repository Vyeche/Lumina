"""Lumen, the helper sprite (mascot.py): offscreen Qt tests.

Time comes from a fake clock, so nothing here sleeps or depends on how fast
the machine is (the PS4 runner is about 11x slower than a desktop).
"""

import random
import math
import os
import sys

import pytest

try:
    import PyQt5.QtWidgets as QtWidgets
    _HAS_QT = True
except ImportError:
    QtWidgets = None
    _HAS_QT = False

requires_qt = pytest.mark.skipif(not _HAS_QT, reason="PyQt5 not installed")

if _HAS_QT and os.environ.get("LUMINA_TEST_DISPLAY") != "1":
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

sys.path.insert(0, "src")


_APP = None


def _app():
    # Kept in a module global: a QApplication nothing refers to is freed,
    # and the next widget then aborts the whole run.
    global _APP
    app = QtWidgets.QApplication.instance()
    if app is None:
        try:
            app = QtWidgets.QApplication([])
        except Exception as exc:  # pragma: no cover
            pytest.skip(f"no Qt application: {exc}")
    _APP = app
    return app


class Clock:
    def __init__(self, t=1000.0):
        self.t = t

    def __call__(self):
        return self.t


def _docker(width=380, height=900):
    app = _app()
    from Lumina.sphere_docker import SphereDocker
    d = SphereDocker()
    d._send_to_krita = lambda c: None
    d.resize(width, height)
    d.show()
    for _ in range(5):
        app.processEvents()
    return d


def _lumen(d, clock):
    """A fresh sprite on the docker's content, with a fake clock."""
    from Lumina.mascot import Lumen
    from Lumina.sphere_docker import _settings
    old = d._mascot
    content = old._content
    old.set_enabled(False)
    old.dispose()
    g = Lumen(d, content, settings=_settings, clock=clock)
    g.krita_active = lambda: True    # whichever window has focus while the tests run
    g.enabled = True
    d._mascot = g
    g.start()
    return g


def _controls(d):
    """Rects of the controls a sprite must never sit on, found
    independently of mascot._occupied."""
    from Lumina.mascot import _rect_in
    from PyQt5.QtWidgets import QAbstractButton
    content = d._mascot._content
    rects = []
    for w in content.findChildren(QAbstractButton):
        if w.isVisibleTo(content):
            rects.append(_rect_in(w, content))
    for row in (d.hue_row, d.saturation_row, d.light_row, d.contrast_row,
                d.power_row, d.advanced):
        if row.isVisibleTo(content):
            rects.append(_rect_in(row, content))
    for dot in d._target_dots.values():
        rects.append(_rect_in(dot, content))
    return rects


@requires_qt
@pytest.mark.parametrize("width,compact", [(380, False), (300, False), (380, True)])
def test_perches_never_cover_a_control(width, compact):
    from PyQt5.QtCore import QRect
    from Lumina.mascot import find_perches
    d = _docker(width)
    if compact:
        d._set_compact(True)
        _app().processEvents()
    m = d._mascot
    perches = find_perches(d, m._content, m.size())
    assert perches, "no free spot found at all"
    for p in perches:
        box = QRect(p.centre.x() - m.width() // 2, p.centre.y() - m.height() // 2,
                    m.width(), m.height())
        for r in _controls(d):
            assert not box.intersects(r), (p, r)
        assert m._content.rect().contains(box), p


@requires_qt
def test_it_lands_on_a_perch_and_hides_without_one():
    d = _docker()
    m = d._mascot
    m.reperch(first=True)
    assert m.isVisible() and m.perch is not None
    import Lumina.mascot as M
    real = M.find_perches
    M.find_perches = lambda *a, **k: []
    try:
        m.reperch()
        assert not m.isVisible() and m.perch is None
    finally:
        M.find_perches = real


@requires_qt
def test_a_tip_shows_once_ever_and_survives_a_restart():
    clock = Clock()
    d = _docker()
    g = _lumen(d, clock)
    clock.t += 100
    assert g.tip("preset") is True
    _settle(g, clock, 1.0)                 # flash, zap, then the words
    assert "lit preset" in g.bubble.text
    clock.t += 100
    assert g.tip("preset") is False
    # A new sprite (a restart) reads the seen list back.
    g2 = _lumen(d, clock)
    clock.t += 100
    assert g2.tip("preset") is False
    assert g2.tip("lamp") is True


@requires_qt
def test_quiet_while_drawing():
    from Lumina.mascot import CANVAS_QUIET_S
    clock = Clock()
    d = _docker()
    g = _lumen(d, clock)
    clock.t += 100
    g.idea(force=True)
    _settle(g, clock, 1.0)
    assert g.bubble.isVisible()
    # A press on the canvas closes the bubble, fades it out and silences it.
    g.note_canvas(True)
    assert not g.bubble.isVisible()
    assert not g.hit.isVisible()
    clock.t += 1
    g._tick()
    assert g.alpha == pytest.approx(g.FADED)
    assert not g._frame.isActive()
    clock.t += 100
    assert g.tip("lamp") is False
    # Released, but the canvas was busy a moment ago: still quiet.
    g.note_canvas(False)
    clock.t += CANVAS_QUIET_S / 2
    assert g.tip("lamp") is False
    clock.t += CANVAS_QUIET_S
    g._come_back()
    clock.t += 2
    g._tick()
    assert g.alpha == pytest.approx(1.0)
    assert g.tip("lamp") is True


@requires_qt
def test_no_remark_within_the_gap_of_the_last():
    from Lumina.mascot import SPEAK_GAP_S
    clock = Clock()
    d = _docker()
    g = _lumen(d, clock)
    clock.t += 100
    assert g.tip("lamp") is True
    clock.t += SPEAK_GAP_S / 2
    assert g.tip("target") is False
    assert "target" not in g._seen          # not burned while it waited
    clock.t += SPEAK_GAP_S
    assert g.tip("target") is True


@requires_qt
def test_the_switch_hides_it_and_is_remembered():
    clock = Clock()
    d = _docker()
    g = _lumen(d, clock)
    assert g.isVisible()
    g.set_enabled(False)
    assert not g.isVisible() and not g.bubble.isVisible()
    from Lumina.mascot import Lumen
    from Lumina.sphere_docker import _settings
    again = Lumen(d, g._content, settings=_settings, clock=clock)
    assert again.enabled is False
    again.set_enabled(True)
    assert Lumen(d, g._content, settings=_settings, clock=clock).enabled is True


@requires_qt
def test_settings_checkbox_drives_it():
    d = _docker()
    m = d._mascot
    m.set_enabled(True)
    d._settings_panel.helper_cb.setChecked(False)
    assert m.enabled is False and not m.isVisible()
    d._settings_panel.helper_cb.setChecked(True)
    assert m.enabled is True


@requires_qt
def test_frame_timer_stops_at_rest():
    clock = Clock()
    d = _docker()
    g = _lumen(d, clock)
    g._play("flap", 0.7)
    assert g._frame.isActive()
    clock.t += 5
    g._tick()
    assert not g._frame.isActive()
    assert not g.animating()


@requires_qt
def test_reactions_only_observe():
    clock = Clock()
    d = _docker()
    g = _lumen(d, clock)
    before = ({k: v.name() for k, v in d._targets.items()},
              d._active_preset if hasattr(d, "_active_preset") else None,
              d.processor.engine.light_intensity)
    for event in ("preset", "lamp", "target", "eyedropper", "sphere"):
        clock.t += 20
        g.note(event, "x")
    after = ({k: v.name() for k, v in d._targets.items()},
             d._active_preset if hasattr(d, "_active_preset") else None,
             d.processor.engine.light_intensity)
    assert before == after


@requires_qt
def test_canvas_press_reaches_the_sprite():
    clock = Clock()
    d = _docker()
    g = _lumen(d, clock)
    d._mascot_canvas(True)
    assert g.drawing is True
    d._mascot_canvas(False)
    assert g.drawing is False


def test_every_tip_in_the_order_exists():
    from Lumina.mascot import IDEAS, TIP_ORDER, TIPS
    assert set(TIP_ORDER) <= set(TIPS)
    assert len(IDEAS) >= 5
    for text in list(TIPS.values()) + IDEAS:
        assert len(text) <= 160, text


# ---------------------------------------------------------------------------
# Canvas mode: docked in a main window, as inside Krita
# ---------------------------------------------------------------------------
def _krita_like(side="right"):
    """A main window with a central 'canvas' and the docker docked beside it."""
    app = _app()
    from PyQt5.QtCore import Qt
    from PyQt5.QtWidgets import QMainWindow, QWidget
    from Lumina.sphere_docker import SphereDocker
    win = QMainWindow()
    win.setCentralWidget(QWidget())
    d = SphereDocker()
    d._send_to_krita = lambda c: None
    area = Qt.RightDockWidgetArea if side == "right" else Qt.LeftDockWidgetArea
    win.addDockWidget(area, d)
    win.resize(1300, 900)
    win.show()
    for _ in range(10):
        app.processEvents()
    return win, d


def _settle(g, clock, seconds=3.0):
    for _ in range(int(seconds * 10)):
        clock.t += 0.1
        g._tick()


@requires_qt
@pytest.mark.parametrize("side", ["right", "left"])
def test_home_is_the_canvas_corner_by_the_docker(side):
    from PyQt5.QtCore import QPoint, QRect
    clock = Clock()
    win, d = _krita_like(side)
    g = _lumen(d, clock)
    assert g.canvas_mode and g.parent() is win
    central = win.centralWidget()
    canvas = QRect(central.mapTo(win, QPoint(0, 0)), central.size())
    assert canvas.contains(g.geometry())
    docker = QRect(d.mapTo(win, QPoint(0, 0)), d.size())
    near_docker = abs(g.geometry().center().x() - docker.center().x())
    far_side = abs(g.geometry().center().x() - (canvas.left() if side == "right"
                                                 else canvas.right()))
    assert near_docker < far_side
    assert g.geometry().center().y() > canvas.center().y()      # low corner


@requires_qt
def test_a_held_tip_beam_never_stays_lit_on_its_own():
    """The beam goes with its words: put the tip away any other way (a
    move, a pick-up, settings) and no stray arc is left in the panel."""
    clock = Clock()
    win, d = _krita_like()
    g = _lumen(d, clock)
    clock.t += 100
    assert g.tip("lamp") is True
    _settle(g, clock, 3.0)
    assert g.bubble.isVisible() and g.zap.isVisible() and g.zap.held
    g.hide_bubble()
    _settle(g, clock, 0.5)
    assert not g.zap.isVisible() and not g.zap.held
    g._tip_read()                                   # (a late click: nothing left to do)
    assert not g.zap.isVisible()


@requires_qt
def test_a_dragged_home_keeps_her_paws_clear_of_the_scrollbars():
    from PyQt5.QtCore import QPointF
    clock = Clock()
    win, d = _krita_like()
    g = _lumen(d, clock)
    cr = g._canvas_rect()
    pt = g._clamp_to_canvas(QPointF(cr.right() + 500, cr.bottom() + 500))
    assert cr.bottom() - (pt.y() + g.H / 2) >= g.HOME_INSET - 1
    assert cr.right() - (pt.x() + g.W / 2) >= g.HOME_INSET - 1
    top = g._clamp_to_canvas(QPointF(cr.left() - 500, cr.top() - 500))
    assert (top.y() - g.H / 2) - cr.top() >= g.TOP_INSET - 1    # ears clear of the tabs


@requires_qt
def test_a_tip_flies_to_its_control_then_home():
    from PyQt5.QtCore import QPoint
    clock = Clock()
    win, d = _krita_like()
    g = _lumen(d, clock)
    home = g.pos_f
    clock.t += 100
    assert g.tip("lamp") is True
    assert g.visiting and not g.bubble.isVisible()   # flash first, then fly
    _settle(g, clock, 1.6)
    # Arrived: it zaps the lamp row from where it hovers, then speaks.
    assert g.zap.isVisible()
    from PyQt5.QtCore import QRect as _R
    lamps_r = _R(d.light_type_row.mapTo(win, QPoint(0, 0)), d.light_type_row.size())
    assert g.zap.geometry().intersects(lamps_r)
    _settle(g, clock, 0.6)
    assert g.bubble.isVisible() and "form zones" in g.bubble.text
    lamps = d.light_type_row
    lamp_y = lamps.mapTo(win, QPoint(0, lamps.height() // 2)).y()
    assert abs(g.pos_f.y() - lamp_y) < 80
    # It stays, pointing, with the ring lit, until something is clicked...
    _settle(g, clock, 30.0)
    assert g.visiting and g.bubble.isVisible() and g.zap.isVisible() and g.zap.held
    assert not g.animating()                       # ...holding still: no repaints
    from PyQt5.QtGui import QImage
    img = QImage(g.zap.size(), QImage.Format_ARGB32)
    img.fill(0)
    g.zap.render(img)                              # the steady glow is really drawn
    lit = sum(1 for y in range(0, img.height(), 2) for x in range(0, img.width(), 2)
              if (img.pixel(x, y) >> 24) > 40)
    assert lit > 30
    from PyQt5.QtCore import QEvent, QPointF, Qt
    from PyQt5.QtGui import QMouseEvent
    from PyQt5.QtWidgets import QApplication
    press = QMouseEvent(QEvent.MouseButtonPress, QPointF(5, 5), Qt.LeftButton,
                        Qt.LeftButton, Qt.NoModifier)
    QApplication.sendEvent(d._sphere, press)       # a click anywhere (it still lands)
    QApplication.processEvents()
    _settle(g, clock, 1.5)
    assert not g.bubble.isVisible() and not g.zap.isVisible()
    assert not g.visiting and g.at_home
    assert (g.pos_f - home).manhattanLength() < 2


@requires_qt
def test_only_its_body_catches_the_mouse():
    from PyQt5.QtCore import Qt
    clock = Clock()
    win, d = _krita_like()
    g = _lumen(d, clock)
    assert g.testAttribute(Qt.WA_TransparentForMouseEvents)
    assert g.bubble.testAttribute(Qt.WA_TransparentForMouseEvents)
    assert g.hit.isVisible()
    assert g.hit.width() <= g.width() // 2 and g.hit.height() <= g.height() // 2
    assert g.geometry().contains(g.hit.geometry())


@requires_qt
def test_it_is_big_on_the_canvas_and_small_in_the_panel():
    clock = Clock()
    win, d = _krita_like()
    g = _lumen(d, clock)
    assert g.width() >= 100 and g.height() >= 85       # about Audra's cat
    d.setFloating(True)
    for _ in range(5):
        _app().processEvents()
    g.reperch()
    assert not g.canvas_mode and g.width() <= 60


class _Player:
    def __init__(self):
        self.played = []

    def __call__(self, path):
        self.played.append(os.path.basename(path).split("-")[1])


@requires_qt
def test_sounds_mark_the_moments_and_keep_quiet_while_drawing(tmp_path):
    clock = Clock()
    win, d = _krita_like()
    g = _lumen(d, clock)
    rec = _Player()
    g.sounds._player = rec
    g.sounds._folder = str(tmp_path)
    clock.t += 100
    g.tip("lamp")
    _settle(g, clock, 2.0)
    assert rec.played == ["chime", "zap"]
    g.note_canvas(True)
    g.pet()
    assert rec.played == ["chime", "zap"]          # silent while the pen is down
    g.note_canvas(False)
    clock.t += 10
    g.set_sound(False)
    g.pet()
    assert rec.played == ["chime", "zap"]
    from Lumina.mascot import Lumen
    from Lumina.sphere_docker import _settings
    assert Lumen(d, g._content, settings=_settings, clock=clock).sounds.enabled is False


def test_sound_files_are_small_quiet_wavs(tmp_path):
    import wave
    from Lumina.lumen_sound import SOUND_NAMES, Sounds
    s = Sounds(folder=str(tmp_path), player=lambda p: None)
    for name in SOUND_NAMES:
        path = s._path(name)
        with wave.open(path) as w:
            seconds = w.getnframes() / w.getframerate()
            assert 0.05 < seconds <= 0.6, (name, seconds)
            frames = w.readframes(w.getnframes())
        import struct
        peak = max(abs(v) for v in struct.unpack("<%dh" % (len(frames) // 2), frames))
        assert peak <= 0.25 * 32767, (name, peak)


def test_no_player_means_silence(tmp_path):
    from Lumina.lumen_sound import Sounds
    s = Sounds(folder=str(tmp_path), player=None)
    s._player = None
    assert s.play("chime") is False


@requires_qt
def test_pen_down_fades_it_on_the_canvas_and_cancels_a_visit():
    clock = Clock()
    win, d = _krita_like()
    g = _lumen(d, clock)
    clock.t += 100
    g.tip("lamp")
    _settle(g, clock, 0.4)                 # mid-flight
    g.note_canvas(True)
    assert not g.visiting and g.at_home
    _settle(g, clock, 0.5)
    assert g.alpha == pytest.approx(g.FADED)
    assert not g.hit.isVisible()


@requires_qt
def test_closing_the_docker_takes_it_out_of_the_main_window():
    from Lumina.mascot import Lumen
    clock = Clock()
    win, d = _krita_like()
    g = _lumen(d, clock)
    d._teardown()
    for _ in range(5):
        _app().processEvents()
    from PyQt5.QtCore import QCoreApplication, QEvent
    QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
    assert not [w for w in win.findChildren(Lumen)]


@requires_qt
def test_a_floating_docker_keeps_it_in_the_panel():
    clock = Clock()
    win, d = _krita_like()
    d.setFloating(True)
    for _ in range(5):
        _app().processEvents()
    g = _lumen(d, clock)
    assert not g.canvas_mode
    assert g.parent() is g._content


@requires_qt
def test_menu_is_opaque_and_popups_never_block_a_perch():
    from Lumina.mascot import MENU_QSS, _occupied
    from PyQt5.QtWidgets import QMenu
    assert "background-color" in MENU_QSS
    d = _docker()
    content = d._mascot._content
    menu = QMenu(content)
    menu.show()
    try:
        _occupied(content, set())          # must not trip over the pop-up
    finally:
        menu.close()


@requires_qt
def test_a_control_deleted_mid_scan_is_passed_over():
    # Python can clean up an old control between any two steps of the scan.
    from PyQt5 import sip
    from PyQt5.QtWidgets import QPushButton, QWidget
    from Lumina.mascot import _occupied
    _app()
    content = QWidget()
    content.resize(200, 200)

    class Sweeper(QPushButton):
        def isVisibleTo(self, other):
            if not sip.isdeleted(doomed):
                sip.delete(doomed)
            return super().isVisibleTo(other)

    first = Sweeper("a", content)
    doomed = QPushButton("b", content)
    last = QPushButton("c", content)
    for i, b in enumerate((first, doomed, last)):
        b.setGeometry(0, 40 * i, 60, 30)
    rects = _occupied(content, set())
    assert [r.top() for r in rects] == [0, 80]


@requires_qt
def test_a_panel_deleted_mid_scan_ends_the_search_quietly(monkeypatch):
    from PyQt5 import sip
    from Lumina import mascot
    d = _docker()
    g = _lumen(d, Clock())
    assert not g.canvas_mode

    def gone(*_args):
        sip.delete(g)
        raise RuntimeError("wrapped C/C++ object of type ColorSlider has been deleted")
    monkeypatch.setattr(mascot, "find_perches", gone)
    g.reperch()                            # no exception
    assert sip.isdeleted(g)


@requires_qt
def test_settings_sound_checkbox_drives_it():
    d = _docker()
    m = d._mascot
    d._settings_panel.sound_cb.setChecked(False)
    assert m.sounds.enabled is False
    d._settings_panel.sound_cb.setChecked(True)
    assert m.sounds.enabled is True


def test_tests_never_reach_the_speakers():
    from Lumina.lumen_sound import Sounds
    assert Sounds().available is False


@requires_qt
def test_panel_clicks_make_soft_sounds(tmp_path):
    d = _docker()
    rec = _Player()
    d._ui_sounds._player = rec
    d._ui_sounds._folder = str(tmp_path)
    d._ui_sounds._clock = Clock(0.0)
    steps = [("sparkle", lambda: d._select_target("light")),
             ("tick", lambda: d._on_light_type_changed("Spot")),
             ("bloom", lambda: d._on_preset_clicked("candle", True)),
             ("unbloom", lambda: d._on_preset_clicked("candle", True))]   # the lit one: off
    for i, (_name, action) in enumerate(steps):
        d._ui_sounds._clock.t = i * 1.0
        action()
    assert rec.played == [n for n, _a in steps]
    # Off in Settings: silent, and remembered.
    d._settings_panel.ui_sound_cb.setChecked(False)
    d._ui_sounds._clock.t = 50.0
    d._select_target("base")
    assert rec.played == [n for n, _a in steps]
    from Lumina.sphere_docker import SphereDocker
    assert SphereDocker()._ui_sounds.enabled is False


@requires_qt
def test_dragging_it_on_the_canvas_gives_it_a_new_home():
    from PyQt5.QtCore import QEvent, QPoint, QPointF, Qt
    from PyQt5.QtGui import QMouseEvent
    clock = Clock()
    win, d = _krita_like()
    g = _lumen(d, clock)
    start = QPointF(g.pos_f)

    def ev(kind, local):
        return QMouseEvent(kind, QPointF(local), Qt.LeftButton, Qt.LeftButton, Qt.NoModifier)
    centre = g.hit.rect().center()
    g._press(ev(QEvent.MouseButtonPress, centre))
    g._drag(ev(QEvent.MouseMove, centre + QPoint(-200, -150)))
    assert g.moving()
    g._release(ev(QEvent.MouseButtonRelease, centre + QPoint(-200, -150)))
    assert (g.pos_f - start).manhattanLength() > 300
    moved = QPointF(g.pos_f)
    # Its home is now there: a tip trip comes back to it, and so does a restart.
    assert (g.home_point() - moved).manhattanLength() < 3
    g2 = _lumen(d, clock)
    assert (g2.home_point() - moved).manhattanLength() < 3
    g2._back_to_corner()
    assert g2._home_frac is None


@requires_qt
def test_bubble_hides_while_it_hops_and_pops_back():
    clock = Clock()
    win, d = _krita_like()
    g = _lumen(d, clock)
    clock.t += 100
    g.idea(force=True)
    _settle(g, clock, 1.2)
    assert g.bubble.isVisible()
    g._play("hop", 0.5)
    clock.t += 0.1
    g._tick()
    assert not g.bubble.isVisible()          # hidden while it moves
    _settle(g, clock, 0.6)
    assert g.bubble.isVisible()               # back once it is steady


@requires_qt
def test_it_wanders_on_the_canvas_and_comes_home():
    clock = Clock()
    win, d = _krita_like()
    g = _lumen(d, clock)
    g._rng.seed(1)
    home = QPointF_(g.home_point())
    seen_away = False
    for _ in range(6):
        g._on_wander()
        for _ in range(120):
            clock.t += 0.1
            g._tick()
            if (g.pos_f - home).manhattanLength() > 20:
                seen_away = True
    assert seen_away
    assert (g.pos_f - home).manhattanLength() < 3 and g.at_home


def QPointF_(p):
    from PyQt5.QtCore import QPointF
    return QPointF(p)


@requires_qt
def test_the_star_fits_inside_its_frame_on_a_hop():
    clock = Clock()
    win, d = _krita_like()
    g = _lumen(d, clock)
    g._play("alert", 1.0)
    g._play("hop", 0.5)
    clock.t += 0.25                       # top of the hop
    img = g.grab().toImage()
    top_rows = [img.pixelColor(x, 0).alpha() for x in range(img.width())]
    assert max(top_rows) < 40, "something is cut off at the top"


@requires_qt
def test_the_lemon_and_a_knob_sound_when_they_start_to_sweat(tmp_path):
    d = _docker()
    rec = _Player()
    d._ui_sounds._player = rec
    d._ui_sounds._folder = str(tmp_path)
    d._ui_sounds._clock = Clock(0.0)
    lemon = d.cylinder
    lemon._active = True
    lemon._start_sweat()
    assert rec.played == ["sweat"]
    lemon._active = False
    d._ui_sounds._clock.t = 5.0
    lemon._start_sweat()                      # not held any more: silent
    assert rec.played == ["sweat"]
    d._sweating_slider = d.hue_row.slider
    d._slider_dragging = True
    d._ui_sounds._clock.t = 10.0
    d._start_slider_sweat()
    assert rec.played == ["sweat", "sweat"]


@requires_qt
def test_the_settings_popup_makes_soft_sounds(tmp_path):
    d = _docker()
    rec = _Player()
    d._ui_sounds._player = rec
    d._ui_sounds._folder = str(tmp_path)
    clock = Clock(0.0)
    d._ui_sounds._clock = clock
    panel = d._settings_panel

    def step(action):
        clock.t += 1.0
        action()
        _app().processEvents()
    step(panel.show)
    step(lambda: panel.hex_cb.setChecked(False))
    step(lambda: panel.hex_cb.setChecked(True))
    step(lambda: panel._set_quality(128, "Low"))
    step(panel.apply_btn.click)
    step(panel.hide)
    assert rec.played == ["open", "toggle_off", "toggle_on", "tick", "pick", "close"]
    # Restoring state into the popup is silent.
    before = list(rec.played)
    step(lambda: panel.sync_from(10, 20, 30, 200, True, hex_labels=False))
    assert rec.played == before


@requires_qt
def test_a_new_tip_drops_a_waiting_pet_reply():
    clock = Clock()
    win, d = _krita_like()
    g = _lumen(d, clock)
    clock.t += 100
    g._rng.random = lambda: 0.0            # the pet always answers
    g.pet()                                # "Hehe!" waits out the hop
    clock.t += 0.05
    g._tick()
    g.next_tip()                           # right-click > A tip, please
    seen = set()
    for _ in range(40):
        clock.t += 0.1
        g._tick()
        if g.bubble.isVisible():
            seen.add(g.bubble._text)
    from Lumina.mascot import PET_LINES
    assert len(seen) == 1 and not (seen & set(PET_LINES)), seen


@requires_qt
def test_mouth_moves_only_while_the_bubble_shows():
    clock = Clock()
    win, d = _krita_like()
    g = _lumen(d, clock)
    clock.t += 100
    g._play("hop", 0.5)
    clock.t += 0.1
    g._say("Hello there!", 5.0)            # said mid-hop: bubble waits
    assert not g.bubble.isVisible() and g._talk_until == 0.0
    _settle(g, clock, 0.7)
    assert g.bubble.isVisible() and g._talk_until > 0.0


@requires_qt
def test_a_wander_never_swallows_a_pending_idea():
    clock = Clock()
    win, d = _krita_like()
    g = _lumen(d, clock)
    clock.t += 100
    g.idea(force=True)                     # flash first; the words are pending
    pending = g._later
    g._on_wander()
    assert g._later is pending and g._flight is None
    _settle(g, clock, 1.0)
    assert g.bubble.isVisible()


# -- code-review regressions ---------------------------------------------------

@requires_qt
def test_a_tip_cut_short_by_the_pen_comes_back_later():
    from Lumina.sphere_docker import _settings
    clock = Clock()
    win, d = _krita_like()
    g = _lumen(d, clock)
    g._seen.discard("lamp")
    clock.t += 100
    assert g.tip("lamp")
    _settle(g, clock, 0.3)                 # chime done, words not up yet
    g.note_canvas(True)
    assert "lamp" not in g._seen
    assert "lamp" not in str(_settings().value("helper/seen", ""))
    assert g._pending == ("tip", "lamp")
    g.note_canvas(False)
    clock.t += 10
    g._retry_pending()
    _settle(g, clock, 2.5)
    assert "form zones" in g.bubble.text and "lamp" in g._seen


@requires_qt
def test_the_pen_mid_outing_sends_it_home_and_it_wanders_again():
    clock = Clock()
    win, d = _krita_like()
    g = _lumen(d, clock)
    g._rng.seed(1)
    home = QPointF_(g.home_point())
    g._rng.random = lambda: 0.1            # an outing
    g._on_wander()
    _settle(g, clock, 2.5)                 # out there, resting
    assert not g.at_home
    g.note_canvas(True)
    assert g.at_home and (g.pos_f - home).manhattanLength() < 2
    g.note_canvas(False)
    clock.t += 30
    g._fade_to(1.0, 0.01)
    _settle(g, clock, 0.5)
    g._on_wander()
    assert not g.at_home                   # off again


@requires_qt
def test_a_docker_closed_and_opened_again_gets_lumen_back():
    from Lumina.mascot import Lumen
    win, d = _krita_like()
    d.close()
    _app().processEvents()
    assert d._mascot is None
    d.show()
    for _ in range(5):
        _app().processEvents()
    assert isinstance(d._mascot, Lumen) and d._live_mascot() is not None


@requires_qt
def test_settings_sliders_do_not_rewrite_the_ini():
    d = _docker()
    saves = []
    d._mascot._save = lambda: saves.append(1)
    az = d._settings_panel.azimuth
    az.setValue((az.value() + 40) % 360)
    assert saves == []


@requires_qt
def test_hiding_it_stops_every_timer():
    clock = Clock()
    win, d = _krita_like()
    g = _lumen(d, clock)
    g._welcome.start(2500)
    g.set_enabled(False)
    from PyQt5.QtCore import QTimer
    running = [t for t in g.findChildren(QTimer) if t.isActive() and t is not g._relayout]
    assert running == []


@requires_qt
def test_a_lost_canvas_release_clears_drawing_on_return():
    d = _docker()
    g = d._mascot
    g.enabled = True
    g.note_canvas(True)
    assert g.drawing
    g.pointer_in(True)                     # no button held in tests
    assert not g.drawing


@requires_qt
def test_its_body_shows_a_hand_in_the_panel_too():
    from PyQt5.QtCore import Qt
    d = _docker()
    assert d._mascot.hit.cursor().shape() == Qt.PointingHandCursor


def test_sound_cache_is_per_user(tmp_path, monkeypatch):
    import tempfile
    from Lumina import lumen_sound
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path))
    folder = lumen_sound._cache_folder()
    if not sys.platform.startswith(("win", "darwin")):
        assert folder.startswith(str(tmp_path))
    assert not folder.startswith(tempfile.gettempdir() + os.sep + "lumina-lumen")
    snd = lumen_sound.Sounds(folder=str(tmp_path / "s"), player=lambda p: None)
    path = snd._path("chime")
    assert path and os.path.getsize(path) > 1000
    assert sorted(os.listdir(tmp_path / "s")) == ["lumen-chime-v5.wav"]


# -- wandering: panel visits and edge patrols ------------------------------------

def _docker_rect_in(win, d):
    from PyQt5.QtCore import QPoint, QRect
    return QRect(d.mapTo(win, QPoint(0, 0)), d.size())


@requires_qt
def test_it_pops_into_the_panel_touches_a_control_and_flies_back_out():
    from Lumina.mascot import TOUR_SCALE
    clock = Clock()
    win, d = _krita_like()
    g = _lumen(d, clock)
    home = QPointF_(g.home_point())
    assert g._tour()
    _settle(g, clock, 1.8)                 # arrived, touching
    dock = _docker_rect_in(win, d)
    assert dock.contains(g.pos_f.toPoint())
    assert g.S == pytest.approx(TOUR_SCALE)
    assert not g.hit.isVisible()           # never blocks a click in the panel
    assert "rub" in g._moves
    _settle(g, clock, 1.3)                 # touched, on its way out
    _settle(g, clock, 2.0)
    assert not dock.contains(g.pos_f.toPoint())
    assert g.S == pytest.approx(g.CANVAS_SCALE)
    _settle(g, clock, 5.0)
    assert g.at_home and (g.pos_f - home).manhattanLength() < 3


@requires_qt
def test_the_pointer_entering_the_panel_shoos_it_out():
    clock = Clock()
    win, d = _krita_like()
    g = _lumen(d, clock)
    assert g._tour()
    _settle(g, clock, 1.8)
    g.pointer_in(True)
    assert not g._touring
    _settle(g, clock, 2.0)
    assert not _docker_rect_in(win, d).contains(g.pos_f.toPoint())
    assert g.S == pytest.approx(g.CANVAS_SCALE)


@requires_qt
def test_the_pen_mid_visit_puts_it_home_full_size():
    clock = Clock()
    win, d = _krita_like()
    g = _lumen(d, clock)
    g._tour()
    _settle(g, clock, 1.0)
    g.note_canvas(True)
    assert g.at_home and not g._touring and g.S == pytest.approx(g.CANVAS_SCALE)
    assert (g.pos_f - QPointF_(g.home_point())).manhattanLength() < 2


@requires_qt
@pytest.mark.parametrize("trick", ["walk", "jump", "stretch"])
def test_a_trick_picked_mid_visit_brings_her_home_full_size_and_she_naps_clear_of_the_edges(
        trick):
    # Vye: picking a trick while the helper was in the panel sent it back
    # out on the canvas still small, and asleep it lay over the scrollbar
    from Lumina import mascot_skins
    from Lumina.mascot import TOUR_SCALE, DOZE_AFTER_S
    clock = Clock()
    win, d = _krita_like()
    g = _lumen(d, clock)
    g.skin = mascot_skins.get("luna")
    g._home_frac = None                        # home: the corner by the scrollbars
    g.set_size(150)
    try:
        assert g._tour()
        _settle(g, clock, 1.8)                 # in the panel, small, touching
        assert g.S == pytest.approx(TOUR_SCALE)
        g.antic(trick)
        _settle(g, clock, 15.0)
        assert not g._touring and g.S == pytest.approx(g.canvas_scale())
        assert g.at_home and (g.pos_f - QPointF_(g.home_point())).manhattanLength() < 3
        assert g._canvas_rect().contains(g.geometry())
        g._last_activity = g._last_canvas = clock.t - DOZE_AFTER_S - 1
        g._check_doze()                        # a yawn first...
        _settle(g, clock, 2.5)                 # ...then she curls up
        assert g.asleep
        assert g._canvas_rect().contains(g.geometry())
    finally:
        g.skin = mascot_skins.get("lumen")


@requires_qt
@pytest.mark.parametrize("size", [100, 150, 200])
def test_grown_back_at_once_it_is_moved_clear_of_the_edges(size):
    # (at a bigger helper size, grown in place it hung over the scrollbar)
    from Lumina.mascot import TOUR_SCALE
    clock = Clock()
    win, d = _krita_like()
    g = _lumen(d, clock)
    g._home_frac = None                        # home: the corner by the scrollbars
    g.set_size(size)
    g._set_scale(TOUR_SCALE)                   # small, by a stale spot near the corner
    g._touring = True
    g.at_home = True
    g._flight = None
    g.pos_f = QPointF_(g.home_point())
    g._place()
    g._end_tour_now()
    assert g.S == pytest.approx(g.canvas_scale())
    assert g._canvas_rect().contains(g.geometry())


@requires_qt
def test_patrols_keep_to_the_edges_near_the_docker():
    from PyQt5.QtCore import QPoint, QRect
    clock = Clock()
    win, d = _krita_like()
    g = _lumen(d, clock)
    g._rng.seed(3)
    central = win.centralWidget()
    canvas = QRect(central.mapTo(win, QPoint(0, 0)), central.size())
    home = g.home_point()
    for _ in range(40):
        p = g._edge_point()
        on_side = abs(p.x() - home.x()) < 2
        on_bottom = abs(p.y() - home.y()) < 2
        assert on_side or on_bottom, p
        assert canvas.contains(p.toPoint())
        # the bottom run stays in the docker's half of the canvas
        assert p.x() > canvas.center().x() - 1          # docker on the right


# -- bubble timer, jokes, chatter and antics -------------------------------------

@requires_qt
def test_a_bubble_timer_that_fires_early_rearms_instead_of_sticking():
    clock = Clock()
    win, d = _krita_like()
    g = _lumen(d, clock)
    clock.t += 100
    g._say("Hello!", 5.0)
    clock.t += 4.9                         # Qt's coarse timer: a little early
    g._bubble_done()
    assert g._bubble_text and g._bubble_timer.isActive()
    clock.t += 0.2
    g._bubble_done()
    assert not g._bubble_text and not g.bubble.isVisible()


@requires_qt
def test_a_missed_bubble_timer_is_caught_by_the_frame_tick():
    clock = Clock()
    win, d = _krita_like()
    g = _lumen(d, clock)
    clock.t += 100
    g._say("Hello!", 2.0)
    g._bubble_timer.stop()
    _settle(g, clock, 3.5)
    assert not g._bubble_text


@requires_qt
def test_a_joke_has_a_setup_a_beat_and_a_punchline():
    from Lumina.mascot import JOKES, JOKE_BEAT_S
    clock = Clock()
    win, d = _krita_like()
    g = _lumen(d, clock)
    clock.t += 100
    assert g.joke(force=True)
    _settle(g, clock, 1.2)
    setups = {a for a, _b in JOKES}
    punches = {b for _a, b in JOKES}
    assert g._bubble_text in setups
    _settle(g, clock, JOKE_BEAT_S + 1.2)
    assert g._bubble_text in punches


@requires_qt
def test_it_chats_now_and_then_but_never_soon_after_a_stroke():
    from Lumina.mascot import CHATTER, JOKES
    clock = Clock()
    win, d = _krita_like()
    g = _lumen(d, clock)
    g._fade_to(1.0, 0.01)
    _settle(g, clock, 0.3)
    g._last_canvas = clock.t - 5           # drew five seconds ago
    g._on_chat()
    _settle(g, clock, 1.0)
    assert not g._bubble_text
    clock.t += 60
    g._rng.random = lambda: 0.9            # a remark, not a joke
    g._on_chat()
    _settle(g, clock, 0.6)
    assert g._bubble_text in CHATTER
    assert g._chat.isActive()              # and it plans the next one


@requires_qt
def test_chatty_off_means_no_unasked_remarks_and_is_remembered():
    from Lumina.mascot import Lumen
    from Lumina.sphere_docker import _settings
    clock = Clock()
    win, d = _krita_like()
    g = _lumen(d, clock)
    g._chatty_from_menu(False)
    clock.t += 300
    g._on_chat()
    _settle(g, clock, 1.0)
    assert not g._bubble_text
    assert g.joke(force=True)              # asked for: still yes
    again = Lumen(d, g._content, settings=_settings, clock=clock)
    assert again.chatty is False
    again.dispose()
    g._chatty_from_menu(True)


@requires_qt
@pytest.mark.parametrize("name", ["spin", "dance", "sneeze", "stretch", "scan"])
def test_every_antic_plays_draws_and_ends(name):
    clock = Clock()
    win, d = _krita_like()
    g = _lumen(d, clock)
    g._fade_to(1.0, 0.01)
    _settle(g, clock, 0.3)
    assert g.antic(name) == name
    for _ in range(30):
        clock.t += 0.1
        g._tick()
        g.grab()                           # paints every frame without error
    assert name not in g._moves and g._later is None


@requires_qt
def test_antics_wait_while_it_is_busy():
    clock = Clock()
    win, d = _krita_like()
    g = _lumen(d, clock)
    g._say("Busy talking", 5.0)
    g._on_antic()
    assert not set(g._moves) & set(g.ANTICS)
    assert g._antic_timer.isActive()


# -- the panel: captions, header sounds, right-click menu ------------------------

@requires_qt
def test_captions_click_their_buttons():
    d = _docker()
    clicked = []
    d._preset_btns[0].clicked.connect(lambda _c=False: clicked.append("preset"))
    from PyQt5.QtCore import QPoint, QEvent, Qt
    from PyQt5.QtGui import QMouseEvent
    ev = QMouseEvent(QEvent.MouseButtonPress, QPoint(2, 2), Qt.LeftButton,
                     Qt.LeftButton, Qt.NoModifier)
    d._preset_caps[0].mousePressEvent(ev)
    assert clicked == ["preset"]
    cap = d.light_type_row.captions[2]               # "Spot"
    cap.mousePressEvent(ev)
    assert d.light_type_row.mode() == "Spot"


@requires_qt
def test_header_controls_have_sounds(tmp_path):
    from PyQt5.QtCore import QPoint, QEvent, Qt
    from PyQt5.QtGui import QMouseEvent
    d = _docker()
    rec = _Player()
    d._ui_sounds._player = rec
    d._ui_sounds._folder = str(tmp_path)
    d._ui_sounds._clock = Clock(0.0)
    ev = QMouseEvent(QEvent.MouseButtonPress, QPoint(2, 2), Qt.LeftButton,
                     Qt.LeftButton, Qt.NoModifier)
    steps = [("undo", lambda: d._on_prev_swatch_pressed(ev)),
             ("set", lambda: d._on_current_swatch_pressed(ev)),
             ("dropper", d._on_eyedropper_tool),
             ("toggle_on", d._toggle_hex_lock),
             ("toggle_off", d._toggle_hex_lock),
             ("copy", lambda: d._on_hex_pressed("prev", ev))]
    for i, (_n, act) in enumerate(steps):
        d._ui_sounds._clock.t = i * 1.0
        act()
    assert rec.played == [n for n, _a in steps]
    assert d._hex_prev.text() == "copied"


@requires_qt
def test_right_click_menu_has_the_shortcuts_and_they_work():
    d = _docker()
    menu = d._build_context_menu()

    def find(m, text):
        for a in m.actions():
            if a.text() == text:
                return a
            if a.menu() is not None:
                hit = find(a.menu(), text)
                if hit is not None:
                    return hit
        return None
    for text in ("Eyedropper", "Use Base as the brush colour", "Undo", "Redo",
                 "Edit Shade", "Edit Base", "Edit Light", "Compact panel",
                 "Sound effects", "Show helper", "Settings...",
                 "Yes, reset colours and lighting", "Candle", "Spot"):
        assert find(menu, text) is not None, text
    find(menu, "Edit Light").trigger()
    assert d._active_target == "light"
    find(menu, "Spot").trigger()
    assert d.light_type_row.mode() == "Spot"
    find(menu, "Candle").trigger()
    assert d._active_preset == "candle"
    menu = d._build_context_menu()
    assert find(menu, "Turn the preset off") is not None
    was = d._settings_panel.compact_cb.isChecked()
    find(menu, "Compact panel").trigger()
    assert d._settings_panel.compact_cb.isChecked() is (not was)
    find(menu, "Compact panel").trigger()
    from PyQt5.QtWidgets import QApplication
    QApplication.clipboard().setText("#336699")
    menu = d._build_context_menu()
    paste = [a for a in menu.actions() if a.text().startswith("Paste")][0]
    assert paste.isEnabled() and "#336699" in paste.text()
    paste.trigger()
    assert d._targets["light"].name() == "#336699"
    QApplication.clipboard().setText("not a colour")
    menu = d._build_context_menu()
    paste = [a for a in menu.actions() if a.text().startswith("Paste")][0]
    assert paste.isEnabled()                # always clickable
    paste.trigger()
    assert "Nothing to paste" in d._readout.text()
    assert d._targets["light"].name() == "#336699"
    # Settings opens a moment after the menu has gone, and stays open
    import Lumina.sphere_docker as _SD
    later = []
    real_single_shot = _SD.QTimer.singleShot
    _SD.QTimer.singleShot = staticmethod(lambda ms, fn: later.append((ms, fn)))
    try:
        find(d._build_context_menu(), "Settings...").trigger()
    finally:
        _SD.QTimer.singleShot = real_single_shot
    assert later and later[0][0] > 0       # not while the menu is still closing
    later[0][1]()
    _app().processEvents()
    assert d._settings_panel.isVisible()
    d._settings_panel.hide()


@requires_qt
def test_right_click_menu_offers_the_sponsor_page(monkeypatch):
    import Lumina.sphere_docker as _SD
    d = _docker()
    acts = [a for a in d._build_context_menu().actions() if not a.isSeparator()]
    support = acts[-1]                      # last, out of the way
    assert support.text() == "Support Lumina \u2665" and support.isEnabled()
    opened = []
    monkeypatch.setattr(_SD.QDesktopServices, "openUrl",
                        staticmethod(lambda url: opened.append(url.toString()) or True))
    support.trigger()
    assert opened == ["https://github.com/sponsors/Vyeche"]
    monkeypatch.setattr(_SD.QDesktopServices, "openUrl", staticmethod(lambda url: False))
    support.trigger()
    assert "github.com/sponsors/Vyeche" in d._readout.text()


@requires_qt
def test_right_click_on_lumen_opens_only_its_own_menu():
    from PyQt5.QtCore import QPoint
    from PyQt5.QtGui import QContextMenuEvent
    d = _docker()
    ev = QContextMenuEvent(QContextMenuEvent.Mouse, QPoint(2, 2))
    d._mascot.hit.contextMenuEvent(ev)
    assert ev.isAccepted()


@requires_qt
def test_the_helpers_menu_switches_helper_and_offers_luna_a_walk(monkeypatch):
    import Lumina.mascot as M
    from PyQt5.QtCore import QPoint
    from Lumina import mascot_skins
    clock = Clock()
    win, d = _krita_like()
    g = _lumen(d, clock)
    shown = []
    monkeypatch.setattr(M.QMenu, "exec_", lambda self, *a: shown.append(self))

    def sub(menu, title):
        return next(a.menu() for a in menu.actions() if a.text() == title)
    try:
        g._menu(QPoint(0, 0))
        helpers = sub(shown[-1], "Change helper")
        names = {a.text().split(":")[0]: a for a in helpers.actions()}
        assert set(names) == {"Lumen", "Luna"} and names["Lumen"].isChecked()
        assert "Walk" not in [a.text() for a in sub(shown[-1], "Do a trick").actions()]
        names["Luna"].trigger()
        assert g.skin.key == "luna"
        g._menu(QPoint(0, 0))
        tricks = [a.text() for a in sub(shown[-1], "Do a trick").actions()]
        assert tricks[0] == "Walk"
        sub(shown[-1], "Change helper").actions()[0].trigger()       # and back
        assert g.skin.key == "lumen"
    finally:
        g.skin = mascot_skins.get("lumen")


@requires_qt
def test_luna_walks_out_along_the_floor_and_home_again():
    from Lumina import mascot_skins
    clock = Clock()
    win, d = _krita_like()
    g = _lumen(d, clock)
    g.skin = mascot_skins.get("luna")
    try:
        _settle(g, clock, 0.5)
        home = g.home_point()
        assert g.antic("walk") == "walk"
        start, end = g._flight[0], g._flight[1]
        assert end.y() == start.y() and abs(end.x() - start.x()) > 60 * g.S    # level: a walk
        assert "crouch" not in g._moves                                      # not a pounce
        _settle(g, clock, 12.0)
        assert g._flight is None and (g.pos_f - home).manhattanLength() < 2
    finally:
        g.skin = mascot_skins.get("lumen")


@requires_qt
@pytest.mark.parametrize("key", ["lumen", "luna"])
def test_the_whole_helper_catches_clicks_and_its_bubble_sits_close(key):
    from PyQt5.QtCore import QPoint
    from Lumina import mascot_skins
    clock = Clock()
    win, d = _krita_like()
    g = _lumen(d, clock)
    g.set_skin(key)
    try:
        _settle(g, clock, 1.5)
        g._sync_hit()
        sk = g.skin
        pad = g.hit.geometry()
        # the pad covers the body as drawn: head to paws
        for y in (sk.hit[1] + 1, 0.0, sk.hit[3] - 1):
            at = QPoint(int(g.pos_f.x()), int(g.pos_f.y() + (g.BODY_DY + y) * g.S))
            assert pad.contains(at), (y, pad, at)
        if key == "luna":                      # below her head: her body and paws
            assert pad.bottom() >= g.pos_f.y() + (g.BODY_DY + 20) * g.S
        g._say("A tip about the sphere.", 3.0)
        assert g.bubble.isVisible()
        b = g.bubble.geometry()
        assert b.bottom() < g.pos_f.y()        # above: just clear of its ears or antennae
        top = g.pos_f.y() + (g.BODY_DY + sk.top) * g.S
        assert top - g.BUBBLE_GAP - 3 <= b.bottom() <= top
        assert g.bubble._font.pixelSize() >= 14
    finally:
        g.set_skin("lumen")


# -- dropping it into the panel and back out -------------------------------------

@requires_qt
def test_the_panel_relayouting_mid_carry_does_not_strand_the_drag():
    """Lifting it out of the panel makes the panel relayout; that used to
    move the hit pad (losing the mouse), so it was carried for ever."""
    from PyQt5.QtCore import QEvent, QPoint, QPointF, Qt
    from PyQt5.QtGui import QMouseEvent
    clock = Clock()
    win, d = _krita_like()
    g = _lumen(d, clock)

    def ev(kind, local):
        return QMouseEvent(kind, QPointF(local), Qt.LeftButton, Qt.LeftButton, Qt.NoModifier)
    g._live_in_panel(QPointF(_docker_rect_in(win, d).center()))
    _settle(g, clock, 2.0)
    grab = g.hit.rect().center()
    out = QPoint(-int(g.pos_f.x()) - 80, 0)
    g._press(ev(QEvent.MouseButtonPress, grab))
    g._drag(ev(QEvent.MouseMove, grab + out))
    pad_parent = g.hit.parent()
    g.reperch()                                   # what the relayout timer would run
    assert g.hit.parent() is pad_parent and g.hit.isVisible() and g._lifted is not None
    assert g._relayout.isActive()                 # ...it waits for the drop instead
    g._release(ev(QEvent.MouseButtonRelease, grab + out))
    assert g.canvas_mode and g._drag_from is None and g._lifted is None
    _settle(g, clock, 1.0)
    assert g.hit.isVisible()                      # it can be picked up again
    g._back_to_corner()


@requires_qt
@pytest.mark.parametrize("skin", ["lumen", "luna"])
def test_relayouts_during_a_trip_do_not_restart_it(skin):
    """A panel that keeps relayouting while it travels home (each relayout
    re-perching) must not start the trip over every time: it got stuck
    crouching or flying in place, never landing."""
    from PyQt5.QtCore import QPointF
    clock = Clock()
    win, d = _krita_like()
    g = _lumen(d, clock)
    g.set_skin(skin)
    g._live_on_canvas()
    _settle(g, clock, 2.0)
    g._live_in_panel(QPointF(_docker_rect_in(win, d).center()))
    assert g._flight is not None
    for _ in range(200):                     # a relayout every 0.12 s, for 24 s
        clock.t += 0.12
        g._tick()
        g.reperch()
        if g._flight is None:
            break
    assert g._flight is None and g.perch is not None
    assert (g.pos_f - QPointF(g.perch.centre)).manhattanLength() <= 2
    g._back_to_corner()


@requires_qt
def test_a_drag_whose_mouse_is_lost_is_set_down_not_carried_for_ever():
    from PyQt5.QtCore import QEvent, QPoint, QPointF, Qt
    from PyQt5.QtGui import QMouseEvent
    from PyQt5.QtWidgets import QApplication
    clock = Clock()
    win, d = _krita_like()
    g = _lumen(d, clock)

    def ev(kind, local):
        return QMouseEvent(kind, QPointF(local), Qt.LeftButton, Qt.LeftButton, Qt.NoModifier)
    c = g.hit.rect().center()
    g._press(ev(QEvent.MouseButtonPress, c))
    g._drag(ev(QEvent.MouseMove, c + QPoint(-40, -20)))
    assert g._dragged
    g.hit.hide()                                  # the pad lost the mouse
    QApplication.processEvents()
    assert g._drag_from is None and not g._dragged
    clock.t += 5.0
    g._tick()
    assert g._carry_mood is None                  # no fretting about being held


@requires_qt
def test_closing_the_panel_while_dragging_the_helper_is_clean(monkeypatch):
    # The hidden hit pad asked for the helper to be set down in a panel that
    # was already gone, and Krita showed an error.
    from PyQt5.QtCore import QEvent, QPoint, QPointF, Qt, QTimer
    from PyQt5.QtGui import QMouseEvent
    app = _app()
    clock = Clock()
    win, d = _krita_like()
    g = _lumen(d, clock)
    _settle(g, clock, 2.0)
    lost = []
    real = type(g)._grab_lost
    monkeypatch.setattr(type(g), "_grab_lost",
                        lambda self: (lost.append(self._drag_from), real(self)))

    def ev(kind, at):
        return QMouseEvent(kind, QPointF(at), Qt.LeftButton, Qt.LeftButton,
                           Qt.NoModifier)
    c = g.hit.rect().center()
    g._press(ev(QEvent.MouseButtonPress, c))
    g._drag(ev(QEvent.MouseMove, c + QPoint(-40, -20)))
    assert g._dragged and g._drag_from is not None
    d.close()
    # The queued call, if there is one, runs before this one
    done = []
    QTimer.singleShot(0, lambda: done.append(1))
    while not done:
        app.processEvents()
    assert lost == [] and g._drag_from is None


@requires_qt
def test_a_removed_helper_lets_go_of_the_panel(request):
    # PyQt5 5.15.13 kept every closed panel in memory through its helper.
    import gc
    import logging
    import weakref
    # pytest keeps logged errors, and their frames would hold the panel
    logging.disable(logging.CRITICAL)
    request.addfinalizer(lambda: logging.disable(logging.NOTSET))
    app = _app()
    d = _docker()
    g = d._mascot
    g.dispose()
    assert g._docker is None and g._content is None and g._host is None
    assert g.hit._owner is None
    g.dispose()                                   # twice is harmless
    panel = weakref.ref(d)
    del d, g
    for _ in range(5):
        app.processEvents()
    gc.collect()
    assert panel() is None


@requires_qt
def test_carried_out_of_the_panel_and_back_in_it_stays_in_the_panel():
    from PyQt5.QtCore import QEvent, QPoint, QPointF, Qt
    from PyQt5.QtGui import QMouseEvent
    clock = Clock()
    win, d = _krita_like()
    g = _lumen(d, clock)

    def ev(kind, local):
        return QMouseEvent(kind, QPointF(local), Qt.LeftButton, Qt.LeftButton, Qt.NoModifier)
    g._live_in_panel(QPointF(_docker_rect_in(win, d).center()))
    _settle(g, clock, 2.0)
    assert not g.canvas_mode
    grab = g.hit.rect().center()
    out = QPoint(-int(g.pos_f.x()) - 80, 0)
    g._press(ev(QEvent.MouseButtonPress, grab))
    g._drag(ev(QEvent.MouseMove, grab + out))          # out past the edge...
    assert g.parent() is win and g.isVisible()
    g._drag(ev(QEvent.MouseMove, grab + QPoint(3, 6)))  # ...and back in
    g._release(ev(QEvent.MouseButtonRelease, grab + QPoint(3, 6)))
    assert not g.canvas_mode and g.parent() is g._content and g._lifted is None
    _settle(g, clock, 2.0)
    assert g.isVisible() and g.perch is not None
    g._back_to_corner()


@requires_qt
def test_drop_it_on_the_docker_and_it_lives_in_the_panel_then_drag_it_out():
    from PyQt5.QtCore import QEvent, QPoint, QPointF, Qt
    from PyQt5.QtGui import QMouseEvent
    clock = Clock()
    win, d = _krita_like()
    g = _lumen(d, clock)

    def ev(kind, local):
        return QMouseEvent(kind, QPointF(local), Qt.LeftButton, Qt.LeftButton, Qt.NoModifier)
    dock = _docker_rect_in(win, d)
    target = QPoint(dock.center().x(), dock.top() + dock.height() // 3)
    grab = g.hit.rect().center()
    offset = target - g.hit.mapTo(win, grab)
    g._press(ev(QEvent.MouseButtonPress, grab))
    g._drag(ev(QEvent.MouseMove, grab + offset))
    assert dock.contains(g.pos_f.toPoint())        # it can be carried over the docker
    g._release(ev(QEvent.MouseButtonRelease, grab + offset))
    assert not g.canvas_mode and g.parent() is g._content
    assert g.S == pytest.approx(1.0) and g.perch is not None
    _settle(g, clock, 1.5)
    assert g.isVisible()
    # Remembered: a restart keeps it in the panel even though it is docked.
    g = _lumen(d, clock)
    assert not g.canvas_mode
    # Dragged out past the panel's edge: back on the canvas, where it was let go.
    grab = g.hit.rect().center()
    out = QPoint(-int(g.pos_f.x()) - 80, 0)      # past the panel's left edge
    g._press(ev(QEvent.MouseButtonPress, grab))
    g._drag(ev(QEvent.MouseMove, grab + out))
    # carried over the window, not clipped by the panel on the way out
    assert g.parent() is win and g.isVisible() and g.hit.parent() is g._content
    assert not _docker_rect_in(win, d).contains(g.pos_f.toPoint())
    g._release(ev(QEvent.MouseButtonRelease, grab + out))
    assert g.canvas_mode and g.parent() is win and g.S == pytest.approx(g.CANVAS_SCALE)
    central = win.centralWidget()
    from PyQt5.QtCore import QRect
    assert QRect(central.mapTo(win, QPoint(0, 0)), central.size()).contains(
        g.pos_f.toPoint())
    assert not g._panel_home
    g._back_to_corner()


@requires_qt
def test_menu_moves_it_into_the_panel_and_out_again():
    clock = Clock()
    win, d = _krita_like()
    g = _lumen(d, clock)
    assert g._live_in_panel(QPointF_(_docker_rect_in(win, d).center()))
    assert not g.canvas_mode and g._panel_home
    g._live_on_canvas()
    assert g.canvas_mode and g.at_home and not g._panel_home


@requires_qt
def test_no_room_in_the_panel_sends_it_back_to_the_canvas():
    import Lumina.mascot as M
    clock = Clock()
    win, d = _krita_like()
    g = _lumen(d, clock)
    real = M.find_perches
    M.find_perches = lambda *a, **k: []
    try:
        assert not g._live_in_panel(QPointF_(_docker_rect_in(win, d).center()))
    finally:
        M.find_perches = real
    assert g.canvas_mode and not g._panel_home


# -- tricks, the idle limit, popup ripples, the eyedropper toggle ---------------

@requires_qt
@pytest.mark.parametrize("name", ["juggle", "faint", "zoomies", "bounce", "destruct"])
def test_every_trick_plays_draws_and_comes_home(name):
    clock = Clock()
    win, d = _krita_like()
    g = _lumen(d, clock)
    g._fade_to(1.0, 0.01)
    _settle(g, clock, 0.3)
    home = QPointF_(g.home_point())
    assert g.antic(name) == name
    for _ in range(150):
        clock.t += 0.1
        g._tick()
        g.grab()
    assert g.at_home and (g.pos_f - home).manhattanLength() < 3
    assert name not in g._moves and g._later is None and g._flight is None


@requires_qt
@pytest.mark.parametrize("name", ["faint", "zoomies", "bounce", "destruct"])
def test_a_trick_picked_while_luna_naps_wakes_her_first(name):
    from Lumina import mascot_skins
    clock = Clock()
    win, d = _krita_like()
    g = _lumen(d, clock)
    g.skin = mascot_skins.get("luna")
    g._fade_to(1.0, 0.01)
    _settle(g, clock, 0.3)
    home = QPointF_(g.home_point())
    g._fall_asleep()
    assert g.antic(name) == name
    assert not g.asleep                  # eyes open: not a faint in her sleep
    for _ in range(150):
        clock.t += 0.1
        g._tick()
        g.grab()
    assert g.at_home and (g.pos_f - home).manhattanLength() < 3
    assert name not in g._moves and g._later is None and g._flight is None


@requires_qt
@pytest.mark.parametrize("first", ["walk", "jump", "zoomies", "faint"])
def test_a_trick_picked_mid_way_through_another_plays_out(first):
    # Vye: "sometimes nothing works when I click on the trick": a walk's next
    # step and the trick's own follow-up shared one slot, so a self-destruct
    # picked mid-walk stopped at "2..." while she walked on
    from Lumina import mascot_skins
    clock = Clock()
    win, d = _krita_like()
    g = _lumen(d, clock)
    g.skin = mascot_skins.get("luna")
    g._fade_to(1.0, 0.01)
    _settle(g, clock, 0.3)
    g.antic(first)
    _settle(g, clock, 0.5)
    g.antic("destruct")
    said, poof = set(), 0.0
    for _ in range(120):
        clock.t += 0.1
        g._tick()
        poof = max(poof, g._prog("destruct") or 0.0)
        said.add(g._bubble_text)
    assert poof > 0.9 and "...just kidding!" in said, (first, poof, said)
    assert "faint" not in g._moves


@requires_qt
def test_lunas_zoomies_dash_and_her_bounce_goes_wall_to_wall():
    # Vye: "Zoomies does nothing. Bounce off the walls doesn't do anything":
    # for her they were a plain walk and three small hops mid-floor
    from PyQt5.QtCore import QPoint, QRect
    from Lumina import mascot_skins
    for name in ("zoomies", "bounce"):
        clock = Clock()
        win, d = _krita_like()
        g = _lumen(d, clock)
        g.skin = mascot_skins.get("luna")
        g._fade_to(1.0, 0.01)
        _settle(g, clock, 0.3)
        central = win.centralWidget()
        canvas = QRect(central.mapTo(win, QPoint(0, 0)), central.size())
        g.antic(name)
        xs, t = [], 0.0
        while g._flight is not None or t < 0.5:
            clock.t += 0.05
            t += 0.05
            g._tick()
            xs.append(g.pos_f.x())
            if name == "zoomies" and not g._walking:
                break                              # back home
        if name == "zoomies":
            gone = sum(abs(b - a) for a, b in zip(xs, xs[1:]))
            assert gone / g.S / t > 75, gone / g.S / t       # her walk was about 42
        else:
            w = g._rest_wh()[0]
            assert min(xs) < canvas.left() + w and max(xs) > canvas.right() - w


@requires_qt
def test_luna_turns_round_instead_of_snapping():
    # Vye: at the end of her stretch she snapped from side-on to facing you
    from Lumina import mascot_skins
    clock = Clock()
    win, d = _krita_like()
    g = _lumen(d, clock)
    g.skin = mascot_skins.get("luna")
    g._fade_to(1.0, 0.01)
    _settle(g, clock, 0.3)
    g.antic("stretch")
    _settle(g, clock, 1.0)
    while "bow" in g._moves:
        clock.t += 0.02
        g._tick()
        g.grab()
    g.grab()
    assert g._view == (False, 0.0) and clock.t - g._view_t < 0.1   # turning now


@requires_qt
def test_nothing_unasked_cuts_into_a_trick():
    # seen live: a wander walked Luna off a second into the stretch you'd
    # picked, so the trick seemed to do nothing
    from Lumina import mascot_skins
    clock = Clock()
    win, d = _krita_like()
    g = _lumen(d, clock)
    g.skin = mascot_skins.get("luna")
    g._fade_to(1.0, 0.01)
    _settle(g, clock, 0.3)
    g.antic("stretch")
    _settle(g, clock, 1.2)                   # (past her yawn: nothing else waits)
    g._rng.random = lambda: 0.1             # the roll that walks her off
    g._on_wander()
    g._on_antic()
    assert "bow" in g._moves and g._flight is None


def _edge_ink(img, band: int = 2, floor: bool = True) -> int:
    """How many solid pixels touch the image's edges (the bottom one, her
    floor, only if ``floor``)."""
    from PyQt5.QtGui import QColor
    w, h = img.width(), img.height()
    n = 0
    for x in range(w):
        for y in list(range(band)) + (list(range(h - band, h)) if floor else []):
            n += QColor.fromRgba(img.pixel(x, y)).alpha() > 200
    for y in range(h):
        for x in list(range(band)) + list(range(w - band, w)):
            n += QColor.fromRgba(img.pixel(x, y)).alpha() > 200
    return n


@requires_qt
@pytest.mark.parametrize("right", [True, False])
def test_luna_faints_inside_her_frame(right, monkeypatch):
    # toppled about her feet she swung out past the frame: her tail or
    # paws were cut off at its edge
    from Lumina import mascot_skins
    clock = Clock()
    win, d = _krita_like()
    g = _lumen(d, clock)
    g.skin = mascot_skins.get("luna")
    monkeypatch.setattr(g, "_docker_on_right_safe", lambda: right)
    g._fade_to(1.0, 0.01)
    _settle(g, clock, 0.3)
    g.antic("faint")
    worst = 0
    for _ in range(28):
        clock.t += 0.1
        g._tick()
        p = g._prog("faint")
        lying = p is not None and 0.35 <= p < 0.8     # (wobbling, her paws press the floor)
        worst = max(worst, _edge_ink(g.grab().toImage(), band=1, floor=lying))
    assert worst == 0


@requires_qt
def test_bounce_hits_a_canvas_corner():
    from PyQt5.QtCore import QPoint, QRect
    clock = Clock()
    win, d = _krita_like()
    g = _lumen(d, clock)
    central = win.centralWidget()
    canvas = QRect(central.mapTo(win, QPoint(0, 0)), central.size())
    g.antic("bounce")
    corner = g._flight[1]
    assert abs(corner.x() - (canvas.left() + 8 + g.W / 2)) < 2     # docker on the right
    assert abs(corner.y() - (canvas.top() + 8 + g.H / 2)) < 2
    assert g._arc == 0.0                                          # straight lines


@requires_qt
def test_self_destruct_counts_down_poofs_and_comes_back():
    clock = Clock()
    win, d = _krita_like()
    g = _lumen(d, clock)
    g.antic("destruct")
    assert "3" in g._bubble_text
    _settle(g, clock, 0.9)
    assert g._bubble_text.startswith("2")
    _settle(g, clock, 0.8)
    assert g._bubble_text.startswith("1")
    _settle(g, clock, 0.9)
    assert not g._bubble_text and 0.55 <= g._prog("destruct") < 0.75   # *poof*
    g.grab()
    _settle(g, clock, 2.0)
    assert "kidding" in g._bubble_text


@requires_qt
def test_it_stops_bobbing_after_a_while_so_krita_is_left_alone():
    from Lumina.mascot import HOVER_AFTER_S
    clock = Clock()
    win, d = _krita_like()
    g = _lumen(d, clock)
    g._fade_to(1.0, 0.01)
    g._play("blink", 0.2)
    _settle(g, clock, 1.0)
    assert g.hovering() and g._frame.isActive()
    _settle(g, clock, HOVER_AFTER_S + 1.0)
    assert not g.hovering() and not g._frame.isActive()
    g.antic("spin")                         # anything at all wakes it again
    assert g._frame.isActive()


@requires_qt
def test_the_trick_menu_lists_them():
    clock = Clock()
    win, d = _krita_like()
    g = _lumen(d, clock)
    assert {n for _l, n in g.TRICKS} == {"spin", "dance", "sneeze", "juggle", "faint",
                                        "zoomies", "bounce", "destruct"}


@requires_qt
def test_settings_popup_ripples_on_its_own_controls():
    d = _docker()
    panel = d._settings_panel
    panel.show()
    _app().processEvents()
    panel.compact_cb.setChecked(not panel.compact_cb.isChecked())
    assert panel._ripple.isVisible()
    panel._ripple.hide()
    d._ripple_slider(panel.azimuth)
    assert panel._ripple.isVisible()
    panel.compact_cb.setChecked(not panel.compact_cb.isChecked())
    panel.hide()


@requires_qt
def test_a_second_click_on_the_eyedropper_turns_it_off(tmp_path):
    d = _docker()
    rec = _Player()
    d._ui_sounds._player = rec
    d._ui_sounds._folder = str(tmp_path)
    d._ui_sounds._clock = Clock(0.0)
    d._sampler_prev_tool = "KritaSelected/KisToolBrush"   # armed, as in Krita
    d._eyedropper_btn.setChecked(True)
    d._eyedropper_btn.click()                              # the user clicks it again
    assert not d._eyedropper_btn.isChecked()
    assert d._sampler_prev_tool is None
    assert rec.played == ["toggle_off"]


@requires_qt
def test_active_tool_is_read_from_the_toolbox_not_toolbar_toggles():
    from PyQt5.QtWidgets import QAction, QDockWidget, QMainWindow, QToolButton
    from Lumina.sphere_docker import SphereDocker
    _app()
    win = QMainWindow()
    toggle = QAction("Main toolbar", win)
    toggle.setObjectName("mainToolBar")          # checked, has "Tool" in its name
    toggle.setCheckable(True)
    toggle.setChecked(True)
    box = QDockWidget("Toolbox", win)
    box.setObjectName("ToolBox")
    holder = QtWidgets.QWidget(box)
    for name, on in (("KritaShape/KisToolBrush", False),
                     ("KritaSelected/KisToolColorSampler", True)):
        b = QToolButton(holder)
        b.setObjectName(name)
        b.setCheckable(True)
        b.setChecked(on)

    class _Win:
        def qwindow(self):
            return win

    class _App:
        def activeWindow(self):
            return _Win()

        def actions(self):
            return [toggle]
    assert SphereDocker._active_tool_name(_App()) == "KritaSelected/KisToolColorSampler"


# -- choosing a helper, its size, the bold readout ------------------------------

@requires_qt
def test_two_helpers_to_choose_from_and_every_one_draws_every_pose():
    from Lumina import mascot_skins
    keys = [s.key for s in mascot_skins.choices()]
    assert keys[:2] == ["lumen", "luna"]
    from PyQt5.QtGui import QImage, QPainter, QColor
    for skin in mascot_skins.choices():
        for pose in (mascot_skins.Pose(light=QColor("#ffd27f")),
                     mascot_skins.Pose(light=QColor("#ffd27f"), happy=1.0, talking=True),
                     mascot_skins.Pose(light=QColor("#ffd27f"), x_eyes=True),
                     mascot_skins.Pose(light=QColor("#ffd27f"), asleep=True, blink=1.0)):
            im = QImage(108, 120, QImage.Format_ARGB32)
            im.fill(0)
            p = QPainter(im)
            p.translate(54, 60)
            p.scale(2, 2)
            skin.draw(p, pose)
            p.end()
            # it drew something, and nothing outside its box
            assert any(im.pixel(x, y) >> 24 for x in range(0, 108, 6) for y in range(0, 120, 6))
            edge = [im.pixel(x, y) >> 24 for x in (0, 107) for y in range(120)]
            assert max(edge) < 40, skin.key


@requires_qt
def test_settings_picks_the_helper_and_its_size_and_both_are_remembered():
    from Lumina.mascot import Lumen
    from Lumina.sphere_docker import _settings
    clock = Clock()
    win, d = _krita_like()
    g = _lumen(d, clock)
    panel = d._settings_panel
    panel.skin_combo.setCurrentIndex(panel.skin_combo.findData("luna"))
    assert g.skin.key == "luna"
    big = g.W
    panel.helper_size.setValue(150)
    assert g.size_pct == 150 and g.W > big
    assert g.S == pytest.approx(g.CANVAS_SCALE * 1.5)
    again = Lumen(d, g._content, settings=_settings, clock=clock)
    assert again.skin.key == "luna" and again.size_pct == 150
    again.dispose()
    # the welcome uses the chosen helper's name
    g._seen.discard("welcome")
    clock.t += 100
    g.tip("welcome", force=True)
    _settle(g, clock, 1.0)
    assert "I'm Luna" in g._bubble_text
    panel.skin_combo.setCurrentIndex(panel.skin_combo.findData("lumen"))
    panel.helper_size.setValue(100)
    assert g.S == pytest.approx(g.CANVAS_SCALE)


@requires_qt
def test_readout_words_are_bold_numbers_plain_and_text_stays_plain():
    from PyQt5.QtWidgets import QLabel
    from Lumina.sphere_docker import _Readout
    _app()
    r = _Readout()
    line = "H 62°   S 85%   V 84%   ·   Core shadow"
    r.setText(line)
    assert r.text() == line
    rich = QLabel.text(r)
    for word in ("<b>H</b>", "<b>S</b>", "<b>V</b>", "<b>Core shadow</b>"):
        assert word in rich
    assert "<b>62" not in rich and "<b>85" not in rich


# -- every tip has a way in --------------------------------------------------------

@requires_qt
def test_every_tip_has_a_trigger():
    from Lumina.mascot import TIPS, Lumen
    direct = {"preset", "lamp", "target", "eyedropper"}
    chained = {k for keys in Lumen.TIP_CHAINS.values() for k in keys}
    assert set(TIPS) - {"welcome"} <= direct | chained


@requires_qt
def test_the_panel_reports_the_moments_tips_hang_on():
    from PyQt5.QtCore import QPoint, QEvent, Qt
    from PyQt5.QtGui import QMouseEvent, QColor
    d = _docker()
    seen = []
    d._mascot.note = lambda event, detail="": seen.append(event)
    ev = QMouseEvent(QEvent.MouseButtonPress, QPoint(2, 2), Qt.LeftButton,
                     Qt.LeftButton, Qt.NoModifier)
    d._undo_targets()
    d._on_prev_swatch_pressed(ev)
    d._on_recent_pick(QColor("#336699"))
    d._last_sphere_pick = 0.0
    d._on_sphere_brush(QColor("#884422"))
    d._toggle_settings()
    d._toggle_settings()
    for event in ("undo", "before", "recent", "sphere", "settings"):
        assert event in seen, (event, seen)


@requires_qt
def test_a_second_sphere_click_teaches_nudging():
    clock = Clock()
    win, d = _krita_like()
    g = _lumen(d, clock)
    g._seen.update({"sphere"})
    g._seen.discard("nudge")
    clock.t += 100
    g.note("sphere")
    _settle(g, clock, 2.5)
    assert "arrow keys" in g._bubble_text


@requires_qt
def test_chatter_offers_an_unseen_tip_then_reminders():
    from Lumina.mascot import TIP_ORDER
    clock = Clock()
    win, d = _krita_like()
    g = _lumen(d, clock)
    g._seen = set(TIP_ORDER) - {"quality"}
    clock.t += 100
    assert g.offer_tip()
    _settle(g, clock, 2.5)
    assert "Quality" in g._bubble_text
    g.hide_bubble()
    clock.t += 100
    assert g.offer_tip()                   # all seen: a reminder


# -- props, gender, walking, carry moods, eyes on the pointer ---------------------

@requires_qt
def test_every_prop_fits_every_helper():
    from PyQt5.QtGui import QImage, QPainter, QColor
    from Lumina import mascot_skins, mascot_props
    _app()
    for skin in mascot_skins.choices():
        for key, _name in mascot_props.choices()[1:]:
            im = QImage(108, 120, QImage.Format_ARGB32)
            im.fill(0)
            p = QPainter(im)
            p.translate(54, 60 + 12)               # BODY_DY at scale 2
            p.scale(2, 2)
            pose = mascot_skins.Pose(light=QColor("#ffcf8a"))
            mascot_props.draw(p, key, skin, QColor("#ff8fb1"), pose)
            p.end()
            rows = [y for y in range(120) if any(im.pixel(x, y) >> 24 for x in range(108))]
            assert rows, (skin.key, key)
            assert rows[0] > 0 and rows[-1] < 119, (skin.key, key)


@requires_qt
def test_each_helper_keeps_its_own_accessory_and_gender():
    from Lumina.mascot import Lumen
    from Lumina.sphere_docker import _settings
    clock = Clock()
    win, d = _krita_like()
    g = _lumen(d, clock)
    panel = d._settings_panel
    panel.skin_combo.setCurrentIndex(panel.skin_combo.findData("luna"))
    _app().processEvents()
    assert panel.gender_combo.currentData() == "she"          # Luna's default
    panel.prop_combo.setCurrentIndex(panel.prop_combo.findData("bow"))
    panel.prop_color_combo.setCurrentIndex(panel.prop_color_combo.findData("#7fb2ff"))
    assert g.look() == {"prop": "bow", "color": "#7fb2ff", "gender": "she"}
    panel.skin_combo.setCurrentIndex(panel.skin_combo.findData("lumen"))
    _app().processEvents()
    assert panel.prop_combo.currentData() == "none"           # Lumen's own
    assert panel.gender_combo.currentData() == "they"
    again = Lumen(d, g._content, settings=_settings, clock=clock)
    assert again._looks["luna"]["prop"] == "bow"
    again.dispose()
    g._looks["luna"] = g._default_look(__import__("Lumina.mascot_skins",
                                                  fromlist=["x"]).get("luna"))
    g._save()


@requires_qt
def test_luna_walks_on_level_ground_and_pounces_to_go_up():
    from Lumina import mascot_skins
    clock = Clock()
    win, d = _krita_like()
    g = _lumen(d, clock)
    g.skin = mascot_skins.get("luna")
    start = QPointF_(g.pos_f)
    g._fly_to(start + QPointF_(__import__('PyQt5.QtCore', fromlist=['x']).QPointF(-150, 0)))
    assert g._walking and g._arc == 0.0
    g._flight = None
    g._fly_to(start + QPointF_(__import__('PyQt5.QtCore', fromlist=['x']).QPointF(-60, -200)))
    assert not g._walking and g._arc >= 34.0
    g._flight = None
    # tips: it waits on the ground by the panel, never mid-air
    point = g.visit_point(d.light_type_row)
    from PyQt5.QtCore import QPointF as _QP
    assert abs(point.y() - g._clamp_to_canvas(_QP(point.x(), 10_000)).y()) < 1
    g.skin = mascot_skins.get("lumen")


@requires_qt
def test_carried_too_long_it_gets_happy_or_cries():
    from PyQt5.QtCore import QEvent, QPoint, QPointF, Qt
    from PyQt5.QtGui import QMouseEvent
    clock = Clock()
    win, d = _krita_like()
    g = _lumen(d, clock)

    def ev(kind, local):
        return QMouseEvent(kind, QPointF(local), Qt.LeftButton, Qt.LeftButton, Qt.NoModifier)
    for mood in ("happy", "sad"):
        g._rng.choice = lambda seq, m=mood: m if m in seq else seq[0]
        c = g.hit.rect().center()
        g._press(ev(QEvent.MouseButtonPress, c))
        g._drag(ev(QEvent.MouseMove, c + QPoint(-30, -20)))
        clock.t += 3.0
        g._tick()                                  # held still: the tick notices
        assert g._carry_mood == mood
        g.grab()                                   # tears / kicking legs draw
        g._release(ev(QEvent.MouseButtonRelease, c + QPoint(-30, -20)))
        assert g._carry_mood is None and g._bubble_text
        g.hide_bubble()
        clock.t += 20


@requires_qt
def test_eyes_then_head_then_ears_then_an_easy_rest():
    """Eyes at once, the head 2-3 frames behind (at most ~25 degrees), the
    ears behind the head; pointer still, back to rest over ~1.5 s."""
    import Lumina.mascot as M
    from PyQt5.QtCore import QPoint
    clock = Clock()
    win, d = _krita_like()
    g = _lumen(d, clock)
    real = M.QCursor

    class _Cursor:
        at = QPoint(0, 0)

        @classmethod
        def pos(cls):
            return cls.at
    M.QCursor = _Cursor
    try:
        centre = g.mapToGlobal(g.rect().center())
        _Cursor.at = centre + QPoint(-900, 0)
        g._follow_pointer()
        assert g._gaze.x() < -0.6 * g.GAZE_RX                # the eyes: straight away
        for _ in range(3):
            g._follow_pointer()
        assert g._head.x() < -0.4 * g.HEAD_MAX               # the head: soon after
        assert abs(g._ears.x()) < abs(g._head.x())           # the ears trail it
        for _ in range(40):
            g._follow_pointer()
        assert abs(g._head.x()) <= g.HEAD_MAX + 1e-6         # never past ~25 degrees
        assert g.HEAD_MAX == pytest.approx(25.0 / 35.0, abs=0.02)
        turned = g._head.x()
        clock.t += M.GAZE_IDLE_S + 0.1                        # the pointer rests
        for _ in range(int(0.75 / (M.GAZE_MS / 1000.0))):     # half way through
            g._follow_pointer()
        assert abs(g._head.x()) < abs(turned)                # on its way back...
        assert abs(g._head.x()) > 0.02                       # still easing, not snapped
        for _ in range(int(0.75 / (M.GAZE_MS / 1000.0))):     # ...and done by ~1.5 s
            g._follow_pointer()
        assert abs(g._head.x()) < 0.1 * abs(turned)
    finally:
        M.QCursor = real


@requires_qt
def test_luna_flops_over_onto_her_side_and_gets_back_up():
    _app()
    from PyQt5.QtGui import QColor
    from Lumina.mascot_skins import LunaSkin, Pose
    luna = LunaSkin()

    def at(p_):
        return Pose(light=QColor("#ffd27f"), act="flop", act_p=p_, stir=1.0)
    assert not luna.side_on(at(0.02))                        # leaning over from the sit
    assert luna.side_on(at(0.5))                             # down on her side
    rig = luna._side_rig(at(0.5))
    bx, by, brx, bry, _rot = rig["body"]
    assert by + bry > luna.GROUND - 1.0                      # lying on the floor
    assert rig["face"]["happy"] > 0.9                        # content, eyes squeezed
    assert rig["face"]["soft_mouth"] > 0.9                   # a relaxed mouth, not the smile
    assert rig["head"][2] > 30.0                             # head tipped, a cheek to the floor
    assert 0.0 < rig["face"]["three_q"] < 1.0                # turned partway toward us
    assert not luna.side_on(at(0.97))                        # back up, sitting


@requires_qt
def test_its_eyes_follow_the_pointer():
    import Lumina.mascot as M
    from PyQt5.QtCore import QPoint
    clock = Clock()
    win, d = _krita_like()
    g = _lumen(d, clock)
    real = M.QCursor

    class _Cursor:
        at = QPoint(0, 0)

        @classmethod
        def pos(cls):
            return cls.at
    M.QCursor = _Cursor
    try:
        centre = g.mapToGlobal(g.rect().center())
        _Cursor.at = centre + QPoint(-600, 0)       # far to the left
        for _ in range(12):
            g._follow_pointer()
        assert g._gaze.x() < -1.0 and abs(g._gaze.y()) < 0.6
        assert g._head.x() < -0.4                   # the head turned after them
        assert abs(g._gaze.x()) <= g.GAZE_RX + 1e-6  # never past the eyelids
        _Cursor.at = centre + QPoint(0, 600)        # below
        for _ in range(12):
            g._follow_pointer()
        assert g._gaze.y() > 0.8
        clock.t += 4.0                              # pointer still: look ahead
        for _ in range(15):
            g._follow_pointer()
        assert abs(g._gaze.x()) < 0.2 and 0.1 < g._gaze.y() < 0.6
    finally:
        M.QCursor = real


def test_lunas_tail_moves_as_a_wave_from_base_to_tip():
    from Lumina import mascot_skins as MS
    luna = MS.LunaSkin()
    luna._tail_step(MS.Pose(now=0.0))                 # at rest
    # a sudden swing: the base answers first, the tip last
    _a, _l = luna._tail_step(MS.Pose(now=1 / 30.0, carried=1.0, swing=1.0))
    o = luna._tail["o"]
    assert abs(o[0]) > abs(o[1]) > abs(o[2]) > abs(o[3])
    for i in range(2, 30):
        luna._tail_step(MS.Pose(now=i / 30.0, carried=1.0, swing=1.0))
    assert abs(luna._tail["o"][3] - luna._tail["o"][0]) < 0.05   # caught up


def test_lunas_tail_wraps_round_her_paws_when_she_sleeps():
    from Lumina import mascot_skins as MS
    luna = MS.LunaSkin()
    luna._tail_step(MS.Pose(now=0.0))
    assert not luna._tail["front"]
    for i in range(1, 120):
        luna._tail_step(MS.Pose(now=i / 30.0, asleep=True))
    assert luna._tail["front"]


def test_lunas_planted_feet_do_not_skate_while_she_walks():
    from Lumina import mascot_skins as MS
    luna = MS.LunaSkin()
    for trot in (False, True):          # walking, and at a trot
        stride = luna.step_cycle(trot)  # base units walked per step cycle
        for leg in range(4):
            seen = []
            for k in range(400):
                dist = k * 0.05
                _c, feet = luna._walk_feet(MS.Pose(walk=2 * math.pi * dist / stride + 1e-9,
                                                   trot=float(trot)))
                hx, fx, lift, _near = feet[leg]
                if lift == 0.0:
                    seen.append(round(dist + hx + fx, 3))
            # each planted stretch keeps the foot at one spot on the ground
            spots = sorted(set(seen))
            assert all(b - a > 5.0 for a, b in zip(spots, spots[1:])), (trot, spots)


@requires_qt
def test_luna_stays_inside_her_sprite_through_every_move():
    """The frame clips anything outside x -27..27, y -36..24 (body at +6)."""
    from PyQt5.QtGui import QImage, QPainter, QColor
    from Lumina import mascot_skins as MS, mascot_props as MP
    _app()
    luna = MS.LunaSkin()
    light = QColor("#ffd27f")
    props = [k for k, _n in MP.choices() if k != "none"]
    runs = {
        "swish": [dict(stir=1.0, swish=1.0)] * 40,
        "falls asleep": [{}] * 3 + [dict(asleep=True)] * 60,
        "carried": [dict(carried=1.0, swing=(-1) ** (i // 6)) for i in range(40)],
        "held still": [dict(carried=1.0, stir=1.0)] * 40,
        "walks": [dict(walk=1.0 + 0.3 * i, stir=1.0) for i in range(40)],
        "trots": [dict(walk=1.0 + 0.3 * i, trot=1.0, stir=1.0) for i in range(40)],
        # curled and belly-up, long enough for a twitch of each kind
        "curls up": [{}] * 3 + [dict(asleep=True, nap="curl")] * 420,
        "sprawls": [{}] * 3 + [dict(asleep=True, nap="sprawl")] * 420,
        "wakes from a sprawl": [dict(asleep=True, nap="sprawl")] * 30 + [dict(nap="sprawl")] * 20,
    }
    # woken straight into a move, or picked up, while the nap still eases out
    for nap in ("curl", "sprawl"):
        for act in ("knead", "flop", "groom", "chest", "yawn"):
            runs["%s, woken to %s" % (nap, act)] = (
                [dict(asleep=True, nap=nap)] * 12
                + [dict(nap=nap, act=act, act_p=i / 23.0, stir=1.0) for i in range(24)])
        runs["%s, picked up" % nap] = ([dict(asleep=True, nap=nap)] * 12
                                       + [dict(nap=nap, carried=1.0)] * 20)
    for act, frames in (("bow", 78), ("yawn", 54), ("groom", 96), ("chest", 78), ("knead", 60),
                        ("flop", 108), ("crouch", 15), ("air", 21), ("land", 12)):
        runs[act] = [dict(act=act, act_p=i / (frames - 1), stir=1.0, facing=(-1) ** i)
                     for i in range(frames)]
    for name, run in runs.items():
        luna._tail = None
        for i, kw in enumerate(run):
            im = QImage(108, 120, QImage.Format_ARGB32)
            im.fill(0)
            p = QPainter(im)
            p.translate(54, 60 + 12)            # BODY_DY at scale 2
            p.scale(2, 2)
            pose = MS.Pose(light=light, now=i / 30.0, **kw)
            luna.draw(p, pose)
            if i % 3 == 0:                      # her accessories go everywhere too
                prop = props[(i // 3) % len(props)]
                p.save()
                luna.place_prop(p, pose)
                MP.draw(p, prop, luna, QColor("#ff8fb1"), MS.Pose(now=pose.now, light=light))
                p.restore()
            p.end()
            edge = [im.pixel(x, y) >> 24 for x in (0, 107) for y in range(120)] + \
                   [im.pixel(x, y) >> 24 for y in (0, 119) for x in range(108)]
            assert max(edge) < 60, (name, i)


@requires_qt
def test_luna_crouches_then_leaps_then_lands_front_paws_first():
    from PyQt5.QtCore import QPointF
    from Lumina import mascot_skins
    clock = Clock()
    win, d = _krita_like()
    g = _lumen(d, clock)
    g.skin = mascot_skins.get("luna")
    try:
        start = QPointF(g.pos_f)
        g._fly_to(start + QPointF(-60, -200))           # up: a pounce
        assert "crouch" in g._moves and g._leap_due is not None
        clock.t += 0.2
        g._tick()
        assert g.pos_f == start                          # crouching: not off yet
        g.grab()
        clock.t += 0.3
        g._tick()
        assert g._leap_due is None and g.pos_f != start  # sprung
        g.grab()                                         # drawn mid-air
        for _ in range(40):
            clock.t += 0.05
            g._tick()
            if g._flight is None:
                break
        assert g._flight is None and "touch" in g._moves
        g.grab()
        far = QPointF(g.pos_f) + QPointF(-260 * g.S, 0)
        g._fly_to(far)                                   # a long way: a trot
        assert g._walking and g._trot
        clock.t += 0.3
        g._tick()
        g.grab()
    finally:
        g.skin = mascot_skins.get("lumen")


@requires_qt
@pytest.mark.parametrize("name", ["stretch", "yawn", "groom", "chest", "knead", "flop"])
def test_lunas_own_moves_play_draw_and_end(name):
    from Lumina import mascot_skins
    clock = Clock()
    win, d = _krita_like()
    g = _lumen(d, clock)
    g.skin = mascot_skins.get("luna")
    try:
        g._fade_to(1.0, 0.01)
        _settle(g, clock, 0.3)
        assert g.antic(name) == name
        assert {"stretch": "bow"}.get(name, name) in g._moves
        for _ in range(40):
            clock.t += 0.1
            g._tick()
            g.grab()
        assert not set(g._moves) & {"bow", "yawn", "groom", "chest", "knead", "flop"}
    finally:
        g.skin = mascot_skins.get("lumen")


@requires_qt
def test_luna_kneads_when_petted_and_has_her_own_tricks():
    from Lumina import mascot_skins
    clock = Clock()
    win, d = _krita_like()
    g = _lumen(d, clock)
    g.skin = mascot_skins.get("luna")
    try:
        g.pet()
        assert "knead" in g._moves and "hop" not in g._moves
        assert {n for _l, n in g.CAT_TRICKS} == {"walk", "jump", "stretch", "yawn", "groom",
                                                 "chest", "knead", "flop"}
    finally:
        g.skin = mascot_skins.get("lumen")


@requires_qt
def test_luna_yawns_before_she_dozes_off():
    from Lumina import mascot, mascot_skins
    clock = Clock()
    win, d = _krita_like()
    g = _lumen(d, clock)
    g.skin = mascot_skins.get("luna")
    try:
        clock.t += mascot.DOZE_AFTER_S + 1
        g._check_doze()
        assert not g.asleep and "yawn" in g._moves
        _settle(g, clock, 2.0)
        assert g.asleep
    finally:
        g.asleep = False
        g.skin = mascot_skins.get("lumen")


@requires_qt
def test_luna_sleeps_as_a_loaf_a_crescent_or_belly_up():
    import random
    from Lumina import mascot, mascot_skins
    clock = Clock()
    win, d = _krita_like()
    g = _lumen(d, clock)
    g.skin = mascot_skins.get("luna")
    g._rng = random.Random(7)                   # the same naps every run
    seen = set()
    try:
        for _ in range(30):
            g.asleep = False
            g._moves.clear()
            g._later = None
            clock.t += mascot.DOZE_AFTER_S + 1
            g._check_doze()                     # the yawn...
            _settle(g, clock, 2.0)              # ...then asleep, one way or another
            assert g.asleep
            seen.add(g._nap)
            g.grab()
        assert seen == {"loaf", "curl", "sprawl"}
    finally:
        g.asleep = False
        g.skin = mascot_skins.get("lumen")


def test_luna_twitches_now_and_then_in_her_sleep():
    """A whisker, the toe beans or an ear, a few seconds apart; still between."""
    from Lumina import mascot_skins as MS
    luna = MS.LunaSkin()
    kinds, still = set(), 0
    for i in range(int(3 * MS.LunaSkin.DREAM_S * 30)):
        rig = luna._front_rig(MS.Pose(now=i / 30.0, asleep=True, nap="sprawl"))
        face = rig["face"]
        if abs(face.get("whisker", 0.0)) > 0.1:
            kinds.add("whisker")
        elif any(abs(s - base[2]) > 0.1 for (_x, _y, s), base in
                 zip(rig["paws"], MS.LunaSkin.SPRAWL_PAWS)):
            kinds.add("toes")
        elif face.get("twitch", 0.0) > 0.1:
            kinds.add("ear")
        else:
            still += 1
    assert kinds == {"whisker", "toes", "ear"}
    assert still > 0.7 * 3 * MS.LunaSkin.DREAM_S * 30      # mostly she just sleeps


@requires_qt
def test_petting_luna_awake_from_a_curl_or_a_sprawl():
    from Lumina import mascot_skins
    clock = Clock()
    win, d = _krita_like()
    g = _lumen(d, clock)
    g.skin = mascot_skins.get("luna")
    try:
        for nap in ("curl", "sprawl"):
            g.asleep, g._nap = True, nap
            for _ in range(10):                 # the nap eased fully in
                clock.t += 0.05
                g.grab()
            g.pet()                             # wakes her: she kneads
            assert not g.asleep and "knead" in g._moves
            for _ in range(10):
                clock.t += 0.05
                g._tick()
                g.grab()
            g._moves.clear()
    finally:
        g.asleep = False
        g.skin = mascot_skins.get("lumen")


@requires_qt
def test_purring_slows_lunas_head():
    import Lumina.mascot as M
    from Lumina import mascot_skins
    from PyQt5.QtCore import QPoint
    clock = Clock()
    win, d = _krita_like()
    g = _lumen(d, clock)
    g.skin = mascot_skins.get("luna")
    real = M.QCursor

    class _Cursor:
        at = QPoint(0, 0)

        @classmethod
        def pos(cls):
            return cls.at
    M.QCursor = _Cursor
    try:
        centre = g.mapToGlobal(QPoint(int(g.W / 2), int(g.H / 2 + (g.BODY_DY - 4) * g.S)))
        _Cursor.at = centre + QPoint(int(-400 * g.S), 0)     # well off to one side

        def turn(purring):
            g._head = M.QPointF(0, 0)
            g._gaze = M.QPointF(0, 0)
            g._moves.pop("knead", None)
            if purring:
                g._play("knead", 100.0)
            for _ in range(4):
                g._follow_pointer()
            soon = g._head.x()
            for _ in range(60):
                g._follow_pointer()
            return soon, g._head.x()
        soon, full = turn(False)
        soon_p, full_p = turn(True)
        assert full < -0.5                                   # awake: a good look
        assert abs(full_p) == pytest.approx(0.4 * abs(full), rel=0.05)   # purring: 60% less
        assert abs(soon_p) < 0.5 * abs(soon)                 # ...and slower to turn
    finally:
        M.QCursor = real
        g._moves.pop("knead", None)
        g.skin = mascot_skins.get("lumen")


@requires_qt
def test_a_glance_moves_the_eyes_but_not_the_head():
    import Lumina.mascot as M
    from PyQt5.QtCore import QPoint
    clock = Clock()
    win, d = _krita_like()
    g = _lumen(d, clock)
    real = M.QCursor

    class _Cursor:
        at = QPoint(0, 0)

        @classmethod
        def pos(cls):
            return cls.at
    M.QCursor = _Cursor
    try:
        centre = g.mapToGlobal(QPoint(int(g.W / 2), int(g.H / 2 + (g.BODY_DY - 4) * g.S)))
        _Cursor.at = centre + QPoint(int(-30 * g.S), 0)     # just to one side
        for _ in range(15):
            g._follow_pointer()
        assert g._gaze.x() < -0.2                            # the eyes went
        assert abs(g._head.x()) < 1e-6                       # the head did not
    finally:
        M.QCursor = real


def test_a_slow_blink_closes_over_7_frames_holds_4_then_opens_over_10():
    from Lumina import mascot
    f = mascot.FRAME_MS / 1000.0
    s = mascot.SLOW_BLINK_S
    assert s == pytest.approx(21 * f)

    def at(frames):
        return mascot._blink_shape(frames * f / s)
    assert at(0) == 0.0 and 0.0 < at(3) < 1.0
    assert at(7) == pytest.approx(1.0)
    assert all(at(n) == 1.0 for n in (7.5, 9, 10.9))        # held shut
    assert 0.0 < at(15) < 1.0 and at(21) == 0.0
    # it opens more gently than it closed: 3.5 frames in, closing is half
    # done, opening has barely begun
    assert at(3.5) == pytest.approx(0.5) and at(11 + 3.5) > 0.6


@requires_qt
def test_lunas_eyes_are_big_soft_and_youthful():
    _app()
    from Lumina.mascot_skins import LunaSkin
    luna = LunaSkin()
    k = luna.EYE_LOOK
    assert luna.eye_y > -4.0                                # below the head's midline
    assert k["round"] >= 0.8 and k["ry"] >= k["rx"]         # large, round / soft-oval
    assert k["iris"] >= 0.95                                # no white ring round the iris
    assert 0.0 < k["lid_clip"] <= 0.1                       # the lid just touches its top
    assert k["pupil"] >= 0.65 and k["pupil_aspect"] >= 0.8  # a large, soft pupil, not a slit
    assert "lash" in k and k["lash"] != (70, 50, 46)        # a soft lid curve, not a dark liner
    assert 0.20 <= k["travel"] <= 0.25 and 0.15 <= k["glint_follow"] <= 0.20   # never cross-eyed
    assert luna.eye_r > k["rx"]                             # glasses go round the eyes

    def mid_y(c):
        a, c1, c2, b = c
        return 0.125 * a.y() + 0.375 * c1.y() + 0.375 * c2.y() + 0.125 * b.y()
    args = (k["rx"], k["ry"])
    # the lid's crest really does cover 15-20 % of the iris (open, at rest)
    up, _lo = luna._lid_curves(*args, 0.0, 0.0, 1.0, k["round"])
    ri = k["iris"] * k["rx"]
    iris_top = -k["ry"] + (1.0 - 2.0 * k["lid_clip"]) * ri - ri
    assert 0.0 < (mid_y(up) - iris_top) / (2 * ri) <= 0.1
    up0, lo0 = luna._lid_curves(*args, 0.0, 0.0, 1.0, 1.0)
    up1, lo1 = luna._lid_curves(*args, 1.0, 0.0, 1.0, 1.0)
    assert mid_y(up0) < 0 < mid_y(lo0)                       # open
    assert mid_y(up1) == pytest.approx(mid_y(lo1[::-1]))     # shut: the lids meet...
    assert mid_y(lo1) < mid_y(lo0)                           # ...on a shallow curve, not a U
    upc, _ = luna._lid_curves(*args, 0.0, 0.0, 1.08, 1.0)
    assert mid_y(upc) < mid_y(up0)                           # curious: wider
    _, los = luna._lid_curves(*args, 0.0, 0.55, 1.0, 1.0)
    assert mid_y(los) < mid_y(lo0)                           # happy: the lower lid lifts


def _eye_pixels(pose_kw, look_x=0.0, look_y=0.0):
    """Luna's right eye, drawn big: its pixels."""
    from PyQt5.QtGui import QColor, QImage, QPainter
    from Lumina.mascot_skins import LunaSkin, Pose
    luna = LunaSkin()
    S = 16
    img = QImage(12 * S, 12 * S, QImage.Format_ARGB32)
    img.fill(0)
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing)
    p.scale(S, S)
    p.translate(6 - luna.eye_dx, 6 - luna.eye_y)
    luna._open_eye(p, luna.eye_dx, luna.eye_y, 1, look_x, look_y,
                   Pose(light=QColor("#ffd27f"), **pose_kw))
    p.end()
    return [QColor(img.pixel(x, y)) for y in range(0, img.height(), 2)
            for x in range(0, img.width(), 2) if (img.pixel(x, y) >> 24) > 250]


@requires_qt
def test_lunas_eyes_stay_nestled_in_the_lids_wherever_she_looks():
    """The iris is always framed by the lids: no blank white of the eye,
    ahead or looking aside (only the catchlights are white)."""
    _app()
    from Lumina.mascot_skins import LunaSkin
    sclera = LunaSkin.EYE_LOOK["sclera"]
    for lx, ly in ((0.0, 0.0), (1.6, 0.0), (-1.6, 0.0), (0.0, 1.1), (0.0, -1.1)):
        px = _eye_pixels({}, look_x=lx, look_y=ly)
        blue = [c for c in px if c.blue() > c.red() + 40]
        dark = [c for c in px if max(c.red(), c.green(), c.blue()) < 70]
        bare = [c for c in px if all(abs(v - w) <= 3 for v, w in
                                     zip((c.red(), c.green(), c.blue()), sclera))]
        assert len(blue) > 0.25 * len(px), (lx, ly)           # mostly blue iris
        assert len(dark) > 0.15 * len(px), (lx, ly)           # a large pupil
        assert len(bare) < 0.02 * len(px), (lx, ly)           # no blank white showing




# -- in the background it naps; unasked, it is mostly quiet ------------------------

def _recording(g, tmp_path):
    rec = _Player()
    g.sounds._player = rec
    g.sounds._folder = str(tmp_path)
    return rec


@requires_qt
def test_no_sound_or_unasked_fun_while_krita_is_in_the_background(tmp_path):
    clock = Clock()
    win, d = _krita_like()
    g = _lumen(d, clock)
    rec = _recording(g, tmp_path)
    clock.t += 100
    away = [True]
    g.krita_active = lambda: not away[0]
    assert g.tip("lamp") is False                 # kept for later, not lost
    assert "lamp" not in g._seen
    assert not g._idle_and_free()
    g._on_chat()
    g._on_fidget()
    assert rec.played == [] and not g._bubble_text
    g.pet()
    assert rec.played == []                       # not a peep from another window
    away[0] = False
    g.pet()
    assert rec.played == ["pet"]


@requires_qt
def test_it_naps_quietly_once_krita_is_left_and_wakes_when_you_do_something(tmp_path):
    clock = Clock()
    win, d = _krita_like()
    g = _lumen(d, clock)
    rec = _recording(g, tmp_path)
    clock.t += 100
    from PyQt5.QtCore import Qt
    g._app_state_changed(Qt.ApplicationInactive)
    assert g._away.isActive()
    g._app_state_changed(Qt.ApplicationActive)     # back within the grace time
    assert not g._away.isActive()
    g._on_away()
    assert not g.asleep                            # Krita is active: no nap
    away = [True]
    g.krita_active = lambda: not away[0]
    g._on_away()
    assert g.asleep and rec.played == []           # asleep, silently
    away[0] = False
    assert g.asleep                                # coming back alone doesn't wake it...
    g.note("target")
    assert not g.asleep                            # ...what you do does


@requires_qt
def test_unasked_acts_get_one_sound_per_gap_and_yours_always_sound(tmp_path):
    from Lumina.mascot import AMBIENT_SOUND_GAP_S
    clock = Clock()
    win, d = _krita_like()
    g = _lumen(d, clock)
    rec = _recording(g, tmp_path)
    clock.t += 100
    g._unasked()
    g._sound("chatter")
    clock.t += 3
    g._sound("giggle")                     # the same act's punchline: still voiced
    assert rec.played == ["chatter", "giggle"]
    clock.t += 30
    g._unasked()
    g._sound("achoo")                      # a second act soon after: silent
    assert rec.played == ["chatter", "giggle"]
    clock.t += 1
    g.pet()                                # you: always answered
    assert rec.played == ["chatter", "giggle", "pet"]
    clock.t += AMBIENT_SOUND_GAP_S
    g._unasked()
    g._sound("chatter")
    assert rec.played[-1] == "chatter" and len(rec.played) == 4


@requires_qt
def test_no_unasked_sound_between_strokes(tmp_path):
    """A pause between strokes isn't a break: what it does unasked stays
    silent for a while after your last stroke, and a nap it wakes from
    because you drew again ends without a chirp."""
    from Lumina.mascot import SOUND_QUIET_S
    clock = Clock()
    win, d = _krita_like()
    g = _lumen(d, clock)
    rec = _recording(g, tmp_path)
    clock.t += 1000
    g.note_canvas(True)
    g.note_canvas(False)
    clock.t += SOUND_QUIET_S - 5
    g._unasked()
    g._sound("chatter")
    assert rec.played == []
    g.asleep = True
    g.note_canvas(True)
    g.note_canvas(False)
    g._wake()
    assert rec.played == []
    clock.t += SOUND_QUIET_S + 1           # a real break: it may speak again
    g._unasked()
    g._sound("chatter")
    assert rec.played == ["chatter"]


@requires_qt
def test_what_you_pick_from_the_menu_keeps_its_sound(tmp_path, monkeypatch):
    from PyQt5.QtCore import QPoint
    import Lumina.mascot as m
    clock = Clock()
    win, d = _krita_like()
    g = _lumen(d, clock)
    rec = _recording(g, tmp_path)
    clock.t += 100
    g._unasked()
    g._sound("chatter")                    # spends the unasked budget
    clock.t += 30

    def exec_(menu, *_a):
        g._unasked()                       # a wander starts while it's open:
        g._sound("achoo")                  # silent, the budget is spent
        menu.aboutToHide.emit()            # Qt hides the menu, then runs your pick
        g._sound("giggle")
    monkeypatch.setattr(m.QMenu, "exec_", exec_)
    g._menu(QPoint(0, 0))
    assert rec.played == ["chatter", "giggle"]


@requires_qt
def test_an_unasked_act_does_not_mute_a_tip_you_set_off(tmp_path):
    clock = Clock()
    win, d = _krita_like()
    g = _lumen(d, clock)
    rec = _recording(g, tmp_path)
    clock.t += 100
    g._unasked()
    g._sound("chatter")                    # spends the unasked budget
    clock.t += 20
    g.note("lamp")                         # you do something: a tip on its way
    g._on_fidget()                         # a fidget lands mid-tip...
    _settle(g, clock, 2.0)
    assert rec.played[1:] == ["chime", "zap"]  # ...and the tip still sounds


@requires_qt
def test_waking_chirps_only_now_and_then(tmp_path):
    from Lumina.mascot import AMBIENT_SOUND_GAP_S
    clock = Clock()
    win, d = _krita_like()
    g = _lumen(d, clock)
    rec = _recording(g, tmp_path)
    clock.t += 100
    for _ in range(3):
        g._fall_asleep()
        clock.t += 30
        g.note("slider")
    assert rec.played.count("wake") == 1
    clock.t += AMBIENT_SOUND_GAP_S
    g._fall_asleep()
    g.note("slider")
    assert rec.played.count("wake") == 2


@requires_qt
def test_it_dozes_after_a_short_while_with_nothing_from_you():
    from Lumina.mascot import DOZE_AFTER_S
    clock = Clock()
    win, d = _krita_like()
    g = _lumen(d, clock)
    g.note("slider")
    clock.t += DOZE_AFTER_S - 30
    g._check_doze()
    assert not g.asleep
    # re-armed for the time that is left, not a whole period more
    assert g._doze.remainingTime() <= 31 * 1000
    clock.t += 30
    g._check_doze()
    assert g.asleep


@requires_qt
def test_lunas_walk_keeps_her_legs_on_and_her_back_level():
    import math
    from Lumina.mascot_skins import LunaSkin, Pose
    sk = LunaSkin()
    for trot in (0.0, 1.0):
        prev = None
        for i in range(240):
            c = i / 240
            rig = sk._side_rig(Pose(walk=2 * math.pi * c + 1e-3, trot=trot))
            assert rig["body"][4] == 0.0 and rig["head"][2] == 0.0   # no rocking
            hips = [hip[1] for hip, _f, _n, _b in rig["legs"]]
            assert max(hips) - min(hips) < 1e-9    # a lifting paw doesn't hoist its hip
            bends = [b for *_x, b in rig["legs"]]
            if prev is not None:                   # knees fold smoothly: no snap
                assert max(abs(a - b) for a, b in zip(bends, prev)) < 0.1
            prev = bends


@requires_qt
def test_lunas_walking_legs_start_inside_her_and_her_tail_stays_on():
    # Vye: "the legs look disconnected ... like they're not attached", and
    # trotting "the tail is in the wrong place, or detached": her hips sat
    # on her outline (just outside it, trotting), and her tail rose with
    # whichever paw was lifted last
    import math
    from Lumina.mascot_skins import LunaSkin, Pose
    sk = LunaSkin()
    for trot in (0.0, 1.0):
        tails = []
        for i in range(240):
            rig = sk._side_rig(Pose(walk=2 * math.pi * i / 240 + 1e-3, trot=trot))
            bx, by, brx, bry, _r = rig["body"]
            for (hx, hy), _f, near, _b in rig["legs"]:
                inside = 1.0 - ((hx - bx) / brx) ** 2 - ((hy - by) / bry) ** 2
                assert inside > 0.2, (trot, i / 240, hx, near)
            tails.append(rig["tail_y"])
        # it bobs with her body (0.6 of it), no more: a paw's lift is 3+
        assert max(tails) - min(tails) < 1.6, (trot, max(tails) - min(tails))


@requires_qt
def test_lunas_stretch_shows_both_front_paws():
    # Vye: stretching, "one leg is missing in the front": the near paw sat
    # right behind the far one, under her chin, and was hidden
    from Lumina.mascot_skins import LunaSkin, Pose
    sk = LunaSkin()
    for i in range(8, 24):                       # down in the stretch
        rig = sk._side_rig(Pose(act="bow", act_p=i / 40))
        near = [f for h, f, n, _b in rig["legs"] if n and h[0] >= 0][0]
        far = [f for h, f, n, _b in rig["legs"] if not n and h[0] >= 0][0]
        # (either one ahead: the far paw now reaches past the near one, since
        # right under the near forearm only a sliver of it showed)
        assert abs(near[0] - far[0]) > 2.0, (i / 40, near, far)


@requires_qt
def test_luna_never_rocks_to_and_fro_in_her_stretch_or_crouch():
    # Vye: "a strange humping sprite animation is no go". The stretch ended in
    # a body shake and the crouch wiggled her rear: each part now goes out
    # and comes back at most once
    from Lumina.mascot_skins import LunaSkin, Pose
    sk = LunaSkin()
    for act, secs in (("bow", 2.6), ("crouch", 0.42), ("crouch", 1.8)):
        n = int(secs * 60)
        rigs = [sk._side_rig(Pose(act=act, act_p=i / n, now=i / 60.0)) for i in range(n)]
        tracks = {"body x": [r["body"][0] for r in rigs], "body y": [r["body"][1] for r in rigs],
                  "body turn": [r["body"][4] for r in rigs], "tail": [r["tail_y"] for r in rigs]}
        for j in range(4):
            tracks["hip %d" % j] = [r["legs"][j][0][0] for r in rigs]
            tracks["foot %d" % j] = [r["legs"][j][1][0] for r in rigs]
        for name, v in tracks.items():
            steps = [b - a for a, b in zip(v, v[1:]) if abs(b - a) > 1e-3]
            turns = sum(1 for a, b in zip(steps, steps[1:]) if a * b < 0)
            assert turns <= 1, (act, secs, name, turns)


@requires_qt
def test_no_line_runs_over_lunas_hind_paw():
    # Vye: "one strange line": the fold of her haunch ran on down across the
    # paw below it, plain to see while she washed with the front leg lifted
    from PyQt5.QtGui import QImage, QPainter, QColor
    from PyQt5.QtCore import QPointF, Qt
    from Lumina.mascot_skins import LunaSkin, Pose
    for kw in (dict(act="groom", act_p=0.3), dict(act="groom", act_p=0.65)):
        sk, seen = LunaSkin(), []
        paint = sk._mitten

        def spy(p, outline, at, *a, **k):
            if abs(at.x() - 10.0) < 1e-6 and abs(at.y() - 20.2) < 1e-6:
                seen.extend(p.transform().map(QPointF(8.2 + 0.2 * i, 19.1)) for i in range(-2, 3))
            return paint(p, outline, at, *a, **k)
        sk._mitten = spy
        img = QImage(600, 520, QImage.Format_ARGB32)
        img.fill(Qt.transparent)
        q = QPainter(img)
        q.translate(300, 260)
        q.scale(10, 10)
        sk.draw(q, Pose(now=0.4, light=QColor(255, 220, 160), **kw))
        q.end()
        grey = [QColor(img.pixel(int(at.x()), int(at.y()))).lightness() for at in seen]
        assert len(grey) == 5 and max(grey) - min(grey) < 12, (kw, grey)


@requires_qt
def test_lunas_tail_is_solid_where_it_meets_her():
    # its root faded out beside her body: on a dark background a dark gap
    # showed there, and the tail looked come off
    from PyQt5.QtGui import QImage, QPainter, QColor
    from PyQt5.QtCore import QPointF, Qt
    from Lumina.mascot_skins import LunaSkin, Pose
    for kw in (dict(act="bow", act_p=0.4), dict(act="groom", act_p=0.3), dict(walk=1.0)):
        sk, seen = LunaSkin(), []
        paint = sk._paint_tail

        def spy(p, pose, angles, lags):
            # from her body out along the first stretch of it
            seen.extend(p.transform().map(QPointF(8.5 + d * math.cos(angles[0]), 14.5 + d * math.sin(angles[0])))
                        for d in (0.0, 0.5, 1.0, 1.5, 2.0, 2.5, 3.0))
            paint(p, pose, angles, lags)
        sk._paint_tail = spy
        img = QImage(600, 520, QImage.Format_ARGB32)
        img.fill(Qt.transparent)
        q = QPainter(img)
        q.translate(300, 260)
        q.scale(10, 10)
        sk.draw(q, Pose(now=0.4, light=QColor(255, 220, 160), **kw))
        q.end()
        solid = [QColor.fromRgba(img.pixel(int(at.x()), int(at.y()))).alpha() for at in seen]
        assert len(solid) == 7 and min(solid) > 240, (kw, solid)


@requires_qt
def test_lunas_rump_is_round_in_her_stretch():
    # Vye: her back leg stood straight up and down at the back of her rump,
    # so its edge cut the rump off flat, like a wall
    from PyQt5.QtGui import QImage, QPainter, QColor
    from PyQt5.QtCore import Qt
    from Lumina.mascot_skins import LunaSkin, Pose
    sk, S = LunaSkin(), 10
    for t in (0.3, 0.42, 0.5):
        img = QImage(60 * S, 52 * S, QImage.Format_ARGB32)
        img.fill(Qt.transparent)
        q = QPainter(img)
        q.setRenderHint(QPainter.Antialiasing)
        q.translate(30 * S, 26 * S)
        q.scale(S, S)
        sk.draw(q, Pose(act="bow", act_p=t, now=t, light=QColor(255, 220, 160)))
        q.end()
        lefts = {}
        for y in range(img.height()):
            for x in range(img.width()):
                if QColor.fromRgba(img.pixel(x, y)).alpha() > 200:
                    lefts[y] = x
                    break
        bottom = max(lefts)
        # her back, from her rump down to her paw (below the tail)
        ys = [y for y in range(bottom - 18 * S, bottom - 2 * S) if y in lefts]
        straight = 0
        for i, y0 in enumerate(ys):
            n = 0
            for y in ys[i:]:
                if abs(lefts[y] - lefts[y0]) > 2:
                    break
                n += 1
            straight = max(straight, n)
        assert straight < 5 * S, (t, straight / S)


@requires_qt
def test_lunas_washing_paw_has_an_arm():
    # her paw at her mouth hid its whole arm (shoulder just under it), so it
    # floated in front of her chest
    import math
    from Lumina.mascot_skins import LunaSkin, Pose
    sk = LunaSkin()
    for i in range(4, 19):
        rig = sk._front_rig(Pose(act="groom", act_p=i / 40))
        sx, sy, fx, fy, _up = rig["raised"]
        assert math.hypot(fx - sx, fy - sy) > 6.0, i / 40


@requires_qt
def test_lunas_legs_show_through_a_leap_and_its_landing():
    # Vye: "when the cat lands after it jumps ... its feet collapse strangely":
    # her body sank over her paws, so her legs vanished under it
    from Lumina.mascot_skins import LunaSkin, Pose
    sk = LunaSkin()
    for act in ("air", "land"):
        prev = None
        for i in range(41):
            rig = sk._side_rig(Pose(act=act, act_p=i / 40))
            _bx, by, _rx, ry, _rot = rig["body"]
            bottom = by + ry * rig.get("sq", 1.0)
            assert max(f[1] for _h, f, _n, _b in rig["legs"]) - bottom > 1.0, (act, i)
            if prev is not None:                  # and she springs up: no pop
                assert abs(by - prev) < 0.6, (act, i)
            prev = by


@requires_qt
def test_a_cat_never_rocks_side_to_side_unasked():
    from Lumina.mascot import Lumen
    assert "dance" not in Lumen.CAT_ANTICS


def _events(n=10):
    for _ in range(n):
        _app().processEvents()


@requires_qt
def test_hiding_the_panels_never_loses_the_helper():
    """An outing started or under way while the panels were hidden left it
    hidden for good; a tip's bubble stayed behind over the painting."""
    clock = Clock()
    win, d = _krita_like()
    g = _lumen(d, clock)
    g.reperch()
    assert g.isVisible()
    for start_hidden in (True, False):
        for roll in (0.1, 0.5, 0.7):
            g.at_home = True
            g._rng = type("Rng", (random.Random,), {"random": lambda self, r=roll: r})(1)
            if start_hidden:
                d.hide(); g.reperch()
                g._on_wander()
            else:
                g._on_wander()
                _settle(g, clock, 0.5)
                d.hide(); g.reperch()
            assert not g._touring and g._flight is None
            d.show(); _events(); g.reperch()
            assert g.isVisible() and g.hit.isVisible(), (start_hidden, roll)
            assert g.at_home and g.S == g.canvas_scale()
    g._seen.clear()
    clock.t += 1000
    assert g.tip("preset")
    _settle(g, clock, 8)
    assert g.bubble.isVisible()
    d.hide(); g.reperch()
    _settle(g, clock, 2)
    assert not g.bubble.isVisible() and not g._bubble_text and not g.zap.isVisible()
    d.show()


@requires_qt
def test_the_helper_is_never_left_faded_after_being_off_or_hidden():
    clock = Clock()
    win, d = _krita_like()
    g = _lumen(d, clock)
    g.reperch()
    g.set_enabled(False)
    g.note_canvas(True); g.note_canvas(False)
    g.set_enabled(True)
    _settle(g, clock, 2)
    assert g.alpha == 1.0 and g.hit.isVisible()
    g.note_canvas(True); _settle(g, clock, 2); g.note_canvas(False)
    assert g.alpha < 0.1
    d.hide(); g.reperch()
    clock.t += 60
    g._come_back()
    d.show(); _events(); g.reperch()
    _settle(g, clock, 2)
    assert g.alpha == 1.0 and g.hit.isVisible()


@requires_qt
def test_undocking_in_the_middle_of_a_stroll_raises_nothing():
    clock = Clock()
    win, d = _krita_like()
    g = _lumen(d, clock)
    g.reperch()
    g.at_home = False
    g._patrol(2)
    d.setFloating(True); _events(); g.reperch()
    assert not g.canvas_mode
    g._patrol(1)
    d.setFloating(False)


@requires_qt
def test_a_tip_goes_home_when_the_window_is_resized():
    clock = Clock()
    win, d = _krita_like()
    g = _lumen(d, clock)
    g.reperch()
    g._seen.clear()
    clock.t += 1000
    assert g.tip("preset")
    _settle(g, clock, 8)
    assert g.visiting and g.bubble.isVisible()
    win.resize(1000, 900); _events(); g.reperch(); _settle(g, clock, 5)
    assert not g.visiting and not g.bubble.isVisible()
    assert win.rect().contains(g.geometry())
    g._say("Hehe!", 30.0)                       # a remark made at home too
    _settle(g, clock, 1)
    assert g.bubble.isVisible()
    win.resize(900, 700); _events(); g.reperch(); _settle(g, clock, 1)
    assert not g.bubble.isVisible()


@requires_qt
def test_the_helper_notices_the_canvas_changing_size():
    """Another docker opening shrinks the canvas while the window and our own
    docker stay put: the helper sat on the new docker and took its clicks."""
    from PyQt5.QtCore import QSize
    from PyQt5.QtGui import QResizeEvent
    clock = Clock()
    win, d = _krita_like()
    g = _lumen(d, clock)
    g.reperch()
    g._relayout.stop()
    size = win.centralWidget().size()
    _app().sendEvent(win.centralWidget(), QResizeEvent(size - QSize(250, 0), size))
    assert g._relayout.isActive()


@requires_qt
def test_a_waiting_tip_leaves_a_carried_helper_alone():
    from PyQt5.QtCore import QPoint
    clock = Clock()
    win, d = _krita_like()
    g = _lumen(d, clock)
    g.reperch()
    g._seen.clear()
    clock.t += 1000
    g._drag_from = QPoint(5, 5)
    assert not g.tip("preset")
    assert g._pending == ("tip", "preset") and "preset" not in g._seen
    g._drag_from = None
    assert g.tip("preset")


@requires_qt
def test_a_tip_is_not_spent_where_nobody_can_see_it():
    clock = Clock()
    d = _docker(height=900)
    g = _lumen(d, clock)
    g.reperch()
    g._seen.clear()
    clock.t += 1000
    from PyQt5.QtCore import QPointF, QRect
    g._visible_rect_content = lambda: QRect(0, 0, 300, 200)
    g.pos_f = QPointF(100, 700)
    assert not g.tip("preset") and "preset" not in g._seen
    assert g._can_speak(force=True)             # asked for from the menu: answer
    g.pos_f = QPointF(100, 100)
    assert g.tip("preset")


@requires_qt
def test_a_bubble_with_no_room_is_kept_on_screen():
    _app()
    from PyQt5.QtCore import QPoint, QRect
    from PyQt5.QtGui import QColor
    from PyQt5.QtWidgets import QWidget
    from Lumina.mascot import SpeechBubble
    parent = QWidget()
    parent.resize(300, 200)
    b = SpeechBubble(parent)
    for y in range(0, 200, 20):
        b.show_text("A rather long remark that takes several lines. " * 2,
                    QPoint(150, y), QColor("white"), QRect(0, 0, 300, 200))
        assert parent.rect().contains(b.geometry()), y
