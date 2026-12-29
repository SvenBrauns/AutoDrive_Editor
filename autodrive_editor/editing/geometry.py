"""Small geometry helpers on map positions (x, z)."""

import math

Point = tuple[float, float]


def normalized_angle(degrees: float) -> float:
    """The angle from 0 up to, but never, 360 degrees."""

    degrees = float(degrees) % 360.0

    return 0.0 if min(degrees, 360.0 - degrees) < 0.000001 else degrees


def fraction_along(point: Point, a: Point, b: Point) -> float:
    """Where the foot of the point lies on the line from a (0) to b (1), kept between them."""

    dx, dz = b[0] - a[0], b[1] - a[1]
    length_squared = dx * dx + dz * dz

    if length_squared == 0:
        return 0.0

    along = ((point[0] - a[0]) * dx + (point[1] - a[1]) * dz) / length_squared

    return min(max(along, 0.0), 1.0)


def distance_to_segment(point: Point, a: Point, b: Point) -> float:
    t = fraction_along(point, a, b)

    return math.hypot(point[0] - (a[0] + t * (b[0] - a[0])), point[1] - (a[1] + t * (b[1] - a[1])))
