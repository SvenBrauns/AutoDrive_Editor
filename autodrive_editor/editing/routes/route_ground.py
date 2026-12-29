"""What driving costs on the game's drivability map (see navigation_costmap), for building route
legs (route_pipeline) and for searching them (route_search)."""

import math
from dataclasses import dataclass

from autodrive_editor.editing.geometry import Point, distance_to_segment, heading_to, point_ahead
from autodrive_editor.file_io.navigation_costmap import BLOCKED_VALUE, ROAD_VALUE, NavigationCostmap

Lane = tuple[Point, Point]

# Distance between checked points, in metres.
SAMPLE = 0.5
# Cost per metre of each band of cell values (see navigation_costmap): roads and yards, fields
# (expensive, to spare the crops), grass, then rougher ground.
BAND_COSTS = (1.0, 8.0, 3.0, 6.0, 8.0, 10.0)
BAND_WIDTH = 34
# Cost factor of planned lanes driven in their direction and against it.
SAME_LANE = 0.5
AGAINST_LANE = 1.5
# Headings within this cosine count as along a lane.
ALONG_LANE = 0.7
# Lanes are cheap only this close, so routes join them instead of running beside them.
ON_LANE = 1.0
# Cost of blocked cells near the waypoints.
FREE_ZONE_COST = 3.0
# Cost per metre of crossing blocked cells elsewhere.
OBSTACLE_COST = 100.0
# Extra cost per metre closer to a blocked cell than half the vehicle width plus the margin.
NEAR_BLOCKED_COST = 20.0
# From a cell to its 8 neighbours: columns, rows, distance.
CELL_STEPS = [(-1, 0, 1.0), (1, 0, 1.0), (0, -1, 1.0), (0, 1, 1.0)]
CELL_STEPS += [(dx, dz, math.sqrt(2)) for dx in (-1, 1) for dz in (-1, 1)]


@dataclass(frozen=True)
class Vehicle:
    turning_radius: float = 10.0
    width: float = 3.0
    margin: float = 0.5


@dataclass(frozen=True)
class RouteRequest:
    # Points the route passes in order, at least start and goal.
    waypoints: tuple[Point, ...]
    # Headings the route may start and end with, in radians; None for any heading.
    start_headings: tuple[float, ...] | None = None
    goal_headings: tuple[float, ...] | None = None
    # Planned lanes, each from its first to its second point.
    lanes: tuple[Lane, ...] = ()
    # Around the waypoints, and from the start forward and to the goal along their headings,
    # blocked cells can be driven on.
    free_radius: float = 3.0
    free_length: float = 20.0
    # Radius of the arcs and of the fallback search, e.g. CURVE_RADIUS; None for the vehicle's.
    turning_radius: float | None = None
    # Per waypoint a fixed heading to pass it at, or None; only inner waypoints use it.
    waypoint_headings: tuple[float | None, ...] = ()

    @property
    def start(self) -> Point:
        return self.waypoints[0]

    @property
    def goal(self) -> Point:
        return self.waypoints[-1]


class Grid:
    """The part of the drivability map within `margin` around the points, with the blocked cells
    widened by `widen` metres."""

    def __init__(self, costmap: NavigationCostmap, points, margin: float, widen: float):
        self.half_width, self.half_height = costmap.width / 2, costmap.height / 2
        xs = [x + self.half_width for x, _ in points]
        zs = [z + self.half_height for _, z in points]
        self.first_column = max(0, math.floor(min(xs) - margin))
        self.first_row = max(0, math.floor(min(zs) - margin))
        end_column = min(costmap.width, math.ceil(max(xs) + margin))
        end_row = min(costmap.height, math.ceil(max(zs) + margin))
        self.columns, self.rows = end_column - self.first_column, end_row - self.first_row
        self.covers_map = (self.columns, self.rows) == (costmap.width, costmap.height)

        rows = [
            costmap.row(row, self.first_column, end_column)
            for row in range(self.first_row, end_row)
        ]
        self.cells = b"".join(rows)
        self.blocked = _widen_blocked(rows, self.columns, widen)

    def index(self, x: float, z: float) -> int | None:
        column = int(x + self.half_width) - self.first_column
        row = int(z + self.half_height) - self.first_row

        if 0 <= column < self.columns and 0 <= row < self.rows:
            return row * self.columns + column

        return None

    def center(self, index: int) -> Point:
        row, column = divmod(index, self.columns)

        return (
            column + self.first_column - self.half_width + 0.5,
            row + self.first_row - self.half_height + 0.5,
        )


