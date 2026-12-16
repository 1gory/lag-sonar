"""Приложение menu bar: значки, таймер и склейка всего остального.

Значков по одному на сервис (`config.SERVICES`), кольцо сети у них общее.

Единственное место, где живёт состояние UI. Правило: в главном потоке не
выполняется ни одной сетевой операции — иначе панель меню подвисает на время
таймаута, и это сразу видно.
"""

from __future__ import annotations

import logging
import os
import sys
import threading

import objc
from AppKit import (
    NSApplication,
    NSApplicationActivationPolicyAccessory,
    NSImageLeft,
    NSPasteboard,
    NSPasteboardTypeString,
    NSStatusBar,
    NSVariableStatusItemLength,
    NSWorkspace,
)
from Foundation import NSObject, NSTimer
from PyObjCTools import AppHelper

from . import __version__, config, icon, menu as menu_module
from .runner import UNMEASURED, Monitor

log = logging.getLogger("lag_sonar")


def _setup_logging() -> None:
    config.LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        filename=str(config.LOG_PATH),
        level=logging.INFO,
        # Явно: у запущенного из Finder приложения нет UTF-8-локали,
        # и без этого кириллица в журнале превращается в \uXXXX.
        encoding="utf-8",
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )


def _layers(verdict) -> str:
    """Расклад по слоям одной строкой: `+` работает, `-` сломан, `·` не проверялся."""
    mark = {True: "+", False: "-", None: "·"}
    return "; ".join(f"{mark[row.ok]}{row.label}: {row.value}" for row in verdict.details)


class LagSonarController(NSObject):
    """Контроллер значков в menu bar: по одному на сервис, цикл измерения общий."""

    def initWithMonitor_(self, monitor):
        self = objc.super(LagSonarController, self).init()
        if self is None:
            return None

        self._monitor = monitor
        self._verdicts = {s.key: UNMEASURED for s in config.SERVICES}
        self._timer = None
        self._busy = False

        self._status_items = {}
        for service in config.SERVICES:
            item = NSStatusBar.systemStatusBar().statusItemWithLength_(
                NSVariableStatusItemLength
            )
            # Буква обязательна: два одинаковых кружка не различить,
            # а порядок значков в строке меню macOS может менять.
            item.button().setTitle_(service.letter)
            item.button().setImagePosition_(NSImageLeft)
            self._status_items[service.key] = item
            self._show(service, UNMEASURED)

        NSWorkspace.sharedWorkspace().notificationCenter().addObserver_selector_name_object_(
            self, "wakeFromSleep:", "NSWorkspaceDidWakeNotification", None
        )

        self._start_cycle()
        return self

    # --- цикл измерения -----------------------------------------------------

    @objc.python_method
    def _start_cycle(self) -> None:
        """Запустить измерение в фоне. Главный поток не блокируется."""
        if self._busy:
            return
        self._busy = True
        threading.Thread(target=self._measure, name="lag-sonar-cycle", daemon=True).start()

    @objc.python_method
    def _measure(self) -> None:
        try:
            verdicts = self._monitor.tick()
        except Exception as exc:  # noqa: BLE001
            log.exception("цикл измерения упал: %r", exc)
            verdicts = self._verdicts
        AppHelper.callAfter(self._apply, verdicts)

    @objc.python_method
    def _apply(self, verdicts) -> None:
        """Обновить значки и меню. Вызывается только в главном потоке."""
        self._busy = False
        for service in config.SERVICES:
            verdict = verdicts.get(service.key, UNMEASURED)
            previous = self._verdicts[service.key]
            self._verdicts[service.key] = verdict

            # Пишем только переходы: запись каждого цикла раздула бы журнал,
            # а интересны именно моменты, когда что-то сломалось или починилось.
            # Расклад по слоям пишется вместе с переходом — по одному заголовку
            # задним числом не понять, какой слой и насколько тормозил.
            if (previous.ring, previous.core) != (verdict.ring, verdict.core):
                log.info(
                    "%s %s/%s -> %s/%s · %s | %s",
                    service.key,
                    previous.ring.value,
                    previous.core.value,
                    verdict.ring.value,
                    verdict.core.value,
                    verdict.headline,
                    _layers(verdict),
                )
            try:
                self._show(service, verdict)
            except Exception as exc:  # noqa: BLE001
                log.exception("не удалось обновить значок %s: %r", service.key, exc)
        self._schedule(self._monitor.interval)

    @objc.python_method
    def _schedule(self, delay: float) -> None:
        if self._timer is not None:
            self._timer.invalidate()
        self._timer = NSTimer.scheduledTimerWithTimeInterval_target_selector_userInfo_repeats_(
            delay, self, "timerFired:", None, False
        )

    @objc.python_method
    def _show(self, service, verdict) -> None:
        item = self._status_items[service.key]
        item.button().setImage_(icon.render(verdict.ring, verdict.core))
        item.button().setToolTip_(f"{service.label}: {verdict.headline or 'Всё работает'}")
        item.setMenu_(
            menu_module.build(verdict, self, version=__version__, service_key=service.key)
        )

    # --- действия -----------------------------------------------------------

    def timerFired_(self, _timer) -> None:
        self._start_cycle()

    def wakeFromSleep_(self, _notification) -> None:
        """После пробуждения состояние сети почти наверняка другое."""
        log.info("пробуждение из сна — внеочередная проверка")
        self._start_cycle()

    def refresh_(self, _sender) -> None:
        self._start_cycle()

    def copyReport_(self, sender) -> None:
        verdict = self._verdicts.get(sender.representedObject(), UNMEASURED)
        pasteboard = NSPasteboard.generalPasteboard()
        pasteboard.clearContents()
        pasteboard.setString_forType_(menu_module.report_text(verdict), NSPasteboardTypeString)

    def quit_(self, _sender) -> None:
        NSApplication.sharedApplication().terminate_(self)


def _use_system_certs() -> None:
    """В собранном .app взять системные корневые сертификаты.

    OpenSSL из python.org ищет их в каталоге установленного Python. Внутри
    автономного приложения этого каталога на чужом маке нет, и все TLS-пробы
    падали бы с ошибкой проверки сертификата — значок врал бы «Claude не отвечает».
    """
    system_bundle = "/etc/ssl/cert.pem"
    if getattr(sys, "frozen", False) and "SSL_CERT_FILE" not in os.environ:
        if os.path.exists(system_bundle):
            os.environ["SSL_CERT_FILE"] = system_bundle


def main(argv: list[str] | None = None) -> int:
    _use_system_certs()
    _setup_logging()
    log.info("lag-sonar %s запускается", __version__)

    app = NSApplication.sharedApplication()
    # Accessory: без значка в Dock и без окна — только menu bar.
    app.setActivationPolicy_(NSApplicationActivationPolicyAccessory)

    controller = LagSonarController.alloc().initWithMonitor_(Monitor())
    app.setDelegate_(controller)

    AppHelper.runEventLoop(installInterrupt=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
