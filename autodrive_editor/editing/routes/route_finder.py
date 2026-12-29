"""Route finder: a drivable route over the game's drivability map (see navigation_costmap).

Each leg between two waypoints is first built from straight pieces and arcs (see route_pipeline);
only a leg that cannot be built that way is searched (see route_search). The costs (route_ground):

- Blocked cells cost so much that routes go a long way round them. Where there is no way round,
  the route crosses them and the crossing points are marked, so the editor can show where nodes
  have to move. Within half the vehicle width plus the safety margin of blocked cells each metre
  costs extra, so routes keep their distance where there is room but can still pass gates, which
  the map shows only about 3 m wide for a 4 m gate.
- Each metre costs by the kind of ground (roads and yards 1, grass 3, fields 8, …), so routes
  keep to roads and yards, also where a road goes around a meadow or an orchard.
- Lanes already planned are cheap in their direction, so routes join them. Against their
  direction they cost more, so a way back gets its own lane where there is room and only shares
  the lane where there is not.
- Around the waypoints and along the start and goal headings, blocked cells can be driven on, as
  nodes may sit under a roof or in a hall.

Routes never loop. Where the waypoints lie too close for the turning radius, nothing is searched;
where the search finds no way on, the route ends there. Both leave a gap (see Route.gap).
"""

import logging
import math
import time
from dataclasses import dataclass, field, replace

from autodrive_editor.editing.geometry import Point, heading_to
from autodrive_editor.editing.routes.dubins import shortest_path
from autodrive_editor.editing.routes.route_ground import Ground, RouteRequest, Vehicle
from autodrive_editor.editing.routes.route_pipeline import LegBuilder, bisector
from autodrive_editor.editing.routes.route_search import ANY_HEADINGS, Search, is_loop, loop_start
from autodrive_editor.file_io.navigation_costmap import NavigationCostmap

logger = logging.getLogger(__name__)

# Area around the waypoints that is searched first, and how often it grows. It grows only when
# the search found no complete route and tried to leave the area.
WINDOW_MARGIN = 60.0
WINDOW_GROWTH = (1, 3, 6)
# Default radius of the arcs routes are built with (the "Curve radius" setting).
CURVE_RADIUS = 6.0


@dataclass
class Route:
    points: list[Point]
    # Index in `points` of each waypoint.
    waypoint_indices: list[int]
    # For each point, whether it lies on a blocked cell outside the free zones.
    blocked: list[bool]
    # Where no drivable connection was found: straight from the last point through the
    # waypoints not reached, the first of them waypoint number `gap_to`. Empty when complete.
    gap: list[Point] = field(default_factory=list)
    gap_to: int = 0
    # Whether the gap is there because two waypoints lie too close for the turning radius; then
    # nothing was searched and the gap runs from waypoint `gap_to - 1` to `gap_to`.
    too_close: bool = False

    @property
    def is_complete(self) -> bool:
        return not self.gap

    @property
    def is_clear(self) -> bool:
        return self.is_complete and not any(self.blocked)


