"""The road lanes around a junction and the roads on its far side."""

import math
from dataclasses import dataclass
from enum import Enum

from autodrive_editor.editing.geometry import (
    Point,
    distance_to_segment,
    heading_to,
    lerp,
    nearest_on_line,
)
from autodrive_editor.editing.routes.dubins import Pose
from autodrive_editor.model.autodrive_data import AutoDriveData
from autodrive_editor.model.connections import is_reverse_connection

# Places where a curve leaves or joins its lane are tried every LEAVE_STEP metres up to
# ALONG_ROAD from the junction, and lanes are followed that far plus the room for a curve.
ALONG_ROAD = 25.0
# Room for a curve beyond that.
CURVE_ROOM = 36.0
# The lane in the other direction of a two-lane road lies this close.
OPPOSITE_LANE = 12.0
# A road across the junction starts or ends at most this far from the junction's foot ...
ACROSS = 80.0
# ... and at most this far to the side of the stem's line, on the far side of the road.
ACROSS_SIDEWAYS = 10.0


class CurveKind(Enum):
    IN = "in"
    OUT = "out"


BOTH = (CurveKind.IN, CurveKind.OUT)


class Stem(Enum):
    """The stem into the yard: matching the road, one two-way road, two one-way lanes, or one
    one-way lane into or out of the yard (curves of that kind only)."""

    AUTO = "auto"
    TWO_WAY = "two_way"
    TWO_LANES = "two_lanes"
    IN_ONLY = "in_only"
    OUT_ONLY = "out_only"

    @property
    def kinds(self) -> tuple[CurveKind, ...]:
        return {Stem.IN_ONLY: (CurveKind.IN,), Stem.OUT_ONLY: (CurveKind.OUT,)}.get(self, BOTH)


@dataclass(frozen=True)
class RoadLane:
    """Part of a road lane near the junction: its node IDs and positions in driving order."""

    node_ids: tuple[int, ...]
    points: tuple[Point, ...]


def road_lanes(autodrive_data: AutoDriveData, source_id: int, target_id: int) -> list[RoadLane]:
    """The lanes of the road with the connection: a two-way road gives its lane each way, a
    one-way lane gives itself and the nearest lane the other way within OPPOSITE_LANE, if any."""

    nodes = autodrive_data.nodes
    source, target = nodes[source_id], nodes[target_id]
    lane = _follow(autodrive_data, source_id, target_id)

    if source_id in target.outgoing:
        return [lane, _reversed(lane)]

    foot = ((source.x + target.x) / 2, (source.z + target.z) / 2)
    heading = math.atan2(target.z - source.z, target.x - source.x)
    best = None

    for node in nodes.values():
        if math.hypot(node.x - foot[0], node.z - foot[1]) > OPPOSITE_LANE + 20:
            continue

        for other_id in node.outgoing:
            other = nodes.get(other_id)

            if other is None or {node.node_id, other_id} & set(lane.node_ids):
                continue

            if is_reverse_connection(node, other):
                continue

            other_heading = math.atan2(other.z - node.z, other.x - node.x)

            if math.cos(other_heading - heading) > -0.7:
                continue

            distance = distance_to_segment(foot, (node.x, node.z), (other.x, other.z))

            if distance <= OPPOSITE_LANE and (best is None or distance < best[0]):
                best = (distance, node.node_id, other_id)

    if best is None:
        return [lane]

    return [lane, _follow(autodrive_data, best[1], best[2])]


def uses_two_lanes(stem: Stem, lanes: list[RoadLane]) -> bool:
    """Whether the stem is two one-way lanes. Auto gives two lanes on a road of two one-way
    lanes, a two-way stem on a two-way road or a single one-way lane."""

    if stem == Stem.AUTO:
        return len(lanes) == 2 and lanes[1].node_ids != lanes[0].node_ids[::-1]

    return stem == Stem.TWO_LANES


def is_on_two_way_road(autodrive_data: AutoDriveData, node_id: int) -> bool:
    """Whether the node has a two-way connection."""

    node = autodrive_data.nodes[node_id]

    return bool(node.outgoing & node.incoming)


def foot_on_lane(lane: RoadLane, point: Point) -> Pose:
    """The lane point closest to `point`, with the lane heading there."""

    _, index, share = nearest_on_line(point, lane.points)
    a, b = lane.points[index : index + 2]

    return (*lerp(a, b, share), heading_to(a, b))


