"""Junction template: where a yard road meets a public road.

One-way curves lead in from each road lane to the junction node and out from it to each lane;
the stem into the yard starts at the junction node. A stem of two one-way lanes has a meeting
point per lane instead, half the lane gap to each side of the stem's centre line. Each curve
leaves or joins its lane tangentially at the curve radius, so it works on straight and curved
roads, with two one-way lanes (as from the AI scan) or one two-way road. Where a curve is
blocked on the drivability map, other places along the lane are tried, then tighter radii down
to MIN_RADIUS, then the route finder; a curve that still does not fit is left out and listed.

Headings are in radians in the x-z plane; as z points south on the map, a rising heading is a
turn to the right.
"""

import math
from collections.abc import Callable
from dataclasses import dataclass, field
from itertools import pairwise

from autodrive_editor.editing.commands.add_route import AddRouteCommand, NewNodes
from autodrive_editor.editing.geometry import Point
from autodrive_editor.editing.junctions.junction_curves import (
    SNAP,
    BlockedCheck,
    Curve,
    RouteSearch,
    fitting_curve,
    lane_poses,
    missing_across_text,
    missing_text,
    straight_curve,
)
from autodrive_editor.editing.junctions.road_lanes import BOTH, CurveKind, RoadLane, foot_on_lane
from autodrive_editor.editing.path_shapes import spaced_points
from autodrive_editor.editing.routes.dubins import Pose
from autodrive_editor.editing.routes.route_finder import Vehicle
from autodrive_editor.file_io.navigation_costmap import NavigationCostmap
from autodrive_editor.i18n import tr
from autodrive_editor.model.autodrive_data import AutoDriveData
from autodrive_editor.model.connections import (
    CONNECTION_STATES,
    NO_CONNECTION,
    ConnectionType,
    read_connection_state,
)

# Nodes on a curve are at most this many degrees of turn apart.
NODE_TURN = math.radians(22.5)
# Curve points this close to the line behind the junction, on a piece this parallel to it, lie on
# it (curves from road ends 1 m apart reach it a few centimetres beside it), in metres / radians.
STEM_TOLERANCE = 0.1
STEM_PARALLEL = math.radians(2)
# Distance between the two lanes of a two-lane stem.
LANE_GAP = 5.5


@dataclass
class JunctionPlan:
    curves: list[Curve]
    # The curves that do not fit, as text for the user, and as straight lines between their ends.
    missing: list[str]
    gaps: list[tuple[Point, Point]] = field(default_factory=list)

    def paths(self) -> list[tuple[Point, ...]]:
        """Lines for the preview."""

        return [curve.points for curve in self.curves]


def stem_poses(junction: Pose, tip: Point, spacing: float) -> list[Pose]:
    """The stem's centre line from the junction to the tip: leaving along the junction's
    heading and bending in one arc to the tip. Poses at most `spacing` and NODE_TURN apart."""

    x, z, heading = junction
    ux, uz = math.cos(heading), math.sin(heading)
    # The tip along the heading and to its right (where a rising heading turns).
    along = (tip[0] - x) * ux + (tip[1] - z) * uz
    side = (tip[1] - z) * ux - (tip[0] - x) * uz
    length = math.hypot(along, side)

    if length < 1e-6:
        return [junction]

    angle = 2 * math.atan2(side, along)
    radius = math.inf

    if abs(side) > 1e-6 * length:
        radius = length * length / (2 * side)
        length = radius * angle

    count = math.ceil(max(length / spacing, abs(angle) / NODE_TURN))
    poses = []

    for step in range(count + 1):
        arc = length * step / count
        turn = 0.0 if math.isinf(radius) else arc / radius
        forward = arc if math.isinf(radius) else radius * math.sin(turn)
        right = 0.0 if math.isinf(radius) else radius * (1 - math.cos(turn))
        poses.append((x + forward * ux - right * uz, z + forward * uz + right * ux, heading + turn))

    poses[-1] = (*tip, poses[-1][2])

    return poses


def plan_junction(
    lanes: list[RoadLane],
    junction: Pose,
    kinds: tuple[CurveKind, ...],
    radius: float,
    costmap: NavigationCostmap | None,
    vehicle: Vehicle,
    marker_ids: frozenset[int] = frozenset(),
    find_route: RouteSearch | None = None,
    gap: float = 0.0,
    across: list[tuple[CurveKind, RoadLane]] = (),
) -> JunctionPlan:
    """The curves of each kind between each lane and the junction, whose heading points into
    the yard; with a lane `gap`, curves in meet at the in-lane and curves out at the out-lane of
    a two-lane stem. Curves avoid blocked cells (see FREE_RADIUS) and never end on a marker
    node. Straight lanes lead to and from the road `across` (see roads_across)."""

    reach = max((math.dist(junction[:2], lane.points[0]) for _, lane in across), default=0.0)
    checker = BlockedCheck(costmap, junction, radius, vehicle, reach)
    plan = JunctionPlan([], [])
    in_pose, out_pose = lane_poses(junction, gap) if gap > 0 else (junction, junction)
    poses = {CurveKind.IN: in_pose, CurveKind.OUT: out_pose}

    for kind in kinds:
        pose = poses[kind]

        for lane in lanes:
            curve = fitting_curve(lane, kind, pose, radius, checker, marker_ids, find_route)

            if curve is None:
                plan.missing.append(missing_text(lane, kind, pose))
                plan.gaps.append((pose[:2], foot_on_lane(lane, pose[:2])[:2]))
            else:
                plan.curves.append(curve)

    for kind, lane in across:
        curve = lane_across(plan, lane, kind, poses[kind], junction, radius, checker, find_route)

        if curve is not None:
            plan.curves.append(curve)

    return plan


