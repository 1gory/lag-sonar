"""Русский и английский интерфейс: полнота таблицы и отсутствие русского в английском."""

from __future__ import annotations

import ast
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from lag_sonar import config, i18n
from lag_sonar.diagnosis import diagnose
from lag_sonar.i18n import EN, set_lang, tr
from lag_sonar.model import Probe
from test_diagnosis import LINKED, NO_VPN, UNPLUGGED, fail, probes

CYRILLIC = re.compile("[А-Яа-яЁё]")


@pytest.fixture(autouse=True)
def back_to_russian():
    yield
    set_lang("ru")


def _tr_literals() -> list[tuple[str, str]]:
    found = []
    for path in (ROOT / "lag_sonar").glob("*.py"):
        for node in ast.walk(ast.parse(path.read_text())):
            if (
                isinstance(node, ast.Call)
                and getattr(node.func, "id", getattr(node.func, "attr", None)) == "tr"
                and node.args
                and isinstance(node.args[0], ast.Constant)
            ):
                found.append((path.name, node.args[0].value))
    return found


def test_every_tr_string_has_translation():
    literals = _tr_literals()
    assert len(literals) > 40  # обход действительно находит вызовы
    missing = [(name, text) for name, text in literals if text not in EN]
    assert missing == []


def test_translations_keep_placeholders():
    for ru, en in EN.items():
        assert set(re.findall(r"{(\w+)}", ru)) == set(re.findall(r"{(\w+)}", en)), ru
        assert not CYRILLIC.search(en), en


def test_tr_follows_language():
    set_lang("en")
    assert tr("таймаут") == "timeout"
    assert tr("timeout") == "timeout"  # повторный tr безопасен
    set_lang("ru")
    assert tr("таймаут") == "таймаут"


def test_set_lang_rejects_unknown():
    with pytest.raises(ValueError):
        set_lang("de")


def test_system_lang_falls_back_to_english(monkeypatch):
    monkeypatch.setattr(i18n, "_preferred_languages", lambda: ["de-DE", "ru-RU"])
    assert i18n.system_lang() == "en"
    monkeypatch.setattr(i18n, "_preferred_languages", lambda: ["ru-RU", "en-US"])
    assert i18n.system_lang() == "ru"

    def broken():
        raise RuntimeError("нет NSLocale")

    monkeypatch.setattr(i18n, "_preferred_languages", broken)
    assert i18n.system_lang() == "en"


SCENARIOS = {
    "healthy": (probes(), LINKED),
    "slow": (probes(claude_api=Probe("claude_api", True, 2400.0, extra={"status": 401, "age_s": 9.0})), LINKED),
    "blocked": (probes(claude_api=Probe("claude_api", False, 110.0, detail="доступ заблокирован", extra={"status": 403})), NO_VPN),
    "claude_down": (probes(claude_api=fail("claude_api", "таймаут")), LINKED),
    "antigravity_down": (probes(antigravity_api=fail("antigravity_api", "таймаут")), LINKED),
    "incident": (probes(claude_status=Probe("claude_status", True, extra={"indicator": "major", "description": "Elevated errors"})), LINKED),
    "isp_down": (probes(direct=fail("direct"), tunnel=fail("tunnel"), dns=fail("dns"), gateway=fail("gateway", "таймаут")), LINKED),
    "dns_down": (probes(dns=fail("dns", "имя не разрешается")), LINKED),
    "vpn_down": (probes(tunnel=fail("tunnel", "таймаут")), LINKED),
    "no_link": (probes(link=fail("link"), gateway=Probe.skip("gateway", "шлюз неизвестен"), direct=Probe.skip("direct", "нет физического интерфейса")), UNPLUGGED),
}


def _as_probed_in_english(probe_set):
    """Пробы создаются сетевым слоем на текущем языке — переводим их детали так же."""
    return {k: Probe(p.name, p.ok, p.latency_ms, tr(p.detail), p.skipped, p.extra) for k, p in probe_set.items()}


@pytest.mark.parametrize("name", SCENARIOS)
def test_english_verdicts_have_no_cyrillic(name):
    from lag_sonar.menu import report_text

    set_lang("en")
    probe_set, topo = SCENARIOS[name]
    probe_set = _as_probed_in_english(probe_set)
    for service in config.SERVICES:
        text = report_text([diagnose(probe_set, topo, service)])
        assert not CYRILLIC.search(text), text


def test_cli_labels_have_translations():
    from lag_sonar import cli

    for _, text in [*cli.RING_LABEL.values(), *cli.CORE_LABEL.values()]:
        assert text in EN, text


@pytest.mark.parametrize("name", ["healthy", "isp_down", "slow"])
def test_cli_render_in_english(name):
    from lag_sonar import cli

    set_lang("en")
    probe_set, topo = SCENARIOS[name]
    probe_set = _as_probed_in_english(probe_set)
    for service in config.SERVICES:
        out = cli.render(diagnose(probe_set, topo, service), service, color=False)
        assert not CYRILLIC.search(out), out


def test_cli_help_in_english(capsys):
    from lag_sonar import cli

    with pytest.raises(SystemExit):
        cli.main(["--lang", "en", "--help"])
    out = capsys.readouterr().out
    assert "--watch" in out
    assert not CYRILLIC.search(out), out
