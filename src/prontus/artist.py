# ruff: noqa: E501
"""Draws in the owner's own app. "Draw a car" used to end with a chosen pencil and an empty page, because a model can pick a tool but not
move a hand. So it writes the picture as shapes, the way it already writes programs, and the hand here follows their outlines with the
tool that is chosen. An app that takes no pen gets the same picture pasted in, and whether anything arrived is looked at, not assumed."""

from __future__ import annotations

import math
import re
import xml.etree.ElementTree as ET
from collections.abc import Iterable
from dataclasses import dataclass, field

from prontus.types import Element, Rect

Point = tuple[float, float]
MOST_POINTS, GAP = 1500, 5.0  # about three seconds of drawing, a point every five dots
_NUMBER = re.compile(r"[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?")
_COLORS = {"black": "000000", "white": "ffffff", "red": "e53935", "green": "43a047", "blue": "1e88e5", "yellow": "fdd835", "orange": "fb8c00", "purple": "8e24aa",
           "pink": "f48fb1", "brown": "795548", "gray": "9e9e9e", "grey": "9e9e9e", "lightgray": "d3d3d3", "lightgrey": "d3d3d3", "darkgray": "616161",
           "skyblue": "87ceeb", "lightblue": "add8e6", "darkblue": "0d47a1", "navy": "0a1f5c", "gold": "ffc107", "silver": "c0c0c0", "cyan": "00bcd4",
           "teal": "00897b", "lime": "cddc39", "maroon": "7f0000", "beige": "f5f5dc", "tan": "d2b48c", "crimson": "dc143c", "tomato": "ff6347", "lightgreen": "90ee90"}


@dataclass
class Shape:
    lines: list[list[Point]] = field(default_factory=list)
    fill: tuple[float, float, float] | None = (0, 0, 0)
    stroke: tuple[float, float, float] | None = None
    width: float = 1.0


def read(text: str) -> tuple[list[Shape], float, float]:
    """The shapes of an SVG and the size of its page. Only outlines and plain colours: no pictures, links, styles or scripts are followed."""
    found = re.search(r"<svg\b.*</svg\s*>", text, re.S)
    if not found or re.search(r"<!(?:DOCTYPE|ENTITY)", text, re.I):
        raise ValueError("that is not a drawing")
    try:
        root = ET.fromstring(re.sub(r"\s(?:xlink|sodipodi|inkscape):[\w-]+=(\"[^\"]*\"|'[^']*')", "", found[0]))  # noqa: S314  entities are refused above
    except ET.ParseError as e:
        raise ValueError(f"the drawing could not be read: {e}") from e
    box = [float(n) for n in _NUMBER.findall(root.get("viewBox") or "")]
    if len(box) != 4 or box[2] <= 0 or box[3] <= 0:
        box = [0, 0, _length(root.get("width"), 100), _length(root.get("height"), 100)]
    shapes: list[Shape] = []
    _walk(root, (1, 0, 0, 1, -box[0], -box[1]), {}, shapes)
    shapes = [s for s in shapes if s.lines and (s.fill or s.stroke)]
    if not shapes:
        raise ValueError("there is nothing in that drawing")
    return shapes, box[2], box[3]


VECTOR = re.compile(r"\b(?:figma|figjam|penpot|illustrator|affinity|inkscape|sketch)\b", re.I)


def clean(text: str) -> str:
    """The whole drawing with its text and gradients, for apps that take SVG as layers. Nothing that runs, loads or links stays in it."""
    read(text)
    root = ET.fromstring(re.sub(r"\s(?:sodipodi|inkscape):[\w-]+=(\"[^\"]*\"|'[^']*')", "", re.sub(r"\sxlink:href=", " href=", re.search(r"<svg\b.*</svg\s*>", text, re.S)[0])))  # noqa: S314  entities are refused by read

    def go(node: ET.Element) -> None:
        for child in list(node):
            kind = child.tag.rsplit("}", 1)[-1].lower() if isinstance(child.tag, str) else ""
            if kind in {"", "script", "foreignobject", "image", "iframe", "a", "animate", "set", "handler"} or kind == "style" and re.search(r"url\(|@import", child.text or "", re.I):
                node.remove(child)
                continue
            go(child)
        for name in list(node.attrib):
            bare = name.rsplit("}", 1)[-1].lower()
            if bare.startswith("on") or bare == "href" and not node.attrib[name].startswith("#") or re.search(r"url\(\s*['\"]?(?!#)", node.attrib[name], re.I):
                del node.attrib[name]

    go(root)
    ET.register_namespace("", "http://www.w3.org/2000/svg")
    if "}" not in root.tag:
        root.set("xmlns", "http://www.w3.org/2000/svg")
    return ET.tostring(root, encoding="unicode")


