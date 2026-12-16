# Countdown Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A `↻ 1.734 с` line at the top of the menu counts down to the next check while the menu is open.

**Architecture:** `menu.py` gets the text and a way to replace the top of an existing menu; `app.py` owns one `NSMenu`, its delegate, a 50 ms timer while open, and a cycle timer in common modes.

**Tech Stack:** Python 3.10, PyObjC (NSMenu, NSMenuDelegate, NSTimer, NSRunLoop), pytest.

**Spec:** `docs/superpowers/specs/2026-12-16-countdown-design.md`

## Global Constraints

- Text: `↻ {n} с` / `↻ {n} s`, `n` with exactly three decimals, never negative; `↻ …` while a check runs.
- No network or blocking work on the main thread (existing rule in `app.py`).
- Every new user-visible literal goes through `tr()` and has an `EN` entry.

## Review Focus

1. Menu open across a check: the counter reaches 0, shows `↻ …`, then the rows refresh in place and the counter restarts from ~2.000.
2. Hovered action or open language submenu while a check lands: it stays open (actions are not recreated).
3. Menu closed: no 50 ms timer keeps running (battery).
4. A check that takes longer than the interval: the counter stays at `↻ …`, never shows a negative number.
5. Language switch while the menu was open: next open shows the counter in the new language.

---

### Task 1: Countdown text and in-place refresh in `menu.py`

**Files:** Modify `lag_sonar/menu.py`, `lag_sonar/i18n.py`; Test `tests/test_menu.py`

**Interfaces — Produces:**
- `countdown_text(remaining: float | None) -> str`
- `build(verdicts, target, *, version="", countdown="", menu=None) -> NSMenu` — fills `menu` (cleared first) or a new one; item 0 is the counter.
- `update(menu, verdicts, countdown="") -> None` — replaces every item above the `refresh:` item; the items from `refresh:` down are untouched.
- `set_countdown(menu, text) -> None` — retitles item 0.

- [ ] Write failing tests: `countdown_text(1.7344) == "↻ 1.734 с"`, `countdown_text(-0.2) == "↻ 0.000 с"`, `countdown_text(None) == "↻ …"`, English gives `"↻ 1.734 s"`; `build` into the same menu twice keeps the item count; `update` keeps the `refresh:` item and everything after it as the same objects and puts the new headline in; item 0 title equals the countdown passed in.
- [ ] Run `python3 -m pytest tests/test_menu.py -q` — Expected: FAIL (names missing).
- [ ] Implement; add `"↻ {n} с": "↻ {n} s"` to `EN`.
- [ ] Run `python3 -m pytest tests/ -q` — Expected: all pass.
- [ ] Commit.

### Task 2: Live counter in `app.py`, README

**Files:** Modify `lag_sonar/app.py`, `scripts/render_readme_images.py`, `README.md`, `docs/images/menu.png`

**Interfaces — Consumes:** Task 1's `build`, `update`, `set_countdown`, `countdown_text`.

- [ ] Controller keeps one `NSMenu` set on the status item once, is its delegate; `_show()` calls `update` (or `build` when empty / on language switch).
- [ ] Cycle timer: `NSTimer.timerWithTimeInterval_…` added with `NSRunLoopCommonModes`; `_schedule` stores `_next_at = time.monotonic() + delay`.
- [ ] `menuWillOpen_` starts a repeating 0.05 s common-modes timer calling `set_countdown`; `menuDidClose_` invalidates it. Remaining = `None` while `_busy`.
- [ ] Verify live with a script driving the controller (no screen recording available): counter decreases, `↻ …` during a check, action item objects survive a check, timer gone after close.
- [ ] Mockup: counter line on top, separator before Quit; regenerate `docs/images/menu.png`; README changelog line.
- [ ] Run `python3 -m pytest tests/ -q` — Expected: all pass. Commit.
