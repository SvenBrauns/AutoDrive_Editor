from PySide6.QtCore import QPointF
from PySide6.QtGui import QColor, QPainter, QPolygonF

from autodrive_editor.file_io.traffic_splines import TrafficLane
from autodrive_editor.rendering.display_style import DisplayStyle
from autodrive_editor.rendering.layers.map_layer_item import MapLayerItem, bounds_of
from autodrive_editor.rendering.screen_size import cosmetic_pen


class TrafficLaneLayerItem(MapLayerItem):
    """The traffic lanes of the map as thin lines below the network, while the Roads task of the
    Generate tool is active."""

    COVERS_NETWORK = False

    def __init__(self, display_style: DisplayStyle):
        super().__init__(display_style, display_style.traffic_lane_z)

        self.lines: list[QPolygonF] = []

    def set_lanes(self, lanes: list[TrafficLane]):
        self.lines = [QPolygonF([QPointF(x, z) for x, _, z in lane.points]) for lane in lanes]
        # Room for the line width, which is fixed on screen.
        self.set_bounds(bounds_of(self.lines), 1)
        self.update()

    def paint(self, painter: QPainter, option, widget=None):
        if not self.lines:
            return

        style = self.display_style
        color = QColor(*style.traffic_lane_color, style.traffic_lane_alpha)

        painter.setRenderHint(QPainter.Antialiasing, True)
        painter.setPen(cosmetic_pen(color, style.traffic_lane_px))

        exposed = option.exposedRect

        for line in self.lines:
            if line.boundingRect().intersects(exposed):
                painter.drawPolyline(line)
