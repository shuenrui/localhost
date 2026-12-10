#!/usr/bin/env python3
"""Shared diagram library for the wiki pages (SR-629 part 2a).

Small inline-SVG generators in the house style of ~/work/wiki-ui-mockups
(iso.js / iso.py, DESIGN.md): ink outlines, a hatched shade side, pill labels,
one accent per meaning. Every colour is a CSS variable (--w-*, defined in
site_src/app.css for M2 light and M3 dark), so a figure follows the palette
and the dark toggle without being rebuilt. Pattern ids are unique per SVG, so
several figures can live on one page.

Primitives (all return SVG markup, all draw into a Fig):

    pill(fig, x, y, text, kind=...)   a pill label (tag colours = meaning)
    box(fig, x, y, z, w, d, h, ...)   an isometric block whose height is a number
    stack(fig, x, y, z, w, d, hs)     blocks stacked on one base
    arrow(fig, x1, y1, x2, y2)        a joined arrow (flow direction)
    leader(fig, x1, y1, x2, y2)       a dashed leader from a label to its shape
    bars(fig, rows, ...)              horizontal bars with value labels + tags
    memory_bar(fig, ...)              a memory bar with a "needs" marker
    flow(fig, stages, out)            left-to-right blocks joined by arrows

No figure may carry a number that is not passed in: the callers pass measured
or recorded values only, and omit the figure when the data is missing.
"""

from __future__ import annotations

import html
import itertools
import math

esc = html.escape

_C = math.cos(math.pi / 6)
_S = 0.5
_uid = itertools.count(1)

INK = "var(--w-ink)"
PAPER = "var(--w-paper)"
CARD = "var(--w-card)"
FACE = "var(--w-face)"
MUTE = "var(--w-mute)"
HATCH = "var(--w-hatch)"
HATCHBG = "var(--w-hatchbg)"

# name -> (main, tint, top, on-main, text-on-paper)
ROLE = {
    "blue": ("--w-blue", "--w-blue-tint", "--w-blue-top", "--w-on-blue", "--w-blue-text"),
    "yellow": ("--w-yellow", "--w-yellow-tint", "--w-yellow-top", "--w-on-yellow", "--w-yellow-text"),
    "green": ("--w-green", "--w-green-tint", "--w-green-top", "--w-on-green", "--w-green-text"),
    "red": ("--w-red", "--w-red-tint", "--w-red-top", "--w-on-red", "--w-red-text"),
    "ink": ("--w-inkk", "--w-ink-tint", "--w-face", "--w-on-inkk", "--w-ink"),
}

# Source tags: colour = meaning (DESIGN.md). "untested" and "derived" are not
# provenance tiers; they say "no measurement" and "computed from sourced
# numbers", so they wear the neutral ink, never an accent.
TAG = {
    "we": ("--w-green-tint", "--w-green", "--w-green-text"),
    "docs": ("--w-blue-tint", "--w-blue", "--w-blue-text"),
    "user": ("--w-yellow-tint", "--w-yellow", "--w-yellow-text"),
    "broke": ("--w-red-tint", "--w-red", "--w-red-text"),
    "untested": ("--w-card", "--w-hatch", "--w-mute"),
    "derived": ("--w-ink-tint", "--w-ink", "--w-ink"),
    "ink": ("--w-inkk", "--w-inkk", "--w-on-inkk"),
}
TAG_WORD = {"we": "we tested", "docs": "their docs", "user": "user report",
            "broke": "broke", "untested": "untested", "derived": "derived"}


def v(name: str) -> str:
    return "var(%s)" % name


def P(x: float, y: float, z: float):
    """Isometric projection (same as iso.js): x right-down, y left-down, z up."""
    return ((x - y) * _C, (x + y) * _S - z)


def pts(points) -> str:
    return " ".join("%.1f,%.1f" % p for p in points)


def text_w(s: str, fs: float, weight: int = 700) -> float:
    """Advance-width estimate for Inter, generous so a pill never clips."""
    w = 0.0
    for ch in s:
        if ch in "ilj.,:;'|!":
            w += 0.32
        elif ch in "ftrI()[]":
            w += 0.42
        elif ch.isdigit() or ch == " ":
            w += 0.62
        elif ch.isupper():
            w += 0.72
        else:
            w += 0.60
    if weight >= 700:
        w *= 1.04
    return w * fs


