"""The waypoints of the Find route tool and the routes through them."""

import math
from dataclasses import dataclass, replace

from autodrive_editor.editing.geometry import Point, heading_to, lerp, share_along
from autodrive_editor.editing.routes.route_finder import Route
from autodrive_editor.editing.routes.route_nodes import SNAP_DISTANCE, node_headings
from autodrive_editor.model.autodrive_data import AutoDriveData

# A waypoint inserted this close to where routes split or merge goes into all of them.
SPLIT_DISTANCE = 5.0


@dataclass(frozen=True)
class Waypoint:
    """A point the route passes: an existing node, a point on an existing connection (split
    there when the route is added) or a free map position."""

    x: float
    z: float
    node_id: int | None = None
    # The connection (source, target) and how far along it the point lies, from 0 to 1.
    connection: tuple[int, int] | None = None
    fraction: float = 0.0

    @property
    def is_free(self) -> bool:
        return self.node_id is None and self.connection is None

    @property
    def point(self) -> Point:
        return self.x, self.z

    def followed(self, autodrive_data: AutoDriveData) -> "Waypoint":
        """The waypoint where its node or connection is now, a free one if that is gone."""

        nodes = autodrive_data.nodes

        if self.node_id in nodes:
            node = nodes[self.node_id]
            return Waypoint(node.x, node.z, node.node_id)

        if self.connection is not None:
            source, target = map(nodes.get, self.connection)

            if source and target and target.node_id in source.outgoing:
                x, z = lerp((source.x, source.z), (target.x, target.z), self.fraction)
                return replace(self, x=x, z=z)

        return Waypoint(self.x, self.z)

    def headings(self, autodrive_data: AutoDriveData) -> tuple[float, ...] | None:
        """The directions a vehicle drives through the waypoint, None for a free one."""

        if self.node_id is not None:
            return node_headings(autodrive_data, self.node_id)

        if self.connection is None:
            return None

        source, target = (autodrive_data.nodes[node_id] for node_id in self.connection)
        heading = heading_to((source.x, source.z), (target.x, target.z))
        headings = []

        if target.node_id in source.outgoing:
            headings.append(heading)

        if source.node_id in target.outgoing:
            headings.append(heading + math.pi if heading <= 0 else heading - math.pi)

        return tuple(headings) or None


def waypoint_on_connection(
    autodrive_data: AutoDriveData, source_id: int, target_id: int, point: Point
) -> Waypoint:
    """The waypoint on the connection closest to the point, but not on its nodes."""

    source, target = autodrive_data.nodes[source_id], autodrive_data.nodes[target_id]
    a, b = (source.x, source.z), (target.x, target.z)
    fraction = min(max(share_along(point, a, b), 0.01), 0.99)

    return Waypoint(*lerp(a, b, fraction), connection=(source_id, target_id), fraction=fraction)


