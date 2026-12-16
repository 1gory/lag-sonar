"""Тот же вердикт, что показывает иконка, но текстом в терминале.

Нужен, чтобы проверять диагностику на живой сети, не поднимая GUI, и чтобы
было куда посмотреть, когда иконка говорит о проблеме, а хочется подробностей.
"""

from __future__ import annotations

import argparse
import sys
import time

from . import config, i18n
from .i18n import tr
from .model import CoreState, RingState, Service, Verdict
from .runner import Monitor

RESET = "\033[0m"
DIM = "\033[2m"
BOLD = "\033[1m"

RING_LABEL = {
    RingState.OK: ("\033[32m", "сеть в порядке"),
    RingState.DNS_DOWN: ("\033[33m", "DNS не резолвит"),
    RingState.VPN_DOWN: ("\033[35m", "VPN или роутер не пропускает"),
    RingState.ISP_DOWN: ("\033[31m", "сеть не работает"),
    RingState.NO_LINK: ("\033[90m", "нет линка"),
    RingState.UNKNOWN: ("\033[90m", "неизвестно"),
}

CORE_LABEL = {
    CoreState.OK: ("\033[32m", "{label} отвечает"),
    CoreState.SLOW: ("\033[33m", "{label} тормозит"),
    CoreState.BLOCKED: ("\033[35m", "{label} заблокирован"),
    CoreState.DOWN: ("\033[31m", "{label} не отвечает"),
    CoreState.INCIDENT: ("\033[31m", "авария у {vendor}"),
    CoreState.UNKNOWN: ("\033[90m", "{label} — неизвестно"),
}

MARK = {True: "\033[32m✓\033[0m", False: "\033[31m✕\033[0m", None: f"{DIM}·{RESET}"}


def render(verdict: Verdict, service: Service = config.SERVICES[0], color: bool = True) -> str:
    def paint(code: str, text: str) -> str:
        return f"{code}{text}{RESET}" if color else text

    ring_color, ring_text = RING_LABEL[verdict.ring]
    core_color, core_text = CORE_LABEL[verdict.core]
    ring_text = tr(ring_text)
    core_text = tr(core_text).format(label=service.label, vendor=service.vendor)

    lines = [
        f"{paint(ring_color, '◎')} {paint(BOLD, tr(verdict.headline or 'Всё работает'))}",
        f"  {paint(ring_color, ring_text)} · {paint(core_color, core_text)}",
        "",
    ]
    width = max((len(row.label) for row in verdict.details), default=0)
    for row in verdict.details:
        mark = MARK[row.ok] if color else {True: "+", False: "-", None: " "}[row.ok]
        lines.append(f"  {mark} {row.label.ljust(width)}  {row.value}")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    # Язык нужен раньше справки: она собирается до разбора остальных флагов.
    early = argparse.ArgumentParser(add_help=False)
    early.add_argument("--lang", choices=i18n.LANGS)
    i18n.set_lang(early.parse_known_args(argv)[0].lang or i18n.system_lang())

    parser = argparse.ArgumentParser(
        prog="lag-sonar", description=tr("Диагностика сети по слоям: сеть, VPN, Claude, Antigravity")
    )
    parser.add_argument(
        "--watch",
        action="store_true",
        help=tr("повторять опрос, пока не прервут (Ctrl+C)"),
    )
    parser.add_argument("--no-color", action="store_true", help=tr("без ANSI-цветов"))
    parser.add_argument(
        "--lang", choices=i18n.LANGS, help=tr("язык вывода (по умолчанию — язык macOS)")
    )
    args = parser.parse_args(argv)

    monitor = Monitor()
    try:
        while True:
            started = time.monotonic()
            verdicts = monitor.tick()
            if args.watch:
                sys.stdout.write("\033[2J\033[H" if not args.no_color else "\n")
            print("\n\n".join(
                render(verdicts[s.key], s, color=not args.no_color) for s in config.SERVICES
            ))
            if not args.watch:
                return 0 if all(v.all_good for v in verdicts.values()) else 1
            footer = tr("цикл {cycle} с · следующий через {wait} с · Ctrl+C для выхода").format(
                cycle=f"{time.monotonic() - started:.1f}", wait=f"{monitor.interval:.0f}"
            )
            print(f"\n{DIM}{footer}{RESET}")
            time.sleep(monitor.interval)
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
