"""Контроллер значка: только то, что проверяется без строки меню и сети."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

pytest.importorskip("AppKit", reason="нужен PyObjC")

from lag_sonar import app, config, menu
from lag_sonar.runner import UNMEASURED


def _controller():
    """Контроллер без значка и без цикла замеров (initWithMonitor_ не вызывается)."""
    c = app.LagSonarController.alloc().init()
    c._menu = menu.build([UNMEASURED for _ in config.SERVICES], None)
    c._busy, c._next_at, c._ticker = False, None, None
    return c


def test_second_open_does_not_leak_the_countdown_timer():
    """Лишний таймер на 20 Гц жил бы до выхода из приложения и ел батарею."""
    c = _controller()
    c.menuWillOpen_(c._menu)
    first = c._ticker
    c.menuWillOpen_(c._menu)
    assert not first.isValid()
    c.menuDidClose_(c._menu)
    assert c._ticker is None
