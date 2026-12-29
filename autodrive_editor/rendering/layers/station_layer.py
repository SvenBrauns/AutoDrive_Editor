from PySide6.QtCore import QPointF
from PySide6.QtGui import QColor, QPainter, QPolygonF, QTransform

from autodrive_editor.file_io.savegame_stations import Stop
from autodrive_editor.rendering.display_style import DisplayStyle
from autodrive_editor.rendering.layers.map_layer_item import BOUNDS_MARGIN, MapLayerItem
from autodrive_editor.rendering.screen_size import cosmetic_pen, screen_size, view_scale

# Arrow pointing up, 1 long, centred on the stop: tip, right corner, notch, left corner.
ARROW = QPolygonF([QPointF(0, -0.5), QPointF(0.35, 0.5), QPointF(0, 0.25), QPointF(-0.35, 0.5)])


class StationLayerItem(MapLayerItem):
    """An arrow at each stop of the stations in the savegame, along its lane, below the network."""

    COVERS_NETWORK = False

    def __init__(self, display_style: DisplayStyle):
        super().__init__(display_style, display_style.station_z)

        self.stops: list[Stop] = []
        self.headings: dict[Stop, float] = {}

    def set_stops(self, stops: list[Stop], headings: dict[Stop, float] | None = None):
        """headings: the arrow angle by stop, if not the stop's own heading."""

        self.stops = list(stops)
        self.headings = dict(headings or {})
        positions = QPolygonF([QPointF(x, z) for x, _, z in (stop.position for stop in stops)])
        # Room for the arrows, which keep a minimum size on screen.
        self.set_bounds(positions.boundingRect(), BOUNDS_MARGIN)
        self.update()

    def paint(self, painter: QPainter, option, widget=None):
        scale = view_scale(painter)

        if not self.stops or not self.visibility.stations or scale <= 0:
            return

        style = self.display_style
        length = (
            screen_size(
                style.stop_arrow_length, scale, style.stop_arrow_min_px, style.stop_arrow_max_px
            )
            / scale
        )

        painter.setRenderHint(QPainter.Antialiasing, True)
        painter.setPen(cosmetic_pen(QColor(*style.stop_outline_color), style.stop_outline_px))
        painter.setBrush(QColor(*style.stop_color))

        exposed = option.exposedRect.adjusted(-length, -length, length, length)

        for stop in self.stops:
            x, _, z = stop.position

            if not exposed.contains(x, z):
                continue

            transform = (
                QTransform()
                .translate(x, z)
                .rotate(self.headings.get(stop, stop.heading))
                .scale(length, length)
            )
            painter.drawPolygon(transform.map(ARROW))
