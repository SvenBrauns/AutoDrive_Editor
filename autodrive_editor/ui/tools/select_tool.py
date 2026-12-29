from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QMouseEvent, QPainterPath

from autodrive_editor.i18n import tr
from autodrive_editor.selection.selection_coordinator import SelectionCoordinator
from autodrive_editor.ui.tools.area_drag_tool import AreaDragTool


class SelectTool(AreaDragTool):
    """Left click selects a node, Ctrl + left click toggles it. A double-click selects the
    whole road piece, Ctrl + double-click adds it.
    Right dragging selects all nodes in a box, Shift + right dragging
    in a freehand lasso. Left dragging pans."""

    def __init__(self, view, selection_coordinator: SelectionCoordinator):
        super().__init__(view)

        self.selection_coordinator = selection_coordinator
        self._area.area_preview_requested.connect(selection_coordinator.handle_area_preview)
        self._area.area_preview_cleared.connect(selection_coordinator.clear_area_preview)

        # The release after a double-click must not select the single node again.
        self._double_clicked = False

    def area_selected(self, path: QPainterPath, modifiers):
        self.selection_coordinator.handle_area(path, modifiers)

    def mouse_double_click(self, event: QMouseEvent) -> bool:
        if event.button() != Qt.LeftButton:
            return False

        self._double_clicked = True
        self.selection_coordinator.handle_double_click(
            event.position().toPoint(), event.modifiers()
        )

        return True

    def click(self, event: QMouseEvent):
        if self._double_clicked:
            self._double_clicked = False
        else:
            self.selection_coordinator.handle_click(event.position().toPoint(), event.modifiers())

    def status_hint(self) -> str | None:
        return tr(
            "Click selects a node, Ctrl+click toggles, double-click selects the road piece, "
            "right-drag selects an area, Shift+right-drag draws a lasso"
        )

    def hover_cursor(self, view_position: QPoint) -> Qt.CursorShape:
        return Qt.ArrowCursor if self.view.has_node_at(view_position) else Qt.OpenHandCursor
