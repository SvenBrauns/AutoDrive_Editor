"""Measures of closed lines given as lists of points."""


def area(outline) -> float:
    """Positive for a line running clockwise on the map."""

    following = outline[1:] + outline[:1]
    return sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(outline, following, strict=True)) / 2


def bounds(outline):
    xs, zs = zip(*outline, strict=True)
    return min(xs), min(zs), max(xs), max(zs)