def roads_across(
    autodrive_data: AutoDriveData, lanes: list[RoadLane], foot: Point, heading: float
) -> list[tuple[CurveKind, RoadLane]]:
    """The road on the far side, opposite a stem leaving `foot` along the heading: where turn
    curves from the road lanes meet (OUT: the lane from that node on) and where turn curves to
    them split (IN: the lane up to that node). Each lies within ACROSS of the foot and
    ACROSS_SIDEWAYS of the line opposite the stem, and needs at least two curves."""

    nodes = autodrive_data.nodes
    on_road = {node_id for lane in lanes for node_id in lane.node_ids}
    ends = {CurveKind.OUT: {}, CurveKind.IN: {}}

    for road_id in on_road:
        node = nodes[road_id]

        for kind, firsts in ((CurveKind.OUT, node.outgoing), (CurveKind.IN, node.incoming)):
            for first_id in firsts - on_road:
                end = _branch_end(nodes, road_id, first_id, kind == CurveKind.OUT, on_road)

                if end is not None:
                    ends[kind].setdefault(end[0], set()).add(end[1])

    result = []

    for kind, found in ends.items():
        best = None

        for end_id, lasts in found.items():
            node = nodes[end_id]
            dx, dz = node.x - foot[0], node.z - foot[1]
            distance = math.hypot(dx, dz)

            if len(lasts) < 2 or not 0 < distance <= ACROSS:
                continue

            opposite = -(dx * math.cos(heading) + dz * math.sin(heading))
            sideways = abs(dx * math.sin(heading) - dz * math.cos(heading))
            onward = (node.outgoing if kind == CurveKind.OUT else node.incoming) - lasts

            if opposite <= 0 or sideways > ACROSS_SIDEWAYS or not onward:
                continue

            if best is None or distance < best[0]:
                best = (distance, end_id, min(onward))

        if best is not None:
            _, end_id, onward_id = best
            node_ids = (end_id, onward_id) if kind == CurveKind.OUT else (onward_id, end_id)
            points = tuple((nodes[i].x, nodes[i].z) for i in node_ids)
            result.append((kind, RoadLane(node_ids, points)))

    return result


def _branch_end(
    nodes: dict, road_id: int, first_id: int, forward: bool, on_road: set[int]
) -> tuple[int, int] | None:
    """Follows a branch from a road node (along its connections if `forward`, against them
    otherwise) to the first node where it meets or splits from others: that node and the one
    before it. None if the branch returns to the road, ends, or leads beyond 2 * ACROSS."""

    start = nodes[road_id]
    previous_id, current_id = road_id, first_id

    while current_id not in on_road:
        current = nodes.get(current_id)

        if current is None or math.hypot(current.x - start.x, current.z - start.z) > 2 * ACROSS:
            return None

        if len(current.outgoing | current.incoming) >= 3:
            return current_id, previous_id

        onward = (current.outgoing if forward else current.incoming) - {previous_id}

        if len(onward) != 1:
            return None

        previous_id, current_id = current_id, next(iter(onward))

    return None


def _follow(autodrive_data: AutoDriveData, source_id: int, target_id: int) -> RoadLane:
    """The lane through the connection, followed both ways while it goes on about straight,
    until ALONG_ROAD plus CURVE_ROOM beyond the connection."""

    nodes = autodrive_data.nodes
    reach = ALONG_ROAD + CURVE_ROOM
    ahead = _walk(nodes, source_id, target_id, reach, forward=True)
    behind = _walk(nodes, target_id, source_id, reach, forward=False)
    node_ids = [*reversed(behind), source_id, target_id, *ahead]

    return RoadLane(tuple(node_ids), tuple((nodes[i].x, nodes[i].z) for i in node_ids))


def _walk(nodes: dict, previous_id: int, current_id: int, reach: float, forward: bool) -> list[int]:
    """Node IDs after `current_id` going on from `previous_id` along driving connections (forward)
    or against them, the straightest way at forks, until `reach` metres."""

    walked = 0.0
    result = []
    seen = {previous_id, current_id}

    while walked < reach:
        previous, current = nodes[previous_id], nodes[current_id]
        heading = math.atan2(current.z - previous.z, current.x - previous.x)
        candidates = current.outgoing if forward else current.incoming
        best = None

        for other_id in candidates:
            other = nodes.get(other_id)

            if other is None or other_id in seen:
                continue

            # Driven connections only, not reverse ones.
            if current_id not in (other.incoming if forward else other.outgoing):
                continue

            turn = abs(
                math.remainder(
                    math.atan2(other.z - current.z, other.x - current.x) - heading, math.tau
                )
            )

            if turn < math.radians(60) and (best is None or turn < best[0]):
                best = (turn, other_id)

        if best is None:
            break

        walked += math.dist((current.x, current.z), (nodes[best[1]].x, nodes[best[1]].z))
        previous_id, current_id = current_id, best[1]
        seen.add(current_id)
        result.append(current_id)

    return result


def _reversed(lane: RoadLane) -> RoadLane:
    return RoadLane(lane.node_ids[::-1], lane.points[::-1])
