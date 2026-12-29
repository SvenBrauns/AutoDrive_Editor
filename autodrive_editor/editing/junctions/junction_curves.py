"""The curves between road lanes and a junction: turn curves and straight lanes across the road."""

import math
from collections.abc import Callable, Iterator
from dataclasses import dataclass

from autodrive_editor.editing.geometry import (
    Point,
    crossings,
    heading_to,
    lerp,
    nearest_on_line,
    walked_lengths,
)
from autodrive_editor.editing.junctions.road_lanes import (
    ALONG_ROAD,
    OPPOSITE_LANE,
    CurveKind,
    RoadLane,
)
from autodrive_editor.editing.routes.dubins import DubinsPath, Pose, gentle_path
from autodrive_editor.editing.routes.route_finder import Route, RouteRequest, Vehicle
from autodrive_editor.editing.routes.route_ground import Grid
from autodrive_editor.file_io.navigation_costmap import NavigationCostmap
from autodrive_editor.i18n import tr

# Builds a curve that does not fit as drawn, see RouteFinder.find.
RouteSearch = Callable[[RouteRequest], Route | None]

# Curves tighten in RADIUS_STEP steps down to MIN_RADIUS where the curve radius does not fit.
MIN_RADIUS = 4.0
RADIUS_STEP = 1.0
# Places where a curve leaves or joins its lane are tried every LEAVE_STEP metres up to
# ALONG_ROAD from the junction.
LEAVE_STEP = 1.0
# An existing lane node this close to such a place is used instead of a new one.
SNAP = 1.0
# Around the junction node and the curve's road end, blocked cells do not count: the junction
# may lie under a roof, and roads run close to fences.
FREE_RADIUS = 3.0
# Curves leave and join a road lane with this kink at the road node, like hand-made forks.
FORK_KINK = math.radians(20)
# Points checked along a curve, in metres.
SAMPLE = 0.5
# Straight lanes across try these multiples of the curve radius, the gentlest first.
ACROSS_RADII = (8, 4, 2, 1)


@dataclass(frozen=True)
class RoadEnd:
    """Where a curve leaves or joins its lane: an existing node, or a point on the connection
    from lane node `index` to the next one."""

    point: Point
    node_id: int | None = None
    index: int | None = None


@dataclass(frozen=True)
class Curve:
    kind: CurveKind
    lane: RoadLane
    road_end: RoadEnd
    # From the road end to the junction (IN) or from the junction to the road end (OUT).
    points: tuple[Point, ...]
    radius: float
    # Built by the route finder, not as a Dubins path.
    searched: bool = False
    # A straight lane across the road (see roads_across), not a turn curve.
    across: bool = False


def lane_poses(junction: Pose, gap: float) -> tuple[Pose, Pose]:
    """The meeting points of a two-lane stem: the in-lane half the gap to the right of the way
    into the yard, the out-lane half the gap to the left."""

    x, z, heading = junction
    right_x, right_z = -math.sin(heading) * gap / 2, math.cos(heading) * gap / 2

    return (x + right_x, z + right_z, heading), (x - right_x, z - right_z, heading)


def junction_distance(
    lanes: list[RoadLane], foot: Point, heading: float, radius: float, gap: float = 0.0
) -> float:
    """How far from `foot` along the heading the curves of a junction meet: far enough past each
    lane the line crosses that both the curve in from it and the one out to it fit as an arc of
    the radius, turning the angle φ between lane and stem or its supplement: r (1 + |cos φ|)
    / sin φ past the lane, one radius where the stem leaves the road square. With a lane `gap`,
    far enough for both lanes of the stem (see lane_poses)."""

    if gap > 0:
        return max(
            junction_distance(lanes, pose[:2], heading, radius)
            for pose in lane_poses((*foot, heading), gap)
        )

    distance = radius

    for lane in lanes:
        for along, index, _ in crossings(foot, heading, lane.points):
            angle = heading_to(*lane.points[index : index + 2]) - heading
            past = radius * (1 + abs(math.cos(angle))) / abs(math.sin(angle))
            distance = max(distance, along + past)

    return distance


def tighter_radii(radius: float) -> Iterator[float]:
    """The radius and smaller ones down to MIN_RADIUS."""

    while radius >= MIN_RADIUS - 1e-9:
        yield radius
        radius -= RADIUS_STEP


