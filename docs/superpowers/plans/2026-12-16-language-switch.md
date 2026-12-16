# Русский и английский интерфейс — план реализации

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Интерфейс lag-sonar (меню, отчёт, подсказка, CLI) переключается между русским и английским; картинки README — на английском.

**Architecture:** Модуль `i18n.py` с таблицей `EN` (ключ — русский текст) и функцией `tr()`. Язык — переменная модуля, её ставят приложение (из `NSUserDefaults`) и CLI (из `--lang`). Строки переводятся там, где создаются; постоянные — при показе.

**Tech Stack:** Python 3.10, PyObjC, pytest. Новых зависимостей нет.

**Spec:** `docs/superpowers/specs/2026-12-16-language-switch-design.md`

## Global Constraints

- Тесты: `python3 -m pytest tests/ -q`, все офлайн.
- Коммиты на английском (subject и body), без `Co-Authored-By`, почта из `git config` репозитория.
- Не переводятся: журнал (`log.*`), комментарии, докстринги, дизайн-документы.
- Подменю называется ровно «Язык / Language», пункты «Русский» и «English».
- Ключ настройки в `NSUserDefaults`: `language`, значения `"ru"` / `"en"`.

## Review Focus

1. Переключили язык, а опубликованный вердикт ещё на старом языке → после внеочередного замера меню на новом языке (гистерезис обновляет цифры при том же состоянии). Ручная проверка в Task 3.
2. Строка с подстановкой переведена, а подстановки в переводе другие → `KeyError` в фоне и значок застывает. Тест `test_translations_keep_placeholders` в Task 1.
3. Новая строка в `tr()` без перевода → в английском режиме вылезает русский. Тест `test_every_tr_string_has_translation` в Task 1.
4. `NSLocale` недоступен или язык macOS не русский и не английский → английский. Тест `test_system_lang_falls_back_to_english` в Task 1.
5. Сохранённое значение в `NSUserDefaults` мусорное → язык macOS. `i18n.set_lang` принимает только `"ru"`/`"en"`, иначе `ValueError`; приложение проверяет значение перед вызовом. Тест `test_set_lang_rejects_unknown` в Task 1.

---

### Task 1: `i18n` и перевод диагностики, проб, меню

**Files:**
- Create: `lag_sonar/i18n.py`
- Modify: `lag_sonar/diagnosis.py`, `lag_sonar/probes.py`, `lag_sonar/runner.py` (только `detail="сбой пробы"`), `lag_sonar/menu.py`
- Test: `tests/test_i18n.py`

**Interfaces:**
- Produces: `i18n.LANGS = ("ru", "en")`; `i18n.lang() -> str`; `i18n.set_lang(code: str) -> None` (`ValueError` на чужое); `i18n.system_lang() -> str` (`"ru"`, если первый язык из `NSLocale.preferredLanguages()` начинается с `ru`, иначе `"en"`; при любой ошибке `"en"`); `i18n.tr(text: str) -> str`; `i18n.EN: dict[str, str]`. `menu.headlines()` применяет `tr()` к каждому заголовку (так переводится постоянный `UNMEASURED` и «Всё работает»).

- [ ] **Step 1: Write the failing tests** в `tests/test_i18n.py` (фикстура `autouse` возвращает `set_lang("ru")` после теста):

```python
def test_every_tr_string_has_translation():
    # ast-обход lag_sonar/*.py: первый аргумент каждого вызова tr(...) — строковая константа, и она в EN
    assert missing == []

def test_translations_keep_placeholders():
    for ru, en in EN.items():
        assert set(re.findall(r"{(\w+)}", ru)) == set(re.findall(r"{(\w+)}", en)), ru

def test_tr_follows_language():
    set_lang("en"); assert tr("таймаут") == "timeout"
    set_lang("ru"); assert tr("таймаут") == "таймаут"
    set_lang("en"); assert tr("timeout") == "timeout"  # повторный tr безопасен

def test_set_lang_rejects_unknown():
    with pytest.raises(ValueError): set_lang("de")

def test_system_lang_falls_back_to_english(monkeypatch): ...  # подменить источник языков: ["de-DE"] → "en", ["ru-RU"] → "ru", исключение → "en"

@pytest.mark.parametrize("scenario", SCENARIOS)  # норма, медленно, 403, Claude down, AG down, авария, NO_VPN, ISP down, DNS down, VPN down, нет линка
def test_english_verdicts_have_no_cyrillic(scenario):
    set_lang("en")
    for s in config.SERVICES:
        v = diagnose(probes, topo, s)
        text = report_text([v])
        assert not re.search("[А-Яа-яЁё]", text), text
```