class Ground:
    """The costs around the waypoints of a request: the kind of ground, blocked cells, planned
    lanes, and the free zones where blocked cells can be driven on."""

    def __init__(
        self, costmap: NavigationCostmap, vehicle: Vehicle, request: RouteRequest, margin: float
    ):
        self.radius = request.turning_radius or vehicle.turning_radius
        self.corridor_width = vehicle.width / 2 + vehicle.margin
        margin = max(margin, 2 * self.radius + 10)
        self.grid = Grid(costmap, request.waypoints, margin, self.corridor_width)
        self.lanes = _lane_cells(self.grid, request.lanes, vehicle.width + vehicle.margin)
        # The lowest cost per metre.
        self.cheapest = min(BAND_COSTS) * (SAME_LANE if self.lanes else 1.0)
        self.waypoints, self.free_radius = request.waypoints, request.free_radius
        # From the start forward along each start heading, to the goal along each goal heading.
        length = request.free_length
        self.free_corridors = [
            (request.start, point_ahead(request.start, heading, length))
            for heading in request.start_headings or ()
        ] + [
            (request.goal, point_ahead(request.goal, heading, -length))
            for heading in request.goal_headings or ()
        ]

    def in_free_zone(self, x: float, z: float) -> bool:
        if any(math.hypot(x - px, z - pz) <= self.free_radius for px, pz in self.waypoints):
            return True

        return any(
            distance_to_segment((x, z), a, b) <= self.corridor_width for a, b in self.free_corridors
        )

    def is_blocked(self, point: Point) -> bool:
        index = self.grid.index(*point)

        if index is None:
            return False

        return self.grid.cells[index] >= BLOCKED_VALUE and not self.in_free_zone(*point)

    def kind(self, x: float, z: float) -> tuple[int, float]:
        """How blocked the cell is (0 free, 1 within the safety distance, 2 blocked; free zones
        count as free) and the base cost of its kind of ground, without the slope."""

        index = self.grid.index(x, z)

        if index is None:
            return 2, math.inf

        value = self.grid.cells[index]
        blocked = 0

        if self.grid.blocked[index] and not self.in_free_zone(x, z):
            blocked = 2 if value >= BLOCKED_VALUE else 1

        return blocked, BAND_COSTS[_band(value)[0]]

    def cost(self, index: int, x: float | None = None, z: float | None = None) -> float:
        """Cost per metre of the cell's ground."""

        grid = self.grid
        value = grid.cells[index]

        if not grid.blocked[index]:
            return COST_TABLE[value]

        if x is None:
            x, z = grid.center(index)

        if self.in_free_zone(x, z):
            return FREE_ZONE_COST if value >= BLOCKED_VALUE else COST_TABLE[value]

        return OBSTACLE_COST if value >= BLOCKED_VALUE else COST_TABLE[value] + NEAR_BLOCKED_COST

    def lane_factor(self, index: int, direction_x: float, direction_z: float) -> float:
        """Cheaper on a planned lane in its direction, dearer near one against it."""

        alignments = [
            (direction_x * lane_x + direction_z * lane_z, on_lane)
            for lane_x, lane_z, on_lane in self.lanes.get(index, ())
        ]

        if any(alignment > ALONG_LANE and on_lane for alignment, on_lane in alignments):
            return SAME_LANE

        if any(alignment < -ALONG_LANE for alignment, _ in alignments):
            return AGAINST_LANE

        return 1.0


def furthest(first: int, last: int, fits) -> int:
    """The furthest index up to `last` that fits, or `first` if none: doubling the distance until
    one fails, then halving."""

    good, bad, span = first, last + 1, 1

    while good < last:
        target = min(first + span, last)

        if not fits(target):
            bad = target
            break

        good, span = target, span * 2

    while bad - good > 1:
        middle = (good + bad) // 2

        if fits(middle):
            good = middle
        else:
            bad = middle

    return good


def _band(value: int) -> tuple[int, int]:
    """The band of a cell value and the place within it."""

    band, offset = divmod(max(0, value - ROAD_VALUE), BAND_WIDTH)

    return min(band, len(BAND_COSTS) - 1), offset


def cell_cost(value: int) -> float:
    """Cost per metre of a cell value. Steeper ground costs up to double within its band."""

    band, offset = _band(value)

    return BAND_COSTS[band] * (1 + offset / BAND_WIDTH)


COST_TABLE = [cell_cost(value) for value in range(256)]
BLOCKED_TABLE = bytes(value >= BLOCKED_VALUE for value in range(256))


def _widen_blocked(rows: list[bytes], columns: int, widen: float) -> bytes:
    """One byte per cell, 1 where a cell lies within `widen` metres of a blocked cell. Each row is
    one big integer with a byte per cell, so the widening is done with shifts."""

    reach = max(0, math.ceil(widen - 0.5))
    masks = [int.from_bytes(row.translate(BLOCKED_TABLE), "little") for row in rows]
    result = [0] * len(rows)

    for offset in range(reach + 1):
        # A blocked cell reaches this far sideways in the rows `offset` away.
        cells = math.floor(math.sqrt((reach + 0.5) ** 2 - offset * offset))

        for row, mask in enumerate(masks):
            widened = mask

            for shift in range(8, 8 * cells + 1, 8):
                widened |= (mask << shift) | (mask >> shift)

            for other in {row - offset, row + offset}:
                if 0 <= other < len(rows):
                    result[other] |= widened

    full = (1 << (8 * columns)) - 1

    return b"".join((mask & full).to_bytes(columns, "little") for mask in result)


def _lane_cells(
    grid: Grid, lanes: tuple[Lane, ...], reach: float
) -> dict[int, list[tuple[float, float, bool]]]:
    """Per cell within `reach` of planned lanes: the direction of each lane and whether the cell
    is on it (within ON_LANE)."""

    cells: dict[int, list[tuple[float, float, bool]]] = {}

    for a, b in lanes:
        if math.dist(a, b) < 1e-6:
            continue

        heading = heading_to(a, b)
        direction = (math.cos(heading), math.sin(heading))

        for x, z in cells_around(a, b, reach):
            index = grid.index(x, z)

            if index is None:
                continue

            distance = distance_to_segment((x, z), a, b)

            if distance <= reach:
                cells.setdefault(index, []).append((*direction, distance <= ON_LANE))

    return cells


def cells_around(a: Point, b: Point, margin: float) -> list[Point]:
    """The centres of the cells within `margin` of the rectangle around a and b."""

    xs, zs = (
        range(math.floor(min(ends) - margin), math.ceil(max(ends) + margin) + 1)
        for ends in zip(a, b, strict=True)
    )

    return [(x + 0.5, z + 0.5) for z in zs for x in xs]
