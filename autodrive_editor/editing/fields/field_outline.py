"""Outlines of the fields on a savegame's ground map (see field_ground).

A field is every field pixel connected over the pixel edges, so fields that touch are one. Its
outline is its outer edge as a closed polygon of map positions (the first point is not repeated),
clockwise as seen on the map. Islands inside the field are left out.
"""

import math
from itertools import pairwise

from autodrive_editor.editing.path_shapes import Point
from autodrive_editor.file_io.field_ground import FieldGround

# The outline leaves out bends of the pixel edge smaller than this, in pixels.
TOLERANCE = 1.0

# Walking along the pixel edges with the field on the right: the step of each heading (east,
# south, west, north) and the pixels ahead on the left and on the right.
STEPS = ((1, 0), (0, 1), (-1, 0), (0, -1))
AHEAD_LEFT = ((0, -1), (0, 0), (-1, 0), (-1, -1))
AHEAD_RIGHT = ((0, 0), (-1, 0), (-1, -1), (0, -1))
NORTH = 3

Pixel = tuple[int, int]


class FieldOutlines:
    """Finds the outline of the field at a position and remembers the ones found."""

    def __init__(self, ground: FieldGround, metres_per_pixel: float):
        self.ground = ground
        self.metres_per_pixel = metres_per_pixel
        # The outline by each field pixel with no field on its left.
        self._outlines: dict[Pixel, list[Point]] = {}

    def outline_at(self, x: float, z: float) -> list[Point] | None:
        """The outline of the field at the map position; None where there is no field."""

        half = self.ground.size / 2
        column = math.floor(x / self.metres_per_pixel + half)
        row = math.floor(z / self.metres_per_pixel + half)

        if not self.ground.is_field(column, row):
            return None

        left_pixels: list[Pixel] = []

        while True:
            while self.ground.is_field(column - 1, row):
                column -= 1

            if (column, row) in self._outlines:
                outline = self._outlines[column, row]
                break

            corners, lefts = self._walk_edge(column, row)
            left_pixels += lefts

            if signed_area(corners) > 0:
                outline = self._simplified(corners)
                break

            # The edge of an island: go on from its west side.
            west, south = min(corners)
            column, row = west - 1, south

        self._outlines.update(dict.fromkeys(left_pixels, outline))

        return outline

    def _walk_edge(self, column: int, row: int) -> tuple[list[Pixel], list[Pixel]]:
        """The edge that runs along the left side of the pixel: its corners, and the field pixels
        that have it on their left."""

        is_field = self.ground.is_field
        start = x, y, heading = column, row + 1, NORTH
        corners, left_pixels = [], []

        while True:
            if heading == NORTH:
                left_pixels.append((x, y - 1))

            x, y = x + STEPS[heading][0], y + STEPS[heading][1]
            left, right = AHEAD_LEFT[heading], AHEAD_RIGHT[heading]

            if not is_field(x + right[0], y + right[1]):
                corners.append((x, y))
                heading = (heading + 1) % 4
            elif is_field(x + left[0], y + left[1]):
                corners.append((x, y))
                heading = (heading - 1) % 4

            if (x, y, heading) == start:
                return corners, left_pixels

    def _simplified(self, corners: list[Pixel]) -> list[Point]:
        # The middles of the first and last pixel of each straight edge: they lie on the line that
        # a staircase of pixels stands for, and close to the corners of straight edges.
        points = []

        for (x0, y0), (x1, y1) in pairwise([*corners, corners[0]]):
            length = abs(x1 - x0) + abs(y1 - y0)
            dx, dy = (x1 - x0) / length / 2, (y1 - y0) / length / 2
            points.append((x0 + dx, y0 + dy))

            if length > 1:
                points.append((x1 - dx, y1 - dy))

        half, scale = self.ground.size / 2, self.metres_per_pixel

        return [
            ((x - half) * scale, (y - half) * scale) for x, y in straightened(points, TOLERANCE)
        ]


def straightened(polygon: list[Point], tolerance: float) -> list[Point]:
    """The closed polygon without the points closer than the tolerance to the line through the
    others (Douglas–Peucker)."""

    far = max(range(len(polygon)), key=lambda i: math.dist(polygon[0], polygon[i]))

    return [
        *_straightened_line(polygon[: far + 1], tolerance)[:-1],
        *_straightened_line([*polygon[far:], polygon[0]], tolerance)[:-1],
    ]


def signed_area(polygon: list[Point]) -> float:
    """Positive for a polygon that runs clockwise as seen on the map (z grows downwards)."""

    return sum(a[0] * b[1] - b[0] * a[1] for a, b in pairwise([*polygon, polygon[0]])) / 2


def _straightened_line(points: list[Point], tolerance: float) -> list[Point]:
    keep = {0, len(points) - 1}
    parts = [(0, len(points) - 1)]

    while parts:
        first, last = parts.pop()
        (ax, ay), (bx, by) = points[first], points[last]
        dx, dy = bx - ax, by - ay
        length = math.hypot(dx, dy)
        farthest, distance = first, tolerance

        for index in range(first + 1, last):
            px, py = points[index][0] - ax, points[index][1] - ay
            away = abs(px * dy - py * dx) / length if length else math.hypot(px, py)

            if away > distance:
                farthest, distance = index, away

        if farthest != first:
            keep.add(farthest)
            parts += [(first, farthest), (farthest, last)]

    return [points[index] for index in sorted(keep)]
