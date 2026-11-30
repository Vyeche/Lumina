"""Shared pytest setup for the plugin's tests.

Every test gets its own empty settings folder. The docker loads and saves
Lumina.ini through QSettings (user scope), so without this the tests shared
one real file: what an earlier test saved (undo history, colours) changed
what a later one saw, and results differed between a desktop that had run
the suite before and a fresh CI runner.
"""
import pytest

try:
    from PyQt5.QtCore import QSettings
except ImportError:          # tests that need Qt skip themselves
    QSettings = None


@pytest.fixture(autouse=True)
def _isolated_settings(tmp_path):
    if QSettings is None:
        yield
        return
    folder = str(tmp_path / "settings")
    QSettings.setPath(QSettings.IniFormat, QSettings.UserScope, folder)
    yield
