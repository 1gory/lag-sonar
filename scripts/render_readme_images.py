#!/usr/bin/env python3
"""Pictures for README.md, drawn by the same code as the menu bar icon.

    python3 scripts/render_readme_images.py    # writes docs/images/*.png

Re-run after changing icon.py so the README never shows a stale icon.
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

from AppKit import (
    NSAffineTransform,
    NSBezierPath,
    NSBitmapImageRep,
    NSColor,
    NSFont,
    NSFontAttributeName,
    NSForegroundColorAttributeName,
    NSGraphicsContext,
    NSMakeRect,
    NSPNGFileType,
    NSRectFill,
    NSString,
)

from lag_sonar import config, i18n, icon, menu
from lag_sonar.diagnosis import diagnose
from lag_sonar.model import CoreState as C, Probe, RingState as R, Topology
from make_app_icon import render as render_app_icon

OUT = ROOT / "docs" / "images"
SCALE = 2  # retina: crisp on GitHub at the displayed size

LEGEND = [
    ("Ring: the network", [
        ((R.OK, C.OK, None), "network is fine"),
        ((R.DNS_DOWN, C.UNKNOWN, None), "online, but DNS\ndoes not resolve"),
        ((R.VPN_DOWN, C.UNKNOWN, None), "direct works,\nVPN does not"),
        ((R.ISP_DOWN, C.UNKNOWN, None), "nothing gets out:\nISP or router"),
        ((R.NO_LINK, C.UNKNOWN, None), "no link,\nWi-Fi is off"),
        ((R.UNKNOWN, C.UNKNOWN, None), "not measured yet\n(startup)"),
    ]),
    ("Core: both services in the same state", [
        ((R.OK, C.OK, None), "both answer"),
        ((R.OK, C.SLOW, None), "both slower\nthan 1.5 s"),
        ((R.OK, C.BLOCKED, None), "region blocked,\nturn on a VPN"),
        ((R.OK, C.DOWN, None), "neither answers"),
        ((R.OK, C.UNKNOWN, None), "cannot tell:\nno network"),
    ]),
    ("Core split: Claude on the left, Antigravity on the right", [
        ((R.OK, C.OK, C.DOWN), "red half:\nnot answering"),
        ((R.OK, C.OK, C.SLOW), "amber half:\nslow"),
        ((R.OK, C.OK, C.BLOCKED), "purple half:\nblocked"),
        ((R.OK, C.INCIDENT, C.OK), "red “!”: Anthropic\nincident"),
        ((R.OK, C.OK, C.UNKNOWN), "grey outline:\nnot measured"),
        ((R.OK, C.SLOW, C.DOWN), "any mix:\nslow + down"),
    ]),
]


def _canvas(width: float, height: float, draw) -> bytes:
    """Draw in points on a SCALE× bitmap and return PNG bytes."""
    w, h = int(width * SCALE), int(height * SCALE)
    rep = NSBitmapImageRep.alloc().initWithBitmapDataPlanes_pixelsWide_pixelsHigh_bitsPerSample_samplesPerPixel_hasAlpha_isPlanar_colorSpaceName_bytesPerRow_bitsPerPixel_(
        None, w, h, 8, 4, True, False, "NSCalibratedRGBColorSpace", 0, 0
    )
    NSGraphicsContext.saveGraphicsState()
    NSGraphicsContext.setCurrentContext_(NSGraphicsContext.graphicsContextWithBitmapImageRep_(rep))
    transform = NSAffineTransform.transform()
    transform.scaleBy_(SCALE)
    transform.concat()
    draw()
    NSGraphicsContext.restoreGraphicsState()
    return bytes(rep.representationUsingType_properties_(NSPNGFileType, None))


def _icon_at(x: float, y: float, scale: float, ring, core, second) -> None:
    NSGraphicsContext.saveGraphicsState()
    transform = NSAffineTransform.transform()
    transform.translateXBy_yBy_(x, y)
    transform.scaleBy_(scale)
    transform.concat()
    icon._draw(ring, core, second)
    NSGraphicsContext.restoreGraphicsState()


def _text(text: str, x: float, y: float, font, color) -> None:
    NSString.stringWithString_(text).drawAtPoint_withAttributes_(
        (x, y), {NSFontAttributeName: font, NSForegroundColorAttributeName: color}
    )


def legend() -> bytes:
    cell_w, cell_h, title_h, pad = 128.0, 118.0, 30.0, 12.0
    width = cell_w * max(len(items) for _, items in LEGEND) + 2 * pad
    height = (cell_h + title_h) * len(LEGEND) + pad
    small = NSFont.systemFontOfSize_(11)
    bold = NSFont.boldSystemFontOfSize_(13)
    ink = NSColor.colorWithWhite_alpha_(0.12, 1)

    def draw():
        NSColor.colorWithWhite_alpha_(0.97, 1).set()
        NSBezierPath.bezierPathWithRoundedRect_xRadius_yRadius_(
            NSMakeRect(0, 0, width, height), 14, 14
        ).fill()
        for row, (title, items) in enumerate(LEGEND):
            top = height - pad - row * (cell_h + title_h)
            _text(title, pad + 6, top - title_h + 8, bold, ink)
            base = top - title_h - cell_h
            for i, ((ring, core, second), caption) in enumerate(items):
                x = pad + i * cell_w
                _icon_at(x + (cell_w - icon.SIZE * 3.4) / 2, base + 44, 3.4, ring, core, second)
                for n, line in enumerate(caption.split("\n")):
                    w = NSString.stringWithString_(line).sizeWithAttributes_({NSFontAttributeName: small}).width
                    _text(line, x + (cell_w - w) / 2, base + 22 - n * 14, small, ink)

    return _canvas(width, height, draw)


def menu_mock() -> bytes:
    """The dropdown in English when Claude is fine and Antigravity times out.

    Rows come from the real diagnosis and menu code; only the chrome is drawn here.
    The language submenu is shown open; the top line counts down to the next check.
    """
    i18n.set_lang("en")
    topo = Topology("en0", "192.168.0.10", "192.168.0.1", "utun6", True, "AmneziaWG")
    probes = {
        "link": Probe("link", True),
        "gateway": Probe("gateway", True, 4.0),
        "direct": Probe("direct", True, 74.0),
        "tunnel": Probe("tunnel", True, 119.0),
        "dns": Probe("dns", True, 5.0),
        "claude_api": Probe("claude_api", True, 433.0, extra={"status": 401}),
        "claude_status": Probe("claude_status", True, extra={"indicator": "none", "description": "All Systems Operational"}),
        "antigravity_api": Probe("antigravity_api", False, detail=i18n.tr("таймаут")),
    }
    verdicts = [diagnose(probes, topo, s) for s in config.SERVICES]
    heads = menu.headlines(verdicts)
    rows = menu._rows(verdicts)
    labels = max(len(r.label) for r in rows)
    lines = [f"{menu.MARK[r.ok]}  {r.label.ljust(labels)}   {r.value}" for r in rows]
    actions = [i18n.tr("Проверить сейчас"), i18n.tr("Скопировать отчёт"), "Язык / Language", i18n.tr("Выйти из lag-sonar")]

    ui = NSFont.systemFontOfSize_(13)
    mono = NSFont.monospacedSystemFontOfSize_weight_(12, 0)
    white = NSColor.colorWithWhite_alpha_(0.93, 1)
    grey = NSColor.colorWithWhite_alpha_(0.6, 1)
    line_h, bar_h, pad = 21.0, 26.0, 10.0
    panel_w = 430.0
    sub_w = 130.0  # the language submenu, opened to the left
    panel_h = line_h * (1 + len(heads) + len(lines) + len(actions)) + 4 * 9 + 2 * pad
    width, height = sub_w + panel_w + 40, bar_h + panel_h + 16

    def draw():
        NSColor.colorWithSRGBRed_green_blue_alpha_(0.11, 0.12, 0.15, 1).set()
        NSRectFill(NSMakeRect(0, 0, width, height))
        # menu bar strip with the icon at its right end
        NSColor.colorWithWhite_alpha_(0.2, 1).set()
        NSRectFill(NSMakeRect(0, height - bar_h, width, bar_h))
        icon_x = width - 70
        NSColor.colorWithWhite_alpha_(1, 0.18).set()
        NSBezierPath.bezierPathWithRoundedRect_xRadius_yRadius_(
            NSMakeRect(icon_x - 6, height - bar_h + 2, icon.SIZE + 12, bar_h - 4), 5, 5
        ).fill()
        _icon_at(icon_x, height - bar_h + (bar_h - icon.SIZE) / 2, 1.0, R.OK, C.OK, C.DOWN)
        _text("12:00", width - 42, height - bar_h + 5, ui, white)
        # dropdown panel
        px, top = width - panel_w - 12, height - bar_h - 4
        NSColor.colorWithWhite_alpha_(0.17, 1).set()
        NSBezierPath.bezierPathWithRoundedRect_xRadius_yRadius_(
            NSMakeRect(px, top - panel_h, panel_w, panel_h), 10, 10
        ).fill()
        y = top - pad - line_h

        def separator():
            nonlocal y
            NSColor.colorWithWhite_alpha_(1, 0.12).set()
            NSBezierPath.bezierPathWithRect_(NSMakeRect(px + 12, y + line_h - 2, panel_w - 24, 1)).fill()
            y -= 9

        _text(menu.countdown_text(1.734), px + 16, y + 3, mono, grey)
        y -= line_h
        for head in heads:
            _text(head, px + 16, y + 3, ui, grey)
            y -= line_h
        separator()
        for line in lines:
            _text(line, px + 16, y + 3, mono, grey)
            y -= line_h
        separator()
        for action in actions:
            if action is actions[-1]:
                separator()
            if action == "Язык / Language":
                _text("›", px + panel_w - 24, y + 3, ui, white)
                # highlighted row and the open submenu next to it
                NSColor.colorWithSRGBRed_green_blue_alpha_(0.2, 0.45, 0.95, 0.55).set()
                NSBezierPath.bezierPathWithRoundedRect_xRadius_yRadius_(
                    NSMakeRect(px + 6, y - 1, panel_w - 12, line_h), 5, 5
                ).fill()
                sx, sh = px - sub_w + 4, 2 * line_h + 12
                NSColor.colorWithWhite_alpha_(0.22, 1).set()
                NSBezierPath.bezierPathWithRoundedRect_xRadius_yRadius_(
                    NSMakeRect(sx, y + line_h + 6 - sh, sub_w - 8, sh), 8, 8
                ).fill()
                _text("Русский", sx + 26, y + 3, ui, white)
                _text("✓", sx + 10, y + 3 - line_h, ui, white)
                _text("English", sx + 26, y + 3 - line_h, ui, white)
            _text(action, px + 16, y + 3, ui, white)
            y -= line_h

    return _canvas(width, height, draw)


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "app-icon.png").write_bytes(render_app_icon(256))
    (OUT / "legend.png").write_bytes(legend())
    (OUT / "menu.png").write_bytes(menu_mock())
    for name in ("app-icon.png", "legend.png", "menu.png"):
        print(f"wrote {OUT / name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
