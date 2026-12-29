from autodrive_editor.editing.commands.edit_command import DataChange, EditCommand
from autodrive_editor.i18n import tr
from autodrive_editor.model.autodrive_data import AutoDriveData

NodePosition = tuple[float, float, float]


class MoveNodesCommand(EditCommand):
    """Moves one or more nodes to new x, y, z positions.

    Commands with the same merge_key are combined into one undo step,
    so a whole drag can be undone at once.
    """

    COMMAND_ID = 1001

    def __init__(
        self,
        autodrive_data: AutoDriveData,
        new_positions: dict[int, NodePosition],
        text: str | None = None,
        merge_key=None,
    ):
        node_count = len(new_positions)

        if text is None:
            text = (
                tr("Move node") if node_count == 1 else tr("Move {count} nodes", count=node_count)
            )

        super().__init__(text, autodrive_data)

        self.new_positions = new_positions
        self.old_positions = {i: autodrive_data.nodes[i].position for i in new_positions}
        self.merge_key = merge_key

        self._update_obsolete_state()

    def id(self) -> int:
        if self.merge_key is None:
            return -1

        return self.COMMAND_ID

    def mergeWith(self, other) -> bool:
        if (
            self.merge_key is None
            or other.merge_key != self.merge_key
            or other.autodrive_data is not self.autodrive_data
            or set(other.new_positions) != set(self.new_positions)
        ):
            return False

        self.new_positions = other.new_positions

        self._update_obsolete_state()

        return True

    def apply(self) -> DataChange:
        return self._set_positions(self.new_positions)

    def revert(self) -> DataChange:
        return self._set_positions(self.old_positions)

    def _set_positions(self, positions: dict[int, NodePosition]) -> DataChange:
        for node_id, (x, y, z) in positions.items():
            node = self.autodrive_data.nodes[node_id]

            node.x, node.y, node.z = x, y, z

        return DataChange(moved_node_ids=frozenset(positions))

    def _update_obsolete_state(self):
        # Qt drops obsolete commands, so a move that ends where it
        # started does not leave an empty undo step behind.
        self.setObsolete(self.old_positions == self.new_positions)
