#!/usr/bin/env python3
"""Draws the README's figures into `assets/readme/`, a light and a dark SVG of each.

- `hero`: the wordmark drawing itself into the cells of a table, over a spreadsheet's
  lattice, with the tagline and the twelve formats
- `formats`: one table of the test corpus saved to eight formats, each as its own viewer
  draws it, taking turns beside the `save()` call that wrote it
- `excel`: the README's Quick Start table as gridwell writes it to Excel, with a number
  behind each formatted cell and the sum of a column
- `pipeline`: how a table gets from Great Tables, gt or any other tool through the IR and
  gridwell to the twelve formats

A README can't run a script, but an SVG shown as an image plays the CSS animations in its
own `<style>`, so that's all these use, with system fonts (an image can't load any). Every
animation ends on the still picture, which is all that shows with reduced motion.

The figures come from gridwell itself: the formats are `gridwell.formats()`, the Excel
cells are read from the workbook gridwell writes, and the renders in `formats` are the
visual tests' committed goldens (`harness/goldens/`, drawn in CI by Chromium, XeLaTeX,
Typst and LibreOffice). Run it again after changing anything here, or after the goldens
are blessed, with an environment that has gridwell, Great Tables, pandas and Pillow:

    python scripts/readme_graphics.py
"""

from __future__ import annotations

import base64
import io
import random
import re
import zipfile
from html import escape
from pathlib import Path
from xml.etree import ElementTree as ET

import gridwell
import pandas as pd
from great_tables import GT
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "assets" / "readme"
GOLDENS = ROOT / "harness" / "goldens"

SANS = "-apple-system, BlinkMacSystemFont, 'Segoe UI', 'Noto Sans', Helvetica, Arial, sans-serif"
MONO = "ui-monospace, SFMono-Regular, 'SF Mono', Menlo, Consolas, 'Liberation Mono', monospace"
CALIBRI = "Calibri, Carlito, 'Segoe UI', -apple-system, Helvetica, Arial, sans-serif"

# Each format's name in the figures, in the order the registry lists them
NAMES = {
    "html": "HTML",
    "latex": "LaTeX",
    "typst": "Typst",
    "rtf": "RTF",
    "svg": "SVG",
    "ansi": "Terminal",
    "pandoc": "Pandoc",
    "quarto": "Quarto",
    "docx": "Word",
    "xlsx": "Excel",
    "pptx": "PowerPoint",
    "png": "PNG",
}

# GitHub's colors for the panel and the text, and a color for each format
THEMES = {
    "light": {
        "panel": "#ffffff",
        "surface": "#f6f8fa",
        "border": "#d0d7de",
        "ink": "#1f2328",
        "muted": "#59636e",
        "faint": "#8c959f",
        "grid": "#eaeef2",
        "accent": "#0f766e",
        "paper": "#ffffff",
        "html": "#e34c26",
        "latex": "#008b8b",
        "typst": "#239dad",
        "rtf": "#8250df",
        "svg": "#d4a72c",
        "ansi": "#57606a",
        "pandoc": "#4361ee",
        "quarto": "#447099",
        "docx": "#2b579a",
        "xlsx": "#217346",
        "pptx": "#c43e1c",
        "png": "#bf3989",
    },
    "dark": {
        "panel": "#0d1117",
        "surface": "#161b22",
        "border": "#30363d",
        "ink": "#e6edf3",
        "muted": "#9198a1",
        "faint": "#6e7681",
        "grid": "#21262d",
        "accent": "#2dd4bf",
        "paper": "#ffffff",
        "html": "#ff7b5c",
        "latex": "#3cc9c9",
        "typst": "#5fd4e2",
        "rtf": "#b392f0",
        "svg": "#f2cc60",
        "ansi": "#9198a1",
        "pandoc": "#8796ff",
        "quarto": "#75aadb",
        "docx": "#6e9ee6",
        "xlsx": "#4fbf7f",
        "pptx": "#ff8a65",
        "png": "#f778ba",
    },
}

# `draw` strokes a path in (it needs pathLength="1"), `rise`, `fade` and `pop` bring a
# thing in, `pulse` sends a dash along a path again and again, and `flash` shows a thing
# for `--d`, then hides it (hidden when nothing animates, so only the last one shows).
# Each starts at `--t`.
CSS = f"""
text {{ font-family: {SANS}; }}
.mono {{ font-family: {MONO}; }}
.draw {{ stroke-dasharray: 1 2; animation: draw var(--d, .6s) cubic-bezier(.65,0,.35,1) var(--t, 0s) both; }}
@keyframes draw {{ from {{ stroke-dashoffset: 1.01; }} to {{ stroke-dashoffset: 0; }} }}
.rise {{ animation: rise .7s cubic-bezier(.2,.8,.2,1) var(--t, 0s) both; }}
@keyframes rise {{ from {{ opacity: 0; transform: translateY(8px); }} }}
.fade {{ animation: fade .8s ease-out var(--t, 0s) both; }}
@keyframes fade {{ from {{ opacity: 0; }} }}
.pop {{ transform-box: fill-box; transform-origin: center; animation: pop .5s cubic-bezier(.3,1.6,.5,1) var(--t, 0s) both; }}
@keyframes pop {{ from {{ transform: scale(0); }} }}
.pulse {{ stroke-dashoffset: 1; opacity: 0; animation: pulse var(--d) linear var(--t) infinite; }}
@keyframes pulse {{ 0% {{ stroke-dashoffset: 1; opacity: 1; }} 45% {{ stroke-dashoffset: -1.01; opacity: 1; }} 45.01%, 100% {{ stroke-dashoffset: -1.01; opacity: 0; }} }}
.flash {{ opacity: 0; animation: flash var(--d) linear var(--t) forwards; }}
@keyframes flash {{ 0%, 99% {{ opacity: 1; }} 100% {{ opacity: 0; }} }}
@media (prefers-reduced-motion: reduce) {{ * {{ animation: none !important; }} }}
"""


