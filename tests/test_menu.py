"""Текст меню и отчёта, когда сервисов два, а значок один."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

pytest.importorskip("AppKit", reason="нужен PyObjC")

from lag_sonar.menu import report_text
from lag_sonar.model import CoreState, DetailRow, RingState, Verdict

NETWORK = [DetailRow("Wi-Fi / кабель", "en0 · 192.168.0.169", True), DetailRow("DNS", "5 мс", True)]

CLAUDE = Verdict(
    ring=RingState.OK, core=CoreState.OK, headline="Claude отвечает нормально",
    details=NETWORK + [DetailRow("Claude API", "400 мс · HTTP 401", True)],
)
ANTIGRAVITY = Verdict(
    ring=RingState.OK, core=CoreState.DOWN, headline="Antigravity не отвечает: таймаут",
    details=NETWORK + [DetailRow("Antigravity API", "таймаут", False)],
)


def test_report_lists_network_once_and_every_service():
    text = report_text([CLAUDE, ANTIGRAVITY])
    assert text.count("Wi-Fi / кабель") == 1
    assert "Claude API" in text and "Antigravity API" in text
    assert "Claude отвечает нормально" in text
    assert "Antigravity не отвечает: таймаут" in text


def test_report_does_not_repeat_a_shared_headline():
    """При сломанной сети оба заголовка одинаковые — второй раз его не пишем."""
    down = Verdict(ring=RingState.ISP_DOWN, core=CoreState.UNKNOWN,
                   headline="Сеть не работает: роутер не отвечает", details=NETWORK)
    assert report_text([down, down]).count("роутер не отвечает") == 1
