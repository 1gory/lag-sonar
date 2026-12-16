"""Цикл опроса: что и когда измерять, и когда верить результату.

Отвечает на три вопроса, которые не место решать ни пробам, ни диагностике:
какие пробы пора запускать, сколько ждать подтверждения перед сменой иконки
и как часто повторять цикл.
"""

from __future__ import annotations

import logging
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from typing import Callable

from . import config, netinfo, probes as probe_module
from .diagnosis import diagnose
from .i18n import tr
from .model import CoreState, Probe, RingState, Topology, Verdict

log = logging.getLogger("lag_sonar.runner")

# Состояния, при которых опрашиваем чаще: человек ждёт, когда починится.
DEGRADED_RINGS = frozenset(
    {RingState.NO_LINK, RingState.ISP_DOWN, RingState.VPN_DOWN, RingState.DNS_DOWN}
)
DEGRADED_CORES = frozenset(
    {CoreState.DOWN, CoreState.SLOW, CoreState.BLOCKED, CoreState.INCIDENT}
)

# Показывается до первого удачного цикла и когда измерение не состоялось.
UNMEASURED = Verdict(
    ring=RingState.UNKNOWN,
    core=CoreState.UNKNOWN,
    headline="Состояние ещё не измерено",
)


def collect(topo: Topology, need_api: bool, need_status: bool) -> dict[str, Probe]:
    """Запустить пробы параллельно.

    Каждая проба уходит в свой поток: суммарное время цикла определяется самой
    медленной, а не суммой таймаутов. В главном потоке не выполняется ничего.
    """
    tasks: dict[str, Callable[[], Probe]] = {
        "link": lambda: probe_module.probe_link(topo),
        "gateway": lambda: probe_module.probe_gateway(topo),
        "direct": lambda: probe_module.probe_direct(topo),
        "tunnel": lambda: probe_module.probe_tunnel(topo),
        "dns": probe_module.probe_dns,
    }
    for service in config.SERVICES:
        if need_api:
            tasks[service.api_probe] = lambda s=service: probe_module.probe_service_api(s)
        if need_status and service.status_url:
            tasks[service.status_probe] = lambda s=service: probe_module.probe_service_status(s)

    results: dict[str, Probe] = {}
    with ThreadPoolExecutor(max_workers=len(tasks), thread_name_prefix="probe") as pool:
        futures = {name: pool.submit(fn) for name, fn in tasks.items()}
        for name, future in futures.items():
            try:
                results[name] = future.result()
            except Exception as exc:  # noqa: BLE001
                log.warning("проба %s упала: %r", name, exc)
                results[name] = Probe(name, False, detail=tr("сбой пробы"))
    return results


class Monitor:
    """Состояние опроса между тиками.

    Хранит кэш редких проб, счётчик подтверждений для гистерезиса и момент
    последнего опроса каждой группы.
    """

    def __init__(
        self,
        collector: Callable[[Topology, bool, bool], dict[str, Probe]] = collect,
        snapshot: Callable[[], Topology] = netinfo.snapshot,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._collect = collector
        self._snapshot = snapshot
        self._clock = clock

        self._cache: dict[str, Probe] = {}
        self._cache_time: dict[str, float] = {}
        self._last_api: float | None = None
        self._last_status: float | None = None

        self._topology: Topology | None = None
        # Гистерезис у каждого значка свой — по ключу сервиса.
        self._published: dict[str, Verdict] = {}
        self._pending: dict[str, tuple[RingState, CoreState]] = {}
        self._pending_count: dict[str, int] = {}

    # --- расписание ---------------------------------------------------------

    @property
    def _degraded(self) -> bool:
        """Хоть один значок не в норме."""
        return any(
            v.ring in DEGRADED_RINGS or v.core in DEGRADED_CORES
            for v in self._published.values()
        )

    @property
    def interval(self) -> float:
        """Через сколько секунд имеет смысл повторить цикл."""
        return (
            config.NETWORK_INTERVAL_DEGRADED if self._degraded else config.NETWORK_INTERVAL_OK
        )

    def _due(self, last: float | None, ok_period: float, degraded_period: float) -> bool:
        if last is None:
            return True
        period = degraded_period if self._degraded else ok_period
        return self._clock() - last >= period

    # --- цикл ---------------------------------------------------------------

    def tick(self) -> dict[str, Verdict]:
        """Один цикл измерения. Возвращает вердикт на каждый сервис по его ключу."""
        try:
            topo = self._snapshot()
        except Exception as exc:  # noqa: BLE001
            log.warning("не удалось снять топологию: %r", exc)
            topo = self._topology or Topology()

        if not topo.same_shape(self._topology):
            # Сеть сменилась — прошлые замеры больше ни о чём не говорят.
            self._reset_hysteresis()
            self._cache.clear()
            self._cache_time.clear()
            self._last_api = None
            self._last_status = None
        self._topology = topo

        need_api = self._due(
            self._last_api, config.CLAUDE_INTERVAL_OK, config.CLAUDE_INTERVAL_DEGRADED
        )
        need_status = self._due(self._last_status, config.STATUS_INTERVAL, config.STATUS_INTERVAL)

        try:
            fresh = self._collect(topo, need_api, need_status)
        except Exception as exc:  # noqa: BLE001
            # Несостоявшееся измерение — не то же самое, что измеренная поломка.
            # Показывать «сети нет» на основании отсутствия данных нельзя.
            log.warning("сбор проб упал: %r", exc)
            return {
                s.key: self._published.get(s.key, UNMEASURED) for s in config.SERVICES
            }

        now = self._clock()
        if any(s.api_probe in fresh for s in config.SERVICES):
            self._last_api = now
        if any(s.status_probe in fresh for s in config.SERVICES):
            self._last_status = now

        # Кэшируем только редкие пробы: сетевые всегда свежие.
        for name, probe in fresh.items():
            if name.endswith(("_api", "_status")):
                self._cache[name] = probe
                self._cache_time[name] = now

        merged: dict[str, Probe] = {}
        for name, probe in self._cache.items():
            # Помечаем возраст: иначе полуминутной давности задержка в меню
            # выглядит как только что измеренная.
            age = now - self._cache_time.get(name, now)
            merged[name] = replace(probe, extra={**probe.extra, "age_s": age})
        merged.update(fresh)

        return {
            s.key: self._publish(s.key, diagnose(merged, topo, s)) for s in config.SERVICES
        }

    # --- гистерезис ---------------------------------------------------------

    def _reset_hysteresis(self) -> None:
        self._pending.clear()
        self._pending_count.clear()
        self._published.clear()

    def _publish(self, key: str, verdict: Verdict) -> Verdict:
        """Пропустить вердикт через гистерезис.

        Смена показанного состояния требует подтверждения, иначе на канале
        с разбросом от 450 мс до таймаута иконка мигала бы непрерывно.
        Исключение — пропавший линк: этот факт достоверен сразу.
        """
        shape = (verdict.ring, verdict.core)
        published = self._published.get(key)

        if (
            published is None
            or verdict.ring is RingState.NO_LINK
            # Подтверждение текущего состояния: обновляем цифры в меню.
            or shape == (published.ring, published.core)
        ):
            return self._accept(key, verdict)

        if shape == self._pending.get(key):
            self._pending_count[key] += 1
        else:
            self._pending[key] = shape
            self._pending_count[key] = 1

        if self._pending_count[key] >= config.HYSTERESIS:
            return self._accept(key, verdict)
        return published

    def _accept(self, key: str, verdict: Verdict) -> Verdict:
        self._published[key] = verdict
        self._pending.pop(key, None)
        self._pending_count.pop(key, None)
        return verdict
