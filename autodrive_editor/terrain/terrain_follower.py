from collections.abc import Callable

# Returns the terrain height at a map position (x, z), or None if
# there is no heightmap or the position is outside the map.
TerrainHeightProvider = Callable[[float, float], float | None]

Position = tuple[float, float, float]


class TerrainFollower:
    """Lets moved nodes follow the terrain.

    Each node keeps its distance above the terrain it had when the
    edit started, so nodes on the ground stay on the ground and nodes
    on bridges stay above it. Without terrain information the height
    is left unchanged.
    """

    def __init__(self, terrain_height_at: TerrainHeightProvider | None, nodes):
        self.terrain_height_at = terrain_height_at or (lambda x, z: None)
        self.starts: dict[int, Position] = {node.node_id: node.position for node in nodes}
        self._start_heights = {
            node.node_id: self.terrain_height_at(node.x, node.z) for node in nodes
        }

    def moved(self, place: Callable[[float, float], tuple[float, float]]) -> dict[int, Position]:
        """The new position of each node; `place` gives the new (x, z) for the one at the start."""

        return {
            node_id: self._moved(node_id, *place(x, z))
            for node_id, (x, _, z) in self.starts.items()
        }

    def _moved(self, node_id: int, x: float, z: float) -> Position:
        start_x, y, start_z = self.starts[node_id]
        start_height = self._start_heights[node_id]

        if start_height is not None and (x, z) != (start_x, start_z):
            height = self.terrain_height_at(x, z)

            if height is not None:
                y = height + (y - start_height)

        return x, y, z