def lane_across(
    plan, lane: RoadLane, kind: CurveKind, pose: Pose, junction: Pose, radius, checker, find_route
) -> Curve | None:
    """The straight lane between the stem lane at `pose` and a road across; if it does not fit,
    it is listed as missing in the plan."""

    curve = straight_curve(lane, kind, pose, radius, checker, find_route)

    if curve is None:
        plan.missing.append(missing_across_text(lane, kind, junction))
        plan.gaps.append((pose[:2], lane.points[0 if kind == CurveKind.OUT else -1]))

    return curve


def junction_command(
    autodrive_data: AutoDriveData,
    plan: JunctionPlan,
    junction: Pose,
    spacing: float,
    height_for_new_node: Callable[[AutoDriveData, float, float], float],
    junction_id: int | None = None,
    stem: list[Pose] = (),
    gap: float = 0.0,
    tip_id: int | None = None,
    kinds: tuple[CurveKind, ...] = BOTH,
) -> AddRouteCommand:
    """The edit that adds the curves: a new junction node unless `junction_id` is given, new
    nodes along each curve, and the lane connections split where a curve leaves or joins one.
    Curve ends on the same connection closer than SNAP share a node. Curves that end along the
    line behind the junction share its nodes from where they reach it; a piece used both in and
    out is two-way. A two-way stem follows the `stem` poses (see stem_poses) from the junction.
    With a lane `gap`, each lane of the stem gets its own meeting node and runs one-way beside
    the stem poses (`junction_id` is not used then). Both lanes, or the two-way stem, end at
    the node `tip_id` if given. With one of the `kinds` only, the stem is one-way, into the
    yard (IN) or out of it (OUT)."""

    new_nodes = NewNodes(autodrive_data, height_for_new_node)
    new_node = new_nodes.add
    regular = CONNECTION_STATES[ConnectionType.REGULAR]
    # New nodes on lane connections, per connection (source, target): (fraction, point, id).
    splits: dict[tuple[int, int], list[tuple[float, Point, int]]] = {}
    connections = []

    if gap > 0:
        for index, (kind, pose) in enumerate(zip(BOTH, lane_poses(junction, gap), strict=True)):
            meeting_id = new_node(pose[:2])
            curves = [curve for curve in plan.curves if curve.kind == kind]
            connections += _curve_connections(curves, pose, meeting_id, spacing, splits, new_node)
            stem_ids = stem_ids_to_tip(stem, index, gap, meeting_id, tip_id, new_node)

            if kind == CurveKind.OUT:
                stem_ids.reverse()

            connections += [(a, b, regular) for a, b in pairwise(stem_ids)]
    else:
        if junction_id is None:
            junction_id = new_node(junction[:2])

        connections += _curve_connections(
            plan.curves, junction, junction_id, spacing, splits, new_node
        )
        stem_ids = stem_ids_to_tip(stem, None, gap, junction_id, tip_id, new_node)

        if kinds == (CurveKind.OUT,):
            stem_ids.reverse()

        state = regular if len(kinds) == 1 else CONNECTION_STATES[ConnectionType.DUAL]
        connections += [(a, b, state) for a, b in pairwise(stem_ids)]

    for (source_id, target_id), points in splits.items():
        state = read_connection_state(autodrive_data, source_id, target_id)
        chain = [source_id, *(node_id for _, _, node_id in sorted(points)), target_id]
        connections.append((source_id, target_id, NO_CONNECTION))
        connections += [(a, b, state) for a, b in pairwise(chain)]

    return AddRouteCommand(tr("Junction"), autodrive_data, new_nodes.nodes, connections)


def stem_ids_to_tip(
    stem: list[Pose],
    lane_index: int | None,
    gap: float,
    meeting_id: int,
    tip_id: int | None,
    new_node: Callable[[Point], int],
) -> list[int]:
    """Node IDs along the stem (lane_index None) or one of its lanes (see lane_poses), from the
    meeting node to the tip, or to the node `tip_id` if given."""

    points = [
        pose[:2] if lane_index is None else lane_poses(pose, gap)[lane_index][:2]
        for pose in stem[1:]
    ]

    if tip_id is not None:
        return [meeting_id, *(new_node(point) for point in points[:-1]), tip_id]

    return [meeting_id, *(new_node(point) for point in points)]


