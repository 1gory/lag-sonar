# Любой VPN и второй значок Antigravity — план реализации

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** VPN распознаётся по реальному маршруту проверочного трафика, а в строке меню два значка — Claude Code и Antigravity — с общим кольцом сети и своим ядром.

**Architecture:** Сервис (Claude, Antigravity) — запись в `config.SERVICES`. Пробы сети собираются один раз за цикл, API-проба запускается на каждый сервис. `diagnose()` считает вердикт для одного сервиса, `Monitor.tick()` возвращает словарь вердиктов, у каждого свой гистерезис. Приложение держит по `NSStatusItem` на сервис.

**Tech Stack:** Python 3.10, PyObjC, pytest. Новых зависимостей нет.

**Spec:** `docs/superpowers/specs/2026-12-16-any-vpn-and-antigravity-design.md`

## Global Constraints

- Тесты запускаются `python3 -m pytest tests/ -q` (в `.venv` pytest нет). Все офлайн.
- Коммиты: subject и body на английском, без строки `Co-Authored-By: Claude`, почта из `git config` репозитория (`igor.pershin.me@gmail.com`).
- Незакоммиченные правки «VPN или роутер» в `README.md`, `cli.py`, `diagnosis.py` — коммитятся отдельно до Task 1 (`git commit -m "Say VPN or router when only the tunnel fails"`).
- Тексты интерфейса — на русском.
- Antigravity: хост `daily-cloudcode-pa.googleapis.com`, `POST /v1internal:loadCodeAssist`, тело `{}`, `Content-Type: application/json`. Норма — `401`.
- Подписи значков: `C` — Claude Code, `G` — Antigravity.
- Частота API-проб Antigravity — та же, что у Claude (`CLAUDE_INTERVAL_OK`/`_DEGRADED`).

## Review Focus

1. Antigravity-проба в кэше устарела, а свежая Claude-проба дала 403 → ядро Antigravity всё равно BLOCKED (вывод не зависит от возраста). Тест в Task 2.
2. VPN выключен совсем (маршрут к 1.1.1.1 через `en0`) → `vpn_active=False`, строка «VPN · выключен», как сейчас. Тест в Task 1.
3. Сломан только Antigravity, Claude в норме → учащённый опрос включается (интервал DEGRADED). Тест в Task 3.
4. Смена сети сбрасывает гистерезис **обоих** значков. Тест в Task 3.
5. Сбой сборщика проб на первом тике → оба значка получают `UNMEASURED`, а не исключение. Тест в Task 3.

---

### Task 1: VPN по маршруту проверочного трафика

**Files:**
- Modify: `lag_sonar/netinfo.py` (`_default_route`, `snapshot`)
- Test: `tests/test_netinfo.py`

**Interfaces:**
- Produces: `netinfo._egress_route() -> tuple[str | None, str | None]` — `(интерфейс, шлюз)` из `route -n get <config.CONNECTIVITY_TARGETS[0][0]>`, кэш как у `_default_route` (заменяет его). `Topology.default_iface` сохраняет имя поля, но теперь значит «интерфейс, куда уходит проверочный трафик» — поправить docstring.

- [ ] **Step 1: Write the failing tests** — подменяют `netinfo._run`, `netinfo.list_ipv4_interfaces` (возвращает `[Interface("en0", "192.168.0.169")]`) и сбрасывают `netinfo._route_cache`/`_vpn_cache`:

```python
def test_vpn_detected_when_probe_target_routes_into_tunnel(monkeypatch):
    # route get default → en0, а 1.1.1.1 → utun6 (VPN с маршрутами 0/1 + 128/1)
    ...
    topo = netinfo.snapshot()
    assert topo.vpn_active is True
    assert topo.default_iface == "utun6"
    assert any("1.1.1.1" in cmd for cmd in seen_route_cmds)
    assert not any(cmd[-1] == "default" and "-ifscope" not in cmd for cmd in seen_route_cmds)

def test_vpn_off_when_probe_target_routes_via_wifi(monkeypatch):
    topo = netinfo.snapshot()
    assert topo.vpn_active is False
    assert topo.gateway == "192.168.0.1"
```

- [ ] **Step 2:** `python3 -m pytest tests/test_netinfo.py -q` → новые падают.
- [ ] **Step 3:** Реализовать `_egress_route()`, `snapshot()` вызывает его вместо `_default_route()`.
- [ ] **Step 4:** `python3 -m pytest tests/ -q` → всё зелёное.
- [ ] **Step 5:** Commit `Detect VPN by the route probe traffic actually takes`.

---

