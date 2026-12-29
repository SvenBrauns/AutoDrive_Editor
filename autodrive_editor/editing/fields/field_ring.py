"""Rings along the edge of a field: its outline moved inwards or outwards, with rounded corners,
as the points of the new nodes."""

import math
from dataclasses import dataclass

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QPainterPath, QPainterPathStroker, QPolygonF

from autodrive_editor.editing.fields.field_outline import signed_area, straightened
from autodrive_editor.editing.path_shapes import Point
from autodrive_editor.editing.routes.route_nodes import recorded_points
from autodrive_editor.model.autodrive_data import SUBPRIO_FLAG

# Radius of the outer corners of a ring, in metres. Parts of a field too narrow for it get no ring.
CORNER_RADIUS = 6.0
# Any ring goes around a circle of that radius; smaller areas are leftovers of Qt's path cutting.
SMALLEST_RING = 100.0
# Nodes closer than this to the one before are left out, on bends around a corner of the field
# edge that pokes into the ring.
SMALLEST_GAP = 1.0
# Qt turns curves into lines at a fixed error; worked on enlarged by this they come out finer.
SCALE = 16.0
# The area between the two moves is thinned out to this, in metres: on all the points of its
# curves the second move takes a hundred times longer.
THINNING = 0.05


@dataclass(frozen=True)
class FieldRingOptions:
    """Settings of the Field ring task. A negative offset lies inside the field, a positive one
    outside."""

    offset: float = -1.7
    clockwise: bool = False
    spacing: float = 12.0
    flag: int = SUBPRIO_FLAG


def field_rings(outline: list[Point], options: FieldRingOptions) -> list[list[Point]]:
    """The rings along the outline, each in driving order with the first point not repeated.
    Usually one; several where the field is too narrow in between, none where it is too small."""

    # Further in by the radius and out again: this rounds the corners.
    inner = [
        straightened(polygon, THINNING)
        for polygon in _moved([outline], options.offset - CORNER_RADIUS)
        if abs(signed_area(polygon)) > 1.0
    ]
    areas = [
        polygon
        for polygon in _moved(inner, CORNER_RADIUS)
        if abs(signed_area(polygon)) > SMALLEST_RING
    ]

    # Outside the field the ring can close around a gap; only its outer side is driven.
    return [
        _nodes(area, options)
        for area in areas
        if not any(other is not area and _contains(other, area[0]) for other in areas)
    ]


def _moved(polygons: list[list[Point]], distance: float) -> list[list[Point]]:
    """The areas of the polygons, grown by the distance or shrunk by a negative one."""

    path = QPainterPath()

    for polygon in polygons:
        path.addPolygon(_scaled(polygon))
        path.closeSubpath()

    if distance != 0:
        stroker = QPainterPathStroker()
        stroker.setWidth(2 * abs(distance) * SCALE)
        stroker.setJoinStyle(Qt.RoundJoin)
        edge = stroker.createStroke(path)
        edge.setFillRule(Qt.WindingFill)
        path = path.united(edge) if distance > 0 else path.subtracted(edge)

    # The last point of a subpath repeats its first.
    return [
        [(point.x() / SCALE, point.y() / SCALE) for point in polygon][:-1]
        for polygon in path.toSubpathPolygons()
    ]


def _scaled(polygon: list[Point]) -> QPolygonF:
    return QPolygonF([QPointF(x * SCALE, z * SCALE) for x, z in polygon])


def _contains(polygon: list[Point], point: Point) -> bool:
    x, z = point

    return _scaled(polygon).containsPoint(QPointF(x * SCALE, z * SCALE), Qt.OddEvenFill)


def _nodes(points: list[Point], options: FieldRingOptions) -> list[Point]:
    if (signed_area(points) > 0) != options.clockwise:
        points = points[::-1]

    # Start in the middle of the longest straight, so that no corner is cut where the ring closes.
    start = max(range(len(points)), key=lambda i: math.dist(points[i - 1], points[i]))
    (x0, z0), (x1, z1) = points[start - 1], points[start]
    middle = (x0 + x1) / 2, (z0 + z1) / 2

    recorded = recorded_points([middle, *points[start:], *points[:start], middle], options.spacing)
    nodes = recorded[:1]

    for point in recorded[1:-1]:
        if min(math.dist(point, nodes[-1]), math.dist(point, middle)) >= SMALLEST_GAP:
            nodes.append(point)

    return nodes