def at(start: float, duration: float | None = None, **more: str) -> str:
    """A `style` attribute setting when (and for how long) an animation runs."""
    d = f";--d:{duration:.2f}s" if duration is not None else ""
    extra = "".join(f";{k.replace('_', '-')}:{v}" for k, v in more.items())
    return f' style="--t:{start:.2f}s{d}{extra}"'


def n(v: float) -> str:
    """A coordinate, to a tenth."""
    return f"{v:.1f}".rstrip("0").rstrip(".")


def svg(t: dict[str, str], width: int, height: int, title: str, css: str, defs: str, body: list[str]) -> str:
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" role="img" aria-label="{escape(title)}">\n'
        f"<title>{escape(title)}</title>\n<style>{CSS}{css}</style>\n<defs>{defs}</defs>\n"
        f'<rect x="0.5" y="0.5" width="{width - 1}" height="{height - 1}" rx="14" '
        f'fill="{t["panel"]}" stroke="{t["border"]}"/>\n' + "\n".join(body) + "\n</svg>\n"
    )


def text(
    x: float,
    y: float,
    s: str,
    *,
    size: float = 12,
    fill: str,
    anchor: str = "start",
    weight: int = 400,
    cls: str = "",
    style: str = "",
    family: str = "",
) -> str:
    c = f' class="{cls}"' if cls else ""
    a = f' text-anchor="{anchor}"' if anchor != "start" else ""
    w = f' font-weight="{weight}"' if weight != 400 else ""
    f = f' font-family="{family}"' if family else ""
    return f'<text{c} x="{n(x)}" y="{n(y)}" font-size="{size}"{w}{a}{f} fill="{fill}"{style}>{s}</text>'


def formats() -> list[dict]:
    """gridwell's formats, checked against the names the figures give them."""
    found = gridwell.formats()
    assert [f["name"] for f in found] == list(NAMES), "a format was added: name it in NAMES"
    return found


# ── The hero: the wordmark drawing itself into a table ──────────────────────────────────────


# The wordmark's strokes, in its own space: the x-height runs from y=92 to the baseline at
# y=192, with ascenders up to 42 and the g's descender down to 242. The bowls are circles.
def bowl(cx: float) -> str:
    return f"M{cx},92 A50,50 0 1 0 {cx},192 A50,50 0 1 0 {cx},92"


LETTERS = [
    # (the strokes, the cell's left and right edges)
    ((bowl(60), "M110,92 V202 A40,40 0 0 1 70,242 H44"), (0, 130)),  # g
    (("M150,92 V192", "M150,142 A50,50 0 0 1 200,92 H212"), (130, 231)),  # r
    (("M250,92 V192",), (231, 270)),  # i
    ((bowl(340), "M390,42 V192"), (270, 410)),  # d
    (("M430,92 L457,192 L484,104 L511,192 L538,92",), (410, 558)),  # w
    (("M578,142 H678 A50,50 0 1 0 663.4,177.4",), (558, 700)),  # e
    (("M722,42 V168 A24,24 0 0 0 746,192",), (700, 759)),  # l
    (("M772,42 V168 A24,24 0 0 0 796,192",), (759, 820)),  # l
]
DOT = (250, 58, 8.5)  # the i's dot
TOP, BOTTOM = 10, 274  # the table's top and bottom rules


