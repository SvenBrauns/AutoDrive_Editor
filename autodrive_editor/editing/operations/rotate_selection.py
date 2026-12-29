import math

from PySide6.QtCore import QPointF, Signal

from autodrive_editor.editing.commands.move_nodes import MoveNodesCommand, NodePosition
from autodrive_editor.editing.edit_context import EditContext, EditOperation
from autodrive_editor.i18n import tr
from autodrive_editor.model.autodrive_data import NodeData
from autodrive_editor.terrain.terrain_follower import TerrainFollower


class RotateSelectionOperation(EditOperation):
    """Rotates the selected nodes around their average center.

    Every mouse move pushes a MoveNodesCommand with the same merge key,
    so a whole rotation is a single undo step.
    """

    MIN_NODE_COUNT = 2
    DEFAULT_SNAP_ANGLE = 15.0

    # Emitted when the selection or node positions change, so the
    # rotation ring can follow.
    target_changed = Signal()

    def __init__(self, context: EditContext, parent=None):
        super().__init__(context, parent)

        # Step in degrees while Shift snaps the rotation.
        self.snap_angle = self.DEFAULT_SNAP_ANGLE

        self._reset_state()

        self.node_selection.selection_changed.connect(
            lambda node_ids, primary_node_id: self.target_changed.emit()
        )

        self.edit_history.data_changed.connect(lambda data_change: self.target_changed.emit())

    @property
    def is_rotating(self) -> bool:
        return self._follower is not None

    def rotation_target(self) -> tuple[QPointF, float] | None:
        """Returns the average center of the selected nodes and the
        largest distance of a selected node from it, or None if fewer
        than two nodes are selected."""

        nodes = self._selected_nodes()

        if len(nodes) < self.MIN_NODE_COUNT:
            return None

        center_x = sum(node.x for node in nodes) / len(nodes)
        center_z = sum(node.z for node in nodes) / len(nodes)

        radius = max(math.hypot(node.x - center_x, node.z - center_z) for node in nodes)

        return (QPointF(center_x, center_z), radius)

    def _selected_nodes(self) -> list[NodeData]:
        autodrive_data = self.autodrive_data_provider()
        nodes = autodrive_data.nodes if autodrive_data is not None else {}

        return [nodes[i] for i in self.node_selection.selected_node_ids if i in nodes]

    def begin_rotation(self, scene_position: QPointF) -> bool:
        """Starts a rotation grabbed at the given scene position.
        Returns False if the selection cannot be rotated."""

        self._end_rotation()

        if self.edit_history.history_locked:
            return False

        target = self.rotation_target()

        if target is None:
            return False

        self._center, _ = target
        self._start_angle = self._angle_to(scene_position)
        self._follower = TerrainFollower(self.terrain_height_at, self._selected_nodes())
        # Each rotation merges with itself only.
        self._merge_key = object()
        self._autodrive_data = self.autodrive_data_provider()

        return True

    def update_rotation(self, scene_position: QPointF, snap: bool = False) -> float | None:
        """Rotates the selection so the grabbed point follows the
        mouse. Returns the rotation angle in degrees."""

        if not self.is_rotating:
            return None

        if not self._rotated:
            self.edit_history.set_history_locked(True)

            self._rotated = True

        angle = math.degrees(self._angle_to(scene_position) - self._start_angle)

        # Shows -180..180 instead of e.g. 350 for small left turns.
        angle = (angle + 180.0) % 360.0 - 180.0

        if snap:
            angle = round(angle / self.snap_angle) * self.snap_angle

        self._angle = angle

        self._push_positions(self._rotated_positions(angle))

        self.status_changed.emit(tr("Rotation: {angle:.1f}°", angle=angle))

        return angle

    def finish_rotation(self):
        if self._rotated:
            self.status_changed.emit(
                tr(
                    "{count} nodes rotated by {angle:.1f}°",
                    count=len(self._follower.starts),
                    angle=self._angle,
                )
            )

        self._end_rotation()

    def cancel_rotation(self):
        if self._rotated:
            # Rotating back to the start merges into the rotation's
            # command, which then becomes obsolete and disappears.
            self._push_positions(self._follower.starts)

            self.status_changed.emit(tr("Rotation cancelled"))

        self._end_rotation()

    def _rotated_positions(self, angle_degrees: float) -> dict[int, NodePosition]:
        cos_angle = math.cos(math.radians(angle_degrees))
        sin_angle = math.sin(math.radians(angle_degrees))
        center_x, center_z = self._center.x(), self._center.y()

        def rotated(x: float, z: float) -> tuple[float, float]:
            x, z = x - center_x, z - center_z

            return (
                center_x + x * cos_angle - z * sin_angle,
                center_z + x * sin_angle + z * cos_angle,
            )

        return self._follower.moved(rotated)

    def _push_positions(self, positions: dict[int, NodePosition]):
        text = tr("Rotate {count} nodes", count=len(positions))
        self.edit_history.push(
            MoveNodesCommand(self._autodrive_data, positions, text, self._merge_key)
        )

    def _angle_to(self, scene_position: QPointF) -> float:
        return math.atan2(
            scene_position.y() - self._center.y(), scene_position.x() - self._center.x()
        )

    def _end_rotation(self):
        if self._rotated:
            self.edit_history.set_history_locked(False)

        self._reset_state()

    def _reset_state(self):
        self._center = QPointF()
        self._start_angle = 0.0
        self._angle = 0.0
        self._follower: TerrainFollower | None = None
        self._merge_key = None
        self._autodrive_data = None
        self._rotated = False
