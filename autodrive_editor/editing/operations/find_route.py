import logging
import threading
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import Signal

from autodrive_editor.editing.commands.add_route import AddRouteCommand
from autodrive_editor.editing.edit_context import EditContext, EditOperation
from autodrive_editor.editing.operations.background_search import BackgroundSearch
from autodrive_editor.editing.routes.join_rules import join_problem
from autodrive_editor.editing.routes.route_finder import (
    CURVE_RADIUS,
    Route,
    RouteFinder,
    RouteRequest,
    Vehicle,
)
from autodrive_editor.editing.routes.route_nodes import planned_lanes
from autodrive_editor.editing.routes.route_tree import (
    TreeNodes,
    TreeRoute,
    TreeSearch,
    shared_headings,
    tree_chains,
    tree_connections,
)
from autodrive_editor.editing.routes.route_waypoints import (
    RouteWaypoints,
    Waypoint,
    waypoint_on_connection,
)
from autodrive_editor.file_io.navigation_costmap import NavigationCostmap
from autodrive_editor.i18n import tr
from autodrive_editor.model.autodrive_data import AutoDriveData, NodeData
from autodrive_editor.model.connections import (
    CONNECTION_STATES,
    NO_CONNECTION,
    ConnectionType,
    read_connection_state,
)

logger = logging.getLogger(__name__)


@dataclass
class _Found:
    """The route last found for a start and end, and what it was searched with (see
    _inputs); None once the network changed."""

    route: Route | None
    searched: tuple | None


