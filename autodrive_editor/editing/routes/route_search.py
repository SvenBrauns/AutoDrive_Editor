"""Searches a route leg over the drivability map where it cannot be built (see route_pipeline).

Hybrid A*: the search moves in short arcs and straight pieces over position and heading, forward
only and no tighter than the turning radius, so a vehicle with a trailer can drive the route.
Close to the goal it tries Dubins paths, which end exactly there. The search is guided by the
cheapest way from each cell to the goal, found on the cells alone first. Changing from a left to a
right turn costs extra, and afterwards stretches of the route are replaced by Dubins paths
(straight where the poses line up) where these are no longer and no dearer, and lie on no worse
ground and no closer to blocked cells, so routes do not swerve.

Each metre off the line between start and goal costs a little extra, so where that line is clear
the route runs along it and turns around the waypoints, as drawn by hand.
"""

import heapq
import math
from collections import deque
from dataclasses import dataclass, field
from itertools import pairwise

from autodrive_editor.editing.geometry import (
    Point,
    distance_to_segment,
    heading_to,
    lerp,
    line_length,
)
from autodrive_editor.editing.routes.dubins import TURNS, DubinsPath, Pose, advance, shortest_path
from autodrive_editor.editing.routes.route_ground import (
    CELL_STEPS,
    SAMPLE,
    Ground,
    RouteRequest,
    cells_around,
    furthest,
)

# Length of one search step, in metres.
STEP = 2.0
HEADING_BINS = 72
# Size of the cells for visited states, in metres.
STATE_CELL = 1.0
# Extra cost per metre of turning, so straight pieces are preferred.
TURN_COST = 0.1
# Extra cost of changing from a left to a right turn or back, so routes do not swerve from side
# to side.
SWERVE_COST = 1.0
# Extra cost per metre for each metre off the line between start and goal, counted up to
# CHORD_REACH, so routes keep to that line where it is clear. Not within CHORD_FREE turning radii
# of start and goal, where the route turns.
CHORD_COST = 0.1
CHORD_REACH = 4.0
CHORD_FREE = 1.5
# Headings tried where any heading will do.
ANY_HEADINGS = tuple(math.tau * index / 16 for index in range(16))
# Dubins paths are tried this close to the goal, in turning radii plus metres.
DUBINS_RADII = 4
DUBINS_EXTRA = 20.0
# There, paths onto the line between start and goal are tried too, joining it this many turning
# radii further on.
LINE_JOINS = (1.0, 2.0, 3.0, 4.0)
# Search steps of one search, so the preview stays quick. Then the cheapest route found so far
# is taken; without one, the route ends at the furthest point reached.
MAX_EXPANSIONS = 20_000
# A route turning this far one way within LOOP_CIRCLES turning circles of length has a loop.
# Less, so a roundabout or a drive around a large building is no loop.
LOOP_TURN = math.radians(300)
LOOP_CIRCLES = 2
# The estimate to the goal counts this much more, so the search goes for the goal sooner;
# routes become a few percent longer than the cheapest.
HEURISTIC_WEIGHT = 1.2


@dataclass
class Node:
    pose: Pose
    cost: float
    parent: "Node | None"
    # Points driven from the parent to this pose, without the parent's.
    points: list[Point] = field(default_factory=list)
    curvature: float = 0.0
    at_goal: bool = False