class RouteWaypoints:
    """Starts, ends and inner waypoints. There is a route from every start to every end; each has
    its own list of inner waypoints, and a waypoint can be in several routes. Waypoints are kept
    by key; keys grow in the order the waypoints were added."""

    def __init__(self):
        self.points: dict[int, Waypoint] = {}
        self.starts: list[int] = []
        self.ends: list[int] = []
        # The inner waypoints of the route from each start to each end.
        self._vias: dict[tuple[int, int], list[int]] = {}

    def copy(self) -> "RouteWaypoints":
        copied = RouteWaypoints()
        copied.points, copied.starts = dict(self.points), list(self.starts)
        copied.ends = list(self.ends)
        copied._vias = {pair: list(keys) for pair, keys in self._vias.items()}

        return copied

    @property
    def pairs(self) -> list[tuple[int, int]]:
        """The start and end key of each route."""

        return [(start, end) for start in self.starts for end in self.ends]

    @property
    def routes(self) -> list[tuple[int, ...]]:
        """The waypoint keys of each route, from start to end."""

        return [(start, *self._vias.get((start, end), ()), end) for start, end in self.pairs]

    @property
    def is_tree(self) -> bool:
        return len(self.starts) > 1 or len(self.ends) > 1

    def in_order(self) -> list[Waypoint]:
        """The waypoints of the first route in order; without a route the starts and ends."""

        routes = self.routes

        return [self.points[key] for key in (routes[0] if routes else self.starts + self.ends)]

    def add(self, waypoint: Waypoint) -> bool:
        """Adds a waypoint: the start, then the end; with one start and one end the end becomes
        an inner waypoint and this one the end. With several starts or ends it is an inner
        waypoint of all routes, before their ends. False if only a node can be added."""

        if not self.pairs:
            if self.is_tree and waypoint.node_id is None:
                return False

            ends = self.ends if self.starts else self.starts
            ends.append(self._new_key(waypoint))
        elif not self.is_tree:
            self._set_route([*self.routes[0], self._new_key(waypoint)])
        else:
            key = self._new_key(waypoint)

            for pair in self.pairs:
                self._vias.setdefault(pair, []).append(key)

        return True

    def add_end_node(self, waypoint: Waypoint, ends: list[int]) -> bool:
        """Adds the node to `ends` (the starts or the ends) as another one. False if there is a
        start or end that is no node."""

        node_ids = [self.points[key].node_id for key in self.starts + self.ends]

        if waypoint.node_id in node_ids:
            return True

        if None in node_ids:
            return False

        # A new route gets the waypoints all routes share.
        routes = self.routes
        shared = [key for key in routes[0][1:-1] if all(key in r for r in routes)] if routes else []
        ends.append(self._new_key(waypoint))

        for pair in self.pairs:
            self._vias.setdefault(pair, list(shared))

        return True

    def insert(self, waypoint: Waypoint, legs: dict[int, int]) -> int:
        """Adds the waypoint to each route of `legs` (see legs_at), in its leg there. Returns
        its key."""

        key = self._new_key(waypoint)
        pairs = self.pairs

        for index, leg in legs.items():
            self._vias.setdefault(pairs[index], []).insert(leg, key)

        return key

    def remove(self, key: int):
        """Removes the waypoint from all routes. A removed start or end takes its routes along;
        with one start and one end the next inner waypoint takes its place."""

        routes = self.routes
        del self.points[key]

        if len(routes) == 1 and len(routes[0]) > 2:
            self._set_route([other for other in routes[0] if other != key])
            return

        self.starts = [other for other in self.starts if other != key]
        self.ends = [other for other in self.ends if other != key]
        self._vias = {
            pair: [other for other in keys if other != key]
            for pair, keys in self._vias.items()
            if key not in pair
        }

    def legs_at(self, routes: list[Route | None], point: Point, tolerance: float) -> dict[int, int]:
        """Per route that passes within `tolerance` of the point, the leg there: leg k runs from
        the route's waypoint k to k + 1. Routes that run together with one of these within
        SPLIT_DISTANCE of the point, as just past where they split, are included too. Outdated
        routes are left out."""

        shown = {
            index: route
            for index, (keys, route) in enumerate(zip(self.routes, routes, strict=True))
            if route is not None and route.points and len(route.waypoint_indices) == len(keys)
        }
        nearest = {
            index: min(range(len(route.points)), key=lambda i: math.dist(route.points[i], point))
            for index, route in shown.items()
        }
        hit = {
            index
            for index, route in shown.items()
            if math.dist(route.points[nearest[index]], point) <= tolerance
        }
        close = [p for i in hit for p in shown[i].points if math.dist(p, point) <= SPLIT_DISTANCE]

        return {
            index: max(
                leg
                for leg, start in enumerate(route.waypoint_indices[:-1])
                if start <= nearest[index]
            )
            for index, route in shown.items()
            if index in hit
            or any(math.dist(p, q) <= SNAP_DISTANCE for p in route.points for q in close)
        }

    def _set_route(self, keys: list[int]):
        self.starts, self.ends = [keys[0]], [keys[-1]]
        self._vias = {(keys[0], keys[-1]): keys[1:-1]}

    def _new_key(self, waypoint: Waypoint) -> int:
        key = max(self.points, default=-1) + 1
        self.points[key] = waypoint

        return key
