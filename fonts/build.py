#!/usr/bin/env python3
"""Makes Pib Mono: Roboto Mono plus the icons in fonts/icons, each as wide as a letter.

    pip install fonttools skia-pathops
    python3 fonts/build.py                 (downloads Roboto Mono)

An icon called `NN-name.svg` gets the codepoint U+F2B00 + NN, which is where src/icons.blood looks.
"""
import glob, os, re, sys, tempfile, urllib.request
import xml.etree.ElementTree as ET
from fontTools.misc.transform import Transform
from fontTools.pens.cu2quPen import Cu2QuPen
from fontTools.pens.transformPen import TransformPen
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.svgLib.path import parse_path
from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import instantiateVariableFont
from pathops import LineCap, LineJoin, Path, op, PathOp

HERE = os.path.dirname(os.path.abspath(__file__))
SOURCE = "https://raw.githubusercontent.com/google/fonts/main/ofl/robotomono/"
STYLES = [("Regular", "RobotoMono[wght].ttf", 400), ("Bold", "RobotoMono[wght].ttf", 700),
          ("Italic", "RobotoMono-Italic[wght].ttf", 400), ("BoldItalic", "RobotoMono-Italic[wght].ttf", 700)]
FIRST = 0xF2B00
# How wide an icon is drawn, in letters. The space that always follows it leaves room for the rest.
SIZE = 1.3
SOLID = {"drop"}


def outline(svg, solid, stroke):
    """The drawing of an SVG made of lines, as one filled shape."""
    whole = Path()
    for n, e in enumerate(ET.parse(svg).getroot()):
        get = lambda k: float(e.get(k, 0))
        tag = e.tag.split("}")[1]
        if tag == "path":
            d = e.get("d")
        elif tag == "circle":
            r = get("r")
            d = f"M{get('cx') - r} {get('cy')}a{r} {r} 0 1 0 {2 * r} 0a{r} {r} 0 1 0 {-2 * r} 0Z"
        else:
            sys.exit(f"{svg}: <{tag}> is not supported")
        p = Path()
        parse_path(d, p.getPen())
        if solid and n:
            continue
        line = Path(p)
        line.stroke(stroke, LineCap.ROUND_CAP, LineJoin.ROUND_JOIN, 4)
        line.convertConicsToQuads()
        line.simplify()
        if solid:
            p.simplify()
            line = op(line, p, PathOp.UNION)
        whole = op(whole, line, PathOp.UNION)
    return whole


def glyph(shape, transform):
    pen = TTGlyphPen(None)
    shape.draw(TransformPen(Cu2QuPen(pen, 1.0, reverse_direction=False), transform))
    return pen.glyph()


