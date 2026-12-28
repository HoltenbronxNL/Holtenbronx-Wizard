"""Flat vector versions of the HZP logo (same proportions as hzp-crest.py).

  pip install fonttools skia-pathops && python hzp-flat.py

Fonts (Cinzel-Black, Barlow-SemiBold) come from $FONT_DIR or ~/.fonts.
All text becomes merged outlines, so the SVGs need no fonts.
"""
import math
import os
import sys
from pathlib import Path

import pathops
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen
from fontTools.ttLib import TTFont

HERE = Path(__file__).resolve().parent
FONTS = Path(os.environ.get("FONT_DIR") or Path.home() / ".fonts")
NAVY, BLUE, SILVER, WHITE = "#0B1A36", "#123A78", "#DCE8F6", "#FFFFFF"
U = 100  # SVG units per model unit


def load(name):
    if not (FONTS / name).exists():
        sys.exit(f"Font ontbreekt: {FONTS / name}")
    return TTFont(FONTS / name)


def outline(font, text, cap, x, y, width=None, anchor="middle"):
    """Text as one merged path; cap = cap height, width = fit the tracking to this width."""
    glyphs, cmap, hmtx = font.getGlyphSet(), font.getBestCmap(), font["hmtx"]
    s = cap / 700  # both fonts have a cap height of 700
    names = [cmap[ord(c)] for c in text]
    natural = sum(hmtx[n][0] for n in names) * s
    track = (width - natural) / (len(names) - 1) if width else 0
    path, pos = pathops.Path(), 0
    for n in names:
        glyphs[n].draw(TransformPen(path.getPen(glyphSet=glyphs), (s, 0, 0, -s, pos, 0)))
        pos += hmtx[n][0] * s + track
    path.simplify(fix_winding=True)
    x0, y0, x1, y1 = path.bounds
    return move(path, x - (x0 + x1) / 2, y), x1 - x0


def move(path, dx, dy):
    out = pathops.Path()
    path.draw(TransformPen(out.getPen(), (1, 0, 0, 1, dx, dy)))
    return out


def op(a, b, kind):
    return pathops.op(a, b, kind, fix_winding=True)


def polygon(points):
    p = pathops.Path()
    pen = p.getPen()
    pen.moveTo(points[0])
    for q in points[1:]:
        pen.lineTo(q)
    pen.closePath()
    return p


def shield():
    p = pathops.Path()
    pen = p.getPen()
    c = lambda *pts: pen.curveTo(*[(x * U, -y * U) for x, y in pts])
    pen.moveTo((0, -2.42 * U))
    c((0.62, 2.12), (1.35, 2.02), (2.12, 2.10))
    pen.lineTo((2.12 * U, -0.25 * U))
    c((2.12, -1.15), (1.15, -2.05), (0, -2.72))
    c((-1.15, -2.05), (-2.12, -1.15), (-2.12, 0.25))
    pen.lineTo((-2.12 * U, -2.10 * U))
    c((-1.35, 2.02), (-0.62, 2.12), (0, 2.42))
    pen.closePath()
    return p


def inset(path, d):
    edge = pathops.Path(path)
    edge.stroke(2 * d * U, pathops.LineCap.BUTT_CAP, pathops.LineJoin.MITER_JOIN, 10)
    return op(path, edge, pathops.PathOp.DIFFERENCE)


def union(*paths):
    out = paths[0]
    for p in paths[1:]:
        out = op(out, p, pathops.PathOp.UNION)
    return out


def d(path):
    pen = SVGPathPen(None, ntos=lambda v: f"{v:.2f}".rstrip("0").rstrip("."))
    path.draw(pen)
    return pen.getCommands()


def write(name, box, *layers):
    x, y, w, h = box
    body = "\n".join(f'  <path fill="{fill}" d="{d(p)}"/>' for p, fill in layers)
    (HERE / name).write_text(
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{x} {y} {w} {h}" role="img" '
        f'aria-label="Holtenbronx Zilver Productions">\n{body}\n</svg>\n')


cinzel, barlow = load("Cinzel-Black.ttf"), load("Barlow-SemiBold.ttf")

# Monogram: H and P hang from the top line of the bigger Z.
top, air = -0.84 * U, 0.09 * U
small, big = 0.82 * U, 1.64 * U
parts = [outline(cinzel, c, cap, 0, top + cap) for c, cap in (("H", small), ("Z", big), ("P", small))]
total, x, letters = sum(w for _, w in parts) + 2 * air, 0, []
for p, w in parts:
    letters.append(move(p, x + w / 2 - total / 2, 0))
    x += w + air
star = polygon([(math.cos(a) * r * U, (-math.sin(a) * r - 1.42) * U) for a, r in
                ((k * math.pi / 4, (0.35, 0.115, 0.48, 0.115)[k % 4]) for k in range(8))])
mono = union(star, *letters)

outer = shield()
# Wordmark
word, _ = outline(cinzel, "HOLTENBRONX", 0.67 * U, 0, 4.04 * U, width=9.3 * U)
sub, sw = outline(barlow, "ZILVER PRODUCTIONS", 0.26 * U, 0, 4.74 * U, width=6.05 * U)
bars = [polygon([(s * (sw / 2 + a * U), 4.61 * U + b) for a, b in ((0.35, 0), (1.35, -1.7), (2.35, 0), (1.35, 1.7))])
        for s in (-1, 1)]
text = union(word, sub, *bars)

emblem_box, logo_box = (-272, -287, 544, 574), (-560, -300, 1120, 830)
color = [(outer, SILVER), (inset(outer, 0.24), BLUE), (inset(outer, 0.29), NAVY), (mono, WHITE)]
write("hzp-emblem-flat.svg", emblem_box, *color)
write("hzp-logo-flat-dark.svg", logo_box, *color, (text, SILVER))

# One colour: letters and line are real holes, so it works for print, engraving and embroidery.
D = pathops.PathOp.DIFFERENCE
line = op(inset(outer, 0.17), inset(outer, 0.235), D)
single = op(op(outer, line, D), mono, D)
write("hzp-emblem-mono.svg", emblem_box, (single, NAVY))
write("hzp-logo-flat-light.svg", logo_box, (union(single, text), NAVY))