def _curve_connections(
    curves: list[Curve],
    junction: Pose,
    junction_id: int,
    spacing: float,
    splits: dict,
    new_node: Callable[[Point], int],
) -> list:
    """Connections of the curves meeting at the junction node, with new nodes along them and on
    the line behind the junction (see junction_command)."""

    regular = CONNECTION_STATES[ConnectionType.REGULAR]
    # Per curve: its own points from the road to the stem line, and where it reaches the line.
    parts = [_stem_part(curve, junction) for curve in curves]
    stem = _stem_nodes(junction, parts, spacing, new_node, junction_id)
    connections = []

    for curve, (points, back) in zip(curves, parts, strict=True):
        road_id = _road_end_id(curve, splits, new_node)
        spaced = spaced_points(points, min(spacing, curve.radius * NODE_TURN))
        chain = [road_id, *(new_node(point) for point in spaced[1:-1]), stem[back]]

        if curve.kind == CurveKind.OUT:
            chain.reverse()

        connections += [(a, b, regular) for a, b in pairwise(chain)]

    return connections + _stem_connections(curves, parts, stem)


def _stem_part(curve: Curve, junction: Pose) -> tuple[list[Point], float]:
    """The curve's points from the road to where it reaches the line behind the junction (along
    its heading, towards the road), and the distance of that point from the junction, rounded
    to SNAP. Curves that do not end along that line reach it at the junction."""

    points = list(curve.points if curve.kind == CurveKind.IN else reversed(curve.points))
    x, z, heading = junction
    dx, dz = math.cos(heading), math.sin(heading)
    index = len(points) - 1

    while index > 0:
        px, pz = points[index - 1]
        back = (x - px) * dx + (z - pz) * dz
        qx, qz = points[index]
        length = math.hypot(qx - px, qz - pz)
        sideways = abs((qx - px) * dz - (qz - pz) * dx)

        if abs((px - x) * dz - (pz - z) * dx) > STEM_TOLERANCE or back < -1e-6:
            break
        # The last point was moved onto the junction, so the last piece is left out.
        parallel = index == len(points) - 1 or sideways <= length * math.sin(STEM_PARALLEL)

        if not parallel:
            break

        index -= 1

    back = SNAP * round(((x - points[index][0]) * dx + (z - points[index][1]) * dz) / SNAP)

    if back <= 0 or index == 0:
        return points, 0.0

    return [*points[:index], (x - back * dx, z - back * dz)], back


def _stem_nodes(
    junction: Pose,
    parts: list[tuple[list[Point], float]],
    spacing: float,
    new_node: Callable[[Point], int],
    junction_id: int,
) -> dict[float, int]:
    """Node IDs on the line behind the junction by distance from it: the junction, a node where
    each curve reaches the line, and nodes between them at most `spacing` apart."""

    x, z, heading = junction
    dx, dz = math.cos(heading), math.sin(heading)
    distances = sorted({back for _, back in parts} | {0.0})
    stem = {0.0: junction_id}

    for near, far in pairwise(distances):
        count = math.ceil((far - near) / spacing)

        for step in range(1, count + 1):
            back = far if step == count else near + (far - near) * step / count
            stem[back] = new_node((x - back * dx, z - back * dz))

    return stem


def _stem_connections(
    curves: list[Curve], parts: list[tuple[list[Point], float]], stem: dict[float, int]
) -> list:
    """Connections along the line behind the junction: towards it where curves in use them,
    away from it where curves out do, two-way where both do."""

    connections = []

    for near, far in pairwise(sorted(stem)):
        kinds = {curve.kind for curve, (_, back) in zip(curves, parts, strict=True) if back >= far}

        if kinds:
            source, target = (near, far) if kinds == {CurveKind.OUT} else (far, near)
            kind = ConnectionType.DUAL if len(kinds) == 2 else ConnectionType.REGULAR
            connections.append((stem[source], stem[target], CONNECTION_STATES[kind]))

    return connections


def _road_end_id(curve: Curve, splits: dict, new_node: Callable[[Point], int]) -> int:
    end = curve.road_end

    if end.node_id is not None:
        return end.node_id

    source_id, target_id = curve.lane.node_ids[end.index], curve.lane.node_ids[end.index + 1]
    key = (source_id, target_id)

    if key not in splits and (target_id, source_id) in splits:
        key = (target_id, source_id)

    points = splits.setdefault(key, [])

    for _, point, node_id in points:
        if math.dist(point, end.point) < SNAP:
            return node_id

    a, b = curve.lane.points[end.index], curve.lane.points[end.index + 1]

    if key != (source_id, target_id):
        a, b = b, a

    fraction = math.dist(a, end.point) / max(math.dist(a, b), 1e-9)
    node_id = new_node(end.point)
    points.append((fraction, end.point, node_id))

    return node_id
