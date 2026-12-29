from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QPolygonF
from PySide6.QtWidgets import QGraphicsItem

from autodrive_editor.rendering.display_style import DisplayStyle
from autodrive_editor.rendering.visibility import Visibility

# Room around the network for things drawn at a fixed size on screen, like marker names.
BOUNDS_MARGIN = 100.0


class MapLayerItem(QGraphicsItem):
    """One item that covers the whole network and draws a part of it. It paints only what
    lies in the exposed area, so there are no graphics items per node or connection."""

    # False for layers that cover something of their own, which may lie outside the network. They
    # set their bounds themselves.
    COVERS_NETWORK = True

    def __init__(self, display_style: DisplayStyle, z_value: float):
        super().__init__()

        self.setFlag(QGraphicsItem.ItemUsesExtendedStyleOption, True)
        self.setAcceptedMouseButtons(Qt.NoButton)
        self.setZValue(z_value)

        self.display_style = display_style
        self.visibility = Visibility()
        self.bounds = QRectF()

    def boundingRect(self) -> QRectF:
        return self.bounds

    def set_network_bounds(self, network_bounds: QRectF):
        if self.COVERS_NETWORK:
            self.set_bounds(network_bounds, BOUNDS_MARGIN)

    def set_bounds(self, area: QRectF, margin: float):
        # An empty layer must not enlarge the scene.
        empty = area == QRectF()
        bounds = QRectF() if empty else area.adjusted(-margin, -margin, margin, margin)

        if bounds != self.bounds:
            self.prepareGeometryChange()
            self.bounds = bounds

    def set_display_style(self, display_style: DisplayStyle):
        self.display_style = display_style
        self.update()

    def set_visibility(self, visibility: Visibility):
        self.visibility = visibility
        self.update()


def bounds_of(polygons: list[QPolygonF]) -> QRectF:
    bounds = QRectF()

    for polygon in polygons:
        bounds = bounds.united(polygon.boundingRect())

    return bounds