class RouteFinder:
    def __init__(self, costmap: NavigationCostmap, vehicle: Vehicle):
        self.costmap = costmap
        self.vehicle = vehicle

    def find(self, request: RouteRequest, cancelled=lambda: False) -> Route | None:
        """The route through the waypoints with points about SAMPLE apart, or None if the search
        was cancelled. A route that does not reach all waypoints has a gap. The search area grows
        only while the search runs into its edge; a detour further out can be forced with a
        waypoint."""

        self._log_request(request)
        radius = request.turning_radius or self.vehicle.turning_radius
        leg = _too_close_leg(request, radius)

        if leg is not None:
            logger.debug("Waypoints %d and %d too close for the radius", leg + 1, leg + 2)
            gap = list(request.waypoints[leg : leg + 2])
            return Route([], [], [], gap, leg + 1, too_close=True)

        route = self._built(request, radius, cancelled)

        return None if cancelled() else route

    def _built(self, request: RouteRequest, radius: float, cancelled) -> Route | None:
        """The route built leg by leg (see route_pipeline); a leg that cannot be built is
        searched (see _searched). Inner waypoints are passed at their fixed heading, else at the
        heading halfway between the lines into and out of them."""

        ground = Ground(self.costmap, self.vehicle, request, WINDOW_MARGIN)
        builder = LegBuilder(ground)
        waypoints = request.waypoints
        last = len(waypoints) - 1
        points = [request.start]
        blocked = [ground.is_blocked(request.start)]
        indices = [0]
        start_headings = request.start_headings

        for leg in range(last):
            started = time.perf_counter()
            start, goal = points[-1], waypoints[leg + 1]
            fixed = request.waypoint_headings[leg + 1] if request.waypoint_headings else None

            if leg + 1 == last:
                goal_headings = request.goal_headings
            elif fixed is not None:
                goal_headings = (fixed,)
            else:
                goal_headings = (bisector(waypoints[leg], goal, waypoints[leg + 2]),)

            built = builder.build(start, start_headings, goal, goal_headings, cancelled)

            if cancelled():
                return None

            if built is not None and loop_start(built.points, radius):
                built = None

            if built is not None:
                logger.debug(
                    "Leg %d built (%s), cost %.0f, %.3f s",
                    leg + 1,
                    built.kind,
                    built.cost,
                    time.perf_counter() - started,
                )
                points += built.points[1:]
                blocked += [False] * (len(built.points) - 1)
                indices.append(len(points) - 1)
                start_headings = (built.end_heading,)
                continue

            logger.debug("Leg %d cannot be built, searching", leg + 1)
            leg_request = replace(
                request,
                waypoints=(start, goal),
                start_headings=start_headings,
                goal_headings=goal_headings if leg + 1 == last or fixed is not None else None,
                waypoint_headings=(),
            )
            searched = self._searched(leg_request, cancelled)

            if searched is None:
                return None

            leg_points, leg_blocked, reached = searched
            points += leg_points[1:]
            blocked += leg_blocked[1:]

            if not reached:
                gap = [points[-1], *waypoints[leg + 1 :]]
                return Route(points, indices, blocked, gap, leg + 1)

            indices.append(len(points) - 1)
            start_headings = (heading_to(*leg_points[-2:]),)

        return Route(points, indices, blocked)

    def _searched(
        self, request: RouteRequest, cancelled
    ) -> tuple[list[Point], list[bool], bool] | None:
        """The points of the leg found by the search, whether each is blocked and whether the leg
        reaches its goal; None if cancelled."""

        for growth in WINDOW_GROWTH:
            started = time.perf_counter()
            ground = Ground(self.costmap, self.vehicle, request, WINDOW_MARGIN * growth)
            search = Search(ground, request)
            found = search.run(cancelled)

            if found is None or cancelled():
                return None

            points, reached = found
            blocked = [ground.is_blocked(point) for point in points]
            logger.debug(
                "Search window %d × %d m: %s%s%s, %d steps, %.2f s",
                ground.grid.columns,
                ground.grid.rows,
                search.outcome,
                ", crosses blocked cells" if any(blocked) else "",
                "" if reached else ", goal not reached",
                search.expansions,
                time.perf_counter() - started,
            )

            if reached or ground.grid.covers_map or not search.hit_edge:
                break

        return points, blocked, reached

    def _log_request(self, request: RouteRequest):
        if not logger.isEnabledFor(logging.DEBUG):
            return

        def degrees(headings):
            if headings is None:
                return "any"

            return ", ".join(f"{math.degrees(heading) % 360:.0f}°" for heading in headings)

        logger.debug(
            "Route search through %s (cell values %s), start headings %s, goal headings %s, "
            "%d planned lanes, turning radius %s, %s",
            ", ".join(_rounded(point) for point in request.waypoints),
            ", ".join(str(self.costmap.value_at(*point)) for point in request.waypoints),
            degrees(request.start_headings),
            degrees(request.goal_headings),
            len(request.lanes),
            request.turning_radius or "of the vehicle",
            self.vehicle,
        )

        if any(heading is not None for heading in request.waypoint_headings):
            logger.debug(
                "Fixed waypoint headings %s",
                ", ".join("–" if h is None else degrees((h,)) for h in request.waypoint_headings),
            )


def _too_close_leg(request: RouteRequest, radius: float) -> int | None:
    """The first leg whose waypoints lie too close for the radius: every way between them with
    the headings possible there has a loop, even ignoring the ground. None if all legs can be
    driven. Free headings are tried in ANY_HEADINGS and towards the next waypoint."""

    waypoints = request.waypoints
    last = len(waypoints) - 1
    headings = None

    for leg in range(last):
        (ax, az), (bx, bz) = waypoints[leg], waypoints[leg + 1]
        towards = math.atan2(bz - az, bx - ax)

        if headings is None:
            headings = request.start_headings or (towards, *ANY_HEADINGS)

        ends = request.goal_headings if leg + 1 == last else None
        reachable = []

        for end in ends or (towards, *ANY_HEADINGS):
            for start in headings:
                path = shortest_path((ax, az, start), (bx, bz, end), radius)

                if path is not None and not is_loop(path):
                    reachable.append(end)
                    break

        if not reachable:
            return leg

        headings = reachable

    return None


def _rounded(point: Point) -> str:
    return f"({point[0]:.1f}, {point[1]:.1f})"