class Search:
    """The search for one leg, from the start of the request to its goal."""

    def __init__(self, ground: Ground, request: RouteRequest):
        self.ground, self.grid, self.radius = ground, ground.grid, ground.radius
        self.start, self.goal = request.start, request.goal
        self.start_headings = request.start_headings
        self.goal_headings = request.goal_headings
        self.curvatures = [turn / self.radius for turn in (0.0, 0.5, -0.5, 1.0, -1.0)]
        # How the search ended and how many states it looked at, for the debug log.
        self.outcome = "not run"
        self.expansions = 0
        # Whether the search tried to leave the area.
        self.hit_edge = False

    def run(self, cancelled) -> tuple[list[Point], bool] | None:
        """The points of the route and whether it reaches the goal, or None if cancelled."""

        if None in (self.grid.index(*self.start), self.grid.index(*self.goal)):
            self.outcome = "start or goal off the map"
            return [self.start], False

        self.to_goal = self._costs_to_goal(cancelled)

        if self.to_goal is None:
            self.outcome = "cancelled"
            return None

        open_list = []
        best: dict[tuple, float] = {}
        # Without given headings, straight towards the goal is tried too.
        towards = heading_to(self.start, self.goal)

        for heading in self.start_headings or (towards, *ANY_HEADINGS):
            node = Node((*self.start, heading), 0.0, None, [self.start])
            open_list.append((self._estimate(node), len(open_list), node))

        heapq.heapify(open_list)
        counter = len(open_list)
        dubins_distance = DUBINS_RADII * self.radius + DUBINS_EXTRA
        # Cheapest end at the goal seen so far and the node furthest on the way, used when the
        # steps run out.
        best_end: Node | None = None
        furthest_on: tuple[float, Node] | None = None

        while open_list and self.expansions < MAX_EXPANSIONS:
            _, _, node = heapq.heappop(open_list)

            if best.get(_key(node), math.inf) < node.cost:
                continue

            self.expansions += 1

            if self.expansions % 1000 == 0 and cancelled():
                self.outcome = "cancelled"
                return None

            if node.at_goal:
                return self._found(node, "route found")

            estimate = self._estimate(node)

            if furthest_on is None or estimate < furthest_on[0]:
                furthest_on = estimate, node

            children = [self._step(node, curvature) for curvature in self.curvatures]

            if math.dist(node.pose[:2], self.goal) < dubins_distance:
                children.append(self._dubins_end(node))

            for child in children:
                if child is None:
                    continue

                if child.at_goal and (best_end is None or child.cost < best_end.cost):
                    best_end = child

                if child.cost < best.get(_key(child), math.inf):
                    best[_key(child)] = child.cost
                    estimate = HEURISTIC_WEIGHT * self._estimate(child)
                    heapq.heappush(open_list, (child.cost + estimate, counter, child))
                    counter += 1

        if best_end is not None:
            return self._found(best_end, f"cheapest route after {MAX_EXPANSIONS} steps")

        return self._found(furthest_on[1], f"stuck after {self.expansions} steps")

    def _found(self, end: Node, outcome: str) -> tuple[list[Point], bool]:
        """The route to the node, straightened, and up to a loop if it has one."""

        points = [point for node in _chain(self._straighten(end)) for point in node.points]
        loop = loop_start(points, self.radius)

        if loop is not None:
            points = points[: loop + 1]
            outcome += ", cut before a loop"

        self.outcome = f"{outcome}, {line_length(points):.0f} m, cost {end.cost:.0f}"

        return points, end.at_goal and loop is None

    def _straighten(self, end: Node) -> Node:
        """The route to the node with stretches replaced by Dubins paths, which run straight
        where the poses line up. A replacement is no longer and costs no more than the stretch,
        and lies on no worse ground and no closer to blocked cells."""

        nodes = _chain(end)
        lengths = [0.0]

        for previous, node in pairwise(nodes):
            lengths.append(lengths[-1] + line_length([previous.pose[:2], *node.points]))

        worst = [self._worst_ground(node.points) for node in nodes]
        result = nodes[0]
        index = 0

        while index < len(nodes) - 1:
            found = {}

            def fits(target, first=index, found=found) -> bool:
                found[target] = self._shortcut(nodes, lengths, worst, first, target)
                return found[target] is not None

            good = furthest(index, len(nodes) - 1, fits)

            if good > index:
                cost, points, curvature = found[good]
                node = nodes[good]
            else:
                good = index + 1
                node = nodes[good]
                cost, points = node.cost - nodes[index].cost, node.points
                curvature = node.curvature

            result = Node(node.pose, result.cost + cost, result, points, curvature, node.at_goal)
            index = good

        return result

    def _shortcut(
        self,
        nodes: list[Node],
        lengths: list[float],
        worst: list[tuple[int, float]],
        first: int,
        last: int,
    ) -> tuple[float, list[Point], float] | None:
        """Cost, points and last curvature of the Dubins path from node `first` to node `last` if
        it may replace the stretch between them (see _straighten), else None. `lengths` holds
        the route length up to each node, `worst` its worst ground (see _worst_ground)."""

        start, end = nodes[first], nodes[last]
        length = lengths[last] - lengths[first]
        path = shortest_path(start.pose, end.pose, self.radius)

        if path is None or path.length > length + 1e-6 or is_loop(path):
            return None

        most_blocked = max(blocked for blocked, _ in worst[first + 1 : last + 1])
        worst_ground = max(ground for _, ground in worst[first + 1 : last + 1])
        limit = end.cost - start.cost + 1e-6
        cost, curvature = _turning(path, start.curvature)
        points = []
        previous = start.pose

        for pose in path.sample(SAMPLE)[1:]:
            blocked, ground = self.ground.kind(*pose[:2])
            piece = self._piece_cost(pose)

            if piece is None or blocked > most_blocked or ground > worst_ground:
                return None

            cost += piece * math.dist(previous[:2], pose[:2])

            if cost > limit:
                return None

            points.append(pose[:2])
            previous = pose

        return cost, points, curvature

    def _worst_ground(self, points: list[Point]) -> tuple[int, float]:
        """Highest blocked class and ground cost of the points (see Ground.kind)."""

        kinds = [self.ground.kind(*point) for point in points] or [(0, 0.0)]

        return max(blocked for blocked, _ in kinds), max(ground for _, ground in kinds)

    def _estimate(self, node: Node) -> float:
        return 0.0 if node.at_goal else self.to_goal[self.grid.index(*node.pose[:2])]

    def _costs_to_goal(self, cancelled=lambda: False) -> list[float] | None:
        """Cheapest cost from each cell to the goal over the cells, ignoring the turning radius;
        None if cancelled. Dijkstra over the 8 neighbours of each cell; planned lanes count in
        the driving direction of each step, and the distance to the line between start and goal
        counts as on the route."""

        grid, lanes, lane_factor = self.grid, self.ground.lanes, self.ground.lane_factor
        columns = grid.columns
        cell_costs = self._cell_costs()
        costs = [math.inf] * len(cell_costs)
        goal = grid.index(*self.goal)
        costs[goal] = 0.0
        queue = [(0.0, goal)]
        popped = 0

        while queue:
            cost, index = heapq.heappop(queue)

            if cost > costs[index]:
                continue

            popped += 1

            if popped % 10_000 == 0 and cancelled():
                return None

            row, column = divmod(index, columns)
            own = cell_costs[index]

            for d_column, d_row, length in CELL_STEPS:
                other_column, other_row = column + d_column, row + d_row

                if not (0 <= other_column < columns and 0 <= other_row < grid.rows):
                    continue

                other = other_row * columns + other_column
                both = own + cell_costs[other]

                if index in lanes or other in lanes:
                    # The vehicle drives from the other cell to this one.
                    direction = (-d_column / length, -d_row / length)
                    both = own * lane_factor(index, *direction)
                    both += cell_costs[other] * lane_factor(other, *direction)

                new_cost = cost + length * both / 2

                if new_cost < costs[other]:
                    costs[other] = new_cost
                    heapq.heappush(queue, (new_cost, other))

        return costs

    def _cell_costs(self) -> list[float]:
        """The cost per metre of each cell with its chord cost (see _chord_cost). Only cells near
        the line between start and goal are measured; the rest get the full chord cost."""

        grid = self.grid
        costs = [self.ground.cost(i) + CHORD_COST * CHORD_REACH for i in range(len(grid.cells))]
        margin = max(CHORD_REACH, CHORD_FREE * self.radius)

        for x, z in cells_around(self.start, self.goal, margin):
            index = grid.index(x, z)

            if index is not None:
                costs[index] = self.ground.cost(index) + self._chord_cost(*grid.center(index))

        return costs

    def _chord_cost(self, x: float, z: float) -> float:
        """Extra cost per metre off the line between start and goal. None near these, where the
        route turns."""

        (ax, az), (bx, bz) = self.start, self.goal
        free = CHORD_FREE * self.radius

        if math.hypot(x - ax, z - az) < free or math.hypot(x - bx, z - bz) < free:
            return 0.0

        return CHORD_COST * min(distance_to_segment((x, z), self.start, self.goal), CHORD_REACH)

    def _step(self, node: Node, curvature: float) -> Node | None:
        points = []
        cost = node.cost
        pose = node.pose

        for _ in range(round(STEP / SAMPLE)):
            pose = advance(pose, curvature, SAMPLE)
            piece = self._piece_cost(pose)

            if piece is None:
                return None

            cost += piece * SAMPLE
            points.append(pose[:2])

        if curvature:
            cost += TURN_COST * STEP

        if curvature * node.curvature < 0:
            cost += SWERVE_COST

        return Node(pose, cost, node, points, curvature)

    def _piece_cost(self, pose: Pose) -> float | None:
        """Cost per metre at the pose, None outside the area."""

        x, z, heading = pose
        index = self.grid.index(x, z)

        if index is None:
            self.hit_edge = True
            return None

        cost = self.ground.cost(index, x, z)

        if index in self.ground.lanes:
            cost *= self.ground.lane_factor(index, math.cos(heading), math.sin(heading))

        return cost + self._chord_cost(x, z)

    def _dubins_end(self, node: Node) -> Node | None:
        """The goal reached from the node by a Dubins path, or by one onto the line between start
        and goal and along it, whichever is cheaper."""

        headings = self.goal_headings or (heading_to(node.pose, self.goal),)
        ways = [self._dubins_poses(node.pose, (*self.goal, heading)) for heading in headings]

        if not self.goal_headings:
            ways += self._onto_line(node)

        best = None

        for poses in ways:
            cost = node.cost

            for previous, pose in pairwise([node.pose, *poses]):
                piece = self._piece_cost(pose)

                if piece is None:
                    break

                cost += piece * math.dist(previous[:2], pose[:2])
            else:
                if poses and (best is None or cost < best.cost):
                    points = [pose[:2] for pose in poses]
                    end = (*self.goal, poses[-1][2])
                    best = Node(end, cost, node, points, at_goal=True)

        return best

    def _dubins_poses(self, start: Pose, goal: Pose) -> list[Pose]:
        """The poses after the start of the Dubins path to the goal, with the goal's heading at
        the end; none without a path or where it loops."""

        path = shortest_path(start, goal, self.radius)

        if path is None or is_loop(path):
            return []

        poses = path.sample(SAMPLE)[1:]

        return [*poses[:-1], (*poses[-1][:2], goal[2])] if poses else []

    def _onto_line(self, node: Node) -> list[list[Pose]]:
        """For each of LINE_JOINS the poses of a Dubins path from the node onto the line between
        start and goal, that many turning radii further on, then along it to the goal. Only joins
        before the goal."""

        length = math.dist(self.start, self.goal)

        if length < 1e-6:
            return []

        heading = heading_to(self.start, self.goal)
        x, z = node.pose[0] - self.start[0], node.pose[1] - self.start[1]
        along = x * math.cos(heading) + z * math.sin(heading)
        ways = []

        for join in LINE_JOINS:
            share = (along + join * self.radius) / length

            if share >= 1:
                break

            joint = lerp(self.start, self.goal, share)
            poses = self._dubins_poses(node.pose, (*joint, heading))
            count = max(1, math.ceil(math.dist(joint, self.goal) / SAMPLE))

            if poses:
                straight = [lerp(joint, self.goal, k / count) for k in range(1, count + 1)]
                ways.append(poses + [(*point, heading) for point in straight])

        return ways


