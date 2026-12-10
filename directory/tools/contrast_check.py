#!/usr/bin/env python3
"""WCAG contrast gate for the wiki palette (SR-629 part 1).

Reads the --w-* tokens straight out of site_src/app.css — the values that
actually ship — and computes the WCAG 2.x contrast ratio for every
text/background pair the tree front page and the masthead use, in BOTH
palettes (M2 "Pastel lab" light, M3 "Dark neon" dark). Exits 1 if any pair
is below 4.5:1 (WCAG AA for normal text).

Pair inventory (where each is used):
  ink/paper, mute/paper        tree rows, meta, hints; masthead; footer; wiki body
  ink/card, mute/card          folder faces / any card surface; wiki cards, figures
  ink/face, mute/face          icon-btn and control faces
  ink/hatchbg, mute/hatchbg    mode-btn hover; wiki stub banner and inactive tabs
  paper/ink                    pressed mode button (inverted control); wiki ink pills,
                               infobox header, command block
  on-inkk/inkk                 the ink chapter's count pill; ink pills inside figures
  on-{c}/{c}                   coloured chapter count pills; wiki crumb chips, "Good for"
  {c}-text/paper               coloured links and tab counts
  {c}-text/card                wiki citation numbers and counter messages on a card
  {c}-text/{c}-tint            source tags: we / docs / user / broke
  {c}-text/{c}-top             tag tops / folder fronts
  ink/{c}-tint                 ink text over a tinted surface
  ink/ink-tint                 the "derived" source tag (SR-629 part 2a)

The palette values themselves are the approved mockup palette
(~/work/wiki-ui-mockups/multipal.py, P["M2-pastel"] / P["M3-dark-neon"]);
this tool checks what app.css carries, so a drift in either direction is
caught by the ratio, not by trust.

Usage: python3 directory/tools/contrast_check.py
"""

from __future__ import annotations

import os
import re
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # directory/
CSS = os.path.join(HERE, "site_src", "app.css")
MIN = 4.5


def lum(h: str) -> float:
    h = h.lstrip("#")
    c = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    c = [x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4 for x in c]
    return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]


def cr(a: str, b: str) -> float:
    la, lb = sorted([lum(a), lum(b)], reverse=True)
    return (la + 0.05) / (lb + 0.05)


def palettes(css: str) -> dict:
    """Extract every block that defines --w-paper, keyed by its selector:
    light (:root), dark-media (@media prefers-color-scheme), dark-attr
    (:root[data-theme="dark"]). The two dark blocks must agree."""
    out = {}
    for m in re.finditer(r"--w-paper:\s*(#[0-9A-Fa-f]{6})", css):
        start = css.rfind("{", 0, m.start())
        end = css.find("}", m.start())
        if start < 0 or end < 0:
            continue
        sel_start = max(css.rfind("}", 0, start), css.rfind("*/", 0, start)) + 1
        selector = css[sel_start:start].strip()
        block = css[start + 1:end]
        vals = dict(re.findall(r"--w-([a-z-]+):\s*(#[0-9A-Fa-f]{6})", block))
        if "data-theme=\"dark\"" in selector:
            out["dark-attr"] = vals
        elif ":root:not(" in selector:
            out["dark-media"] = vals
        else:
            out["light"] = vals
    return out


def pairs() -> list:
    p = [
        ("ink/paper", "ink", "paper"),
        ("mute/paper", "mute", "paper"),
        ("ink/card", "ink", "card"),
        ("mute/card", "mute", "card"),
        ("ink/face", "ink", "face"),
        ("mute/face", "mute", "face"),
        ("ink/hatchbg", "ink", "hatchbg"),
        ("mute/hatchbg", "mute", "hatchbg"),
        ("paper/ink (pressed control)", "paper", "ink"),
        ("on-inkk/inkk (ink pill)", "on-inkk", "inkk"),
        ("ink/ink-tint (derived tag)", "ink", "ink-tint"),
    ]
    for c in ("red", "green", "blue", "yellow"):
        p += [
            ("on-%s/%s (chapter pill)" % (c, c), "on-" + c, c),
            ("%s-text/paper" % c, c + "-text", "paper"),
            ("%s-text/card" % c, c + "-text", "card"),
            ("%s-text/%s-tint (tag)" % (c, c), c + "-text", c + "-tint"),
            ("%s-text/%s-top" % (c, c), c + "-text", c + "-top"),
            ("ink/%s-tint" % c, "ink", c + "-tint"),
        ]
    return p


def main() -> int:
    with open(CSS, encoding="utf-8") as fh:
        css = fh.read()
    pals = palettes(css)
    for key in ("light", "dark-media", "dark-attr"):
        if key not in pals:
            print("FAIL: no %s --w-* palette found in %s" % (key, CSS))
            return 1
    if pals["dark-media"] != pals["dark-attr"]:
        diff = {k for k in set(pals["dark-media"]) | set(pals["dark-attr"])
                if pals["dark-media"].get(k) != pals["dark-attr"].get(k)}
        print("FAIL: the two dark blocks disagree on: %s" % ", ".join(sorted(diff)))
        return 1

    bad = 0
    for name, pal in (("M2 light", pals["light"]), ("M3 dark", pals["dark-attr"])):
        print("== %s ==" % name)
        ratios = []
        for label, fg, bg in pairs():
            if fg not in pal or bg not in pal:
                print("  FAIL %-34s missing token --w-%s / --w-%s" % (label, fg, bg))
                bad += 1
                continue
            r = cr(pal[fg], pal[bg])
            ratios.append(r)
            ok = r >= MIN
            if not ok:
                bad += 1
            print("  %s %-34s %s on %s  %5.2f:1" %
                  ("ok  " if ok else "FAIL", label, pal[fg], pal[bg], r))
        print("  %d pairs, min %.2f:1" % (len(ratios), min(ratios)))
    if bad:
        print("\n%d pair(s) below %.1f:1 — fix the palette, not the gate." % (bad, MIN))
        return 1
    print("\nall pairs >= %.1f:1 in both palettes" % MIN)
    return 0


if __name__ == "__main__":
    sys.exit(main())