def build(style, source, weight, folder):
    path = os.path.join(folder, source)
    if not os.path.exists(path):
        urllib.request.urlretrieve(SOURCE + source.replace("[", "%5B").replace("]", "%5D"), path)
    font = instantiateVariableFont(TTFont(path), {"wght": weight}, inplace=True)
    cell = font["hmtx"]["a"][0]
    middle = font["OS/2"].sCapHeight / 2
    unit = SIZE * cell / 21
    stroke = 2.5 if weight > 400 else 2.1
    made = {}
    for svg in sorted(glob.glob(os.path.join(HERE, "icons", "*.svg"))):
        number, name = re.match(r"(\d+)-(\w+)\.svg", os.path.basename(svg)).groups()
        made[FIRST + int(number)] = (f"pib.{name}", glyph(outline(svg, name in SOLID, stroke), Transform(unit, 0, 0, -unit, -1.5 * unit, middle + 12 * unit)))
    # The mark of the prompt, which Roboto Mono lacks.
    chevron = Path()
    parse_path("M8.5 5.5L15 12L8.5 18.5", chevron.getPen())
    chevron.stroke(stroke + 0.4, LineCap.ROUND_CAP, LineJoin.ROUND_JOIN, 4)
    chevron.convertConicsToQuads()
    chevron.simplify()
    made[0x276F] = ("pib.prompt", glyph(chevron, Transform(unit, 0, 0, -unit, cell / 2 - 12 * unit, middle + 12 * unit)))
    # Bars and lines, which have to touch from one cell to the next.
    low, high = font["hhea"].descent, font["hhea"].ascent
    tall, thin = high - low, round(cell * 0.12)
    center, half = (low + high) / 2, cell / 2
    line = lambda up, down, left, right, w=thin: ([(0 if left else half - w / 2, center - w / 2, cell if right else half + w / 2, center + w / 2)] if left or right else []) + \
        ([(half - w / 2, low if down else center, half + w / 2, high if up else center)] if up or down else [])
    drawn = {0x2580 + n: [(0, low, cell, low + tall * n / 8)] for n in range(1, 9)} | {
        0x258C: [(0, low, half, high)], 0x2500: line(0, 0, 1, 1), 0x2501: line(0, 0, 1, 1, thin * 2), 0x2502: line(1, 1, 0, 0), 0x253C: line(1, 1, 1, 1),
        0x251C: line(1, 1, 0, 1), 0x2514: line(1, 0, 0, 1)}
    for code, boxes in drawn.items():
        shape = Path()
        for x0, y0, x1, y1 in boxes:
            part = Path()
            parse_path(f"M{x0} {y0}L{x1} {y0}L{x1} {y1}L{x0} {y1}Z", part.getPen())
            shape = op(shape, part, PathOp.UNION)
        made[code] = (f"pib.u{code:04X}", glyph(shape, Transform()))
    # The lines of a tree: the trunk goes under the middle of the icon above, and each branch leaves it
    # in a curve and ends a little before its own icon.
    x, reach = 0.6 * cell, cell * 0.62
    curve = f"M{x} {center + reach}C{x} {center + reach * 0.3} {x + (cell - x) * 0.35} {center} {cell} {center}"
    trunk, upper = f"M{x} {low}L{x} {high}", f"M{x} {high}L{x} {center + reach}"
    for code, parts in {24: [trunk], 25: [trunk, curve], 26: [upper, curve], 27: [f"M0 {center}L{cell * 0.7} {center}"]}.items():
        shape = Path()
        for d in parts:
            part = Path()
            parse_path(d, part.getPen())
            part.stroke(thin, LineCap.BUTT_CAP, LineJoin.ROUND_JOIN, 4)
            part.convertConicsToQuads()
            part.simplify()
            shape = op(shape, part, PathOp.UNION)
        made[FIRST + code] = (f"pib.tree{code}", glyph(shape, Transform()))
    # The round corners of a card, on the same middle as the straight lines.
    turn = half * 0.55
    for code, (side, far) in {0x256D: (cell, low), 0x256E: (0, low), 0x256F: (0, high), 0x2570: (cell, high)}.items():
        away = half if far > center else -half
        over = turn if side else -turn
        shape = Path()
        parse_path(f"M{half} {far}L{half} {center + away}C{half} {center + away - (turn if away > 0 else -turn)} {side - over} {center} {side} {center}", shape.getPen())
        shape.stroke(thin, LineCap.BUTT_CAP, LineJoin.ROUND_JOIN, 4)
        shape.convertConicsToQuads()
        shape.simplify()
        made[code] = (f"pib.u{code:04X}", glyph(shape, Transform()))
    # The dots of what a session does and of the wheel that turns, with the same air on all sides.
    places = [(0, 0), (0, 1), (0, 2), (1, 0), (1, 1), (1, 2), (0, 3), (1, 3)]
    bottom, step, r = font["OS/2"].sCapHeight * -0.12, font["OS/2"].sCapHeight * 1.2 / 3, cell * 0.155
    for mark in "⣀⠶⣤⣶⣿⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏":
        shape = Path()
        for bit, (column, row) in enumerate(places):
            if (ord(mark) - 0x2800) >> bit & 1:
                x, y = cell * (0.27 + 0.46 * column), bottom + step * (3 - row)
                part = Path()
                parse_path(f"M{x - r} {y}a{r} {r} 0 1 0 {2 * r} 0a{r} {r} 0 1 0 {-2 * r} 0Z", part.getPen())
                part.convertConicsToQuads()
                shape = op(shape, part, PathOp.UNION)
        made[ord(mark)] = (f"pib.u{ord(mark):04X}", glyph(shape, Transform()))
    order = font.getGlyphOrder() + [name for name, _ in made.values()]
    for code, (name, shape) in made.items():
        font["glyf"][name] = shape
        shape.recalcBounds(font["glyf"])
        font["hmtx"][name] = (cell, shape.xMin)
        for table in font["cmap"].tables:
            if table.isUnicode() and (code < 0x10000 or table.format == 12):
                table.cmap[code] = name
    if not any(t.format == 12 for t in font["cmap"].tables):
        from fontTools.ttLib.tables._c_m_a_p import CmapSubtable
        full = CmapSubtable.newSubtable(12)
        full.platformID, full.platEncID, full.language = 3, 10, 0
        full.cmap = dict(font.getBestCmap()) | {code: name for code, (name, _) in made.items()}
        font["cmap"].tables.append(full)
    font.setGlyphOrder(order)
    plain = {"BoldItalic": "Bold Italic"}.get(style, style)
    names = {1: "Pib Mono", 2: plain, 3: f"PibMono-{style}", 4: f"Pib Mono {plain}", 6: f"PibMono-{style}"}
    table = font["name"]
    for number in (16, 17, 21, 22, 25):
        table.removeNames(nameID=number)
    for number, text in names.items():
        table.removeNames(nameID=number)
        table.setName(text, number, 3, 1, 0x409)
        table.setName(text, number, 1, 0, 0)
    font["OS/2"].usWeightClass = weight
    bold, italic = "Bold" in style, "Italic" in style
    font["OS/2"].fsSelection = font["OS/2"].fsSelection & ~0b1100001 | (1 if italic else 0) | (32 if bold else 0) | (0 if bold or italic else 64)
    font["head"].macStyle = (1 if bold else 0) | (2 if italic else 0)
    if "STAT" in font:
        del font["STAT"]
    out = os.path.join(HERE, f"PibMono-{style}.ttf")
    font.save(out)
    print(f"{os.path.relpath(out)}  {os.path.getsize(out) // 1000} KB, {len(made)} glyphs added")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as folder:
        for style in STYLES:
            build(*style, folder)