class Fig:
    """One inline SVG figure: viewBox, a title for assistive tech, its own
    pattern ids. Parts are appended in draw order."""

    def __init__(self, width: int, height: int, label: str, cls: str = "wp-svg"):
        self.w = int(width)
        self.h = int(height)
        self.label = label
        self.cls = cls
        self.uid = "wpf%d" % next(_uid)
        self.parts: list[str] = []
        self.defs: list[str] = []
        self._pats: dict = {}

    def add(self, frag: str) -> str:
        self.parts.append(frag)
        return frag

    def pattern(self, bg: str, fg: str, pitch: int = 8, sw: float = 2.2) -> str:
        """Hatched shade fill; one <pattern> per colour pair per figure."""
        key = (bg, fg)
        if key not in self._pats:
            pid = "%s-p%d" % (self.uid, len(self._pats))
            self._pats[key] = pid
            self.defs.append(
                '<pattern id="%s" width="%d" height="%d" patternUnits="userSpaceOnUse" '
                'patternTransform="rotate(45)">'
                '<rect width="%d" height="%d" style="fill:%s"/>'
                '<line x1="0" y1="0" x2="0" y2="%d" style="stroke:%s;stroke-width:%s"/>'
                "</pattern>" % (pid, pitch, pitch, pitch, pitch, bg, pitch, fg, sw))
        return "url(#%s)" % self._pats[key]

    def render(self) -> str:
        return (
            '<svg class="%s" viewBox="0 0 %d %d" role="img" aria-label="%s" '
            'xmlns="http://www.w3.org/2000/svg" preserveAspectRatio="xMidYMid meet">'
            "<title>%s</title><defs>%s</defs>%s</svg>"
            % (self.cls, self.w, self.h, esc(self.label, quote=True), esc(self.label),
               "".join(self.defs), "".join(self.parts)))


# ------------------------------------------------------------------ atoms

def text(x, y, s, *, fs=13.0, weight=700, fill=INK, anchor="start", extra="") -> str:
    """Text with its baseline at y. Tabular numerals come from the page CSS."""
    return ('<text x="%.1f" y="%.1f" text-anchor="%s" style="font-family:var(--font-wiki);'
            "font-size:%gpx;font-weight:%d;fill:%s;%s\">%s</text>"
            % (x, y, anchor, fs, weight, fill, extra, esc(s)))


def pill(fig: Fig, x, y, s, *, kind="ink", fs=13.0, anchor="middle", weight=700) -> str:
    """A pill label centred on (x, y). kind is a TAG key or a ROLE name."""
    if kind in TAG:
        bg, line, fg = (v(n) for n in TAG[kind])
    else:
        main, tint, _top, on, _txt = ROLE[kind]
        bg, line, fg = v(main), INK, v(on)
    w = text_w(s, fs, weight) + 22
    h = fs + 13
    x0 = x - w / 2 if anchor == "middle" else (x if anchor == "start" else x - w)
    frag = ('<g class="wp-svg-pill"><rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" rx="%.1f" '
            'style="fill:%s;stroke:%s;stroke-width:1.5"/>%s</g>'
            % (x0, y - h / 2, w, h, h / 2, bg, line,
               text(x0 + w / 2, y + fs * 0.36, s, fs=fs, weight=weight, fill=fg, anchor="middle")))
    return fig.add(frag)


def box(fig: Fig, x, y, z, w, d, h, *, accent=None, outline=False, top=None, side=None,
        sw=2.0, dash=None) -> str:
    """An isometric block: left face hatched, right face tinted, top face light.

    accent=<ROLE name> fills the block in that colour; outline=True draws an
    empty block (paper faces, dashed edge) for "not read / not used".
    """
    if outline:
        f_top = f_side = f_left = PAPER
        dash = dash or "6 4"
    elif accent:
        main, tint, top_c, _on, _txt = ROLE[accent]
        f_top, f_side = (top or v(top_c)), (side or v(tint))
        f_left = fig.pattern(v(tint), v(main))
    else:
        f_top, f_side = (top or FACE), (side or CARD)
        f_left = fig.pattern(HATCHBG, HATCH)
    stroke = "stroke:%s;stroke-width:%s;stroke-linejoin:round" % (INK, sw)
    if dash:
        stroke += ";stroke-dasharray:%s" % dash
    top_p = [P(x, y, z + h), P(x + w, y, z + h), P(x + w, y + d, z + h), P(x, y + d, z + h)]
    left_p = [P(x, y + d, z), P(x + w, y + d, z), P(x + w, y + d, z + h), P(x, y + d, z + h)]
    right_p = [P(x + w, y, z), P(x + w, y + d, z), P(x + w, y + d, z + h), P(x + w, y, z + h)]
    frag = ('<g class="wp-svg-box">'
            '<polygon points="%s" style="fill:%s;%s"/>'
            '<polygon points="%s" style="fill:%s;%s"/>'
            '<polygon points="%s" style="fill:%s;%s"/></g>'
            % (pts(left_p), f_left, stroke, pts(right_p), f_side, stroke, pts(top_p), f_top, stroke))
    return fig.add(frag)


