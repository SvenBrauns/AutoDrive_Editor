from PySide6.QtCore import Qt

from autodrive_editor.editing.operations.create_nodes import CreateNodesOperation
from autodrive_editor.i18n import tr
from autodrive_editor.model.autodrive_data import REGULAR_FLAG
from autodrive_editor.ui.tools.node_click_tool import NodeClickTool


class CreateNodeTool(NodeClickTool):
    """Left click on empty map creates an unconnected node with the
    tool's flag (regular or subprio), on a connection it inserts the
    node there. Clicking an existing node does nothing. Left dragging
    pans."""

    def __init__(self, view, create_nodes_operation: CreateNodesOperation, flag: int):
        super().__init__(
            view,
            lambda position: create_nodes_operation.create_node_at(position, flag),
            tr(
                "Click on free ground to create a {type} node, on a connection to insert one",
                type="Regular" if flag == REGULAR_FLAG else "Subprio",
            ),
            target_cursor=Qt.ArrowCursor,
            free_cursor=Qt.CrossCursor,
        )