def _key(node: Node) -> tuple[int, int, int, bool]:
    x, z, heading = node.pose
    heading_bin = round(heading / math.tau * HEADING_BINS) % HEADING_BINS

    return math.floor(x / STATE_CELL), math.floor(z / STATE_CELL), heading_bin, node.at_goal


def _chain(end: Node | None) -> list[Node]:
    """The nodes from the start to the node."""

    nodes = []

    while end is not None:
        nodes.append(end)
        end = end.parent

    return nodes[::-1]


def _turning(path: DubinsPath, curvature: float) -> tuple[float, float]:
    """Turning and swerving costs of the path as the search counts them, coming from a piece
    with the given curvature, and the path's last curvature."""

    cost, last = 0.0, 0.0

    for letter, length in zip(path.word, path.lengths, strict=True):
        if length <= 1e-9:
            continue

        last = TURNS[letter] / path.radius

        if last * curvature < 0:
            cost += SWERVE_COST

        if last:
            cost += TURN_COST * length
            curvature = last

    return cost, last


def is_loop(path: DubinsPath) -> bool:
    """Whether the Dubins path has a loop (see LOOP_TURN)."""

    turning = sum(
        length for letter, length in zip(path.word, path.lengths, strict=True) if letter != "S"
    )

    if turning < LOOP_TURN * path.radius:
        return False

    points = [pose[:2] for pose in path.sample(path.radius / 4)]

    return loop_start(points, path.radius) is not None