def stack(fig: Fig, x, y, z, w, d, heights, *, accent=None, gap=0.0) -> str:
    """Blocks stacked on one base; each height is its own number."""
    out = []
    base = z
    for h in heights:
        out.append(box(fig, x, y, base, w, d, h, accent=accent))
        base += h + gap
    return "".join(out)


def leader(fig: Fig, x1, y1, x2, y2) -> str:
    return fig.add('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" '
                   'style="stroke:%s;stroke-width:1.5;stroke-dasharray:4 4"/>'
                   % (x1, y1, x2, y2, INK))


def arrow(fig: Fig, x1, y1, x2, y2, *, head=9.0, sw=2.5) -> str:
    """A straight arrow from (x1,y1) to (x2,y2) with a filled head."""
    ang = math.atan2(y2 - y1, x2 - x1)
    a1 = ang + math.radians(152)
    a2 = ang - math.radians(152)
    p1 = (x2 + head * math.cos(a1), y2 + head * math.sin(a1))
    p2 = (x2 + head * math.cos(a2), y2 + head * math.sin(a2))
    return fig.add(
        '<g class="wp-svg-arrow"><line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" '
        'style="stroke:%s;stroke-width:%s;stroke-linecap:round"/>'
        '<polygon points="%.1f,%.1f %.1f,%.1f %.1f,%.1f" style="fill:%s"/></g>'
        % (x1, y1, x2, y2, INK, sw, x2, y2, p1[0], p1[1], p2[0], p2[1], INK))


def fit(s: str, width: float, fs: float, weight: int = 700) -> str:
    """Clip a label to a pixel width, with an ellipsis. Never used on numbers:
    a value that does not fit is a layout bug, not something to truncate."""
    if text_w(s, fs, weight) <= width:
        return s
    out = s
    while out and text_w(out + "…", fs, weight) > width:
        out = out[:-1]
    return (out.rstrip() + "…") if out else ""


def _bar(x, y, w, h, fill, *, stroke=INK, sw=2.0, dash=None) -> str:
    st = "stroke:%s;stroke-width:%s" % (stroke, sw)
    if dash:
        st += ";stroke-dasharray:%s" % dash
    return ('<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" rx="%.1f" style="fill:%s;%s"/>'
            % (x, y, w, h, min(6, h / 2), fill, st))


# ------------------------------------------------------------- composites

def bars(fig: Fig, rows, *, x0=0, y0=0, label_w=210, bar_w=330, row_h=30, group_h=34,
         value_w=110, tag_w=104, accent="blue", max_value=None):
    """Horizontal bars, one per measured row, grouped by a label.

    rows: [{"group": str, "label": str, "value": float, "value_text": str,
            "tag": TAG key, "href": optional}] -- href is rendered as a link
    on the label so the figure stays navigable. Bars are linear in value
    against the largest value in the figure (stated in the caption by the
    caller). Returns the y after the last row.
    """
    vals = [r["value"] for r in rows if r.get("value") is not None]
    top = max_value or (max(vals) if vals else 1.0) or 1.0
    main, tint, _t, _on, txt = ROLE[accent]
    y = y0
    group = None
    for r in rows:
        if r.get("group") != group:
            group = r.get("group")
            if group is not None:
                pill(fig, x0, y + group_h / 2 - 2, group, kind="ink", fs=12, anchor="start")
                y += group_h
        label = fit(r.get("label") or "", label_w - 12, 12.5, 600)
        lab = ('<a href="%s" style="text-decoration:none">%s</a>' % (esc(r["href"], quote=True), esc(label))
               if r.get("href") else esc(label))
        fig.add('<text x="%.1f" y="%.1f" style="font-family:var(--font-wiki);font-size:12.5px;'
                'font-weight:600;fill:%s">%s</text>' % (x0 + 4, y + row_h / 2 + 4, INK, lab))
        bx = x0 + label_w
        bw = max(3.0, bar_w * (float(r["value"]) / top))
        fig.add(_bar(bx, y + 5, bar_w, row_h - 10, v(tint), dash="3 4", sw=1.2))
        fig.add(_bar(bx, y + 5, bw, row_h - 10, v(main)))
        fig.add(text(bx + bar_w + 10, y + row_h / 2 + 4, r.get("value_text") or "", fs=12.5, weight=800))
        if r.get("tag"):
            pill(fig, x0 + label_w + bar_w + value_w + tag_w / 2, y + row_h / 2,
                 TAG_WORD.get(r["tag"], r["tag"]), kind=r["tag"], fs=10.5)
        y += row_h
    return y


