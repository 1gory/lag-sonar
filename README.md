<p align="center">
  <img src="docs/images/app-icon.png" width="128" alt="lag-sonar icon">
</p>

<h1 align="center">lag-sonar</h1>

<p align="center">
  A macOS menu bar indicator that answers one question at a glance:<br>
  <b>Claude is slow. Is it my network, my VPN, or is it them?</b>
</p>

<p align="center">
  <img src="docs/images/menu.png" width="600" alt="The lag-sonar menu: network layers, Claude and Antigravity">
</p>

lag-sonar measures every layer between your Mac and the AI services you work
with: Wi-Fi, router, ISP, VPN tunnel, DNS, and the APIs themselves. It folds the
result into a single icon. The **ring** shows the network, the **core** shows the
services. A green ring with a red core means your side is fine and the problem
is upstream.

It watches two services:

- **Claude Code**: the Anthropic API plus the official Anthropic status page;
- **Antigravity** (`agy`): Google's Cloud Code endpoint, which serves both Gemini
  and Claude Opus inside Antigravity.

It works with **any VPN client**: AmneziaWG, WireGuard, OpenVPN, V2Box and so on.
The VPN counts as on when probe traffic actually goes into a tunnel, not because
a particular app is running.

The interface speaks **English and Russian**. Switch it in the menu under
**Язык / Language**, or pass `--lang en` / `--lang ru` to the CLI. On first
launch it follows the macOS language.

> The screenshot above is a rendered mock built from the real menu code.

## Reading the icon

<p align="center">
  <img src="docs/images/legend.png" width="800" alt="Every state of the ring and the core">
</p>

**Ring: the network.** It shows the lowest broken layer, because that is the
one to fix first. While the ring is not green, the core usually goes grey: with
no network there is nothing to say about the services.

**Core: the services.** While Claude and Antigravity are in the same state, the
core is one shape. Shape and colour always agree, so the icon stays readable on
any wallpaper:

| shape | meaning |
|---|---|
| ● green dot | answering normally |
| ▲ amber triangle | answering, but slower than 1.5 s |
| ■ purple square | the request is cut off on the way: regional block, turn on a VPN |
| ✕ red cross | not answering |
| ○ grey outline | unknown: no network, or not measured yet |

When the two services disagree, the core **splits in half: Claude on the left,
Antigravity on the right**. Each half takes its own colour. Half shapes are
unreadable at 18 pt, so halves are plain semicircles. The one exception is an
incident declared on the Anthropic status page: it is drawn as a red **“!”** in
the left half, so it never looks like a plain timeout.

Click the icon for the layer-by-layer breakdown with measured latencies. **Copy
report** puts the same text on the clipboard, ready to paste into a chat.

## How it works

You can only tell "my problem" from "their problem" by measuring both paths at
once. Every cycle runs all probes in parallel:

```mermaid
flowchart LR
    mac([Mac]) --> link[Wi-Fi / cable<br>has an IPv4 address?]
    link --> router[Router<br>answers on 80/443/53?]
    router --> direct[Internet, bypassing the VPN<br>TLS to 1.1.1.1 / 8.8.8.8<br>socket bound to en0]
    router --> tunnel[Internet through the VPN<br>TLS to 1.1.1.1 / 8.8.8.8<br>normal routing]
    tunnel --> dns[DNS<br>resolves api.anthropic.com?]
    dns --> claude[Claude API<br>GET /v1/models]
    dns --> ag[Antigravity API<br>POST /v1internal:loadCodeAssist]
    claude -.-> status[Anthropic status page]
```

| direct path | through the VPN | verdict |
|---|---|---|
| ok | ok | the network is fine |
| ok | fails | the VPN, or the router on the way to it |
| fails | fails | the ISP or the router |

Both paths share the router, so "ok / fails" cannot tell the VPN from the
router. To check, repeat the measurement on another network (a phone hotspot,
say). If the VPN works there, the router is to blame.

Three details keep the diagnosis honest:

1. **Probes run all the way to a TLS handshake, not just `connect()`.** A VPN
   client acknowledges TCP connections locally. On a dead tunnel, `connect()`
   returns in 0.4 ms and pretends the network is alive.
2. **The API probe reads status codes.** A request without a key gets `401` when
   the API is reachable and `403` when the region is blocked. The first is the
   healthy answer, the second means you need a VPN.
3. **VPN detection follows the real route.** lag-sonar asks
   `route -n get 1.1.1.1`, not `route get default`. wg-quick and OpenVPN route
   all traffic through `0/1` + `128/1` and leave the default route on Wi-Fi, so
   the default route would wrongly say the VPN is off.

### Antigravity

Antigravity talks to `daily-cloudcode-pa.googleapis.com`. Claude Opus inside
`agy` goes there too, not to `api.anthropic.com`. The probe is
`POST /v1internal:loadCodeAssist` without a key, and the healthy answer is `401`
in about 300 ms.

Google does not reveal a regional block to keyless requests: the answer is the
same with and without a VPN. So the block is inferred from Claude. When
Anthropic answers `403`, Antigravity is also marked blocked, and the menu says
it was "seen via Claude". Antigravity has no status page to check.

### Timing and noise

| what | how often |
|---|---|
| network layers | every 2 s |
| Claude and Antigravity APIs | every 4 s, every 2 s while something is wrong |
| Anthropic status page | every 5 min |

