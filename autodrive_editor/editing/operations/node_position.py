from collections.abc import Callable

from PySide6.QtCore import QPoint

from autodrive_editor.editing.commands.move_nodes import MoveNodesCommand
from autodrive_editor.editing.edit_context import EditContext, EditOperation
from autodrive_editor.i18n import tr
from autodrive_editor.model.autodrive_data import NodeData

# Asks for a node's new (x, y, z); None if cancelled.
PositionRequest = Callable[[NodeData], tuple[float, float, float] | None]


class NodePositionOperation(EditOperation):
    """Sets the exact position of a clicked node."""

    def __init__(self, context: EditContext, ask_position: PositionRequest, parent=None):
        super().__init__(context, parent)

        self.ask_position = ask_position

    def edit_at(self, view_position: QPoint) -> bool:
        target = self.editable_node_at(view_position)

        if target is None:
            return False

        autodrive_data, node = target
        new_position = self.ask_position(node)

        if new_position is None or tuple(new_position) == node.position:
            return False

        self.edit_history.push(
            MoveNodesCommand(
                autodrive_data, {node.node_id: new_position}, tr("Change node position")
            )
        )

        self.status_changed.emit(tr("Position of node {node} changed", node=node.node_id))

        return True
