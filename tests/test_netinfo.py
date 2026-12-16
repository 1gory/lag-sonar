"""Разбор вывода системных утилит на зафиксированных образцах.

Образцы сняты с живой машины 2026-09-30, чтобы разбор проверялся против
настоящего формата, а не против выдуманного.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from lag_sonar import netinfo
from lag_sonar.netinfo import (
    Interface,
    is_tunnel,
    is_virtual,
    parse_route_default,
    parse_scutil_nc,
    pick_physical,
)

ROUTE_VIA_VPN = """   route to: default
destination: default
       mask: default
  interface: utun8
      flags: <UP,DONE,CLONING,STATIC,GLOBAL>
 recvpipe  sendpipe  ssthresh  rtt,msec    rttvar  hopcount      mtu     expire
       0         0         0         0         0         0      1500         0
"""

ROUTE_VIA_WIFI = """   route to: default
destination: default
       mask: default
    gateway: 192.168.0.1
  interface: en0
      flags: <UP,GATEWAY,DONE,STATIC,PRCLONING,GLOBAL>
"""

SCUTIL_NC = """Available network connection services in the current set (*=enabled):
* (Disconnected)   F9CF603C-81A8-4534-BB6E-0231D7161240 PPP --> Healbe Gobe (BaseFW) "Healbe Gobe (BaseFW) 2"         [PPP:Modem]
* (Connected)      F8F6CC2D-A2BD-409C-959D-5A646C247F44 VPN (info.peppervpn.app) "PepperVPN"                      [VPN:info.peppervpn.app]
* (Disconnected)   69A114EE-9C09-4C3E-9DF6-A89CD12FE5AD VPN (hossin.asaadi.V2Box) "V2BOX"                          [VPN:hossin.asaadi.V2Box]
"""


def test_parse_route_through_tunnel_has_no_gateway():
    iface, gateway = parse_route_default(ROUTE_VIA_VPN)
    assert iface == "utun8"
    assert gateway is None


def test_parse_route_through_wifi_yields_gateway():
    iface, gateway = parse_route_default(ROUTE_VIA_WIFI)
    assert iface == "en0"
    assert gateway == "192.168.0.1"


def test_parse_route_handles_empty_output():
    assert parse_route_default("") == (None, None)


def test_parse_scutil_finds_the_connected_vpn():
    assert parse_scutil_nc(SCUTIL_NC) == "PepperVPN"


def test_parse_scutil_returns_none_when_all_disconnected():
    text = SCUTIL_NC.replace("(Connected)     ", "(Disconnected)  ")
    assert parse_scutil_nc(text) is None


def test_parse_scutil_ignores_connected_modems():
    """PPP-модем от фитнес-браслета — не VPN, и путать его нельзя."""
    text = """Available network connection services in the current set (*=enabled):
* (Connected)      F9CF603C-0000-0000-0000-000000000000 PPP --> Healbe Gobe (BaseFW) "Healbe Gobe" [PPP:Modem]
"""
    assert parse_scutil_nc(text) is None


def test_virtual_and_tunnel_classification():
    assert is_virtual("utun8") and is_tunnel("utun8")
    assert is_virtual("lo0") and not is_tunnel("lo0")
    assert is_virtual("awdl0")
    assert not is_virtual("en0")
    assert not is_tunnel("en0")


def test_pick_physical_prefers_the_default_route_interface():
    candidates = [
        Interface("bridge0", "169.254.11.2"),
        Interface("en0", "192.168.0.248"),
    ]
    assert pick_physical(candidates, default_iface="en0").name == "en0"


def test_pick_physical_skips_link_local_addresses():
    """169.254.x — самоназначенный адрес, наружу через него не выйти."""
    candidates = [
        Interface("bridge0", "169.254.11.2"),
        Interface("en0", "192.168.0.248"),
    ]
    assert pick_physical(candidates, default_iface="utun8").name == "en0"


def test_pick_physical_prefers_real_nic_over_vm_bridge():
    """bridge100 — сеть для виртуалок: адрес маршрутизируемый, но наружу не ведёт."""
    candidates = [
        Interface("bridge100", "192.168.64.1"),
        Interface("en0", "192.168.0.248"),
    ]
    assert pick_physical(candidates, default_iface="utun8").name == "en0"


def test_pick_physical_returns_none_without_candidates():
    assert pick_physical([], default_iface=None) is None


def test_pick_physical_falls_back_to_link_local_if_nothing_else():
    candidates = [Interface("bridge0", "169.254.11.2")]
    assert pick_physical(candidates, default_iface=None).name == "bridge0"


ROUTE_TO_TARGET_VIA_TUNNEL = """   route to: 1.1.1.1
destination: 0.0.0.0
       mask: 128.0.0.0
  interface: utun6
      flags: <UP,DONE,STATIC,PRCLONING,GLOBAL>
"""

ROUTE_TO_TARGET_VIA_WIFI = """   route to: 1.1.1.1
destination: default
       mask: default
    gateway: 192.168.0.1
  interface: en0
      flags: <UP,GATEWAY,DONE,STATIC,PRCLONING,GLOBAL>
"""


def _fake_system(monkeypatch, route_to_target: str) -> list[list[str]]:
    """Подменить утилиты: маршрут по умолчанию всегда через Wi-Fi."""
    seen: list[list[str]] = []

    def run(cmd, timeout=2.0):
        if cmd[0].endswith("route"):
            seen.append(cmd)
            if cmd[-1] == "1.1.1.1":
                return route_to_target
            return ROUTE_VIA_WIFI
        return ""

    monkeypatch.setattr(netinfo, "_run", run)
    monkeypatch.setattr(
        netinfo, "list_ipv4_interfaces", lambda: [Interface("en0", "192.168.0.169")]
    )
    monkeypatch.setattr(netinfo, "_route_cache", None)
    monkeypatch.setattr(netinfo, "_vpn_cache", None)
    return seen


def test_vpn_detected_when_probe_target_routes_into_tunnel(monkeypatch):
    """VPN в стиле wg-quick: маршрут по умолчанию на Wi-Fi, а весь трафик — в 0/1 + 128/1."""
    seen = _fake_system(monkeypatch, ROUTE_TO_TARGET_VIA_TUNNEL)
    topo = netinfo.snapshot()
    assert topo.vpn_active is True
    assert topo.default_iface == "utun6"
    assert topo.gateway == "192.168.0.1"
    assert any("1.1.1.1" in cmd for cmd in seen)
    assert not any(cmd[-1] == "default" and "-ifscope" not in cmd for cmd in seen)


def test_vpn_off_when_probe_target_routes_via_wifi(monkeypatch):
    _fake_system(monkeypatch, ROUTE_TO_TARGET_VIA_WIFI)
    topo = netinfo.snapshot()
    assert topo.vpn_active is False
    assert topo.vpn_name is None
    assert topo.default_iface == "en0"
    assert topo.gateway == "192.168.0.1"
