"""Текст меню и отчёта, когда сервисов два, а значок один."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

pytest.importorskip("AppKit", reason="нужен PyObjC")

from lag_sonar import i18n
from lag_sonar.menu import build, countdown_text, report_text, set_countdown, update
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


def _titles(menu) -> list[str]:
    return [menu.itemAtIndex_(i).title() for i in range(menu.numberOfItems())]


def test_countdown_shows_seconds_with_milliseconds():
    assert countdown_text(1.7344) == "↻ 1.734 с"


def test_countdown_never_goes_negative():
    """Цикл запоздал — показываем ноль, а не «-0.200»."""
    assert countdown_text(-0.2) == "↻ 0.000 с"


def test_countdown_while_checking():
    assert countdown_text(None) == "↻ …"


def test_countdown_in_english():
    i18n.set_lang("en")
    try:
        assert countdown_text(1.7344) == "↻ 1.734 s"
    finally:
        i18n.set_lang("ru")


def test_counter_is_the_first_item():
    menu = build([CLAUDE, ANTIGRAVITY], None, countdown="↻ 1.500 с")
    assert _titles(menu)[0] == "↻ 1.500 с"
    set_countdown(menu, "↻ 0.250 с")
    assert _titles(menu)[0] == "↻ 0.250 с"


def test_building_into_the_same_menu_replaces_items():
    menu = build([CLAUDE, ANTIGRAVITY], None)
    count = menu.numberOfItems()
    build([CLAUDE, ANTIGRAVITY], None, menu=menu)
    assert menu.numberOfItems() == count


def test_update_keeps_action_items_and_replaces_the_top():
    """Открытое подменю языка и подсветка не должны сбрасываться каждые 2 с."""
    menu = build([CLAUDE, ANTIGRAVITY], None)
    titles = _titles(menu)
    first_action = titles.index("Проверить сейчас")
    actions = [menu.itemAtIndex_(i) for i in range(first_action, menu.numberOfItems())]

    fixed = Verdict(ring=RingState.OK, core=CoreState.OK, headline="Antigravity отвечает нормально",
                    details=NETWORK + [DetailRow("Antigravity API", "300 мс", True)])
    update(menu, [CLAUDE, fixed], countdown="↻ 2.000 с")

    titles = _titles(menu)
    assert titles[0] == "↻ 2.000 с"
    assert "Antigravity отвечает нормально" in titles
    assert "Antigravity не отвечает: таймаут" not in titles
    start = titles.index("Проверить сейчас")
    assert [menu.itemAtIndex_(i) for i in range(start, menu.numberOfItems())] == actions
