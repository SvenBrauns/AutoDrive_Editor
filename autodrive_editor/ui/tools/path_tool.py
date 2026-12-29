from collections.abc import Callable

from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QMouseEvent

from autodrive_editor.editing.operations.create_path import CreatePathOperation
from autodrive_editor.editing.path_shapes import PathShape
from autodrive_editor.i18n import tr
from autodrive_editor.model.connections import ConnectionType
from autodrive_editor.ui.tools.interaction_mode import InteractionMode
from autodrive_editor.ui.tools.map_tool import MapTool
from autodrive_editor.ui.tools.preview_items import (
    GUIDE_COLOR,
    PreviewHandles,
    PreviewLine,
    path_through,
)

HINTS = {
    PathShape.LINE: tr("Click start and end (node or free ground). Esc finishes"),
    PathShape.BEZIER: tr("Click start and end, then drag the handles. Enter creates the curve"),
    PathShape.ARC: tr("Click start and end, then drag the handle. Enter creates the arc"),
}


class PathTool(MapTool):
    """Draws a line, Bézier curve or circular arc of evenly spaced nodes.
    A dashed preview shows the new nodes; curve handles are dragged with
    the left button. Left dragging elsewhere pans."""

    def __init__(
        self,
        view,
        operation: CreatePathOperation,
        shapes: dict[InteractionMode, PathShape],
        color_provider: Callable[[ConnectionType], tuple[int, int, int]],
        node_diameter: float,
        z_value: float,
    ):
        super().__init__(view)

        self.operation = operation
        self.shapes = shapes
        self._color_provider = color_provider
        self._node_diameter = node_diameter

        self._active = False
        self._mouse_position: QPoint | None = None
        self._dragged_handle: int | None = None

        self.preview = PreviewLine(view, z_value)
        self._guide = PreviewLine(view, z_value)
        self._handles = PreviewHandles(view, z_value + 1)

        operation.preview_changed.connect(self._update_preview)
        view.interaction_mode_changed.connect(self._change_shape)

    @property
    def shape(self) -> PathShape:
        return self.shapes[self.view.interaction_mode]

    def activate(self):
        self._active = True
        self.operation.set_shape(self.shape)

    def _change_shape(self, mode: InteractionMode):
        """The view keeps this tool when only the shape changes; the path stays."""

        if self._active and mode in self.shapes:
            self.operation.change_shape(self.shapes[mode])

    def deactivate(self):
        super().deactivate()

        self._active = False
        self._dragged_handle = None
        self.operation.reset()
        self._update_preview()

    def mouse_press(self, event: QMouseEvent) -> bool:
        if event.button() != Qt.LeftButton:
            return False

        self._dragged_handle = self._handle_at(event.position().toPoint())

        if self._dragged_handle is None:
            self._begin_pan(event)

        return True

    def mouse_move(self, event: QMouseEvent) -> bool:
        position = event.position().toPoint()
        self._mouse_position = position

        if self._dragged_handle is not None and event.buttons() & Qt.LeftButton:
            scene_position = self.view.mapToScene(position)
            self.operation.move_handle(self._dragged_handle, scene_position.x(), scene_position.y())

        elif not self._continue_pan(event):
            self._update_preview()

        return True

    def mouse_release(self, event: QMouseEvent) -> bool:
        if event.button() != Qt.LeftButton:
            return False

        if self._dragged_handle is not None:
            self._dragged_handle = None
            return True

        return super().mouse_release(event)

    def click(self, event: QMouseEvent):
        self.operation.click(event.position().toPoint())

    def cancel(self) -> bool:
        return self.operation.cancel()

    def confirm(self) -> bool:
        return self.operation.apply()

    def status_hint(self) -> str | None:
        return HINTS[self.shape]

    def cursor_at(self, view_position: QPoint) -> Qt.CursorShape:
        if self._dragged_handle is not None:
            return Qt.ClosedHandCursor

        return super().cursor_at(view_position)

    def hover_cursor(self, view_position: QPoint) -> Qt.CursorShape:
        if self._handle_at(view_position) is not None:
            return Qt.OpenHandCursor

        over_node = self.view.has_node_at(view_position)

        return Qt.PointingHandCursor if over_node else Qt.CrossCursor

    def _handle_at(self, view_position: QPoint) -> int | None:
        for index, handle in enumerate(self.operation.handles):
            if self._handles.is_at(handle, view_position):
                return index

        return None

    def _update_preview(self):
        points = self._preview_points() if self._active else []

        if not points:
            self.preview.hide()
            self._guide.hide()
            self._handles.hide()
            return

        color = self._color_provider(self.operation.options.connection_type)
        self.preview.show(path_through([points], dot_radius=self._node_diameter / 2), color)

        # Thin lines from the curve ends to the Bézier control points.
        handles = self.operation.handles
        start, end = self.operation.start, self.operation.end
        guides = []

        if self.shape == PathShape.BEZIER and handles and start and end:
            guides = [[(start.x, start.z), handles[0]], [(end.x, end.z), handles[-1]]]

        self._guide.show(path_through(guides), GUIDE_COLOR, 1.0, Qt.DotLine)
        self._handles.show(handles)

    def _preview_points(self):
        mouse_end = None

        if self._mouse_position is not None and not self.operation.is_adjusting:
            mouse_end = self.operation.end_at(self._mouse_position)

        return self.operation.preview_points(mouse_end)
