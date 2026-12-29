from collections.abc import Callable

from PySide6.QtCore import QPoint
from PySide6.QtGui import QMouseEvent

from autodrive_editor.editing.operations.field_ring import FieldRingOperation
from autodrive_editor.editing.path_shapes import Point
from autodrive_editor.ui.tools.node_click_tool import NodeClickTool
from autodrive_editor.ui.tools.preview_items import PreviewLine, path_through


class FieldRingTool(NodeClickTool):
    """The Field ring task of the Generate tool: shows the ring of the field under the pointer
    as a dashed line; a click creates it. Left dragging pans."""

    def __init__(
        self,
        view,
        operation: FieldRingOperation,
        color_provider: Callable[[], tuple[int, int, int]],
        z_value: float,
    ):
        super().__init__(
            view,
            lambda position: operation.create_at(*self._map_position(position)),
            operation.hint,
            is_target=lambda position: bool(operation.rings_at(*self._map_position(position))),
        )

        self.operation = operation
        self._color_provider = color_provider
        self.preview = PreviewLine(view, z_value)

    def deactivate(self):
        super().deactivate()
        self._show_rings([])

    def mouse_move(self, event: QMouseEvent) -> bool:
        handled = super().mouse_move(event)

        if not self._pan.is_dragging:
            position = self._map_position(event.position().toPoint())
            self._show_rings(self.operation.rings_at(*position))

        return handled

    def mouse_leave(self):
        super().mouse_leave()
        self._show_rings([])

    def _map_position(self, view_position: QPoint) -> Point:
        position = self.view.mapToScene(view_position)

        return position.x(), position.y()

    def _show_rings(self, rings: list[list[Point]]):
        if rings:
            closed = [[*ring, ring[0]] for ring in rings]
            self.preview.show(path_through(closed), self._color_provider())
        else:
            self.preview.hide()