def _length(text: str | None, other: float) -> float:
    n = _NUMBER.match(text or "")
    return float(n[0]) if n and float(n[0]) > 0 and "%" not in (text or "") else other


def _color(text: str | None) -> tuple[float, float, float] | None:
    text = (text or "").strip().lower()
    if text in {"", "none", "transparent"}:
        return None
    if text.startswith("rgb"):
        n = [float(x) for x in _NUMBER.findall(text)][:3]
        return (n[0] / 255, n[1] / 255, n[2] / 255) if len(n) == 3 else (0, 0, 0)
    if text.startswith("url"):
        return (0.75, 0.75, 0.78)
    code = text[1:] if text.startswith("#") else _COLORS.get(text, "444444")
    code = "".join(c * 2 for c in code[:3]) if len(code) in {3, 4} else code[:6]
    return tuple(int(code[i:i + 2], 16) / 255 for i in (0, 2, 4)) if re.fullmatch(r"[0-9a-f]{6}", code) else (0.27, 0.27, 0.27)  # type: ignore[return-value]


def _times(a: tuple, b: tuple) -> tuple:
    return (a[0] * b[0] + a[2] * b[1], a[1] * b[0] + a[3] * b[1], a[0] * b[2] + a[2] * b[3], a[1] * b[2] + a[3] * b[3],
            a[0] * b[4] + a[2] * b[5] + a[4], a[1] * b[4] + a[3] * b[5] + a[5])


def _moved(text: str, m: tuple) -> tuple:
    for name, inside in re.findall(r"(\w+)\s*\(([^)]*)\)", text):
        n = [float(x) for x in _NUMBER.findall(inside)]
        if name == "translate" and n:
            m = _times(m, (1, 0, 0, 1, n[0], n[1] if len(n) > 1 else 0))
        elif name == "scale" and n:
            m = _times(m, (n[0], 0, 0, n[1] if len(n) > 1 else n[0], 0, 0))
        elif name == "rotate" and n:
            c, s = math.cos(math.radians(n[0])), math.sin(math.radians(n[0]))
            x, y = (n[1], n[2]) if len(n) > 2 else (0, 0)
            m = _times(_times(_times(m, (1, 0, 0, 1, x, y)), (c, s, -s, c, 0, 0)), (1, 0, 0, 1, -x, -y))
        elif name == "matrix" and len(n) == 6:
            m = _times(m, tuple(n))
    return m


