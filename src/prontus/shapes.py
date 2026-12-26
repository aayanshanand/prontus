# ruff: noqa: E501 (one shape per line)
"""The logo and every shape it can turn into. Two parts: the arrow is the hand that does things, the dot is the voice.

All shapes sit in a square of 48 by 48 with y going up, and have eight corners in the same order, so that any of them can turn into
any other. They are drawn with a round line of ROUND in their own colour, which rounds the corners. The window draws the same ones.
"""

from __future__ import annotations

SIDE, ROUND = 48.0, 5.0
Point = tuple[float, float]

LIGHT, DEEP, WARM = (0.184, 0.878, 0.745), (0.039, 0.518, 0.533), (1.0, 0.651, 0.169)  # the two sides of the fold, and the voice


def _half(a: Point, b: Point) -> Point:
    return (a[0] + b[0]) / 2, (a[1] + b[1]) / 2


def _mirror(p: Point) -> Point:
    """The same point on the other side of the fold, which runs from the tip down to the right."""
    return SIDE - p[1], SIDE - p[0]


def _kite(tip: Point, left: Point, tail: Point) -> tuple[Point, ...]:
    right = _mirror(left)
    return tip, _half(tip, left), left, _half(left, tail), tail, _half(tail, right), right, _half(right, tip)


TIP: Point = (7.5, 40.5)
SHAPES: dict[str, tuple[Point, ...]] = {
    "arrow": _kite(TIP, (16.2, 11.5), (22.3, 25.7)),
    "needle": _kite((8.5, 39.5), (18.2, 18.2), (39.5, 8.5)),                                                          # of a compass
    "tick": ((9, 26), (6.5, 22.5), (18, 10.5), (29.5, 23), (41, 35.5), (37.5, 38), (27, 27.5), (17.5, 18)),
    "stem": ((17.5, 42.5), (19, 32), (21, 22), (24, 21.5), (27, 22), (29, 32), (30.5, 42.5), (24, 42.5)),               # over its dot it is a "!"
    "square": ((13, 35), (13, 24), (13, 13), (24, 13), (35, 13), (35, 24), (35, 35), (24, 35)),
    "caret": ((23.2, 41), (23.2, 24), (23.2, 7), (24, 7), (24.8, 7), (24.8, 24), (24.8, 41), (24, 41)),
    "wheel": ((20.5, 33), (20.5, 24), (20.5, 15), (24, 13), (27.5, 15), (27.5, 24), (27.5, 33), (24, 35)),
}
# Where the dot is, and how large, for each shape: x, y, radius.
DOTS: dict[str, tuple[float, float, float]] = {
    "arrow": (35.2, 12.8, 5.6), "needle": (24, 24, 3.4), "tick": (35.2, 12.8, 0), "stem": (24, 9.2, 5.4), "square": (24, 24, 0),
}


def for_window() -> dict:
    """The same shapes for the page in the window."""
    def web(c: tuple[float, float, float]) -> str:
        return "#" + "".join(f"{round(v * 255):02x}" for v in c)

    return {"shapes": SHAPES, "dots": DOTS, "round": ROUND, "light": web(LIGHT), "deep": web(DEEP), "warm": web(WARM)}
