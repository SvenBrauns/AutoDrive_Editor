from PySide6.QtCore import QObject, QPoint, QRect, Signal
from PySide6.QtGui import QColor, QPainterPath, QPolygonF
from PySide6.QtWidgets import QApplication, QGraphicsView, QRubberBand

from autodrive_editor.ui.tools.preview_items import PreviewLine


class AreaSelectionController(QObject):
    """Draws the box (or a freehand lasso) while right dragging and reports the selected area
    as a scene path, so selection also works with a rotated view.
    """

    LASSO_COLOR = QColor(51, 153, 255)
    LASSO_Z_VALUE = 10_000.0

    area_requested = Signal(object, object)

    area_preview_requested = Signal(object, object)

    area_preview_cleared = Signal()

    def __init__(self, view: QGraphicsView, parent=None):
        super().__init__(parent)

        self.view = view
        self.drag_active = False

        # The pressed position and, for the lasso, all positions since.
        self._points: list[QPoint] = []
        self._lasso = False

        self._rubber_band = QRubberBand(QRubberBand.Rectangle, self.view.viewport())
        self._rubber_band.hide()
        self._lasso_line = PreviewLine(view, self.LASSO_Z_VALUE)

    def begin(self, press_position: QPoint, lasso: bool = False):
        """Starts a box, or a freehand lasso that follows the mouse."""

        self.cancel()

        self._points = [press_position]
        self._lasso = lasso

    def handle_drag(self, position: QPoint, modifiers):
        self._points = [*self._points, position] if self._lasso else [self._points[0], position]

        if not self.drag_active:
            distance = (position - self._points[0]).manhattanLength()

            if distance < QApplication.startDragDistance():
                return

            self.drag_active = True

        path = self._area_path()

        if self._lasso:
            self._lasso_line.show(path, self.LASSO_COLOR, width=1.5)
        else:
            self._rubber_band.setGeometry(self._box())
            self._rubber_band.show()

        self.area_preview_requested.emit(path, modifiers)

    def finish(self, modifiers):
        path = self._area_path() if self.drag_active else None

        if path is not None:
            self.area_requested.emit(path, modifiers)

        self.cancel()

    def cancel(self):
        self._rubber_band.hide()
        self._lasso_line.hide()

        if self.drag_active:
            self.drag_active = False
            self.area_preview_cleared.emit()

    def _box(self) -> QRect:
        return QRect(self._points[0], self._points[-1]).normalized()

    def _area_path(self) -> QPainterPath:
        if self._lasso:
            polygon = QPolygonF([self.view.mapToScene(point) for point in self._points])
        else:
            polygon = self.view.mapToScene(self._box())

        path = QPainterPath()
        path.addPolygon(polygon)
        path.closeSubpath()

        return path