def _walk(node: ET.Element, m: tuple, look: dict, out: list[Shape]) -> None:
    kind = node.tag.rsplit("}", 1)[-1] if isinstance(node.tag, str) else ""
    if kind in {"defs", "style", "script", "image", "use", "foreignObject", "text", "title", "desc", "metadata", "clipPath", "mask", "pattern", "symbol", ""} or len(out) > 400:
        return
    m = _moved(node.get("transform") or "", m)
    look = dict(look)
    for name in ("fill", "stroke", "stroke-width", "display", "opacity"):
        if node.get(name):
            look[name] = node.get(name)
    for part in (node.get("style") or "").split(";"):
        name, _, value = part.partition(":")
        if value and name.strip() in {"fill", "stroke", "stroke-width", "display", "opacity"}:
            look[name.strip()] = value.strip()
    if look.get("display") == "none" or look.get("opacity") == "0":
        return

    def n(name: str, other: float = 0.0) -> float:
        got = _NUMBER.match((node.get(name) or "").strip())
        return float(got[0]) if got else other

    lines: list[list[Point]] = []
    if kind == "path":
        lines = _path(node.get("d") or "")
    elif kind in {"circle", "ellipse"}:
        rx, ry = (n("r"), n("r")) if kind == "circle" else (n("rx"), n("ry"))
        if rx > 0 and ry > 0:
            lines = [[(n("cx") + rx * math.cos(a * math.pi / 24), n("cy") + ry * math.sin(a * math.pi / 24)) for a in range(49)]]
    elif kind == "rect" and n("width") > 0 and n("height") > 0:
        x, y, w, h = n("x"), n("y"), n("width"), n("height")
        r = min(max(n("rx"), n("ry")), w / 2, h / 2)
        if r > 0:
            lines = [[(cx + r * math.cos(math.radians(a)), cy + r * math.sin(math.radians(a))) for cx, cy, start in
                      ((x + w - r, y + r, -90), (x + w - r, y + h - r, 0), (x + r, y + h - r, 90), (x + r, y + r, 180)) for a in range(start, start + 91, 15)]]
            lines[0].append(lines[0][0])
        else:
            lines = [[(x, y), (x + w, y), (x + w, y + h), (x, y + h), (x, y)]]
    elif kind == "line":
        lines = [[(n("x1"), n("y1")), (n("x2"), n("y2"))]]
    elif kind in {"polyline", "polygon"}:
        v = [float(x) for x in _NUMBER.findall(node.get("points") or "")]
        one = list(zip(v[::2], v[1::2], strict=False))
        lines = [[*one, one[0]] if kind == "polygon" and one else one]
    if lines:
        size = math.sqrt(abs(m[0] * m[3] - m[1] * m[2])) or 1.0
        wide = _NUMBER.match(look.get("stroke-width", "1"))
        out.append(Shape([[(m[0] * x + m[2] * y + m[4], m[1] * x + m[3] * y + m[5]) for x, y in one] for one in lines if len(one) > 1],
                         None if kind == "line" else _color(look.get("fill", "black")), _color(look.get("stroke")), float(wide[0]) * size if wide else size))
    for child in node:
        _walk(child, m, look, out)


def _path(d: str) -> list[list[Point]]:
    parts = re.findall(r"[MmLlHhVvCcSsQqTtAaZz]|" + _NUMBER.pattern, d)
    lines: list[list[Point]] = []
    at = start = (0.0, 0.0)
    knob: Point | None = None
    command, i = "", 0
    need = {"M": 2, "L": 2, "H": 1, "V": 1, "C": 6, "S": 4, "Q": 4, "T": 2, "A": 7}
    while i < len(parts):
        if parts[i].isalpha():
            command, i = parts[i], i + 1
            if command in "Zz":
                if lines:
                    lines[-1].append(start)
                at, knob = start, None
                continue
        big = command.upper()
        if big not in need:
            break
        raw = parts[i:i + need[big]]
        if big == "A" and len(raw) > 3 and re.fullmatch(r"[01]{2}.*|[01]", raw[3]) and len(raw[3]) > 1:  # "a5 5 0 0110 0": flags written together
            glued = raw[3]
            parts[i + 3:i + 4] = [glued[0], glued[1], *([glued[2:]] if glued[2:] else [])]
            raw = parts[i:i + 7]
        if len(raw) < need[big] or any(p.isalpha() for p in raw):
            break
        v, i = [float(p) for p in raw], i + need[big]
        ox, oy = at if command.islower() else (0.0, 0.0)
        if big == "M":
            at = start = (v[0] + ox, v[1] + oy)
            lines.append([at])
            command, knob = ("l" if command == "m" else "L"), None
            continue
        if not lines or lines[-1][-1] != at:
            lines.append([at])
        if big in "LHV":
            to = (v[0] + ox, v[1] + oy) if big == "L" else (v[0] + ox, at[1]) if big == "H" else (at[0], v[0] + oy)
            lines[-1].append(to)
            knob = None
        elif big in "CS":
            a = (v[0] + ox, v[1] + oy) if big == "C" else (2 * at[0] - knob[0], 2 * at[1] - knob[1]) if knob else at
            b, to = [(v[k] + ox, v[k + 1] + oy) for k in ((2, 4) if big == "C" else (0, 2))]
            lines[-1] += [tuple((1 - t) ** 3 * at[k] + 3 * (1 - t) ** 2 * t * a[k] + 3 * (1 - t) * t * t * b[k] + t ** 3 * to[k] for k in (0, 1)) for t in (j / 14 for j in range(1, 15))]
            knob = b
        elif big in "QT":
            a = (v[0] + ox, v[1] + oy) if big == "Q" else (2 * at[0] - knob[0], 2 * at[1] - knob[1]) if knob else at
            to = (v[-2] + ox, v[-1] + oy)
            lines[-1] += [tuple((1 - t) ** 2 * at[k] + 2 * (1 - t) * t * a[k] + t * t * to[k] for k in (0, 1)) for t in (j / 12 for j in range(1, 13))]
            knob = a
        else:
            to = (v[5] + ox, v[6] + oy)
            lines[-1] += _arc(at, to, abs(v[0]), abs(v[1]), math.radians(v[2]), v[3] != 0, v[4] != 0)
            knob = None
        at = to
    return lines