def fitting_curve(
    lane: RoadLane,
    kind: CurveKind,
    junction: Pose,
    radius: float,
    checker: "BlockedCheck",
    marker_ids: frozenset[int],
    find_route: RouteSearch | None,
) -> Curve | None:
    """The shortest clear Dubins curve between the lane and the junction, at the largest radius
    from `radius` down to MIN_RADIUS that has one; else one built by the route finder from the
    place where the shortest curve would leave or join the lane."""

    places = [
        (end, kinked(kind, end.point, heading, junction[:2]))
        for end, heading in _places(lane, junction, marker_ids)
    ]
    shortest = None

    for current in tighter_radii(radius):
        paths = [
            (path.length, number, path)
            for number, (end, heading) in enumerate(places)
            if (path := gentle_path(*_ends(kind, end, heading, junction), current)) is not None
        ]

        if current == radius and paths:
            shortest = min(paths)[1]

        for _, number, path in sorted(paths):
            curve = _clear_curve(lane, kind, places[number][0], path, junction, checker)

            if curve is not None:
                return curve

    if shortest is None or find_route is None:
        return None

    return _searched_curve(lane, kind, *places[shortest], junction, radius, find_route)


def straight_curve(
    lane: RoadLane,
    kind: CurveKind,
    pose: Pose,
    radius: float,
    checker: "BlockedCheck",
    find_route: RouteSearch | None,
) -> Curve | None:
    """The straight lane between the stem lane at `pose` and the end of a road across: the
    gentlest clear Dubins path of the ACROSS_RADII, else one from the route finder."""

    index = 0 if kind == CurveKind.OUT else -1
    end = RoadEnd(lane.points[index], node_id=lane.node_ids[index])
    heading = heading_to(*lane.points)
    kinked_heading = kinked(kind, end.point, heading, pose[:2])

    for factor in ACROSS_RADII:
        path = gentle_path(*_ends(kind, end, kinked_heading, pose), radius * factor)
        curve = path and _clear_curve(lane, kind, end, path, pose, checker, across=True)

        if curve is not None:
            return curve

    if find_route is None:
        return None

    return _searched_curve(lane, kind, end, heading, pose, radius, find_route, across=True)


def _ends(kind: CurveKind, end: RoadEnd, heading: float, junction: Pose) -> tuple[Pose, Pose]:
    """Where a curve between the road end and the junction starts and where it leads."""

    on_road = (*end.point, heading)

    if kind == CurveKind.IN:
        return on_road, junction

    return (*junction[:2], junction[2] + math.pi), on_road


def _clear_curve(
    lane: RoadLane,
    kind: CurveKind,
    end: RoadEnd,
    path: DubinsPath,
    junction: Pose,
    checker: "BlockedCheck",
    across: bool = False,
) -> Curve | None:
    points = [pose[:2] for pose in path.sample(SAMPLE)]

    if not checker.is_clear(points, (junction[:2], end.point)):
        return None

    first, last = (pose[:2] for pose in _ends(kind, end, 0.0, junction))

    return Curve(kind, lane, end, (first, *points[1:-1], last), path.radius, across=across)


def _searched_curve(
    lane: RoadLane,
    kind: CurveKind,
    end: RoadEnd,
    heading: float,
    junction: Pose,
    radius: float,
    find_route: RouteSearch,
    across: bool = False,
) -> Curve | None:
    start, goal = _ends(kind, end, heading, junction)
    route = find_route(
        RouteRequest((start[:2], goal[:2]), (start[2],), (goal[2],), turning_radius=radius)
    )

    if route is None or not route.is_clear:
        return None

    return Curve(kind, lane, end, tuple(route.points), radius, searched=True, across=across)


