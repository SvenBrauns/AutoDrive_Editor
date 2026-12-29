"""Geometry on map positions (x, z). Headings are in radians: 0 along x, rising towards z."""

import math
from itertools import pairwise

Point = tuple[float, float]


def normalized_angle(degrees: float) -> float:
    """The angle from 0 up to, but never, 360 degrees."""

    degrees = float(degrees) % 360.0

    return 0.0 if min(degrees, 360.0 - degrees) < 0.000001 else degrees


def heading_to(a: Point, b: Point) -> float:
    return math.atan2(b[1] - a[1], b[0] - a[0])


def lerp(a: Point, b: Point, share: float) -> Point:
    return a[0] + (b[0] - a[0]) * share, a[1] + (b[1] - a[1]) * share


def point_ahead(point, heading: float, distance: float) -> Point:
    return point[0] + distance * math.cos(heading), point[1] + distance * math.sin(heading)


def share_along(point: Point, a: Point, b: Point) -> float:
    """Where on the segment the point is nearest, from 0 at a to 1 at b."""

    dx, dz = b[0] - a[0], b[1] - a[1]
    squared = dx * dx + dz * dz

    if squared == 0:
        return 0.0

    return min(max(((point[0] - a[0]) * dx + (point[1] - a[1]) * dz) / squared, 0.0), 1.0)


def distance_to_segment(point: Point, a: Point, b: Point) -> float:
    return math.dist(point, lerp(a, b, share_along(point, a, b)))


def nearest_on_line(point: Point, line) -> tuple[float, int, float]:
    """The distance to the line, the index of its nearest segment and the share along that."""

    shares = [share_along(point, a, b) for a, b in pairwise(line)]

    return min(
        (math.dist(point, lerp(line[i], line[i + 1], share)), i, share)
        for i, share in enumerate(shares)
    )


def line_length(line) -> float:
    return sum(math.dist(a, b) for a, b in pairwise(line))


def walked_lengths(line) -> list[float]:
    """The length of the line up to each of its points."""

    walked = [0.0]

    for a, b in pairwise(line):
        walked.append(walked[-1] + math.dist(a, b))

    return walked


def crossings(origin: Point, heading: float, line) -> list[tuple[float, int, float]]:
    """Where the straight line through the origin crosses the line: the distance along the
    heading, the index of the segment crossed and the share along it."""

    dx, dz = math.cos(heading), math.sin(heading)
    found = []

    for index, ((ax, az), (bx, bz)) in enumerate(pairwise(line)):
        ex, ez = bx - ax, bz - az
        denominator = dx * ez - dz * ex

        if abs(denominator) < 1e-9:
            continue

        x, z = ax - origin[0], az - origin[1]
        share = (x * dz - z * dx) / denominator

        if 0 <= share <= 1:
            found.append(((x * ez - z * ex) / denominator, index, share))

    return found