def _arc(a: Point, b: Point, rx: float, ry: float, turn: float, large: bool, sweep: bool) -> list[Point]:
    """From SVG's two ends to a centre, as in the standard, appendix B.2.4."""
    if a == b:
        return []
    if not rx or not ry:
        return [b]
    c, s = math.cos(turn), math.sin(turn)
    dx, dy = (a[0] - b[0]) / 2, (a[1] - b[1]) / 2
    x, y = c * dx + s * dy, -s * dx + c * dy
    big = x * x / (rx * rx) + y * y / (ry * ry)
    if big > 1:
        rx, ry = rx * math.sqrt(big), ry * math.sqrt(big)
    under = rx * rx * y * y + ry * ry * x * x
    k = math.sqrt(max(0.0, (rx * rx * ry * ry - under) / under)) * (-1 if large == sweep else 1)
    cx, cy = k * rx * y / ry, -k * ry * x / rx
    begin = math.atan2((y - cy) / ry, (x - cx) / rx)
    way = math.atan2((-y - cy) / ry, (-x - cx) / rx) - begin
    way = way - 2 * math.pi if not sweep and way > 0 else way + 2 * math.pi if sweep and way < 0 else way
    mx, my = c * cx - s * cy + (a[0] + b[0]) / 2, s * cx + c * cy + (a[1] + b[1]) / 2
    steps = max(4, int(abs(way) / 0.2))
    return [(mx + rx * math.cos(begin + way * j / steps) * c - ry * math.sin(begin + way * j / steps) * s,
             my + rx * math.cos(begin + way * j / steps) * s + ry * math.sin(begin + way * j / steps) * c) for j in range(1, steps)] + [b]


# ---- where, and in which order

