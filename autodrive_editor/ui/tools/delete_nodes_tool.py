from autodrive_editor.editing.operations.delete_nodes import DeleteNodesOperation
from autodrive_editor.i18n import tr
from autodrive_editor.ui.tools.node_click_tool import NodeClickTool


class DeleteNodesTool(NodeClickTool):
    """Left click on a node deletes it, or the whole selection if the
    node is selected; with reconnect, the road around it stays
    connected. Left dragging pans the map."""

    def __init__(self, view, delete_nodes_operation: DeleteNodesOperation, reconnect=False):
        hint = tr("Click a node to delete it; a selected node deletes the whole selection")

        if reconnect:
            hint = tr(
                "Click a node in the middle of a road to delete it and connect its neighbours;"
                " a selected node does this for the whole selection"
            )

        super().__init__(
            view,
            lambda position: delete_nodes_operation.delete_node_at(position, reconnect),
            hint,
        )