### Task 2: Сервисы, проба API на сервис, диагностика на сервис

**Files:**
- Modify: `lag_sonar/model.py` (добавить `Service`), `lag_sonar/config.py` (`SERVICES`, убрать `CLAUDE_HOST`/`CLAUDE_PATH`/`STATUS_URL` в записи сервисов; `DNS_PROBE_NAME` = хост Claude), `lag_sonar/probes.py`, `lag_sonar/diagnosis.py`
- Test: `tests/test_diagnosis.py`

**Interfaces:**
- Produces:
  - `model.Service(frozen dataclass)`: `key: str`, `label: str`, `letter: str`, `vendor: str`, `host: str`, `path: str`, `method: str = "GET"`, `status_url: str | None = None`. Свойства `api_probe -> f"{key}_api"`, `status_probe -> f"{key}_status"`.
  - `config.SERVICES: tuple[Service, ...]` — `Service("claude", "Claude", "C", "Anthropic", "api.anthropic.com", "/v1/models", status_url="https://status.anthropic.com/api/v2/status.json")`, `Service("antigravity", "Antigravity", "G", "Google", "daily-cloudcode-pa.googleapis.com", "/v1internal:loadCodeAssist", method="POST")`.
  - `probes.probe_service_api(service: Service) -> Probe` (имя пробы `service.api_probe`; логика `probe_claude_api` без изменений, плюс метод и тело `{}` для POST). `probes.probe_service_status(service) -> Probe` (имя `service.status_probe`, URL `service.status_url`). Старые `probe_claude_*` удалить.
  - `diagnosis.diagnose(probes, topo, service: Service = config.SERVICES[0]) -> Verdict`.

Поведение `diagnose` для сервиса: всё как сейчас, только вместо `"claude_api"`/`"claude_status"` — пробы сервиса, «Claude» в текстах → `service.label`, «Anthropic» → `service.vendor`, строки меню `f"{label} API"` и `f"Статус {vendor}"`. Новое правило после собственного 403: если **другой** сервис из `config.SERVICES` получил `status == 403`, ядро `BLOCKED`, заголовок `f"{label} недоступен: выход из заблокированного региона (видно по {other.label})"`.

- [ ] **Step 1: Write the failing tests** (фикстура `probes()` дополняется `"antigravity_api": Probe("antigravity_api", True, 300.0, extra={"status": 401})`; `AG = config.SERVICES[1]`):

```python
def test_antigravity_ok_on_401():
    v = diagnose(probes(), LINKED, AG)
    assert v.core is CoreState.OK
    assert any(r.label == "Antigravity API" for r in v.details)
    assert not any(r.label.startswith("Статус") for r in v.details)

def test_antigravity_slow_and_down_use_its_own_probe():
    slow = probes(antigravity_api=Probe("antigravity_api", True, 2400.0, extra={"status": 401}))
    assert diagnose(slow, LINKED, AG).core is CoreState.SLOW
    assert diagnose(slow, LINKED).core is CoreState.OK  # Claude не задет
    down = probes(antigravity_api=fail("antigravity_api"))
    assert diagnose(down, LINKED, AG).core is CoreState.DOWN

def test_antigravity_blocked_when_claude_sees_403():
    p = probes(claude_api=Probe("claude_api", False, 110.0, extra={"status": 403}),
               antigravity_api=Probe("antigravity_api", True, 300.0, extra={"status": 401, "age_s": 30.0}))
    v = diagnose(p, NO_VPN, AG)
    assert v.core is CoreState.BLOCKED
    assert "видно по Claude" in v.headline

def test_claude_headline_unchanged_by_service_split():
    assert "Claude" in diagnose(probes(claude_api=fail("claude_api")), LINKED).headline
```

- [ ] **Step 2:** `python3 -m pytest tests/test_diagnosis.py -q` → новые падают.
- [ ] **Step 3:** Реализовать `Service`, `SERVICES`, пробы и `diagnose(..., service)`. Обновить вызовы в `runner.collect` (временно: `probe_service_api(SERVICES[0])` под ключом `"claude_api"`), чтобы приложение не сломалось до Task 3.
- [ ] **Step 4:** `python3 -m pytest tests/ -q` → всё зелёное (старые тесты диагностики проходят без правок).
- [ ] **Step 5:** Commit `Describe AI services as data and diagnose each one`.

---

### Task 3: Цикл опроса с вердиктом на каждый сервис

**Files:**
- Modify: `lag_sonar/runner.py`
- Test: `tests/test_runner.py`

