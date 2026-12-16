"""Язык интерфейса: русский (как написано в коде) или английский.

Ключ таблицы — сам русский текст, поэтому строки остаются в коде как есть,
а `tr()` можно звать повторно: неизвестный текст возвращается без изменений.
Строки с подстановками — шаблоны: `tr("{label} не отвечает").format(label=...)`.
Журнал, комментарии и докстринги не переводятся.
"""

from __future__ import annotations

LANGS = ("ru", "en")

_lang = "ru"


def lang() -> str:
    return _lang


def set_lang(code: str) -> None:
    global _lang
    if code not in LANGS:
        raise ValueError(f"unknown language: {code!r}")
    _lang = code


def _preferred_languages() -> list[str]:
    from Foundation import NSLocale

    return list(NSLocale.preferredLanguages())


def system_lang() -> str:
    """Язык macOS: русский, если он первый в списке, иначе английский."""
    try:
        return "ru" if _preferred_languages()[0].startswith("ru") else "en"
    except Exception:  # noqa: BLE001 — без NSLocale живём на английском
        return "en"


def tr(text: str) -> str:
    return EN.get(text, text) if _lang == "en" else text


EN: dict[str, str] = {
    # заголовки: сеть
    "Сети нет: интерфейс без адреса": "No network: the interface has no address",
    "Сеть не работает: роутер не отвечает": "Network is down: the router does not answer",
    "Сеть не работает: провайдер не пропускает трафик": "Network is down: the ISP lets nothing through",
    "Интернет напрямую есть, а через {name} не проходит: причина в VPN или в роутере":
        "The internet works directly but not through {name}: the VPN or the router is to blame",
    "Связь есть, но DNS не резолвит имена": "Online, but DNS does not resolve names",
    # заголовки: сервисы
    "Всё работает": "All good",
    "Состояние ещё не измерено": "Not measured yet",
    "{label} отвечает нормально": "{label} is answering normally",
    "{label} отвечает медленно: {ms}": "{label} is slow: {ms}",
    "{label} не отвечает: {detail}": "{label} is not answering: {detail}",
    "{label} недоступен: доступ заблокирован, нужен рабочий VPN":
        "{label} is unreachable: access is blocked, a working VPN is needed",
    "{label} недоступен: выход из заблокированного региона (видно по {witness})":
        "{label} is unreachable: the exit is in a blocked region (seen via {witness})",
    "Состояние {label} неизвестно: нет связи": "{label} state unknown: no connection",
    "Проба {label} не выполнялась": "{label} has not been probed",
    "У {vendor} авария: {description}": "{vendor} incident: {description}",
    "У {vendor} авария": "{vendor} incident",
    # строки меню
    "Wi-Fi / кабель": "Wi-Fi / cable",
    "Роутер": "Router",
    "Интернет напрямую": "Direct internet",
    "Статус {vendor}": "{vendor} status",
    "туннель": "tunnel",
    "нет адреса": "no address",
    "выключен": "off",
    "не проверялся": "not checked",
    "нет ответа": "no answer",
    "{n} мс": "{n} ms",
    "{n} с": "{n} s",
    " (+{n} мс к прямому)": " (+{n} ms over direct)",
    " · {n} с назад": " · {n} s ago",
    "↻ {n} с": "↻ {n} s",
    # пункты меню
    "Проверить сейчас": "Check now",
    "Скопировать отчёт": "Copy report",
    "Выйти из lag-sonar": "Quit lag-sonar",
    # детали проб
    "таймаут": "timeout",
    "ошибка TLS": "TLS error",
    "имя не разрешается": "name does not resolve",
    "соединение отклонено": "connection refused",
    "хост недостижим": "host unreachable",
    "сеть недостижима": "network unreachable",
    "нет интерфейса с IPv4": "no interface with IPv4",
    "шлюз неизвестен": "gateway unknown",
    "порт закрыт": "port closed",
    "не отвечает": "not answering",
    "не проходит": "does not get through",
    "нет физического интерфейса": "no physical interface",
    "VPN выключен": "VPN is off",
    "доступ заблокирован": "access blocked",
    "сбой пробы": "probe crashed",
    # CLI
    "сеть в порядке": "network is fine",
    "DNS не резолвит": "DNS does not resolve",
    "VPN или роутер не пропускает": "VPN or router blocks traffic",
    "сеть не работает": "network is down",
    "нет линка": "no link",
    "неизвестно": "unknown",
    "{label} отвечает": "{label} answers",
    "{label} тормозит": "{label} is slow",
    "{label} заблокирован": "{label} is blocked",
    "{label} не отвечает": "{label} is not answering",
    "авария у {vendor}": "{vendor} incident",
    "{label} — неизвестно": "{label}: unknown",
    "Диагностика сети по слоям: сеть, VPN, Claude, Antigravity": (
        "Layer-by-layer network diagnosis: network, VPN, Claude, Antigravity"
    ),
    "повторять опрос, пока не прервут (Ctrl+C)": "keep probing until interrupted (Ctrl+C)",
    "без ANSI-цветов": "no ANSI colors",
    "язык вывода (по умолчанию — язык macOS)": "output language (default: the macOS language)",
    "цикл {cycle} с · следующий через {wait} с · Ctrl+C для выхода":
        "cycle {cycle} s · next in {wait} s · Ctrl+C to quit",
}