def memory_bar(fig: Fig, x, y, w, h, *, total, needs, total_label, needs_label,
               verdict, verdict_kind, accent="green"):
    """A bar of the machine's memory with a marker where the recipe's recorded
    requirement sits. The verdict pill says what the two recorded numbers
    imply; it is never a compatibility verdict (that lives in My Hardware)."""
    main, tint, _t, _on, txt = ROLE[accent]
    fig.add(_bar(x, y, w, h, v(tint)))
    if needs is not None and total:
        mx = x + w * min(1.0, float(needs) / float(total))
        fig.add('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" style="stroke:%s;stroke-width:3"/>'
                % (mx, y - 9, mx, y + h + 9, INK))
        pill(fig, min(max(mx, x + 60), x + w - 60), y - 22, needs_label, kind="ink", fs=11.5)
    fig.add(text(x + w, y + h + 20, total_label, fs=12, weight=700, anchor="end", fill=MUTE))
    pill(fig, x, y + h + 44, verdict, kind=verdict_kind, fs=12, anchor="start")
    return y + h + 60


def flow(fig: Fig, stages, *, margin=16, top=22, w=88, d=88, gap=58, out=None, out_gap=26):
    """Left-to-right blocks joined by arrows, then an output pill.

    Blocks sit on one screen-horizontal line: stage i is placed so that its
    screen centre is (margin + half a block) + i * advance and the tallest
    block's top face is `top` px below the top of the viewBox. Every block
    therefore has the same footprint height on screen and the arrows run level.

    stages: [{"title": str, "lines": [str], "height": float, "accent": ROLE|None}]
    out: {"text": str, "tag": TAG key} or None.
    Returns (width_used, height_used) so the caller can size the viewBox.
    """
    half = (w + d) * _C / 2                 # half the block's screen width
    advance = 2 * half + gap                # screen distance between block centres
    k = advance / (2 * _C)
    heights = [max(18.0, float(st.get("height") or 40)) for st in stages]
    X = margin + half                       # screen-x of the first block's centre
    Y = top + max(heights)                  # screen-y of the footprint's top corner
    foot_bottom = Y + (w + d) * _S          # lowest screen y of every footprint
    arrow_y = Y + (w + d) * _S / 2 - 10
    n = len(stages)
    for i, st in enumerate(stages):
        wx = i * k + X / (2 * _C) + Y
        wy = -i * k - X / (2 * _C) + Y
        box(fig, wx, wy, 0, w, d, heights[i], accent=st.get("accent"))
        cx = X + i * advance
        ly = foot_bottom + 26
        fig.add(text(cx, ly, st["title"], fs=10.5, weight=800, anchor="middle", fill=MUTE,
                     extra="letter-spacing:.09em;text-transform:uppercase"))
        for j, line in enumerate(st.get("lines") or []):
            fig.add(text(cx, ly + 18 + j * 16, line, fs=12.5 if j == 0 else 11.5,
                         weight=800 if j == 0 else 600, anchor="middle",
                         fill=INK if j == 0 else MUTE))
        if i < n - 1:
            ax1 = cx + half + 8
            arrow(fig, ax1, arrow_y, ax1 + gap - 16, arrow_y)
    right = X + (n - 1) * advance + half
    width = right + margin
    if out:
        px = right + out_gap
        pill(fig, px, arrow_y, out["text"], kind=out.get("tag") or "ink", fs=13, anchor="start")
        width = px + text_w(out["text"], 13) + 26
    lines = max((len(s.get("lines") or []) for s in stages), default=1)
    return width, foot_bottom + 26 + 18 + 16 * lines + 14
