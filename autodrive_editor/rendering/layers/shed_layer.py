from PySide6.QtCore import QPointF
from PySide6.QtGui import QColor, QPainter, QPolygonF

from autodrive_editor.file_io.savegame_sheds import IndoorArea
from autodrive_editor.rendering.display_style import DisplayStyle
from autodrive_editor.rendering.layers.map_layer_item import MapLayerItem, bounds_of
from autodrive_editor.rendering.screen_size import cosmetic_pen


class ShedLayerItem(MapLayerItem):
    """Outlines of the indoor areas of the buildings in the savegame, below the network; with
    silos=True the inner areas of the bunker silos, in their own colour. Picked areas are filled
    stronger."""

    COVERS_NETWORK = False

    def __init__(self, display_style: DisplayStyle, silos: bool = False):
        super().__init__(display_style, display_style.shed_z)

        self.silos = silos
        self.polygons: list[QPolygonF] = []
        self.picked: list[QPolygonF] = []

    def set_areas(self, areas: list[IndoorArea]):
        self.polygons = _polygons(areas)
        # Room for the outline, which is drawn at a fixed width on screen.
        self.set_bounds(bounds_of(self.polygons), 1)
        self.update()

    def set_picked(self, areas: list[IndoorArea]):
        self.picked = _polygons(areas)
        self.update()

    def paint(self, painter: QPainter, option, widget=None):
        shown = self.visibility.silos if self.silos else self.visibility.sheds

        if not self.polygons or not shown:
            return

        style = self.display_style
        color = style.silo_color if self.silos else style.shed_color

        painter.setRenderHint(QPainter.Antialiasing, True)
        painter.setPen(cosmetic_pen(QColor(*color), style.shed_outline_px))

        exposed = option.exposedRect

        for polygons, alpha in ((self.polygons, style.shed_fill_alpha), (self.picked, 160)):
            painter.setBrush(QColor(*color, alpha))

            for polygon in polygons:
                if polygon.boundingRect().intersects(exposed):
                    painter.drawPolygon(polygon)


def _polygons(areas: list[IndoorArea]) -> list[QPolygonF]:
    return [QPolygonF([QPointF(x, z) for x, z in area.corners]) for area in areas]
