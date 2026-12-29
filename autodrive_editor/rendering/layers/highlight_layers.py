from PySide6.QtCore import QPointF
from PySide6.QtGui import QColor, QPainter, QPolygonF

from autodrive_editor.rendering.display_style import DisplayStyle
from autodrive_editor.rendering.layers.map_layer_item import MapLayerItem
from autodrive_editor.rendering.layers.node_layer import (
    NODE_BORDER_COLOR,
    draw_points,
    node_diameter_px,
)
from autodrive_editor.rendering.layers.selection_layer import selected_node_diameter_px
from autodrive_editor.rendering.screen_size import view_scale

# Halo diameter as a multiple of the node diameter.
HALO_FACTOR = 2.2


class HighlightLayerItem(MapLayerItem):
    """Some of the nodes as dots in one color, drawn at every zoom level."""

    def __init__(self, display_style: DisplayStyle, z_value: float):
        super().__init__(display_style, z_value)

        self.points = QPolygonF()

    def set_nodes(self, nodes):
        self.points = QPolygonF([QPointF(node.x, node.z) for node in nodes])
        self.update()

    def paint(self, painter: QPainter, option, widget=None):
        scale = view_scale(painter)

        if self.points.isEmpty() or not self.visibility.nodes or scale <= 0:
            return

        painter.setRenderHint(QPainter.Antialiasing, True)
        self._draw(painter, scale)

    def _draw(self, painter: QPainter, scale: float):
        raise NotImplementedError


class PlanLayerItem(HighlightLayerItem):
    """A colored halo behind the nodes the open plan changed, at least plan_halo_min_px big, so
    the plan stays visible when zoomed out."""

    def __init__(self, display_style: DisplayStyle):
        super().__init__(display_style, display_style.plan_z)

    def _draw(self, painter: QPainter, scale: float):
        style = self.display_style
        diameter_px = max(node_diameter_px(style, scale) * HALO_FACTOR, style.plan_halo_min_px)

        draw_points(painter, [self.points], QColor(*style.plan_color), diameter_px)


class NeighborLayerItem(HighlightLayerItem):
    """The nodes connected to the node under the pointer. Drawn above the selection at the size
    of selected nodes, so a selected neighbour keeps its ring."""

    def __init__(self, display_style: DisplayStyle):
        super().__init__(display_style, display_style.neighbor_node_z)

    def _draw(self, painter: QPainter, scale: float):
        style = self.display_style
        diameter_px = selected_node_diameter_px(style, scale)

        draw_points(painter, [self.points], NODE_BORDER_COLOR, diameter_px + 2)
        draw_points(painter, [self.points], QColor(*style.neighbor_node_color), diameter_px)