def lattice(t: dict, rng: random.Random, W: int, H: int, quiet: str) -> list[str]:
    """A spreadsheet's faint grid, its cells now and then filling in a format's color."""
    cw, ch = 64, 24
    columns = " ".join(f"M{x},0 V{H}" for x in range(0, W + 1, cw))
    rows = " ".join(f"M0,{y} H{W}" for y in range(0, H + 1, ch))
    lines = [f'<path d="{columns} {rows}" stroke="{t["grid"]}" stroke-width="1"/>']
    names = list(NAMES)
    for i in range(34):
        x, y = rng.randrange(0, W // cw) * cw, rng.randrange(0, H // ch) * ch
        color = t[names[i % len(names)]]
        lines.append(
            f'<rect class="blink" x="{x + 1}" y="{y + 1}" width="{cw - 1}" height="{ch - 1}" fill="{color}"'
            f"{at(2.6 + rng.uniform(0, 9), rng.uniform(7, 12))}/>"
        )
    return [f'<g class="fade" mask="url(#{quiet})" clip-path="url(#panel)"{at(0.1)}>{"".join(lines)}</g>']


def hero(t: dict) -> str:
    W, H, cx = 960, 330, 480
    s = 0.44
    ox, oy = cx - 410 * s, 20
    rng = random.Random(11)

    css = """
.blink { opacity: 0; animation: blink var(--d) ease-in-out var(--t) infinite; }
@keyframes blink { 0%, 100% { opacity: 0; } 6% { opacity: .3; } 16% { opacity: 0; } }
.cell { opacity: 0; animation: cell 9s ease-in-out var(--t) infinite; }
@keyframes cell { 0% { opacity: 0; } 4% { opacity: .16; } 12%, 100% { opacity: 0; } }
"""
    defs = (
        f'<radialGradient id="hush" gradientUnits="userSpaceOnUse" cx="{cx}" cy="150" r="560" '
        f'gradientTransform="translate({cx} 150) scale(1 .46) translate(-{cx} -150)">'
        '<stop offset=".42" stop-color="#000"/><stop offset=".8" stop-color="#fff"/></radialGradient>'
        f'<mask id="quiet"><rect width="{W}" height="{H}" fill="url(#hush)"/></mask>'
        f'<clipPath id="panel"><rect x="1" y="1" width="{W - 2}" height="{H - 2}" rx="13"/></clipPath>'
        f'<linearGradient id="spectrum" gradientUnits="userSpaceOnUse" x1="0" y1="0" x2="820" y2="0">'
        + "".join(
            f'<stop offset="{i / 5:.2f}" stop-color="{t[name]}"/>'
            for i, name in enumerate(("html", "pptx", "svg", "xlsx", "typst", "docx"))
        )
        + "</linearGradient>"
    )
    body = lattice(t, rng, W, H, "quiet")

    # The wordmark's table: its rules, then a cell for each letter
    mark = [f'<g transform="translate({n(ox)} {n(oy)}) scale({s})" fill="none" stroke-linecap="round" stroke-linejoin="round">']
    for i, (y, width) in enumerate(((TOP, 6), (BOTTOM, 6))):
        mark.append(
            f'<line class="draw" pathLength="1" x1="-30" y1="{y}" x2="850" y2="{y}" stroke="{t["ink"]}" '
            f'stroke-width="{width}"{at(0.1 + 0.15 * i, 0.9)}/>'
        )
    for i, (_, (_, right)) in enumerate(LETTERS[:-1]):
        mark.append(
            f'<line class="fade" x1="{right}" y1="{TOP + 20}" x2="{right}" y2="{BOTTOM - 20}" '
            f'stroke="{t["faint"]}" stroke-width="2.4" stroke-dasharray="7 9"{at(0.35 + 0.06 * i)}/>'
        )
    for i, (_, (left, right)) in enumerate(LETTERS):
        color = t[("html", "xlsx", "svg", "rtf", "typst", "pptx", "docx", "png")[i]]
        mark.append(
            f'<rect class="cell" x="{left + 4}" y="{TOP + 8}" width="{right - left - 8}" height="{BOTTOM - TOP - 16}" '
            f'rx="10" fill="{color}" stroke="none"{at(2.3 + 0.12 * i)}/>'
        )
    # Then each stroke: the spectrum first, with the ink right behind it
    k = 0
    for strokes, _ in LETTERS:
        for d in strokes:
            start = 0.55 + 0.09 * k
            mark.append(
                f'<path class="draw" pathLength="1" d="{d}" stroke="url(#spectrum)" stroke-width="13"{at(start, 0.5)}/>'
                f'<path class="draw" pathLength="1" d="{d}" stroke="{t["ink"]}" stroke-width="15"{at(start + 0.22, 0.5)}/>'
            )
            k += 1
    mark.append(f'<circle class="pop" cx="{DOT[0]}" cy="{DOT[1]}" r="{DOT[2]}" fill="{t["ink"]}" stroke="none"{at(1.9)}/>')
    mark.append("</g>")
    body += mark

    body.append(
        text(
            cx,
            190,
            "Make a table once. Get it in every format your readers use.",
            size=19,
            weight=500,
            fill=t["muted"],
            anchor="middle",
            cls="rise",
            style=at(2.0),
        )
    )
    found = formats()
    step = 76
    for i, f in enumerate(found):
        x = cx + (i - (len(found) - 1) / 2) * step
        name = f["name"]
        body.append(
            f'<g class="rise"{at(2.2 + 0.05 * i)}>'
            f'<rect x="{n(x - 12)}" y="218" width="24" height="3" rx="1.5" fill="{t[name]}"/>'
            + text(x, 240, NAMES[name], size=13, weight=600, fill=t["ink"], anchor="middle")
            + text(x, 256, "." + f["extension"], size=11, fill=t["muted"], anchor="middle", cls="mono")
            + "</g>"
        )
    body.append(
        f'<g class="rise"{at(2.9)}><rect x="{cx - 104}" y="278" width="208" height="34" rx="8" '
        f'fill="{t["surface"]}" stroke="{t["border"]}"/>'
        f'<text class="mono" x="{cx}" y="300" font-size="14" text-anchor="middle" '
        f'fill="{t["ink"]}"><tspan fill="{t["faint"]}">$</tspan> pip install gridwell</text></g>'
    )
    title = (
        "gridwell: make a table once, get it in every format your readers use. "
        f"Its {len(found)} formats: " + ", ".join(NAMES[f["name"]] for f in found) + "."
    )
    return svg(t, W, H, title, css, defs, body)


# ── One table, eight formats ───────────────────────────────────────────────────────────────

EXAMPLE = "regional-sales"
# The rasterized formats, the file each is saved as, and what draws it
TURNS = [
    ("html", "sales.html", "Chromium"),
    ("latex", "sales.tex", "XeLaTeX"),
    ("typst", "sales.typ", "Typst"),
    ("svg", "sales.svg", "Chromium"),
    ("docx", "sales.docx", "LibreOffice Writer"),
    ("xlsx", "sales.xlsx", "LibreOffice Calc"),
    ("pptx", "sales.pptx", "LibreOffice Impress"),
    ("rtf", "sales.rtf", "LibreOffice Writer"),
]
SLOT = 2.6  # seconds each format has the stage
LEAD = 0.9  # how far into its fade the first turn is at the start (so it never blinks)


def golden(fmt: str, box_w: float, box_h: float) -> tuple[str, float, float]:
    """A golden as a `data:` URI, and the size it's drawn at to fit the box.

    It's embedded at twice that size (or its own, if smaller), in 64 colors.
    """
    im = Image.open(GOLDENS / fmt / f"{EXAMPLE}.png").convert("RGB")
    scale = min(box_w / im.width, box_h / im.height, 1.0)
    w, h = im.width * scale, im.height * scale
    if im.width > 2 * w:
        im = im.resize((round(2 * w), round(2 * h)), Image.Resampling.LANCZOS)
    q = im.quantize(colors=64, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE)
    buf = io.BytesIO()
    q.save(buf, "PNG", optimize=True)
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode(), w, h


def formats_figure(t: dict) -> str:
    W, H = 960, 500
    cycle = SLOT * len(TURNS)
    a, b = 1.2 / cycle * 100, (SLOT / cycle) * 100
    css = f"""
.turn {{ opacity: 0; animation: turn {cycle:.2f}s ease-in-out var(--t) infinite; }}
.turn.first {{ opacity: 1; }}
@keyframes turn {{ 0% {{ opacity: 0; }} {a:.2f}%, {b:.2f}% {{ opacity: 1; }} {b + a:.2f}%, 100% {{ opacity: 0; }} }}
"""
    body = [
        text(
            28,
            36,
            "One table, eight formats, each drawn by its own viewer",
            size=15,
            weight=600,
            fill=t["ink"],
            cls="fade",
            style=at(0.1),
        ),
        text(
            W - 28,
            36,
            f"{EXAMPLE}, from gridwell’s visual tests",
            size=12,
            fill=t["muted"],
            anchor="end",
            cls="fade",
            style=at(0.1),
        ),
    ]

    # The code, a line lighting up for each format in its turn
    px, py, pw, ph = 24, 58, 316, 418
    body.append(
        f'<rect class="fade" x="{px}" y="{py}" width="{pw}" height="{ph}" rx="10" fill="{t["surface"]}" '
        f'stroke="{t["border"]}"{at(0.2)}/>'
    )
    lx, ly, lh = px + 22, py + 36, 27
    code = [
        (f'<tspan fill="{t["accent"]}">import</tspan> gridwell', None),
        ("", None),
        (f'table = gridwell.<tspan fill="{t["accent"]}">Table</tspan>(ir)', None),
        ("", None),
    ]
    for fmt, file, _ in TURNS:
        code.append((f'table.save(<tspan fill="{t[fmt]}">"{file}"</tspan>)', fmt))
    first = 4
    # The turns come in with the panels
    body.append(f'<g class="fade"{at(0.2)}>')
    for i, (_, fmt) in enumerate(code):
        if fmt is None:
            continue
        j = i - first
        cls = "turn first" if j == 0 else "turn"
        body.append(
            f'<g class="{cls}"{at(SLOT * j - LEAD)}>'
            f'<rect x="{px + 8}" y="{ly + lh * i - 18}" width="{pw - 16}" height="26" rx="6" fill="{t[fmt]}" fill-opacity=".14"/>'
            f'<rect x="{px + 8}" y="{ly + lh * i - 18}" width="3" height="26" rx="1.5" fill="{t[fmt]}"/></g>'
        )
    body.append("</g>")
    for i, (line, fmt) in enumerate(code):
        if line:
            body.append(text(lx, ly + lh * i, line, size=13.5, fill=t["ink"], cls="mono rise", style=at(0.3 + 0.06 * i)))
    body.append(
        text(lx, py + ph - 24, "The format comes from the extension.", size=12, fill=t["muted"], cls="fade", style=at(0.9))
    )

    # The stage: each file as its viewer draws it
    sx, sy, sw, sh = 360, 58, 576, 418
    body.append(
        f'<rect class="fade" x="{sx}" y="{sy}" width="{sw}" height="{sh}" rx="10" fill="{t["surface"]}" '
        f'stroke="{t["border"]}"{at(0.2)}/>'
    )
    paper_y, paper_h = sy + 44, sh - 56
    body.append(
        f'<rect class="fade" x="{sx + 12}" y="{paper_y}" width="{sw - 24}" height="{paper_h}" rx="6" '
        f'fill="{t["paper"]}" stroke="{t["border"]}"{at(0.2)}/>'
    )
    box_w, box_h = sw - 24 - 40, paper_h - 32
    body.append(f'<g class="fade"{at(0.2)}>')
    for j, (fmt, file, viewer) in enumerate(TURNS):
        uri, w, h = golden(fmt, box_w, box_h)
        x = sx + sw / 2 - w / 2
        y = paper_y + paper_h / 2 - h / 2
        cls = "turn first" if j == 0 else "turn"
        body.append(
            f'<g class="{cls}"{at(SLOT * j - LEAD)}>'
            f'<circle cx="{sx + 22}" cy="{sy + 22}" r="5" fill="{t[fmt]}"/>'
            + text(
                sx + 36,
                sy + 27,
                f'{NAMES[fmt]}<tspan dx="9" class="mono" font-size="12.5" font-weight="400" fill="{t["muted"]}">{file}</tspan>',
                size=14,
                weight=600,
                fill=t["ink"],
            )
            + text(sx + sw - 16, sy + 27, f"drawn by {viewer}", size=12, fill=t["muted"], anchor="end")
            + f'<image x="{n(x)}" y="{n(y)}" width="{n(w)}" height="{n(h)}" href="{uri}"/>'
            + f'<rect x="{sx + 12}" y="{paper_y + paper_h - 3}" width="{sw - 24}" height="3" fill="{t[fmt]}"/>'
            "</g>"
        )
    body.append("</g>")

    title = (
        f"The {EXAMPLE} table of gridwell's visual tests, with a title, a spanner, row groups, a "
        "footnote and a source note, saved with table.save() to eight formats that take turns "
        "on the stage, each as its own viewer draws it: "
        + "; ".join(f"{file}, {NAMES[fmt]}, drawn by {viewer}" for fmt, file, viewer in TURNS)
        + "."
    )
    return svg(t, W, H, title, css, "", body)


# ── Excel gets numbers ─────────────────────────────────────────────────────────────────────


def cities_gt() -> GT:
    """The README's Quick Start table."""
    cities = pd.DataFrame(
        {
            "city": ["Toronto", "Montréal", "Calgary", "Ottawa", "Edmonton"],
            "province": ["Ontario", "Quebec", "Alberta", "Ontario", "Alberta"],
            "population": [2794356, 1762949, 1306784, 1017449, 1010899],
            "area": [631.1, 364.7, 820.6, 2788.2, 765.6],
        }
    )
    return (
        GT(cities, rowname_col="city")
        .tab_header(title="Canada's largest cities", subtitle="2021 census")
        .fmt_integer(columns="population")
        .fmt_number(columns="area", decimals=1)
        .cols_label(province="Province", population="Population", area="Area (km²)")
    )


NS = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
BUILTIN_FORMATS = {0: "General", 3: "#,##0"}


def shown(value: float, code: str) -> str:
    """A number as Excel shows it in one of the formats the sheet uses."""
    decimals = len(code.split(".")[1]) if "." in code else 0
    return f"{value:,.{decimals}f}" if "#,##" in code else f"{value:.{decimals}f}"


def workbook() -> dict:
    """The cells of the workbook gridwell writes for the Quick Start table.

    Each is (column, row) -> its text, the value it holds (or None), its number format,
    whether it's bold, its alignment and its borders (side -> (width, color)).
    """
    z = zipfile.ZipFile(io.BytesIO(gridwell.Table(cities_gt()).render_xlsx()))
    sheet = ET.fromstring(z.read("xl/worksheets/sheet1.xml"))
    styles = ET.fromstring(z.read("xl/styles.xml"))
    strings = ["".join(si.itertext()) for si in ET.fromstring(z.read("xl/sharedStrings.xml"))]
    assert sheet.find("m:sheetViews/m:sheetView", NS).get("showGridLines") == "0"

    codes = dict(BUILTIN_FORMATS)
    for f in styles.iterfind("m:numFmts/m:numFmt", NS):
        codes[int(f.get("numFmtId"))] = f.get("formatCode")
    bold = [f.find("m:b", NS) is not None for f in styles.iterfind("m:fonts/m:font", NS)]
    borders = []
    for b in styles.iterfind("m:borders/m:border", NS):
        sides = {}
        for side in ("left", "right", "top", "bottom"):
            e = b.find(f"m:{side}", NS)
            if e is not None and e.get("style"):
                rgb = e.find("m:color", NS).get("rgb")
                sides[side] = ({"thin": 1, "medium": 2}[e.get("style")], "#" + rgb[2:].lower())
        borders.append(sides)
    xfs = list(styles.iterfind("m:cellXfs/m:xf", NS))

    cells = {}
    for c in sheet.iterfind("m:sheetData/m:row/m:c", NS):
        ref = re.fullmatch(r"([A-Z])(\d+)", c.get("r"))
        col, row = ord(ref[1]) - ord("A"), int(ref[2])
        xf = xfs[int(c.get("s", 0))]
        align = xf.find("m:alignment", NS)
        code = codes[int(xf.get("numFmtId"))]
        v = c.find("m:v", NS)
        value = None
        if v is None:
            label = ""
        elif c.get("t") == "s":
            label = strings[int(v.text)]
        else:
            value = float(v.text)
            label = shown(value, code)
        cells[col, row] = {
            "text": label,
            "value": value,
            "code": code,
            "bold": bold[int(xf.get("fontId"))],
            "align": align.get("horizontal") if align is not None else ("right" if value is not None else "left"),
            "borders": borders[int(xf.get("borderId"))],
        }
    return cells


def plain(value: float) -> str:
    """A number as Excel's formula bar shows it."""
    return f"{value:.10g}"


def excel(t: dict) -> str:
    W, H = 960, 364
    cells = workbook()
    ncols = 1 + max(c for c, _ in cells)
    nrows = max(r for _, r in cells)
    green = THEMES["light"]["xlsx"]

    wx, wy = 24, 20
    rh, colw, hdrw = 24, 108, 34
    gx = wx + hdrw
    top = wy + 30 + 30 + 22  # the title bar, the formula bar, the column letters
    ww = hdrw + colw * (ncols + 0.55)
    wh = 30 + 30 + 22 + rh * (nrows + 1) + 26

    def x_of(c: int) -> float:
        return gx + colw * c

    def y_of(r: int) -> float:
        return top + rh * (r - 1)

    defs = f'<clipPath id="sheet"><rect x="{wx}" y="{wy}" width="{n(ww)}" height="{wh}" rx="10"/></clipPath>'
    body = [
        f'<g class="fade"{at(0.1)} clip-path="url(#sheet)">'
        f'<rect x="{wx}" y="{wy}" width="{n(ww)}" height="{wh}" fill="{t["panel"]}"/>'
        f'<rect x="{wx}" y="{wy}" width="{n(ww)}" height="30" fill="{green}"/>'
        + text(wx + ww / 2, wy + 20, "cities.xlsx", size=13, weight=600, fill="#ffffff", anchor="middle")
        + "".join(f'<circle cx="{wx + 16 + 16 * i}" cy="{wy + 15}" r="4.5" fill="#ffffff" fill-opacity=".45"/>' for i in range(3))
        + f'<rect x="{wx}" y="{wy + 30}" width="{n(ww)}" height="30" fill="{t["surface"]}"/>'
        f'<rect x="{wx + 8}" y="{wy + 36}" width="58" height="18" rx="3" fill="{t["panel"]}" stroke="{t["border"]}"/>'
        + text(wx + 80, wy + 50, "fx", size=12, fill=t["faint"], cls="mono")
        + f'<rect x="{wx + 100}" y="{wy + 36}" width="{n(ww - 108)}" height="18" rx="3" fill="{t["panel"]}" stroke="{t["border"]}"/>'
        f'<rect x="{wx}" y="{top - 22}" width="{n(ww)}" height="22" fill="{t["surface"]}"/>'
        f'<rect x="{wx}" y="{top - 22}" width="{hdrw}" height="{rh * (nrows + 1) + 22}" fill="{t["surface"]}"/>'
    ]
    for c in range(ncols + 1):
        body.append(text(x_of(c) + colw / 2, top - 7, chr(ord("A") + c), size=11.5, fill=t["muted"], anchor="middle"))
        body.append(f'<line x1="{x_of(c)}" y1="{top - 22}" x2="{x_of(c)}" y2="{top}" stroke="{t["border"]}"/>')
    for r in range(1, nrows + 2):
        body.append(text(wx + hdrw / 2, y_of(r) + 16, str(r), size=11.5, fill=t["muted"], anchor="middle"))
        body.append(f'<line x1="{wx}" y1="{y_of(r)}" x2="{gx}" y2="{y_of(r)}" stroke="{t["border"]}"/>')
    body.append(
        f'<line x1="{wx}" y1="{top}" x2="{wx + ww}" y2="{top}" stroke="{t["border"]}"/>'
        f'<line x1="{gx}" y1="{top - 22}" x2="{gx}" y2="{top + rh * (nrows + 1)}" stroke="{t["border"]}"/>'
    )
    status_y = top + rh * (nrows + 1)
    body.append(
        f'<rect x="{wx}" y="{status_y}" width="{n(ww)}" height="26" fill="{t["surface"]}"/>'
        f'<line x1="{wx}" y1="{status_y}" x2="{wx + ww}" y2="{status_y}" stroke="{t["border"]}"/>'
        + text(wx + 12, status_y + 17, "Ready", size=11.5, fill=t["muted"])
        + "</g>"
        f'<rect x="{wx + 0.5}" y="{wy + 0.5}" width="{n(ww - 1)}" height="{wh - 1}" rx="10" fill="none" stroke="{t["border"]}" class="fade"{at(0.1)}/>'
    )

    # The cells, a row at a time, with the table's own borders (the gridlines are off)
    ink = t["ink"]
    for r in range(1, nrows + 1):
        row = []
        for c in range(ncols):
            cell = cells.get((c, r))
            if cell is None:
                continue
            x0, y0 = x_of(c), y_of(r)
            for side, (width, color) in cell["borders"].items():
                if side == "top":
                    row.append(f'<line x1="{x0}" y1="{y0}" x2="{x0 + colw}" y2="{y0}" stroke="{color}" stroke-width="{width}"/>')
                elif side == "bottom":
                    row.append(
                        f'<line x1="{x0}" y1="{y0 + rh}" x2="{x0 + colw}" y2="{y0 + rh}" stroke="{color}" stroke-width="{width}"/>'
                    )
                elif side == "right":
                    row.append(
                        f'<line x1="{x0 + colw}" y1="{y0}" x2="{x0 + colw}" y2="{y0 + rh}" stroke="{color}" stroke-width="{width}"/>'
                    )
            if cell["text"]:
                right = cell["align"] == "right"
                row.append(
                    text(
                        x0 + colw - 7 if right else x0 + 6,
                        y0 + 16.5,
                        escape(cell["text"]),
                        size=13,
                        weight=700 if cell["bold"] else 400,
                        fill=ink,
                        anchor="end" if right else "start",
                        family=CALIBRI,
                    )
                )
        body.append(f'<g class="rise"{at(0.4 + 0.08 * r)}>{"".join(row)}</g>')

    # The cursor visits the numbers, then selects a column
    numbers = sorted(((c, r) for (c, r), cell in cells.items() if cell["value"] is not None), key=lambda k: (k[0], k[1]))
    tour = [k for k in numbers if k[0] == numbers[0][0]] + [k for k in numbers if k[0] == numbers[-1][0]][-2:-1]
    step, start = 0.85, 1.4

    def readout(ref: tuple[int, int], value: str) -> str:
        name = f"{chr(ord('A') + ref[0])}{ref[1]}"
        return text(wx + 37, wy + 49.5, name, size=12, fill=ink, anchor="middle", cls="mono") + text(
            wx + 108, wy + 49.5, value, size=12.5, fill=ink, cls="mono"
        )

    for i, ref in enumerate(tour):
        cell = cells[ref]
        x0, y0 = x_of(ref[0]), y_of(ref[1])
        body.append(
            f'<g class="flash"{at(start + step * i, step)}>'
            f'<rect x="{x0 - 1}" y="{y0 - 1}" width="{colw + 2}" height="{rh + 2}" fill="none" stroke="{green}" stroke-width="2.2"/>'
            + readout(ref, plain(cell["value"]))
            + "</g>"
        )
    column = [k for k in numbers if k[0] == numbers[0][0]]
    first, last = column[0], column[-1]
    total = sum(cells[k]["value"] for k in column)
    code = cells[first]["code"]
    done = start + step * len(tour)
    x0, y0, y1 = x_of(first[0]), y_of(first[1]), y_of(last[1]) + rh
    body.append(
        f'<g class="fade"{at(done)}>'
        f'<rect x="{x0}" y="{y0}" width="{colw}" height="{y1 - y0}" fill="{green}" fill-opacity=".12"/>'
        f'<rect x="{x0 - 1}" y="{y0 - 1}" width="{colw + 2}" height="{y1 - y0 + 2}" fill="none" stroke="{green}" stroke-width="2.2"/>'
        f'<rect x="{x0 + colw - 3}" y="{y1 - 3}" width="6" height="6" fill="{green}" stroke="{t["panel"]}"/>'
        + readout(first, plain(cells[first]["value"]))
        + text(
            wx + ww - 12,
            status_y + 17,
            f"Count: {len(column)}\u2003\u2003Sum: {shown(total, code)}",
            size=11.5,
            fill=ink,
            anchor="end",
        )
        + "</g>"
    )

    # Beside it: what's in a few of the cells
    cx0, cy0, cw = 596, 20, 340
    body.append(
        f'<rect class="fade" x="{cx0}" y="{cy0}" width="{cw}" height="{wh}" rx="10" fill="{t["surface"]}" stroke="{t["border"]}"{at(0.2)}/>'
    )
    x1 = cx0 + 20
    body.append(
        f'<g class="rise"{at(0.5)}>'
        + text(x1, cy0 + 32, "Numbers stay numbers", size=15, weight=600, fill=ink)
        + text(x1, cy0 + 52, "Each cell keeps the value behind its text,", size=12.5, fill=t["muted"])
        + text(x1, cy0 + 69, "with a number format that shows it the same.", size=12.5, fill=t["muted"])
        + "</g>"
    )
    cols = (x1, x1 + 52, x1 + 150, x1 + 230)
    heads = ("Cell", "Shows", "Holds", "Format")
    body.append(
        f'<g class="rise"{at(0.7)}>'
        + "".join(text(x, cy0 + 104, h, size=11.5, weight=600, fill=t["muted"]) for x, h in zip(cols, heads, strict=True))
        + f'<line x1="{x1}" y1="{cy0 + 112}" x2="{cx0 + cw - 20}" y2="{cy0 + 112}" stroke="{t["border"]}"/>'
        + "</g>"
    )
    samples = [first, (numbers[-1][0], first[1]), tour[-1]]
    for i, ref in enumerate(samples):
        cell = cells[ref]
        y = cy0 + 134 + 26 * i
        name = f"{chr(ord('A') + ref[0])}{ref[1]}"
        body.append(
            f'<g class="rise"{at(0.85 + 0.12 * i)}>'
            + text(cols[0], y, name, size=12.5, fill=t["muted"], cls="mono")
            + text(cols[1], y, cell["text"], size=13, fill=ink, family=CALIBRI)
            + text(cols[2], y, plain(cell["value"]), size=12.5, fill=t["xlsx"], cls="mono")
            + text(cols[3], y, cell["code"], size=12.5, fill=ink, cls="mono")
            + "</g>"
        )
    body.append(
        f'<g class="rise"{at(1.3)}>'
        + text(x1, cy0 + 236, "Great Tables formatted the text; Excel can", size=12.5, fill=t["muted"])
        + text(x1, cy0 + 253, "still sum, sort and chart the numbers.", size=12.5, fill=t["muted"])
        + f'<rect x="{x1}" y="{cy0 + 268}" width="{cw - 40}" height="30" rx="6" fill="{t["panel"]}" stroke="{t["border"]}"/>'
        + text(x1 + 12, cy0 + 288, f"=SUM(C{first[1]}:C{last[1]})", size=12.5, fill=ink, cls="mono")
        + text(cx0 + cw - 32, cy0 + 288, shown(total, code), size=13, weight=600, fill=t["xlsx"], anchor="end", family=CALIBRI)
        + "</g>"
    )

    title = (
        "The README's table of Canada's largest cities as gridwell writes it to Excel: "
        "gridlines off, the table's own borders, and bold labels. The cursor visits "
        + ", ".join(f"{chr(ord('A') + c)}{r} ({cells[c, r]['text']}, holding {plain(cells[c, r]['value'])})" for c, r in tour)
        + f", then selects the column, and the status bar shows Count {len(column)} and Sum "
        f"{shown(total, code)}. Beside it, what three cells show, hold and their number formats: "
        + "; ".join(
            f"{chr(ord('A') + c)}{r} shows {cells[c, r]['text']}, holds {plain(cells[c, r]['value'])}, "
            f"format {cells[c, r]['code']}"
            for c, r in samples
        )
        + "."
    )
    return svg(t, W, H, title, "", defs, body)


# ── How it works ───────────────────────────────────────────────────────────────────────────


def pipeline(t: dict) -> str:
    W, H = 960, 372
    found = formats()
    rng = random.Random(5)
    body = []

    def card(x, y, w, h, start):
        return f'<rect class="fade" x="{x}" y="{y}" width="{w}" height="{h}" rx="10" fill="{t["surface"]}" stroke="{t["border"]}"{at(start)}/>'

    def wire(d, color, start, dur=0.6, pulse=True):
        out = f'<path class="draw" pathLength="1" d="{d}" fill="none" stroke="{color}" stroke-opacity=".45" stroke-width="1.6"{at(start, dur)}/>'
        if pulse:
            out += (
                f'<path class="pulse" pathLength="1" d="{d}" fill="none" stroke="{color}" stroke-width="2.6" '
                f'stroke-linecap="round" style="stroke-dasharray:.14 3;--t:{start + 1.5 + rng.uniform(0, 3):.2f}s;'
                f'--d:{rng.uniform(3.5, 5.5):.2f}s"/>'
            )
        return out

    # The table tools
    sources = [
        ("Great Tables", "Python", "gridwell.Table(gt)"),
        ("gt", "R", "as_gw_table(gt)"),
        ("Any tool", "that writes JSON", "table.json"),
    ]
    sx, sw, sh = 24, 188, 68
    ir_x, ir_y, ir_w, ir_h = 244, 78, 180, 226
    for i, (name, lang, call) in enumerate(sources):
        y = 66 + 86 * i
        body.append(card(sx, y, sw, sh, 0.1 + 0.1 * i))
        body.append(
            f'<g class="rise"{at(0.2 + 0.1 * i)}>'
            + text(
                sx + 16,
                y + 26,
                f'{name}<tspan dx="8" font-size="12" font-weight="400" fill="{t["muted"]}">{lang}</tspan>',
                size=14,
                weight=600,
                fill=t["ink"],
            )
            + text(sx + 16, y + 50, call, size=12, fill=t["accent"], cls="mono")
            + "</g>"
        )
        y_mid, y_to = y + sh / 2, ir_y + 60 + 50 * i
        body.append(
            wire(f"M{sx + sw},{y_mid} C{sx + sw + 24},{y_mid} {ir_x - 24},{y_to} {ir_x},{y_to}", t["accent"], 0.6 + 0.1 * i)
        )
    body.append(text(sx, 40, "The table tool decides", size=13, weight=600, fill=t["ink"], cls="fade", style=at(0.1)))
    body.append(text(sx, 56, "data, formatting, locale, styles", size=12, fill=t["muted"], cls="fade", style=at(0.1)))

    # The IR
    body.append(card(ir_x, ir_y, ir_w, ir_h, 0.8))
    lines = [
        ("{", t["ink"]),
        ('  "ir_version": "1.0",', None),
        ('  "config": {…},', None),
        ('  "styles": {…},', None),
        ('  "header": {…},', None),
        ('  "column_spec": […],', None),
        ('  "table": {', None),
        ('    "thead": {…},', None),
        ('    "tbody": […]', None),
        ("  },", t["ink"]),
        ('  "footer": {…}', None),
        ("}", t["ink"]),
    ]
    for i, (line, color) in enumerate(lines):
        # The indent as no-break spaces, which SVG text keeps
        m = re.match(r'( *)("[a-z_]+")?(.*)', line)
        s = "\u00a0" * len(m[1])
        if m[2]:
            s += f'<tspan fill="{t["accent"]}">{m[2]}</tspan>'
        s += escape(m[3])
        body.append(
            text(ir_x + 16, ir_y + 26 + 16.5 * i, s, size=11.5, fill=color or t["ink"], cls="mono rise", style=at(0.9 + 0.05 * i))
        )
    body.append(text(ir_x, 40, "The IR", size=13, weight=600, fill=t["ink"], cls="fade", style=at(0.8)))
    body.append(text(ir_x, 56, "a finished table, as JSON", size=12, fill=t["muted"], cls="fade", style=at(0.8)))

    # gridwell
    gx, gy, gw, gh = 456, 78, 168, 226
    body.append(
        f'<rect class="fade" x="{gx}" y="{gy}" width="{gw}" height="{gh}" rx="12" fill="{t["panel"]}" stroke="{t["accent"]}" stroke-width="1.6"{at(1.4)}/>'
    )
    body.append(wire(f"M{ir_x + ir_w},{ir_y + ir_h / 2} H{gx}", t["accent"], 1.4, 0.4))
    body.append(
        f'<g class="rise"{at(1.5)}>'
        + text(gx + gw / 2, gy + 34, "gridwell", size=18, weight=700, fill=t["ink"], anchor="middle")
        + text(gx + gw / 2, gy + 52, "one Rust engine", size=12, fill=t["muted"], anchor="middle")
        + "</g>"
    )
    stages = ("parse", "validate", "lay out", "write")
    for i, stage in enumerate(stages):
        y = gy + 70 + 36 * i
        body.append(
            f'<g class="pop"{at(1.7 + 0.18 * i)}>'
            f'<rect x="{gx + 28}" y="{y}" width="{gw - 56}" height="26" rx="13" fill="{t["accent"]}" fill-opacity=".12" stroke="{t["accent"]}" stroke-opacity=".5"/>'
            + text(gx + gw / 2, y + 17.5, stage, size=12.5, weight=600, fill=t["ink"], anchor="middle")
            + "</g>"
        )
        if i:
            body.append(
                f'<path class="fade" d="M{gx + gw / 2},{y - 9} v6" stroke="{t["faint"]}" stroke-width="1.5"{at(1.7 + 0.18 * i)}/>'
            )
    body.append(text(gx, 40, "gridwell renders", size=13, weight=600, fill=t["ink"], cls="fade", style=at(1.4)))
    body.append(text(gx, 56, "as faithfully as each format allows", size=12, fill=t["muted"], cls="fade", style=at(1.4)))
    body.append(
        text(
            gx + gw / 2,
            gy + gh + 30,
            "from Python, R, the CLI, C or Rust",
            size=12,
            fill=t["muted"],
            anchor="middle",
            cls="fade",
            style=at(2.4),
        )
    )

    # The formats
    fx, fw, fh = 664, 130, 30
    body.append(text(fx, 40, "Twelve formats", size=13, weight=600, fill=t["ink"], cls="fade", style=at(2.3)))
    body.append(text(fx, 56, "text, documents, images", size=12, fill=t["muted"], cls="fade", style=at(2.3)))
    for i, f in enumerate(found):
        col, row = i // 6, i % 6
        x, y = fx + col * (fw + 10), 74 + row * 40
        name = f["name"]
        start = 2.4 + 0.07 * i
        if col == 0:
            body.append(
                wire(
                    f"M{gx + gw},{gy + gh / 2} C{gx + gw + 26},{gy + gh / 2} {x - 26},{y + fh / 2} {x},{y + fh / 2}",
                    t[name],
                    start - 0.3,
                )
            )
        else:
            body.append(
                wire(
                    f"M{gx + gw},{gy + gh / 2} C{gx + gw + 26},{gy + gh / 2} {fx - 26},{y + fh / 2 + 20} {fx},{y + fh / 2 + 20}",
                    t[name],
                    start - 0.3,
                    pulse=False,
                )
            )
        body.append(
            f'<g class="pop"{at(start)}>'
            f'<rect x="{x}" y="{y}" width="{fw}" height="{fh}" rx="8" fill="{t["surface"]}" stroke="{t[name]}" stroke-opacity=".8"/>'
            f'<rect x="{x}" y="{y + 7}" width="3" height="{fh - 14}" rx="1.5" fill="{t[name]}"/>'
            + text(x + 12, y + 19.5, NAMES[name], size=12.5, weight=600, fill=t["ink"])
            + text(x + fw - 10, y + 19.5, "." + f["extension"], size=10.5, fill=t["muted"], anchor="end", cls="mono")
            + "</g>"
        )
    title = (
        "How gridwell works. Great Tables in Python (gridwell.Table(gt)), gt in R (as_gw_table(gt)) "
        "or any tool that writes JSON decides the table: its data, formatting, locale and styles. "
        "Each writes the table as gridwell's IR, a finished table as JSON (ir_version 1.0, with its "
        "config, styles, header, column_spec, table and footer). gridwell, one Rust engine used from Python, R, "
        "the CLI, C or Rust, parses, validates, lays out and writes it, to twelve formats: "
        + ", ".join(f"{NAMES[f['name']]} (.{f['extension']})" for f in found)
        + "."
    )
    return svg(t, W, H, title, "", "", body)


FIGURES = {"hero": hero, "formats": formats_figure, "excel": excel, "pipeline": pipeline}


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for name, draw in FIGURES.items():
        for theme, t in THEMES.items():
            path = OUT / f"{name}.{theme}.svg"
            path.write_text(draw(t), encoding="utf-8")
            print(f"wrote {path.relative_to(ROOT)} ({path.stat().st_size / 1024:.1f} KB)")


if __name__ == "__main__":
    main()
