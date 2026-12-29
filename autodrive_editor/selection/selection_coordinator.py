from collections.abc import Callable

from PySide6.QtCore import QObject, QPoint, Qt, Signal
from PySide6.QtGui import QPainterPath

from autodrive_editor.i18n import tr
from autodrive_editor.model.autodrive_data import AutoDriveData, NodeData
from autodrive_editor.rendering.scene_renderer import SceneRenderer
from autodrive_editor.selection.node_selection import NodeSelection
from autodrive_editor.selection.road_piece import connection_piece, road_piece
from autodrive_editor.ui.map_view.map_view import MapView
from autodrive_editor.ui.panels.node_info_formatter import NodeInfoFormatter


class SelectionCoordinator(QObject):
    """Applies clicks and area selections to the node selection and keeps the selection rings and
    the node info up to date.
    """

    NO_SELECTION_INFO = tr("Nothing selected")

    selection_info_changed = Signal(str)

    selection_state_changed = Signal()

    def __init__(
        self,
        view: MapView,
        renderer: SceneRenderer,
        node_selection: NodeSelection,
        node_info_formatter: NodeInfoFormatter,
        autodrive_data_provider: Callable[[], AutoDriveData | None],
        connection_at: Callable | None = None,
        parent=None,
    ):
        super().__init__(parent)

        self.view = view
        self.renderer = renderer
        self.node_selection = node_selection
        self.node_info_formatter = node_info_formatter
        self._autodrive_data_provider = autodrive_data_provider
        self._connection_at = connection_at

        self.node_selection.selection_changed.connect(self.synchronize)

    @property
    def selected_node_ids(self) -> set[int]:
        return self.node_selection.selected_node_ids

    @property
    def primary_node_id(self) -> int | None:
        return self.node_selection.primary_node_id

    def show_node_info(self, node_data: NodeData):
        self.node_selection.replace({node_data.node_id})

    def handle_click(self, view_position: QPoint, modifiers):
        clicked_node = self.get_node_at(view_position)
        control_pressed = bool(modifiers & Qt.ControlModifier)

        if clicked_node is None:
            if not control_pressed:
                self.node_selection.clear()

        elif control_pressed:
            self.node_selection.toggle({clicked_node.node_id}, clicked_node.node_id)

        else:
            self.node_selection.replace({clicked_node.node_id})

    def handle_double_click(self, view_position: QPoint, modifiers):
        """Selects the road piece of the node or connection under the pointer; Ctrl adds it."""

        autodrive_data = self._autodrive_data_provider()
        node = self.get_node_at(view_position)
        connection = None

        if node is None and self._connection_at is not None:
            connection = self._connection_at(view_position)

        if autodrive_data is None or (node is None and connection is None):
            return

        if node is not None:
            node_ids, primary_node_id = road_piece(autodrive_data, {node.node_id}), node.node_id

        else:
            source_id, target_id = connection.source_id, connection.target_id
            node_ids, primary_node_id = (
                connection_piece(autodrive_data, source_id, target_id),
                source_id,
            )

        if modifiers & Qt.ControlModifier:
            self.node_selection.add(node_ids, primary_node_id=primary_node_id)

        else:
            self.node_selection.replace(node_ids, primary_node_id=primary_node_id)

    def select_all(self):
        autodrive_data = self._autodrive_data_provider()

        if autodrive_data is not None:
            self.node_selection.replace(autodrive_data.nodes)

    def grow_to_road_pieces(self):
        """Extends the selection to the whole road pieces of the selected nodes."""

        autodrive_data = self._autodrive_data_provider()

        if autodrive_data is not None:
            self.node_selection.add(road_piece(autodrive_data, self.selected_node_ids))

    def handle_area(self, selection_path: QPainterPath, modifiers):
        node_ids = self._node_ids_in(selection_path)

        if modifiers & Qt.ControlModifier:
            self.node_selection.toggle(node_ids, primary_node_id=min(node_ids, default=None))

        else:
            self.node_selection.replace(node_ids)

    def handle_area_preview(self, selection_path: QPainterPath, modifiers):
        node_ids = self._node_ids_in(selection_path)

        if modifiers & Qt.ControlModifier:
            node_ids ^= self.selected_node_ids

        self.renderer.set_selected_node_ids(node_ids)

    def _node_ids_in(self, selection_path: QPainterPath) -> set[int]:
        nodes = self.renderer.get_nodes_in_selection_path(selection_path)

        return {node.node_id for node in nodes}

    def clear_area_preview(self):
        self.renderer.set_selected_node_ids(self.selected_node_ids)

    def clear(self):
        self.node_selection.clear()

    def synchronize(self):
        self.renderer.set_selected_node_ids(self.selected_node_ids)
        self.refresh_info()
        self.selection_state_changed.emit()

    def refresh_info(self):
        self.selection_info_changed.emit(self._format_selection_info())

    def get_node_at(self, view_position: QPoint) -> NodeData | None:
        """The node drawn under the view position, if any."""

        scene_position = self.view.mapToScene(view_position)

        return self.renderer.get_node_at(
            scene_position.x(), scene_position.y(), self.view.zoom_level
        )

    def _format_selection_info(self) -> str:
        count = len(self.selected_node_ids)

        if count == 0:
            return self.NO_SELECTION_INFO

        autodrive_data = self._autodrive_data_provider()
        primary_node = autodrive_data and autodrive_data.get_node(self.primary_node_id)

        if primary_node is None:
            return tr("{count} nodes selected", count=count)

        node_info = self.node_info_formatter.format_node_info(primary_node, autodrive_data)

        if count == 1:
            return node_info

        header = tr(
            "{count} nodes selected\nPrimary selection: {node}",
            count=count,
            node=primary_node.node_id,
        )

        return f"{header}\n\n{node_info}"
