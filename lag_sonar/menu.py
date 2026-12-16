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


def build(verdicts: list[Verdict], target, *, version: str = "") -> NSMenu:
    """Собрать меню по вердиктам всех сервисов.

    `target` — объект, у которого есть методы `refresh:`, `copyReport:`,
    `setLanguage:` и `quit:`.
    """
    menu = NSMenu.alloc().init()
    menu.setAutoenablesItems_(False)

    for text in headlines(verdicts):
        headline = NSMenuItem.alloc().initWithTitle_action_keyEquivalent_(text, None, "")
        headline.setEnabled_(False)
        menu.addItem_(headline)
    menu.addItem_(NSMenuItem.separatorItem())

    rows = _rows(verdicts)
    width = max((len(row.label) for row in rows), default=0)
    for row in rows:
        title = f"{MARK[row.ok]}  {row.label.ljust(width)}   {row.value}"
        item = NSMenuItem.alloc().initWithTitle_action_keyEquivalent_(title, None, "")
        item.setAttributedTitle_(_mono_attributed(title))
        item.setEnabled_(False)
        menu.addItem_(item)

    menu.addItem_(NSMenuItem.separatorItem())

    refresh = NSMenuItem.alloc().initWithTitle_action_keyEquivalent_(
        tr("Проверить сейчас"), "refresh:", "r"
    )
    refresh.setTarget_(target)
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