The top line of the menu, `↻ 1.734 s`, counts down to the next check while the
menu is open, and the rows refresh in place when it lands. API answers can be a
few seconds old, so the menu marks their age ("9 s ago") rather than passing an
old number off as fresh. The icon changes
only after two identical measurements in a row: on a real VPN link, latency
swings from 450 ms to a timeout, and without this the icon would flicker all the
time. A lost link is the exception and shows up at once.

## Install

The usual way is the standalone `LagSonar.app`. Python and PyObjC are bundled
inside, so the Mac it runs on needs no Python.

```bash
./scripts/build-app.sh                 # build dist/LagSonar.app (~45 MB)
./scripts/install-app.sh               # copy to /Applications, add to Login Items, launch
./scripts/install-app.sh --uninstall   # remove from Login Items and delete
```

Building needs `python3` from python.org (universal2) for py2app. After
changing the code, rebuild and reinstall: the app does not read the source tree.

On first launch macOS asks for two permissions: control of "System Events" (to
add the login item) and **Local Network** access. Local Network is required:
without it the router probe always reports "host unreachable". If you denied
it, go to System Settings → Privacy & Security → Local Network → LagSonar.

Transitions between states are logged with the full layer breakdown to
`~/Library/Logs/lag-sonar.log`.

### From source

Requires Python 3 with PyObjC:

```bash
python3 -c "import AppKit" || pip3 install pyobjc-framework-Cocoa
python3 -m lag_sonar             # the menu bar icon
python3 -m lag_sonar.cli         # one measurement in the terminal
python3 -m lag_sonar.cli --watch # keep measuring
python3 -m lag_sonar.cli --lang en
```

```
◎ Claude is slow: 3.6 s
  network is fine · Claude is slow

  ✓ Wi-Fi / cable      en0 · 192.168.0.10
  ✓ Router             192.168.0.1 · 4 ms
  ✓ Direct internet    75 ms
  ✓ VPN · AmneziaWG    3.3 s (+3225 ms over direct)
  ✓ DNS                5 ms
  ✓ Claude API         3.6 s · HTTP 401 · 9 s ago
  ✓ Anthropic status   All Systems Operational

◎ Antigravity is answering normally
  ...
  ✓ Antigravity API    278 ms · HTTP 401
```

The CLI exits with code 0 only when both services are healthy, so it works in
scripts too. For development you can autostart from source with a LaunchAgent
(`./scripts/install-agent.sh`, `--uninstall` to stop). Do not run it alongside
the app or you will get two icons. `install-app.sh` removes the agent for you.

## Development

```bash
python3 -m pytest tests/ -q              # 162 tests, all offline
python3 scripts/render_icons.py          # contact sheet of every icon in artifacts/
python3 scripts/render_readme_images.py  # regenerate the pictures in this README
```

```
config.py     intervals, timeouts, thresholds and the list of services
netinfo.py    topology: physical interface, gateway, is a VPN on
probes.py     network probes, each with a hard timeout, never raising
diagnosis.py  pure function: probes → verdict for one service, no I/O
icon.py       draws the icon from the states, no network
menu.py       the dropdown and the copyable report
runner.py     polling schedule, cache and per-service hysteresis
app.py        NSStatusItem, timer, background measuring thread
cli.py        the same verdicts in a terminal
i18n.py       English translations, keyed by the Russian text in the code
```

Design notes, in Russian: [the original design](docs/superpowers/specs/2026-09-30-lag-sonar-design.md),
[any VPN + Antigravity](docs/superpowers/specs/2026-12-16-any-vpn-and-antigravity-design.md)
and [the language switch](docs/superpowers/specs/2026-12-16-language-switch-design.md).

To add a string to the interface, wrap it in `tr("…")` and add its English
translation to `lag_sonar/i18n.py`; a test fails if a translation is missing
or its `{placeholders}` differ.

## Changelog

### December 2026: any VPN, Antigravity, one split icon

- **Works with any VPN client.** lag-sonar used to look at the default route
  only, which missed clients that route traffic through `0/1` + `128/1` and
  leave the default route on Wi-Fi. It now follows the route to the probe
  address itself.
- **Antigravity support.** A second service, described as data next to Claude:
  its own API probe, its own verdict, and its own hysteresis, so a flaky
  Antigravity never makes the Claude part of the icon blink.
- **One icon for both services.** Two separate icons took too much room in the
  menu bar. The core now splits into halves only when the services disagree,
  and the familiar shapes stay for the common cases. The menu lists the network
  once, then every service.
- **Incidents stay visible.** An Anthropic incident is drawn as a red "!" in
  Claude's half instead of a red semicircle.
- **English and Russian.** Every string in the menu, report, tooltip and CLI is
  translated. Switch under **Язык / Language** (remembered between launches)
  or with `--lang`; the default follows macOS.
- **Countdown in the menu.** `↻ 1.734 s` on top counts down to the next check,
  and fresh results show up without reopening the menu. Checks used to pause
  while the menu was open.
- **Clearer wording.** When only the tunnel fails, the menu blames "the VPN or
  the router", because the probes cannot tell them apart.

### October 2026: a real app

- Packaged as a standalone `LagSonar.app` with a Login Items installer.
- Transitions are logged with the full layer breakdown; the network is polled
  every 2 s, since Claude's lags last only 10–30 s.

### September 2026: first version

- Layered diagnosis (link, router, ISP, VPN, DNS, Claude API, status page), the
  ring-and-core menu bar icon, the CLI, and an offline test suite.