- [ ] **Step 2:** `python3 -m pytest tests/test_i18n.py -q` → падают (нет модуля).
- [ ] **Step 3:** Реализовать `i18n.py`; обернуть в `tr()` каждую строку интерфейса в `diagnosis.py`, `probes.py`, `runner.py` (`"сбой пробы"`, `UNMEASURED.headline` остаётся русским — переводится в `menu.headlines`), `menu.py` (пункты меню, «Всё работает»). Строки с подстановкой — шаблоны `tr("… {name} …").format(name=...)`; единицы `мс`/`с` в `_ms` — тоже через `tr`.
- [ ] **Step 4:** `python3 -m pytest tests/ -q` → всё зелёное (русские тесты не меняются: по умолчанию `ru`).
- [ ] **Step 5:** Commit `Add an i18n table and translate diagnosis, probes and menu`.

### Task 2: CLI `--lang`

**Files:** Modify `lag_sonar/cli.py`; Test `tests/test_i18n.py`

**Interfaces:** Consumes `i18n.set_lang`, `i18n.system_lang`, `i18n.tr`.

- [ ] **Step 1: Failing test** `test_cli_render_in_english`: `set_lang("en")`, `cli.render(verdict, service, color=False)` без кириллицы для сценария «норма».
- [ ] **Step 2:** Запустить → падает (подписи `RING_LABEL`/`CORE_LABEL` русские).
- [ ] **Step 3:** `render` прогоняет подписи через `tr()` (шаблоны `{label}`/`{vendor}` — до `.format`); `main` добавляет `--lang {ru,en}`, по умолчанию `system_lang()`, и вызывает `set_lang` до первого замера.
- [ ] **Step 4:** Полный прогон зелёный; `python3 -m lag_sonar.cli --lang en` печатает английский.
- [ ] **Step 5:** Commit `Add --lang to the CLI`.

### Task 3: Переключатель в меню приложения

**Files:** Modify `lag_sonar/menu.py`, `lag_sonar/app.py`

**Interfaces:** `menu.build(verdicts, target, *, version="")` добавляет подменю «Язык / Language» с пунктами `Русский`/`English` (`representedObject` — `"ru"`/`"en"`, действие `setLanguage:`, галочка у `i18n.lang()`). `LagSonarController.setLanguage_(sender)`: `set_lang`, `NSUserDefaults.standardUserDefaults().setObject_forKey_(code, "language")`, `_show()`, `_start_cycle()`. В `main()` до создания контроллера: сохранённое значение из `NSUserDefaults`, если оно в `LANGS`, иначе `system_lang()`.

- [ ] **Step 1:** Реализовать (UI без автотеста, как и прежний `app.py`).
- [ ] **Step 2:** Проверка скриптом: контроллер с подставным монитором, вызвать `setLanguage_` с пунктом `English` → заголовки меню и подсказка на английском, `NSUserDefaults` хранит `"en"`; вернуть исходное значение настройки.
- [ ] **Step 3:** Полный прогон зелёный. Commit `Switch the interface language from the menu`.

### Task 4: README на английских картинках, сборка, публикация

**Files:** Modify `scripts/render_readme_images.py`, `README.md`, `docs/images/menu.png`

- [ ] **Step 1:** Скрипт картинок ставит `set_lang("en")` перед `menu_mock()`; пункты меню в макете — через `tr()`; пересобрать картинки, посмотреть.
- [ ] **Step 2:** README: убрать «interface is in Russian», добавить переключатель «Язык / Language» и `--lang`; пример CLI — английский вывод `--lang en`; число тестов; Changelog — пункт про язык.
- [ ] **Step 3:** Commit `Show English in README pictures and document the language switch`; слить в main, `./scripts/build-app.sh && ./scripts/install-app.sh`, `git push origin main`.
