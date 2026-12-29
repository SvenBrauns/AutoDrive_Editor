import math

from PySide6.QtCore import QLineF, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QTransform
from PySide6.QtWidgets import QGraphicsItem

from autodrive_editor.rendering.screen_size import cosmetic_pen


class MapGridItem(QGraphicsItem):
    """The configurable grid drawn over the map."""

    Z_VALUE = -900.0

    GRID_COLOR = QColor(255, 255, 255, 90)

    MAX_VISIBLE_LINES = 4000

    def __init__(self, grid_rect: QRectF, spacing: float, rotation_angle: float):
        super().__init__()

        self.setZValue(self.Z_VALUE)
        self.setAcceptedMouseButtons(Qt.NoButton)

        self.grid_rect = grid_rect
        self.spacing = spacing
        self.rotation_angle = rotation_angle

    def boundingRect(self) -> QRectF:
        return self.grid_rect

    def set_grid_rect(self, grid_rect: QRectF):
        self.prepareGeometryChange()
        self.grid_rect = grid_rect

    def set_grid(self, spacing: float, rotation_angle: float):
        self.spacing = spacing
        self.rotation_angle = rotation_angle
        self.update()

    def paint(self, painter: QPainter, option, widget=None):
        exposed = option.exposedRect.intersected(self.grid_rect)

        if exposed.isEmpty():
            return

        # The exposed area in the coordinates of the rotated grid.
        area = QTransform().rotate(-self.rotation_angle).mapRect(exposed)
        line_count = (area.width() + area.height()) / self.spacing
        spacing = self.spacing * max(1, math.ceil(line_count / self.MAX_VISIBLE_LINES))

        painter.setClipRect(self.grid_rect)
        painter.setPen(cosmetic_pen(self.GRID_COLOR, 1.0))
        painter.rotate(self.rotation_angle)

        top, bottom, left, right = area.top(), area.bottom(), area.left(), area.right()
        painter.drawLines([QLineF(x, top, x, bottom) for x in _steps(left, right, spacing)])
        painter.drawLines([QLineF(left, z, right, z) for z in _steps(top, bottom, spacing)])


def _steps(start: float, end: float, spacing: float) -> list[float]:
    """The grid lines from the last one before start up to end."""

    first, last = math.floor(start / spacing), math.floor(end / spacing)

    return [index * spacing for index in range(first, last + 1)]
