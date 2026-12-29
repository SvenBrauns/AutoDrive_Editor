from collections.abc import Callable

from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QMouseEvent

from autodrive_editor.editing.operations.parallel_lane import ParallelLaneOperation
from autodrive_editor.i18n import tr
from autodrive_editor.ui.tools.preview_items import PreviewLine, path_through
from autodrive_editor.ui.tools.select_tool import SelectTool


class ParallelLaneTool(SelectTool):
    """Shows the lanes beside the selected roads as a dashed preview that follows the pointer.
    A click or Enter creates them; left dragging pans. The roads are selected as with the Select
    tool: right-drag box, Shift+right-drag lasso, Ctrl+click toggles a node; a right-click
    without dragging clears the selection."""

    def __init__(
        self,
        view,
        selection_coordinator,
        operation: ParallelLaneOperation,
        color_provider: Callable[[], tuple[int, int, int]],
        node_diameter: float,
        z_value: float,
    ):
        super().__init__(view, selection_coordinator)

        self.operation = operation
        self._color_provider = color_provider
        self._node_diameter = node_diameter
        self._active = False
        self.preview = PreviewLine(view, z_value)

        operation.preview_changed.connect(self._update_preview)

    def activate(self):
        self._active = True
        self._update_preview()

    def deactivate(self):
        super().deactivate()

        self._active = False
        self._update_preview()

    def mouse_move(self, event: QMouseEvent) -> bool:
        if not super().mouse_move(event):
            self.operation.pointer_moved(event.position().toPoint())

        return True

    def mouse_release(self, event: QMouseEvent) -> bool:
        area_dragged = self._area.drag_active
        handled = super().mouse_release(event)

        if event.button() == Qt.RightButton and not area_dragged:
            self.selection_coordinator.node_selection.clear()

        return handled

    def click(self, event: QMouseEvent):
        position = event.position().toPoint()

        if event.modifiers() & Qt.ControlModifier:
            self.selection_coordinator.handle_click(position, event.modifiers())
        else:
            self.operation.pointer_moved(position)
            self.operation.apply()

    def confirm(self) -> bool:
        return self.operation.apply()

    def status_hint(self) -> str | None:
        return tr(
            "Right-drag or Ctrl+click selects the road, then point beside it. "
            "A click or Enter creates the lane"
        )

    def hover_cursor(self, view_position: QPoint) -> Qt.CursorShape:
        return Qt.CrossCursor

    def _update_preview(self):
        lanes = self.operation.preview_lanes() if self._active else []

        if lanes:
            path = path_through(lanes, dot_radius=self._node_diameter / 2)
            self.preview.show(path, self._color_provider())
        else:
            self.preview.hide()