class FindRouteOperation(EditOperation):
    """Find route: drivable routes from each start to each end through waypoints, which are
    existing nodes or free map positions. Usually there is one start and one end; with several,
    all starts and ends are existing nodes and a route from every start to every end forms a
    tree (see RouteWaypoints). After each change the routes whose waypoints changed are searched
    again in a background thread (see route_tree) and shown as a preview; parts that cross
    obstacles are marked. apply() adds clear routes to the plan as one undo step."""

    # The waypoints or the previewed routes changed.
    preview_changed = Signal()

    def __init__(
        self,
        context: EditContext,
        costmap_provider: Callable[[], NavigationCostmap | None],
        savegame_provider: Callable[[], Path | None],
        vehicle_provider: Callable[[], Vehicle],
        spacing_provider: Callable[[], float],
        plan_node_ids_provider: Callable[[], set[int]],
        height_for_new_node: Callable[[AutoDriveData, float, float], float],
        curve_radius_provider: Callable[[], float] = lambda: CURVE_RADIUS,
        parent=None,
    ):
        super().__init__(context, parent)

        self.costmap_provider = costmap_provider
        self.curve_radius_provider = curve_radius_provider
        self.savegame_provider = savegame_provider
        self.vehicle_provider = vehicle_provider
        self.spacing_provider = spacing_provider
        self.plan_node_ids_provider = plan_node_ids_provider
        self.height_for_new_node = height_for_new_node

        self.waypoints = RouteWaypoints()
        # Earlier states of the waypoints, for Ctrl+Z inside the tool.
        self._undo_waypoints: list[RouteWaypoints] = []
        self._found: dict[tuple[int, int], _Found] = {}

        # Cancels the running search.
        self._running: threading.Event | None = None
        self._search_again = False
        self._background = BackgroundSearch(self)
        self.edit_history.data_changed.connect(self._handle_data_changed)
        # Only an ended plan changes the planned lanes; a new plan is empty.
        self.edit_history.planning_changed.connect(lambda planning: planning or self._outdate())
        # A discarded plan is a complete reset, so its waypoints go too.
        self.edit_history.plan_discarded.connect(self.reset)

    @property
    def is_searching(self) -> bool:
        return self._running is not None

    @property
    def can_undo_waypoints(self) -> bool:
        return bool(self._undo_waypoints)

    @property
    def current_routes(self) -> list[Route | None]:
        """Per route the route found for its current waypoints, None while there is none."""

        inputs = self._inputs()

        return [
            found.route
            if (found := self._found.get(pair)) and found.searched == inputs[pair]
            else None
            for pair in self.waypoints.pairs
        ]

    @property
    def shown_routes(self) -> list[Route | None]:
        """Per route the route last found, shown until the next one is found."""

        return [
            found.route if (found := self._found.get(pair)) else None
            for pair in self.waypoints.pairs
        ]

    @property
    def route(self) -> Route | None:
        """The route of a single start and end through the current waypoints, None while there
        is none or it is outdated."""

        routes = self.current_routes

        return routes[0] if len(routes) == 1 else None

    def undo_waypoints(self) -> bool:
        """Takes back the last change of the waypoints (add, move, remove). Returns False if
        there is none, so Ctrl+Z goes on to the plan's undo."""

        if not self._undo_waypoints:
            return False

        self.waypoints = self._undo_waypoints.pop()
        self._search()

        return True

    def remember_waypoints(self):
        """Keeps the waypoints before a change, e.g. before a waypoint is dragged."""

        self._undo_waypoints.append(self.waypoints.copy())

    def add_waypoint(self, x: float, z: float, node_id: int | None = None):
        """Adds a free waypoint or the node (see RouteWaypoints.add)."""

        waypoint = Waypoint(x, z) if node_id is None else self._at_node(node_id)
        waypoints = self.waypoints.in_order()

        if not waypoints or waypoints[-1].point != waypoint.point:
            self._add(waypoint)

    def add_waypoint_on_connection(self, source_id: int, target_id: int, x: float, z: float):
        """Adds a waypoint on the connection, at the point closest to (x, z)."""

        data = self.autodrive_data_provider()
        self._add(waypoint_on_connection(data, source_id, target_id, (x, z)))

    def add_start(self, node_id: int):
        """Adds another start at the node (Shift+click)."""

        waypoint = self._at_node(node_id)
        self._change(lambda waypoints: waypoints.add_end_node(waypoint, waypoints.starts))

    def add_end(self, node_id: int):
        """Adds another end at the node (Ctrl+click)."""

        waypoint = self._at_node(node_id)
        self._change(lambda waypoints: waypoints.add_end_node(waypoint, waypoints.ends))

    def _at_node(self, node_id: int) -> Waypoint:
        node = self.autodrive_data_provider().nodes[node_id]

        return Waypoint(node.x, node.z, node_id)

    def _add(self, waypoint: Waypoint):
        self._change(lambda waypoints: waypoints.add(waypoint))

    def _change(self, change: Callable[[RouteWaypoints], bool]):
        """Changes the waypoints as one step of the waypoint undo, unless the change is refused."""

        before = self.waypoints.copy()

        if not change(self.waypoints):
            self.status_changed.emit(
                tr("With several starts or ends, all starts and ends are nodes")
            )
        elif self.waypoints.points != before.points:
            self._undo_waypoints.append(before)
            self._search()

    def join_warnings(self) -> list[str]:
        """Why existing nodes among the waypoints are poor places to join the routes."""

        autodrive_data = self.autodrive_data_provider()
        waypoints = self.waypoints
        used = {key for keys in waypoints.routes for key in keys}
        problems = [
            join_problem(
                autodrive_data, waypoint.node_id, key in waypoints.starts, key in waypoints.ends
            )
            for key, waypoint in waypoints.points.items()
            if waypoint.node_id is not None and key in used
        ]

        return [problem for problem in problems if problem is not None]

    def legs_at(self, x: float, z: float, tolerance: float) -> dict[int, int]:
        """The shown routes at the point (see RouteWaypoints.legs_at)."""

        return self.waypoints.legs_at(self.shown_routes, (x, z), tolerance)

    def insert_waypoint(self, x: float, z: float, legs: dict[int, int]) -> int:
        """Adds a free waypoint to each route of `legs` (see legs_at), in its leg there.
        Returns its key."""

        self.remember_waypoints()
        key = self.waypoints.insert(Waypoint(x, z), legs)
        self._search()

        return key

    def remove_waypoint(self, key: int):
        self.remember_waypoints()
        self.waypoints.remove(key)
        self._search()

    def remove_last(self) -> bool:
        """Removes the waypoint added last. Returns whether there was one."""

        points = self.waypoints.points

        if points:
            self.remove_waypoint(max(points))

        return bool(points)

    def move_waypoint(self, key: int, x: float, z: float):
        """Moves a free waypoint. A drag calls remember_waypoints() once before."""

        self.waypoints.points[key] = Waypoint(x, z)
        self._search()

    def clear(self) -> bool:
        """Removes all waypoints. Returns whether there were any."""

        had_waypoints = bool(self.waypoints.points)

        if had_waypoints:
            self.remember_waypoints()

        self.waypoints = RouteWaypoints()
        self._search()

        return had_waypoints

    def reset(self):
        """Starts empty, without waypoint undo, e.g. when the tool is left."""

        self._undo_waypoints = []
        self.waypoints = RouteWaypoints()
        self._search()

    def apply(self) -> bool:
        """Adds the routes to the plan. The tool starts empty; the next click picks a new
        start."""

        autodrive_data = self.editable_data()

        if autodrive_data is None or not self.waypoints.pairs:
            return False

        if not self.edit_history.is_planning:
            self.status_changed.emit(tr("Find route adds routes in planning mode"))
            return False

        routes = self.current_routes

        if self.is_searching or None in routes:
            self.status_changed.emit(
                tr("The routes are still being searched")
                if len(routes) > 1
                else tr("The route is still being searched")
            )
            return False

        if problem := self._problem(routes):
            self.status_changed.emit(problem)
            return False

        command = self._route_command(autodrive_data, routes)
        # Emptied first, so the edit does not start a search for the old waypoints.
        self.waypoints = RouteWaypoints()
        self._undo_waypoints = []
        self.edit_history.push(command)
        self.status_changed.emit(
            tr(
                "{routes} routes with {count} new nodes added",
                routes=len(routes),
                count=len(command.new_nodes),
            )
            if len(routes) > 1
            else tr("Route with {count} new nodes added", count=len(command.new_nodes))
        )

        return True

    def stop_search(self):
        """Cancels a running search and waits until it has ended. For closing the window."""

        self._background.stop()

    def missing_costmap_message(self) -> str | None:
        """Why there is no drivability map, or None if there is one."""

        if self.costmap_provider() is not None:
            return None

        if self.savegame_provider() is None:
            return tr("Find route needs the drivability map of a savegame. Open a savegame")

        return tr(
            "The savegame has no drivability map yet. Save the game in Farming Simulator first "
            "(again after placing buildings)"
        )

    def _inputs(self) -> dict[tuple[int, int], tuple]:
        """What each route is searched with: its waypoints and their fixed headings."""

        waypoints = self.waypoints
        points = {key: waypoint.point for key, waypoint in waypoints.points.items()}
        shared = shared_headings(waypoints.routes, points)

        return {
            pair: (
                tuple(waypoints.points[key] for key in keys),
                tuple(shared.get(key) for key in keys),
            )
            for pair, keys in zip(waypoints.pairs, waypoints.routes, strict=True)
        }

    def _outdate(self):
        """Marks all routes for a new search, e.g. after the network changed, and starts it."""

        for found in self._found.values():
            found.searched = None

        self._search()

    def _search(self):
        """Starts a search for the routes whose waypoints changed. A running search is outdated
        then: it is cancelled, and the new one starts once it has stopped. The last routes stay
        shown."""

        if self._running is not None:
            self._running.set()
            self._search_again = True
            self.preview_changed.emit()
            return

        inputs = self._inputs()
        self._found = {pair: found for pair, found in self._found.items() if pair in inputs}
        stale = [
            pair
            for pair, searched in inputs.items()
            if pair not in self._found or self._found[pair].searched != searched
        ]
        autodrive_data, costmap = self.autodrive_data_provider(), self.costmap_provider()

        if autodrive_data is None or costmap is None:
            self._found = {}
        elif stale:
            search = self._tree_search(autodrive_data)
            finder = RouteFinder(costmap, self.vehicle_provider())
            self._running = self._background.start(
                lambda cancelled: search.run(finder, cancelled),
                lambda routes: self._finish(inputs, routes),
                lambda: self._finish({pair: inputs[pair] for pair in stale}, None, failed=True),
            )

        self.preview_changed.emit()

    def _tree_nodes(self, autodrive_data: AutoDriveData) -> TreeNodes:
        """The nodes for the routes; waypoints that are no node get new IDs."""

        lanes = self._lanes(autodrive_data)
        positions = {
            node_id: (node.x, node.z)
            for node_id in {lane.source_id for lane in lanes} | {lane.target_id for lane in lanes}
            if (node := autodrive_data.nodes.get(node_id)) is not None
        }
        next_id = autodrive_data.next_node_id
        node_ids = {}

        for key, waypoint in self.waypoints.points.items():
            if waypoint.node_id is None:
                node_ids[key] = next_id
                next_id += 1
            else:
                node_ids[key] = waypoint.node_id

            positions[node_ids[key]] = waypoint.point

        vehicle = self.vehicle_provider()
        width = vehicle.width + vehicle.margin

        return TreeNodes(node_ids, positions, tuple(lanes), self.spacing_provider(), width, next_id)

    def _tree_search(self, autodrive_data: AutoDriveData) -> TreeSearch:
        lanes = tuple((lane.source, lane.target) for lane in self._lanes(autodrive_data))
        requests = [
            RouteRequest(
                tuple(waypoint.point for waypoint in route),
                route[0].headings(autodrive_data),
                route[-1].headings(autodrive_data),
                lanes,
                turning_radius=self.curve_radius_provider(),
                waypoint_headings=headings,
            )
            for route, headings in self._inputs().values()
        ]
        nodes = self._tree_nodes(autodrive_data)

        return TreeSearch(self.waypoints.routes, requests, self.current_routes, nodes)

    def _lanes(self, autodrive_data: AutoDriveData):
        """The planned lanes routes can share, without the connections that get split."""

        split = {
            waypoint.connection
            for waypoint in self.waypoints.points.values()
            if waypoint.connection
        }
        split |= {(target, source) for source, target in split}

        return [
            lane
            for lane in planned_lanes(autodrive_data, self.plan_node_ids_provider())
            if (lane.source_id, lane.target_id) not in split
        ]

    def _finish(self, inputs, routes: list[Route] | None, failed: bool = False):
        """Takes the route of each pair of `inputs`; `routes` is None after a cancelled or failed
        search."""

        self._running = None

        if self._search_again:
            self._search_again = False
            self._search()
            return

        for pair, route in zip(inputs, routes or [None] * len(inputs), strict=True):
            self._found[pair] = _Found(route, inputs[pair])

        if failed:
            message = tr("The route search failed. Details are in the log file")
        elif routes is None:
            return
        elif (message := self._problem(routes)) is None:
            message = (
                tr("Routes found. Enter adds them to the plan")
                if len(routes) > 1
                else tr("Route found. Enter adds it to the plan")
            )
            message = ". ".join([message, *self.join_warnings()])

        self.status_changed.emit(message)
        self.preview_changed.emit()

    def _problem(self, routes: list[Route]) -> str | None:
        """Why the routes cannot be added yet; several are named by their start and end node."""

        if all(route.is_clear for route in routes):
            return None

        if len(routes) > 1:
            points = self.waypoints.points
            names = [
                f"{points[start].node_id} → {points[end].node_id}"
                for (start, end), route in zip(self.waypoints.pairs, routes, strict=True)
                if not route.is_clear
            ]

            return tr(
                "Not clear yet (red): {routes}. Move or add waypoints there",
                routes=", ".join(names),
            )

        if not routes[0].is_complete:
            return self._gap_message(routes[0])

        return tr("The route crosses obstacles (red). Move nodes or waypoints until it is clear")

    def _gap_message(self, route: Route) -> str:
        if route.too_close:
            return tr(
                "Waypoints {first} and {second} are too close for the curve radius of {radius} m "
                "(red dashed). Move them apart",
                first=route.gap_to,
                second=route.gap_to + 1,
                radius=f"{self.curve_radius_provider():g}",
            )

        return tr(
            "No drivable way found to waypoint {number} (red dashed). Move or add waypoints there",
            number=route.gap_to + 1,
        )

    def _handle_data_changed(self, _data_change):
        """Waypoints on nodes or connections follow them; waypoints of deleted nodes or
        connections become free ones. The routes are searched again, as moved nodes or the plan
        may change them."""

        autodrive_data = self.autodrive_data_provider()
        points = self.waypoints.points

        if points and autodrive_data is not None:
            self.waypoints.points = {
                key: waypoint.followed(autodrive_data) for key, waypoint in points.items()
            }
            self._outdate()

    def _route_command(self, autodrive_data: AutoDriveData, routes: list[Route]) -> AddRouteCommand:
        """The edit that adds the routes."""

        nodes = self._tree_nodes(autodrive_data)
        new_nodes = []
        split_connections = []

        # Free waypoints become new nodes; a waypoint on a connection splits it with a new node.
        for key, waypoint in self.waypoints.points.items():
            if waypoint.node_id is not None:
                continue

            node_id = nodes.node_ids[key]
            y = self.height_for_new_node(autodrive_data, waypoint.x, waypoint.z)
            new_nodes.append(NodeData(node_id, waypoint.x, y, waypoint.z))

            if waypoint.connection is not None:
                source_id, target_id = waypoint.connection
                state = read_connection_state(autodrive_data, source_id, target_id)
                split_connections += [
                    (source_id, target_id, NO_CONNECTION),
                    (source_id, node_id, state),
                    (node_id, target_id, state),
                ]

        tree = tree_chains(
            [
                TreeRoute(keys, route)
                for keys, route in zip(self.waypoints.routes, routes, strict=True)
            ],
            nodes,
        )

        for node_id, (x, z) in tree.new_positions.items():
            new_nodes.append(
                NodeData(node_id, x, self.height_for_new_node(autodrive_data, x, z), z)
            )

        connections = split_connections + tree_connections(autodrive_data, tree.chains)
        dual = CONNECTION_STATES[ConnectionType.DUAL]
        logger.debug(
            "%d routes: %d new nodes, existing nodes used %s, made dual %s",
            len(routes),
            len(new_nodes),
            sorted({n for chain in tree.chains for n in chain if n in autodrive_data.nodes}),
            [(source, target) for source, target, state in connections if state == dual],
        )

        return AddRouteCommand(tr("Find route"), autodrive_data, new_nodes, connections)
