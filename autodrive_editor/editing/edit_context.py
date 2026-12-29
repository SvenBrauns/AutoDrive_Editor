from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING

from PySide6.QtCore import QObject, QPoint, Signal

from autodrive_editor.editing.edit_history import EditHistory
from autodrive_editor.model.autodrive_data import AutoDriveData, NodeData
from autodrive_editor.terrain.terrain_follower import TerrainHeightProvider

if TYPE_CHECKING:
    from autodrive_editor.selection.node_selection import NodeSelection
    from autodrive_editor.selection.selection_coordinator import SelectionCoordinator
    from autodrive_editor.ui.map_view.map_view import MapView


@dataclass(frozen=True)
class EditContext:
    """The parts of the editor that edit operations work with. Tests leave
    out what an operation does not use."""

    edit_history: EditHistory
    autodrive_data_provider: Callable[[], AutoDriveData | None]
    view: MapView | None = None
    selection_coordinator: SelectionCoordinator | None = None
    node_selection: NodeSelection | None = None
    terrain_height_at: TerrainHeightProvider | None = None
    # Grid snapping of a map position.
    snap_point: Callable[[float, float], tuple[float, float]] | None = None
    # Rotation of the grid in degrees; its axes are the ones for axis locking.
    grid_rotation: Callable[[], float] | None = None


class EditOperation(QObject):
    """Base class of the editing workflows. Each change goes through the
    edit history; messages for the status bar go through status_changed."""

    status_changed = Signal(str)

    def __init__(self, context: EditContext, parent=None):
        super().__init__(parent)

        self.context = context
        self.edit_history = context.edit_history
        self.autodrive_data_provider = context.autodrive_data_provider
        self.view = context.view
        self.selection_coordinator = context.selection_coordinator
        self.node_selection = context.node_selection
        self.terrain_height_at = context.terrain_height_at
        self.snap_point = context.snap_point
        self.grid_rotation = context.grid_rotation

    def editable_data(self) -> AutoDriveData | None:
        """The loaded data, or None while a drag locks it."""

        return None if self.edit_history.history_locked else self.autodrive_data_provider()

    def editable_node_at(self, view_position: QPoint) -> tuple[AutoDriveData, NodeData] | None:
        """The loaded data and the node at the view position, if there is one to edit."""

        autodrive_data = self.editable_data()

        if autodrive_data is None:
            return None

        node = self.selection_coordinator.get_node_at(view_position)

        return None if node is None else (autodrive_data, node)