def room(elements: Iterable[Element], window: Rect) -> Rect:
    """The largest empty part of the window. In an app for drawing that is the page."""
    wide, high = 36, 24
    cw, ch = window.w / wide, window.h / high
    full = [[y < 2 for _ in range(wide)] for y in range(high)]  # the title bar is never a page
    for e in elements:
        r = e.rect
        if r is None or r.w <= 0 or r.h <= 0 or r.w * r.h > 0.3 * window.w * window.h or not e.label:
            continue
        for y in range(max(0, int((r.y - window.y) / ch)), min(high, int((r.y + r.h - window.y - 0.01) / ch) + 1)):
            for x in range(max(0, int((r.x - window.x) / cw)), min(wide, int((r.x + r.w - window.x - 0.01) / cw) + 1)):
                full[y][x] = True
    best, found = 0.0, (wide // 4, high // 4, wide // 2, high // 2)
    tall = [0] * wide
    for y in range(high):
        tall = [0 if full[y][x] else tall[x] + 1 for x in range(wide)]
        for x in range(wide):
            low = tall[x]
            for left in range(x, -1, -1):
                low = min(low, tall[left])
                if not low:
                    break
                w, h = (x - left + 1) * cw, low * ch
                score = min(w, 1.8 * h) * min(h, 1.8 * w)  # a long thin strip is no page
                if score > best:
                    best, found = score, (left, y - low + 1, x - left + 1, low)
    x, y, w, h = found
    return Rect(window.x + x * cw, window.y + y * ch, w * cw, h * ch)


def placed(shapes: list[Shape], wide: float, high: float, area: Rect, most: float = 460.0) -> list[Shape]:
    """The drawing in the middle of this place, as large as fits with some air around it."""
    points = [p for s in shapes for one in s.lines for p in one]
    x0, y0 = max(0.0, min(p[0] for p in points)), max(0.0, min(p[1] for p in points))
    x1, y1 = min(wide, max(p[0] for p in points)), min(high, max(p[1] for p in points))
    if x1 - x0 < 1e-6 and y1 - y0 < 1e-6:
        x0, y0, x1, y1 = 0, 0, wide, high
    size = min(0.84 * area.w / max(x1 - x0, 1e-6), 0.84 * area.h / max(y1 - y0, 1e-6), most / max(x1 - x0, y1 - y0))
    left, top = area.center[0] - size * (x0 + x1) / 2, area.center[1] - size * (y0 + y1) / 2

    def put(p: Point) -> Point:
        return (min(max(left + size * p[0], area.x + 2), area.x + area.w - 2), min(max(top + size * p[1], area.y + 2), area.y + area.h - 2))

    return [Shape([[put(p) for p in one] for one in s.lines], s.fill, s.stroke, s.width * size) for s in shapes]


def _spaced(line: list[Point], gap: float) -> list[Point]:
    out, left = [line[0]], gap
    for a, b in zip(line, line[1:], strict=False):
        way = math.dist(a, b)
        done = 0.0
        while way - done >= left:
            done += left
            out.append((a[0] + (b[0] - a[0]) * done / way, a[1] + (b[1] - a[1]) * done / way))
            left = gap
        left -= way - done
    if math.dist(out[-1], line[-1]) > 0.5:
        out.append(line[-1])
    return out


def _inside(p: Point, line: list[Point]) -> bool:
    hit, (x, y) = False, p
    for (ax, ay), (bx, by) in zip(line, [*line[1:], line[0]], strict=True):
        if (ay > y) != (by > y) and x < (bx - ax) * (y - ay) / (by - ay) + ax:
            hit = not hit
    return hit


def strokes(shapes: list[Shape]) -> list[list[Point]]:
    """What the pencil follows: the outlines, without the parts that a later shape covers."""
    covers = []
    for s in shapes:
        box = [(min(p[0] for p in one), min(p[1] for p in one), max(p[0] for p in one), max(p[1] for p in one)) for one in s.lines]
        covers.append(list(zip(s.lines, box, strict=True)) if s.fill is not None else [])
    total = sum(math.dist(a, b) for s in shapes for one in s.lines for a, b in zip(one, one[1:], strict=False))
    gap = max(GAP, total / MOST_POINTS)
    out: list[list[Point]] = []
    for n, s in enumerate(shapes):
        later = [c for cover in covers[n + 1:] for c in cover]
        for one in s.lines:
            run: list[Point] = []
            for p in _spaced(one, gap):
                if any(b[0] + 1 < p[0] < b[2] - 1 and b[1] + 1 < p[1] < b[3] - 1 and _inside(p, line) for line, b in later):
                    if len(run) > 1:
                        out.append(run)
                    run = []
                else:
                    run.append(p)
            if len(run) > 1:
                out.append(run)
    return out


def inked(before: bytes, after: bytes, wide: int, high: int, window: Rect, line: list[Point]) -> float:
    """How much of this line can be seen now and could not before, from 0 to 1. The grey pictures are of the whole window."""
    seen = 0
    for x, y in line:
        cx, cy = int((x - window.x) / window.w * wide), int((y - window.y) / window.h * high)
        around = [yy * wide + xx for yy in range(cy - 1, cy + 2) for xx in range(cx - 1, cx + 2) if 0 <= xx < wide and 0 <= yy < high]
        seen += any(abs(before[i] - after[i]) > 12 for i in around)
    return seen / max(1, len(line))


def render(svg: str, longest: int = 1400) -> bytes:
    """The drawing with all its colours, or with plain ones where the system cannot draw it."""
    try:
        return _whole(svg, longest)
    except Exception:
        return picture(*read(svg), longest)


def _whole(svg: str, longest: int) -> bytes:
    """The drawing as the system draws SVG, with gradients, transparency and text, on a white card so that it can be seen on dark pages too."""
    import Quartz
    from AppKit import NSCompositingOperationSourceOver, NSGraphicsContext, NSImage
    from Foundation import NSData, NSMutableData

    shapes, wide, high = read(svg)
    data = clean(svg).encode()
    image = NSImage.alloc().initWithData_(NSData.dataWithBytes_length_(data, len(data)))
    if image is None or not image.isValid():
        return picture(shapes, wide, high, longest)
    size = longest / max(wide, high)
    w, h = max(1, round(wide * size)), max(1, round(high * size))
    canvas = Quartz.CGBitmapContextCreate(None, w, h, 8, 0, Quartz.CGColorSpaceCreateDeviceRGB(), Quartz.kCGImageAlphaPremultipliedLast)
    Quartz.CGContextSetInterpolationQuality(canvas, Quartz.kCGInterpolationHigh)
    Quartz.CGContextAddPath(canvas, Quartz.CGPathCreateWithRoundedRect(((0, 0), (w, h)), 28, 28, None))
    Quartz.CGContextClip(canvas)
    Quartz.CGContextSetRGBFillColor(canvas, 1, 1, 1, 1)
    Quartz.CGContextFillRect(canvas, ((0, 0), (w, h)))
    before = NSGraphicsContext.currentContext()
    NSGraphicsContext.setCurrentContext_(NSGraphicsContext.graphicsContextWithCGContext_flipped_(canvas, False))
    image.drawInRect_fromRect_operation_fraction_(((0, 0), (w, h)), ((0, 0), (0, 0)), NSCompositingOperationSourceOver, 1.0)
    NSGraphicsContext.setCurrentContext_(before)
    out = NSMutableData.data()
    to = Quartz.CGImageDestinationCreateWithData(out, "public.png", 1, None)
    Quartz.CGImageDestinationAddImage(to, Quartz.CGBitmapContextCreateImage(canvas), None)
    if not Quartz.CGImageDestinationFinalize(to):
        raise ValueError("the picture could not be made")
    return bytes(out)


def picture(shapes: list[Shape], wide: float, high: float, longest: int = 900) -> bytes:
    """The same drawing as a PNG with its colours, for apps that take no pen."""
    import Quartz
    from Foundation import NSMutableData

    size = longest / max(wide, high)
    w, h = max(1, round(wide * size)), max(1, round(high * size))
    canvas = Quartz.CGBitmapContextCreate(None, w, h, 8, 0, Quartz.CGColorSpaceCreateDeviceRGB(), Quartz.kCGImageAlphaPremultipliedLast)
    Quartz.CGContextTranslateCTM(canvas, 0, h)
    Quartz.CGContextScaleCTM(canvas, size, -size)
    Quartz.CGContextSetLineCap(canvas, Quartz.kCGLineCapRound)
    Quartz.CGContextSetLineJoin(canvas, Quartz.kCGLineJoinRound)
    for s in shapes:
        for paint in ("fill", "stroke"):
            color = getattr(s, paint)
            if color is None:
                continue
            Quartz.CGContextBeginPath(canvas)
            for one in s.lines:
                Quartz.CGContextMoveToPoint(canvas, *one[0])
                for p in one[1:]:
                    Quartz.CGContextAddLineToPoint(canvas, *p)
                if one[0] == one[-1]:
                    Quartz.CGContextClosePath(canvas)
            if paint == "fill":
                Quartz.CGContextSetRGBFillColor(canvas, *color, 1)
                Quartz.CGContextFillPath(canvas)
            else:
                Quartz.CGContextSetRGBStrokeColor(canvas, *color, 1)
                Quartz.CGContextSetLineWidth(canvas, max(s.width, 0.5))
                Quartz.CGContextStrokePath(canvas)
    data = NSMutableData.data()
    to = Quartz.CGImageDestinationCreateWithData(data, "public.png", 1, None)
    Quartz.CGImageDestinationAddImage(to, Quartz.CGBitmapContextCreateImage(canvas), None)
    if not Quartz.CGImageDestinationFinalize(to):
        raise ValueError("the picture could not be made")
    return bytes(data)
