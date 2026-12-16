"""Выпадающее меню: расклад по слоям и действия.

Меню — единственное место, где состояние объясняется словами, поэтому строки
должны читаться как ответ на вопрос «что именно сломалось», а не как дамп проб.
"""

from __future__ import annotations

from AppKit import (
    NSAttributedString,
    NSFont,
    NSFontAttributeName,
    NSMenu,
    NSMenuItem,
)
from Foundation import NSMutableDictionary

from . import i18n
from .i18n import tr
from .model import DetailRow, Verdict

MARK = {True: "✓", False: "✕", None: "·"}

# Тег пункта «Проверить сейчас»: с него начинаются действия, всё выше — состояние.
ACTIONS_TAG = 1


def _mono_attributed(text: str) -> NSAttributedString:
    """Моноширинный шрифт, чтобы колонки строк не разъезжались."""
    attrs = NSMutableDictionary.dictionary()
    attrs[NSFontAttributeName] = NSFont.monospacedDigitSystemFontOfSize_weight_(12, 0)
    return NSAttributedString.alloc().initWithString_attributes_(text, attrs)


def headlines(verdicts: list[Verdict]) -> list[str]:
    """Заголовки всех сервисов без повторов: при сломанной сети они совпадают.

    `tr()` здесь переводит постоянные заголовки (например, «ещё не измерено»);
    остальные уже собраны на текущем языке и проходят без изменений.
    """
    return list(dict.fromkeys(tr(v.headline or "Всё работает") for v in verdicts))


def _rows(verdicts: list[Verdict]) -> list[DetailRow]:
    """Строки всех сервисов; сетевые у них общие и попадают один раз."""
    rows: dict[str, DetailRow] = {}
    for verdict in verdicts:
        for row in verdict.details:
            rows.setdefault(row.label, row)
    return list(rows.values())


def countdown_text(remaining: float | None) -> str:
    """Отсчёт до следующей проверки; `None` — проверка идёт прямо сейчас."""
    if remaining is None:
        return "↻ …"
    return tr("↻ {n} с").format(n=f"{max(remaining, 0.0):.3f}")


def _info(title: str, *, mono: bool = False) -> NSMenuItem:
    """Серая строка без действия."""
    item = NSMenuItem.alloc().initWithTitle_action_keyEquivalent_(title, None, "")
    if mono:
        item.setAttributedTitle_(_mono_attributed(title))
    item.setEnabled_(False)
    return item


def _status_items(verdicts: list[Verdict], countdown: str) -> list[NSMenuItem]:
    """Верх меню: отсчёт, заголовки, строки — всё, что меняется каждый цикл."""
    items = [_info(countdown, mono=True)]
    items += [_info(text) for text in headlines(verdicts)]
    items.append(NSMenuItem.separatorItem())

    rows = _rows(verdicts)
    width = max((len(row.label) for row in rows), default=0)
    for row in rows:
        items.append(_info(f"{MARK[row.ok]}  {row.label.ljust(width)}   {row.value}", mono=True))
    items.append(NSMenuItem.separatorItem())
    return items


def set_countdown(menu: NSMenu, text: str) -> None:
    """Обновить строку отсчёта — она всегда первая."""
    menu.itemAtIndex_(0).setAttributedTitle_(_mono_attributed(text))


def update(menu: NSMenu, verdicts: list[Verdict], countdown: str = "") -> None:
    """Заменить верх меню, не трогая действия.

    Пункты действий остаются теми же объектами, поэтому подсвеченный пункт
    и открытое подменю языка не закрываются, когда приходит свежий замер.
    """
    for _ in range(menu.indexOfItemWithTag_(ACTIONS_TAG)):
        menu.removeItemAtIndex_(0)
    for index, item in enumerate(_status_items(verdicts, countdown)):
        menu.insertItem_atIndex_(item, index)


def build(
    verdicts: list[Verdict], target, *, version: str = "", countdown: str = "", menu: NSMenu | None = None
) -> NSMenu:
    """Собрать меню по вердиктам всех сервисов — в `menu`, если он передан.

    `target` — объект, у которого есть методы `refresh:`, `copyReport:`,
    `setLanguage:` и `quit:`.
    """
    if menu is None:
        menu = NSMenu.alloc().init()
    menu.removeAllItems()
    menu.setAutoenablesItems_(False)
    for item in _status_items(verdicts, countdown):
        menu.addItem_(item)

    refresh = NSMenuItem.alloc().initWithTitle_action_keyEquivalent_(
        tr("Проверить сейчас"), "refresh:", "r"
    )
    refresh.setTarget_(target)
    refresh.setTag_(ACTIONS_TAG)
    menu.addItem_(refresh)

    copy_item = NSMenuItem.alloc().initWithTitle_action_keyEquivalent_(
        tr("Скопировать отчёт"), "copyReport:", "c"
    )
    copy_item.setTarget_(target)
    menu.addItem_(copy_item)

    # Название двуязычное: подменю должно находиться на любом из языков.
    language = NSMenuItem.alloc().initWithTitle_action_keyEquivalent_("Язык / Language", None, "")
    choices = NSMenu.alloc().init()
    for code, name in (("ru", "Русский"), ("en", "English")):
        item = NSMenuItem.alloc().initWithTitle_action_keyEquivalent_(name, "setLanguage:", "")
        item.setTarget_(target)
        item.setRepresentedObject_(code)
        item.setState_(1 if code == i18n.lang() else 0)  # NSControlStateValueOn / Off
        choices.addItem_(item)
    language.setSubmenu_(choices)
    menu.addItem_(language)

    menu.addItem_(NSMenuItem.separatorItem())

    quit_item = NSMenuItem.alloc().initWithTitle_action_keyEquivalent_(
        tr("Выйти из lag-sonar") + (f" {version}" if version else ""), "quit:", "q"
    )
    quit_item.setTarget_(target)
    menu.addItem_(quit_item)

    return menu


def report_text(verdicts: list[Verdict]) -> str:
    """Тот же расклад простым текстом — чтобы вставить в переписку."""
    lines = [*headlines(verdicts), ""]
    rows = _rows(verdicts)
    width = max((len(row.label) for row in rows), default=0)
    for row in rows:
        lines.append(f"{MARK[row.ok]} {row.label.ljust(width)}  {row.value}")
    return "\n".join(lines)
