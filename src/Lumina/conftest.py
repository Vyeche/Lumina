"""Shared pytest setup for the plugin's tests.

Every test gets its own empty settings folder. The docker loads and saves
Lumina.ini through QSettings (user scope), so without this the tests shared
one real file: what an earlier test saved (undo history, colours) changed
what a later one saw, and results differed between a desktop that had run
the suite before and a fresh CI runner.
"""
import gc
import sys
import traceback

import pytest

try:
    from PyQt5.QtCore import QSettings
    from PyQt5.QtWidgets import QApplication
except ImportError:          # tests that need Qt skip themselves
    QSettings = QApplication = None


@pytest.fixture(autouse=True)
def _isolated_settings(tmp_path):
    if QSettings is None:
        yield
        return
    folder = str(tmp_path / "settings")
    QSettings.setPath(QSettings.IniFormat, QSettings.UserScope, folder)
    yield


# PyQt5 aborts the whole process when a slot or timer callback raises and
# sys.excepthook is Python's default, which hides the error and kills the
# run. Record such exceptions instead and fail the test they happened in,
# with the traceback (the same thing pytest-qt does).
_slot_errors = []


def _record_slot_error(etype, value, tb):
    _slot_errors.append("".join(traceback.format_exception(etype, value, tb)))


@pytest.fixture(autouse=True)
def _fail_on_slot_exceptions():
    previous = sys.excepthook
    sys.excepthook = _record_slot_error
    _slot_errors.clear()
    try:
        yield
    finally:
        sys.excepthook = previous
    if _slot_errors:
        errors = list(_slot_errors)
        _slot_errors.clear()
        pytest.fail("exception in a Qt callback:\n" + "\n".join(errors), pytrace=False)


@pytest.fixture(autouse=True)
def _silent_sounds(monkeypatch):
    """No test may play a real sound: Lumen and the panel's click sounds go
    to the desktop's speakers otherwise (paplay / winsound / afplay)."""
    try:
        import Lumina.lumen_sound as snd
    except ImportError:
        try:
            import lumen_sound as snd
        except ImportError:
            yield
            return
    monkeypatch.setattr(snd, "_player", lambda: None)
    yield


@pytest.fixture(autouse=True)
def _no_painting_of_leftover_windows():
    """Stop painting the windows a test leaves open. Nothing refers to them
    any more, so Python's garbage collector destroys them at some later
    moment. They were still being painted, and when the collector ran during
    that, Qt crashed (it can't destroy what is being painted; about 1 run in
    25). In Krita the panel belongs to Krita's own window, so the collector
    never destroys it. (Hiding them instead wakes the helper, which then
    looks for a new spot in a panel that is going away.)"""
    yield
    if QApplication is None or QApplication.instance() is None:
        return
    for w in QApplication.topLevelWidgets():
        w.setUpdatesEnabled(False)
    # Keeps the memory use down (a fifth less in the helper tests). Not a
    # full collect(): after every test that made the run a quarter slower.
    gc.collect(1)


def pytest_sessionfinish(session, exitstatus):
    """Destroy the windows tests left behind while the app is still here.
    Left to the interpreter's exit, PyQt destroys them after Python has
    already freed the QApplication, and a widget hiding its children
    then segfaults: a passing run ends with exit code 139."""
    try:
        from PyQt5 import sip
        from PyQt5.QtWidgets import QWidget
    except ImportError:
        return
    if QApplication.instance() is None:
        return
    gc.collect()
    left = [o for o in gc.get_objects()
            if isinstance(o, QWidget) and not sip.isdeleted(o) and sip.ispyowned(o)]
    for w in sorted(left, key=lambda w: not w.isWindow()):
        if not sip.isdeleted(w):
            sip.delete(w)
