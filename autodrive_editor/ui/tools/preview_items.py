"""What a map tool draws over the map while it is used: lines and round handles. Loading data
clears the scene and deletes these items; they are created again when shown the next time."""

from collections.abc import Callable, Iterable

import shiboken6
from PySide6.QtCore import QLineF, QPoint, QPointF, Qt
from PySide6.QtGui import QBrush, QColor, QPainterPath, QPen
from PySide6.QtWidgets import QGraphicsEllipseItem, QGraphicsItem, QGraphicsPathItem

from autodrive_editor.rendering.screen_size import cosmetic_pen

GUIDE_COLOR = QColor(90, 90, 90)
BLOCKED_COLOR = QColor(230, 30, 30)
HANDLE_COLOR = QColor(30, 30, 30)
# Handle size and how far from its centre a press still grabs it, in pixels.
HANDLE_RADIUS = 6.0
HANDLE_GRAB_DISTANCE = 9.0


def is_alive_in_scene(item, scene) -> bool:
    return item is not None and shiboken6.isValid(item) and item.scene() is scene


def path_through(lines: Iterable, dot_radius: float = 0.0) -> QPainterPath:
    """A path along each line of (x, z) points, with a dot on each point if a radius is given."""

    path = QPainterPath()

    for line in lines:
        points = [QPointF(*point[:2]) for point in line]
        path.moveTo(points[0])

        for point in points[1:]:
            path.lineTo(point)

        for point in points if dot_radius else ():
            path.addEllipse(point, dot_radius, dot_radius)

    return path


class PreviewLine:
    """A line of the same width on screen at every zoom level."""

    def __init__(self, view, z_value: float):
        self._view = view
        self._z_value = z_value
        self._item: QGraphicsPathItem | None = None

    @property
    def path(self) -> QPainterPath | None:
        """The path in scene coordinates, None while hidden."""

        shown = is_alive_in_scene(self._item, self._view.scene()) and self._item.isVisible()

        return self._item.path() if shown else None

    def show(self, path: QPainterPath, color, width=2.0, style=Qt.DashLine, opacity=1.0):
        if not is_alive_in_scene(self._item, self._view.scene()):
            self._item = QGraphicsPathItem()
            self._item.setZValue(self._z_value)
            self._item.setAcceptedMouseButtons(Qt.NoButton)
            self._view.scene().addItem(self._item)

        color = color if isinstance(color, QColor) else QColor(*color)
        self._item.setPen(cosmetic_pen(color, width, style))
        self._item.setPath(path)
        self._item.setOpacity(opacity)
        self._item.setVisible(True)

    def hide(self):
        if is_alive_in_scene(self._item, self._view.scene()):
            self._item.setVisible(False)


def _default_look(index: int) -> tuple[QPen, bool]:
    return QPen(HANDLE_COLOR, 1.5), True


class PreviewHandles:
    """Round handles of the same size on screen at every zoom level."""

    def __init__(self, view, z_value: float):
        self._view = view
        self._z_value = z_value
        self.items: list[QGraphicsEllipseItem] = []

    def show(self, points, look: Callable[[int], tuple[QPen, bool]] = _default_look):
        """Shows a handle at each (x, z); look gives its pen and whether it is filled."""

        scene = self._view.scene()
        self.items = [item for item in self.items if is_alive_in_scene(item, scene)]

        while len(self.items) < len(points):
            radius = HANDLE_RADIUS
            item = QGraphicsEllipseItem(-radius, -radius, 2 * radius, 2 * radius)
            item.setFlag(QGraphicsItem.ItemIgnoresTransformations)
            item.setZValue(self._z_value)
            item.setAcceptedMouseButtons(Qt.NoButton)
            scene.addItem(item)
            self.items.append(item)

        for item in self.items[len(points) :]:
            item.setVisible(False)

        for index, (item, point) in enumerate(zip(self.items, points, strict=False)):
            pen, filled = look(index)
            item.setPen(pen)
            item.setBrush(QBrush(Qt.white if filled else Qt.NoBrush))
            item.setPos(*point)
            item.setVisible(True)

    def hide(self):
        self.show([])

    def is_at(self, point, view_position: QPoint) -> bool:
        """Whether a press at the view position grabs a handle at (x, z)."""

        handle = self._view.mapFromScene(QPointF(*point))

        return QLineF(handle, view_position).length() <= HANDLE_GRAB_DISTANCE