def loop_start(points: list[Point], radius: float) -> int | None:
    """Index of the point where the first loop begins: from there, the heading turns LOOP_TURN
    or more one way within LOOP_CIRCLES turning circles. None without a loop."""

    reach = LOOP_CIRCLES * math.tau * radius
    headings, starts, indices = [], [], []
    along = 0.0

    for index, (a, b) in enumerate(pairwise(points)):
        length = math.dist(a, b)

        if length < 1e-9:
            continue

        heading = heading_to(a, b)

        if headings:
            # Unwrapped, so turning on keeps adding up.
            heading = headings[-1] + math.remainder(heading - headings[-1], math.tau)

        headings.append(heading)
        starts.append(along)
        indices.append(index)
        along += length

    # Pieces within reach before the current one, with rising and with falling headings, so the
    # first holds the lowest heading and the last the highest.
    lowest: deque[int] = deque()
    highest: deque[int] = deque()

    for piece, heading in enumerate(headings):
        for queue, sign in ((lowest, 1), (highest, -1)):
            while queue and starts[piece] - starts[queue[0]] > reach:
                queue.popleft()

            while queue and sign * (headings[queue[-1]] - heading) >= 0:
                queue.pop()

            queue.append(piece)

            if sign * (heading - headings[queue[0]]) >= LOOP_TURN:
                return indices[queue[0]]

    return None