**Interfaces:**
- Consumes: `config.SERVICES`, `probe_service_api`, `probe_service_status`, `diagnose(probes, topo, service)` из Task 2.
- Produces: `Monitor.tick() -> dict[str, Verdict]` (ключ `service.key`, порядок как в `SERVICES`); `Monitor.interval` — DEGRADED, если хоть один опубликованный вердикт деградирован. Сигнатура сборщика прежняя, позиционная: `collect(topo, need_api: bool, need_status: bool)`; при `need_api` — API-проба каждого сервиса, при `need_status` — статус каждого сервиса с `status_url`.

Гистерезис, кэш редких проб и пометка возраста — как сейчас, но по сервису: `_published`, `_pending`, `_pending_count` становятся словарями по ключу сервиса; кэшируются все пробы с суффиксом `_api`/`_status`. Смена топологии сбрасывает всё. Сбой сборщика → `{key: опубликованный или UNMEASURED}`.

- [ ] **Step 1: Обновить существующие тесты:** `monitor.tick()` → `monitor.tick()["claude"]`; `healthy()` получает `"antigravity_api": Probe("antigravity_api", True, 300.0, extra={"status": 401})`; `test_cached_claude_result…` удаляет и `antigravity_api`. Новые тесты:

```python
def test_tick_returns_a_verdict_per_service():
    monitor, _ = make_monitor([healthy()])
    assert list(monitor.tick()) == ["claude", "antigravity"]

def test_hysteresis_is_independent_per_service():
    ag_down = healthy(); ag_down["antigravity_api"] = Probe("antigravity_api", False, detail="таймаут")
    monitor, _ = make_monitor([healthy(), ag_down, ag_down])
    monitor.tick(); monitor.tick()
    v = monitor.tick()
    assert v["antigravity"].core is CoreState.DOWN
    assert v["claude"].core is CoreState.OK

def test_antigravity_trouble_alone_shortens_the_interval(): ...  # ag_down ×3 → interval == NETWORK_INTERVAL_DEGRADED

def test_network_change_resets_both_icons(): ...  # как test_network_change_resets_hysteresis, но ag_down; после смены сети оба вердикта публикуются сразу

def test_collector_failure_on_first_tick_gives_unmeasured_for_both(): ...  # оба == UNMEASURED
```

- [ ] **Step 2:** `python3 -m pytest tests/test_runner.py -q` → падают.
- [ ] **Step 3:** Реализовать.
- [ ] **Step 4:** `python3 -m pytest tests/ -q` → всё зелёное.
- [ ] **Step 5:** Commit `Publish a separate verdict for each AI service`.

---

### Task 4: Два значка, меню, CLI, README

**Files:**
- Modify: `lag_sonar/app.py`, `lag_sonar/menu.py`, `lag_sonar/cli.py`, `README.md`

**Interfaces:**
- Consumes: `Monitor.tick() -> dict[str, Verdict]`, `config.SERVICES` (`label`, `letter`).
- Produces: `menu.build(verdict, target, *, version="", service_key: str)` — у пункта «Скопировать отчёт» `representedObject = service_key`; `copyReport_(sender)` берёт вердикт по `sender.representedObject()`.

Приложение: по `NSStatusItem` на сервис; у кнопки картинка `icon.render(...)`, заголовок `service.letter`, `setImagePosition_(NSImageLeft)`; подсказка — `f"{label}: {headline}"`. Переход пишется в журнал с префиксом `service.key`. Таймер и фоновый цикл — один на оба. CLI печатает вердикты подряд через пустую строку; `CORE_LABEL` без слова «Claude», имя сервиса подставляется при выводе; код выхода 0, только если все `all_good`. README: таблица значков — про буквы `C`/`G`; пример вывода CLI без Pepper (AmneziaWG); раздел про Antigravity: что меряется и что блокировка у него выводится по Claude; число тестов.

- [ ] **Step 1:** Реализовать.
- [ ] **Step 2:** `python3 -m pytest tests/ -q` → зелёное; `python3 -m lag_sonar.cli` печатает два блока, у Antigravity задержка ~300 мс и `HTTP 401`.
- [ ] **Step 3:** `python3 -m lag_sonar` из исходников (временно, установленное приложение выйти): видны два значка `C` и `G`, у каждого своё меню, «Скопировать отчёт» в меню `G` даёт текст про Antigravity.
- [ ] **Step 4:** Commit `Show Claude Code and Antigravity as two menu bar icons`.
- [ ] **Step 5:** `./scripts/build-app.sh && ./scripts/install-app.sh` — только после подтверждения Игоря (заменяет приложение в /Applications).
