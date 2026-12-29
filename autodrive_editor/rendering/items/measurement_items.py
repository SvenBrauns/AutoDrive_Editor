"""What a measurement draws on the map: its two points, the line between them and the result."""

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QPainter, QPen
from PySide6.QtWidgets import QGraphicsItem, QGraphicsLineItem

from autodrive_editor.rendering.screen_size import cosmetic_pen

HANDLE_RADIUS = 9.0
CROSS_SIZE = 5.0
START_COLOR = QColor(30, 170, 255, 230)
END_COLOR = QColor(255, 170, 30, 230)
LINE_COLOR = QColor(255, 255, 0, 230)
LABEL_COLOR = QColor(20, 20, 20, 220)
LABEL_BORDER_COLOR = QColor(255, 255, 255, 230)

LINE_Z_VALUE = 490.0
HANDLE_Z_VALUE = 500.0
LABEL_Z_VALUE = 510.0


class _ScreenItem(QGraphicsItem):
    """An item with a bold text in the middle, of the same size on screen at every zoom."""

    def __init__(self, z_value: float, font_px: int):
        super().__init__()

        self.setZValue(z_value)
        self.setFlag(QGraphicsItem.ItemIgnoresTransformations, True)
        self.setAcceptedMouseButtons(Qt.NoButton)
        self.setVisible(False)

        self.text = ""
        self.bounds = QRectF()
        self.font = QFont()
        self.font.setBold(True)
        self.font.setPixelSize(font_px)

    def boundingRect(self) -> QRectF:
        return self.bounds

    def _draw_text(self, painter: QPainter):
        painter.setPen(Qt.white)
        painter.setFont(self.font)
        painter.drawText(self.bounds, Qt.AlignCenter, self.text)


class MeasurementHandleItem(_ScreenItem):
    """Measurement point A or B."""

    def __init__(self, label: str, color: QColor):
        super().__init__(HANDLE_Z_VALUE, font_px=10)

        self.text = label
        self.color = color
        side = 2 * HANDLE_RADIUS + 4
        self.bounds = QRectF(-side / 2, -side / 2, side, side)

    def show_at(self, position: QPointF | None):
        """Hidden while there is no position."""

        self.setVisible(position is not None)

        if position is not None:
            self.setPos(position)

    def paint(self, painter: QPainter, option, widget=None):
        painter.setRenderHint(QPainter.Antialiasing, True)
        painter.setPen(QPen(Qt.white, 1.5))
        painter.setBrush(self.color)
        painter.drawEllipse(QPointF(0, 0), HANDLE_RADIUS, HANDLE_RADIUS)

        painter.setPen(Qt.white)
        painter.drawLine(-CROSS_SIZE, 0.0, CROSS_SIZE, 0.0)
        painter.drawLine(0.0, -CROSS_SIZE, 0.0, CROSS_SIZE)

        self._draw_text(painter)


class MeasurementLineItem(QGraphicsLineItem):
    """The line between the two points, of the same width on screen at every zoom."""

    def __init__(self):
        super().__init__()

        self.setZValue(LINE_Z_VALUE)
        self.setAcceptedMouseButtons(Qt.NoButton)
        self.setPen(cosmetic_pen(LINE_COLOR, 2.0, Qt.DashLine))

    def paint(self, painter: QPainter, option, widget=None):
        painter.setRenderHint(QPainter.Antialiasing, True)
        super().paint(painter, option, widget)


class MeasurementResultItem(_ScreenItem):
    """The label with the measured distance or angle."""

    def __init__(self):
        super().__init__(LABEL_Z_VALUE, font_px=12)

    def show_text(self, text: str, position: QPointF):
        self.prepareGeometryChange()

        self.text = text
        size = QFontMetricsF(self.font).boundingRect(text)
        self.bounds = QRectF(0, 0, size.width() + 16, size.height() + 8)
        self.bounds.moveCenter(QPointF(0, 0))
        self.setPos(position)
        self.setVisible(True)
        self.update()

    def paint(self, painter: QPainter, option, widget=None):
        painter.setRenderHint(QPainter.Antialiasing, True)
        painter.setPen(LABEL_BORDER_COLOR)
        painter.setBrush(LABEL_COLOR)
        painter.drawRoundedRect(self.bounds, 4.0, 4.0)

        self._draw_text(painter)