def _places(
    lane: RoadLane, junction: Pose, marker_ids: frozenset[int]
) -> list[tuple[RoadEnd, float]]:
    """Places along the lane within ALONG_ROAD of the junction's foot, every LEAVE_STEP metres,
    each with the lane heading there. A place within SNAP of a lane node becomes that node,
    unless it carries a marker or starts or ends the lane part."""

    lengths = walked_lengths(lane.points)
    _, nearest, share = nearest_on_line(junction[:2], lane.points)
    foot = lengths[nearest] + share * (lengths[nearest + 1] - lengths[nearest])
    places = []
    seen_nodes = set()
    count = math.floor(ALONG_ROAD / LEAVE_STEP)

    for step in range(-count, count + 1):
        along = foot + step * LEAVE_STEP

        if not 0 < along < lengths[-1]:
            continue

        index = max(i for i in range(len(lengths) - 1) if lengths[i] <= along)
        snapped = None

        for node_index in (index, index + 1):
            node_id = lane.node_ids[node_index]

            if (
                0 < node_index < len(lane.node_ids) - 1
                and abs(lengths[node_index] - along) < SNAP
                and node_id not in marker_ids
            ):
                snapped = node_index

        if snapped is not None:
            if snapped in seen_nodes:
                continue

            seen_nodes.add(snapped)
            point = lane.points[snapped]
            before = heading_to(lane.points[snapped - 1], point)
            after = heading_to(point, lane.points[snapped + 1])
            heading = before + math.remainder(after - before, math.tau) / 2
            places.append((RoadEnd(point, node_id=lane.node_ids[snapped]), heading))
            continue

        a, b = lane.points[index], lane.points[index + 1]
        fraction = (along - lengths[index]) / max(lengths[index + 1] - lengths[index], 1e-9)
        places.append((RoadEnd(lerp(a, b, fraction), index=index), heading_to(a, b)))

    return places


def kinked(kind: CurveKind, point: Point, lane_heading: float, toward: Point) -> float:
    """The heading of a curve where it leaves (IN) or joins (OUT) a lane at the point: the lane
    heading turned by FORK_KINK to the side where `toward` lies."""

    dx, dz = math.cos(lane_heading), math.sin(lane_heading)
    cross = dx * (toward[1] - point[1]) - dz * (toward[0] - point[0])
    side = math.copysign(1.0, cross) if abs(cross) > 1e-9 else 0.0

    return lane_heading + side * FORK_KINK * (1 if kind == CurveKind.IN else -1)


def missing_text(lane: RoadLane, kind: CurveKind, junction: Pose) -> str:
    """E.g. "No left turn in from the north"."""

    lane_heading = heading_to(lane.points[0], lane.points[-1])

    if kind == CurveKind.IN:
        turn = math.remainder(junction[2] - lane_heading, math.tau)
        direction = compass(lane_heading + math.pi)
        text = (
            tr("No right turn in from the {direction}")
            if turn > 0
            else tr("No left turn in from the {direction}")
        )
    else:
        turn = math.remainder(lane_heading - junction[2] - math.pi, math.tau)
        direction = compass(lane_heading)
        text = (
            tr("No right turn out to the {direction}")
            if turn > 0
            else tr("No left turn out to the {direction}")
        )

    return text.format(direction=direction)


def missing_across_text(lane: RoadLane, kind: CurveKind, junction: Pose) -> str:
    """E.g. "No straight on to the north"."""

    point = lane.points[0 if kind == CurveKind.OUT else -1]
    direction = compass(heading_to(junction[:2], point))

    if kind == CurveKind.OUT:
        return tr("No straight on to the {direction}").format(direction=direction)

    return tr("No straight on from the {direction}").format(direction=direction)


def compass(heading: float) -> str:
    """The compass direction of the heading on the map (x east, z south)."""

    names = (tr("east"), tr("south"), tr("west"), tr("north"))

    return names[round(heading / (math.pi / 2)) % 4]


class BlockedCheck:
    """Whether curve points stay off blocked cells and their safety distance."""

    def __init__(
        self,
        costmap: NavigationCostmap | None,
        junction: Pose,
        radius: float,
        vehicle: Vehicle,
        reach: float = 0.0,
    ):
        """Covers the curves around the junction and points up to `reach` from it."""

        self.junction = junction[:2]
        self.grid = None

        if costmap is None:
            return

        margin = max(ALONG_ROAD + 3 * radius + OPPOSITE_LANE, reach + 3 * radius)
        self.grid = Grid(costmap, [self.junction], margin, vehicle.width / 2 + vehicle.margin)

    def is_clear(self, points: list[Point], free_points: tuple[Point, ...]) -> bool:
        """Whether the points stay clear, apart from those within FREE_RADIUS of the free points
        (the curve's meeting point and road end)."""

        if self.grid is None:
            return True

        for point in points:
            if any(math.dist(point, free) <= FREE_RADIUS for free in free_points):
                continue

            index = self.grid.index(*point)

            if index is None or self.grid.blocked[index]:
                return False

        return True
