from collections.abc import Callable

from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QMouseEvent

from autodrive_editor.editing.operations.connect_nodes import ConnectNodesOperation
from autodrive_editor.i18n import tr
from autodrive_editor.model.connections import ConnectionType
from autodrive_editor.ui.tools.map_tool import MapTool
from autodrive_editor.ui.tools.preview_items import PreviewLine, path_through


class ConnectNodesTool(MapTool):
    """Click nodes one after another to connect them with one
    connection type; a click on free ground or a connection adds a node
    there. A dashed line shows the next connection. Left dragging pans;
    Esc or a right-click ends the chain."""

    def __init__(
        self,
        view,
        connect_nodes_operation: ConnectNodesOperation,
        connection_type: ConnectionType,
        color_provider: Callable[[], tuple[int, int, int]],
        z_value: float,
    ):
        super().__init__(view)

        self.connect_nodes_operation = connect_nodes_operation
        self.connection_type = connection_type

        # Read on every update, so display option changes apply.
        self._color_provider = color_provider
        self.preview = PreviewLine(view, z_value)

    def deactivate(self):
        super().deactivate()

        self.connect_nodes_operation.end_chain()
        self.preview.hide()

    def mouse_move(self, event: QMouseEvent) -> bool:
        if not self._continue_pan(event):
            self._update_preview(event.position().toPoint())

        return True

    def click(self, event: QMouseEvent):
        position = event.position().toPoint()
        self.connect_nodes_operation.click(position, self.connection_type)
        self._update_preview(position)

    def cancel(self) -> bool:
        cancelled = self.connect_nodes_operation.end_chain()
        self.preview.hide()

        return cancelled

    def status_hint(self) -> str | None:
        return tr(
            "Click nodes, free ground or connections one after another. The same type removes a "
            "connection. Esc or right-click finishes"
        )

    def hover_cursor(self, view_position: QPoint) -> Qt.CursorShape:
        over_node = self.view.has_node_at(view_position)

        return Qt.PointingHandCursor if over_node else Qt.CrossCursor

    def _update_preview(self, view_position: QPoint):
        start = self.connect_nodes_operation.start_node

        if start is None:
            self.preview.hide()
            return

        end = self.view.mapToScene(view_position).toTuple()
        self.preview.show(path_through([[(start.x, start.z), end]]), self._color_provider())
