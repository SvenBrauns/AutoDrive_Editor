from collections.abc import Callable

from PySide6.QtCore import QPoint, QPointF, Qt
from PySide6.QtGui import QColor, QMouseEvent, QPainterPath, QPen, QPolygonF
from PySide6.QtWidgets import QGraphicsPathItem

from autodrive_editor.editing.operations.field_ring import FieldRingOperation
from autodrive_editor.editing.path_shapes import Point
from autodrive_editor.ui.tools.map_tool import is_alive_in_scene
from autodrive_editor.ui.tools.node_click_tool import NodeClickTool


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
        self._z_value = z_value
        self._item: QGraphicsPathItem | None = None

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

    @property
    def preview_path(self) -> QPainterPath | None:
        """The dashed preview in scene coordinates, if it is shown."""

        item = self._item if is_alive_in_scene(self._item, self.view.scene()) else None

        return item.path() if item is not None and item.isVisible() else None

    def _map_position(self, view_position: QPoint) -> Point:
        position = self.view.mapToScene(view_position)

        return position.x(), position.y()

    def _show_rings(self, rings: list[list[Point]]):
        if not is_alive_in_scene(self._item, self.view.scene()):
            if not rings:
                return

            self._item = QGraphicsPathItem()
            self._item.setZValue(self._z_value)
            self._item.setAcceptedMouseButtons(Qt.NoButton)
            self.view.scene().addItem(self._item)

        path = QPainterPath()

        for ring in rings:
            path.addPolygon(QPolygonF([QPointF(*point) for point in ring]))
            path.closeSubpath()

        pen = QPen(QColor(*self._color_provider()), 2.0, Qt.DashLine)
        pen.setCosmetic(True)
        self._item.setPen(pen)
        self._item.setPath(path)
        self._item.setVisible(bool(rings))
