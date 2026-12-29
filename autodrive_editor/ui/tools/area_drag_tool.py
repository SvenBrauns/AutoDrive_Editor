from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QMouseEvent, QPainterPath

from autodrive_editor.ui.map_view.area_selection import AreaSelectionController
from autodrive_editor.ui.tools.map_tool import MapTool


class AreaDragTool(MapTool):
    """Right dragging draws a box, or with Shift a lasso, and passes it to area_selected()."""

    RIGHT_CLICK_CANCELS = False

    def __init__(self, view, *args, **kwargs):
        super().__init__(view, *args, **kwargs)

        self._area = AreaSelectionController(view=view, parent=view)
        self._area.area_requested.connect(self.area_selected)
        self._area_pressed = False

    def area_selected(self, path: QPainterPath, modifiers: Qt.KeyboardModifiers):
        raise NotImplementedError

    def deactivate(self):
        super().deactivate()
        self._cancel_area()

    def mouse_press(self, event: QMouseEvent) -> bool:
        if event.button() != Qt.RightButton:
            return super().mouse_press(event)

        self._area_pressed = True
        self._area.begin(
            event.position().toPoint(), lasso=bool(event.modifiers() & Qt.ShiftModifier)
        )

        return True

    def mouse_move(self, event: QMouseEvent) -> bool:
        if not (self._area_pressed and event.buttons() & Qt.RightButton):
            return super().mouse_move(event)

        self._area.handle_drag(event.position().toPoint(), event.modifiers())

        return True

    def mouse_release(self, event: QMouseEvent) -> bool:
        if not (self._area_pressed and event.button() == Qt.RightButton):
            return super().mouse_release(event)

        self._area_pressed = False
        self._area.finish(event.modifiers())

        return True

    def cancel(self) -> bool:
        if not self._area_pressed:
            return False

        self._cancel_area()

        return True

    def cursor_at(self, view_position: QPoint) -> Qt.CursorShape:
        return Qt.CrossCursor if self._area.drag_active else super().cursor_at(view_position)

    def _cancel_area(self):
        self._area_pressed = False
        self._area.cancel()
