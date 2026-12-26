"""Drawings over the screen, for explaining: as a person would make them with a marker, not as a machine would.

Each shape is one or more lines, given as points. The lines are a little uneven, always in the same way for the same place, so a drawing
does not jump when it is made again. Points count from the bottom left, as macOS does.
"""

from __future__ import annotations

import math
import random

Point = tuple[float, float]
SHAPES = ("arrow", "line", "box", "oval", "underline", "cross", "check", "spotlight", "note")
ROOM = 8.0


def _uneven(points: list[Point], much: float, rng: random.Random) -> list[Point]:
    return [(x + rng.uniform(-much, much), y + rng.uniform(-much, much)) for x, y in points]


def _bow(a: Point, b: Point, bend: float, steps: int = 14) -> list[Point]:
    """From a to b with a slight curve, because no hand draws straight."""
    dx, dy = b[0] - a[0], b[1] - a[1]
    long = math.hypot(dx, dy) or 1.0
    middle = ((a[0] + b[0]) / 2 - dy / long * bend, (a[1] + b[1]) / 2 + dx / long * bend)
    out = []
    for n in range(steps + 1):
        t = n / steps
        out.append(tuple((1 - t) ** 2 * p + 2 * t * (1 - t) * m + t * t * q for p, m, q in zip(a, middle, b, strict=True)))
    return out


def _tips(box: tuple[float, float, float, float], to: tuple[float, float, float, float] | None) -> tuple[Point, Point]:
    """Where an arrow begins and ends: from one place to another, or from open space onto the one."""
    x, y, w, h = box
    middle = (x + w / 2, y + h / 2)
    if to is None:
        away = 1 if middle[0] < 500 else -1
        return (middle[0] + away * (w / 2 + 130), middle[1] - h / 2 - 70), (middle[0] + away * (w / 2 + ROOM), middle[1] - h / 4)
    tx, ty, tw, th = to
    goal = (tx + tw / 2, ty + th / 2)

    def edge(at: Point, wide: float, high: float, towards: Point) -> Point:
        dx, dy = towards[0] - at[0], towards[1] - at[1]
        long = math.hypot(dx, dy) or 1.0
        reach = min((wide / 2 + ROOM) / max(abs(dx) / long, 1e-6), (high / 2 + ROOM) / max(abs(dy) / long, 1e-6), long / 2.2)
        return at[0] + dx / long * reach, at[1] + dy / long * reach

    return edge(middle, w, h, goal), edge(goal, tw, th, middle)


def lines(shape: str, box: tuple[float, float, float, float], to: tuple[float, float, float, float] | None = None) -> list[list[Point]]:
    """The lines of one drawing around `box` (x, y, width, height), or from it to `to`."""
    x, y, w, h = box
    rng = random.Random(f"{shape}{round(x)}{round(y)}")
    a, b, c, d = x - ROOM, y - ROOM, x + w + ROOM, y + h + ROOM
    if shape in {"arrow", "line"}:
        start, end = _tips(box, to)
        long = math.hypot(end[0] - start[0], end[1] - start[1])
        shaft = _bow(start, end, min(long * 0.12, 46) * (1 if start[0] < end[0] else -1))
        if shape == "line":
            return [shaft]
        back = math.atan2(shaft[-3][1] - end[1], shaft[-3][0] - end[0])
        size = max(10.0, min(20.0, long * 0.16))
        wings = [(end[0] + size * math.cos(back + s), end[1] + size * math.sin(back + s)) for s in (0.52, -0.52)]
        return [shaft, [wings[0], end, wings[1]]]
    if shape == "oval":
        # Once round and a little further, as a marker does.
        rx, ry, turn = (c - a) / 2 * 1.08, (d - b) / 2 * 1.18, 2 * math.pi * 1.07
        cx, cy = (a + c) / 2, (b + d) / 2
        return [[(cx + rx * (1 + 0.035 * n / 40) * math.cos(2.2 + turn * n / 40), cy + ry * (1 + 0.05 * n / 40) * math.sin(2.2 + turn * n / 40)) for n in range(41)]]
    if shape == "underline":
        return [_bow((a, b), (c, b + rng.uniform(-2, 2)), -3)]
    if shape == "cross":
        return [_bow((a, d), (c, b), 5), _bow((c, d), (a, b), -5)]
    if shape == "check":
        size = max(14.0, min(h, 34.0))
        return [[(c + 4, y + h / 2), (c + 4 + size * 0.35, y + h / 2 - size * 0.4), (c + 4 + size, y + h / 2 + size * 0.55)]]
    corners = _uneven([(a, d), (c, d), (c, b), (a, b)], 1.6, rng)
    return [[p for n in range(4) for p in _bow(corners[n], corners[(n + 1) % 4], 1.5, 6)]]


def length(points: list[Point]) -> float:
    return sum(math.hypot(q[0] - p[0], q[1] - p[1]) for p, q in zip(points, points[1:], strict=False))
