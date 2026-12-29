import math

from PySide6.QtCore import QObject, QPoint, QPointF, QRectF, QTimer, Signal
from PySide6.QtWidgets import QGraphicsView


class ViewZoomController(QObject):
    """Zooms the view at the mouse position and reports the visible scene area."""

    zoom_changed = Signal(float)

    visible_scene_rect_changed = Signal(QRectF)

    ZOOM_FACTOR = 1.15
    MIN_ZOOM = 0.02
    MAX_ZOOM = 50.0

    VIEWPORT_UPDATE_DELAY_MS = 50
    ZOOM_COMPARISON_TOLERANCE = 0.000001

    def __init__(self, view: QGraphicsView, parent=None):
        super().__init__(parent)

        self.view = view

        self._viewport_update_timer = QTimer(self)
        self._viewport_update_timer.setSingleShot(True)
        self._viewport_update_timer.setInterval(self.VIEWPORT_UPDATE_DELAY_MS)
        self._viewport_update_timer.timeout.connect(self.emit_visible_scene_rect)

        for scroll_bar in (view.horizontalScrollBar(), view.verticalScrollBar()):
            scroll_bar.valueChanged.connect(self.schedule_viewport_update)

    @property
    def zoom_level(self) -> float:
        view_transform = self.view.transform()

        return math.hypot(view_transform.m11(), view_transform.m12())

    def set_zoom_level(self, zoom_level: float, anchor: QPoint | None = None):
        """Zooms around the anchor in the view, by default the middle of the map."""

        target_zoom = max(self.MIN_ZOOM, min(float(zoom_level), self.MAX_ZOOM))
        scale_factor = target_zoom / self.zoom_level

        if abs(scale_factor - 1.0) < self.ZOOM_COMPARISON_TOLERANCE:
            return

        if anchor is None:
            anchor = self.view.viewport().rect().center()

        scene_position = self.view.mapToScene(anchor)
        self.view.scale(scale_factor, scale_factor)
        movement = self.view.mapToScene(anchor) - scene_position
        self.view.translate(movement.x(), movement.y())

        self.notify_transform_changed()

    def zoom_step(self, zoom_in: bool, anchor: QPoint | None = None):
        """Zooms one wheel step."""

        factor = self.ZOOM_FACTOR if zoom_in else 1.0 / self.ZOOM_FACTOR
        self.set_zoom_level(self.zoom_level * factor, anchor)

    def zoom_to_points(self, points: list[QPointF], max_zoom: float, margin: int):
        """Fits the points into the map with a margin in pixels, keeping the rotation, but
        zooms in no further than max_zoom."""

        transform = self.view.transform()
        mapped = [transform.map(point) for point in points]
        xs = [point.x() for point in mapped]
        ys = [point.y() for point in mapped]
        viewport = self.view.viewport().rect()
        target = max_zoom

        for extent, room in (
            (max(xs) - min(xs), viewport.width()),
            (max(ys) - min(ys), viewport.height()),
        ):
            if extent > 0:
                target = min(target, self.zoom_level * max(room - 2 * margin, 1) / extent)

        center = transform.inverted()[0].map(
            QPointF((min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2)
        )
        self.set_zoom_level(target)
        self.view.centerOn(center)

    def get_visible_scene_rect(self) -> QRectF:
        return self.view.mapToScene(self.view.viewport().rect()).boundingRect()

    def notify_transform_changed(self):
        self.zoom_changed.emit(self.zoom_level)

        self.schedule_viewport_update()

    def schedule_viewport_update(self, *args):
        self._viewport_update_timer.start()

    def emit_visible_scene_rect(self):
        self.visible_scene_rect_changed.emit(self.get_visible_scene_rect())
