from collections.abc import Callable

from autodrive_editor.editing.clipboard import ClipboardContent, copy_nodes, nodes_for_paste
from autodrive_editor.editing.commands.add_route import AddRouteCommand
from autodrive_editor.editing.edit_context import EditContext, EditOperation
from autodrive_editor.i18n import tr


class ClipboardOperation(EditOperation):
    """Copy, cut and paste of the selected nodes. The clipboard stays
    filled when other data is loaded, so nodes can be pasted into another
    route."""

    def __init__(
        self,
        context: EditContext,
        delete_nodes: Callable[[set[int]], bool],
        paste_position: Callable[[], tuple[float, float]],
        parent=None,
    ):
        super().__init__(context, parent)

        self.delete_nodes = delete_nodes
        self.paste_position = paste_position

        self.content: ClipboardContent | None = None
        # Pasted nodes keep their copied heights, e.g. for a bridge or ramp.
        self.keep_heights = False

    def copy(self) -> bool:
        content = self._copy_selection()

        if content is None:
            return False

        self.content = content
        self.status_changed.emit(tr("{nodes} copied", nodes=self._count_text(len(content.nodes))))

        return True

    def cut(self) -> bool:
        if self.edit_history.history_locked:
            return False

        content = self._copy_selection()

        if content is None:
            return False

        self.content = content
        self.delete_nodes({node.node_id for node in content.nodes})
        self.status_changed.emit(tr("{nodes} cut", nodes=self._count_text(len(content.nodes))))

        return True

    def paste(self, at_original_position: bool = False) -> bool:
        """Pastes centered on the paste position (the mouse), or at the
        copied coordinates. Nodes get the terrain height unless keep_heights is set
        (or at the copied coordinates). The pasted nodes become the selection."""

        autodrive_data = self.autodrive_data_provider()

        if autodrive_data is None or self.edit_history.history_locked:
            return False

        if self.content is None:
            self.status_changed.emit(tr("The clipboard is empty"))
            return False

        if at_original_position:
            offset, height_at = (0.0, 0.0), None
        else:
            target_x, target_z = self.paste_position()
            center_x, center_z = self.content.center
            offset = (target_x - center_x, target_z - center_z)
            height_at = None if self.keep_heights else self.terrain_height_at

        nodes, markers = nodes_for_paste(self.content, autodrive_data, offset, height_at)

        text = tr("Paste node") if len(nodes) == 1 else tr("Paste {count} nodes", count=len(nodes))
        self.edit_history.push(AddRouteCommand(text, autodrive_data, nodes, [], markers))

        new_ids = {node.node_id for node in nodes}
        self.node_selection.replace(new_ids, min(new_ids))

        self.status_changed.emit(tr("{nodes} pasted", nodes=self._count_text(len(nodes))))

        return True

    def _copy_selection(self) -> ClipboardContent | None:
        autodrive_data = self.autodrive_data_provider()

        if autodrive_data is None:
            return None

        content = copy_nodes(autodrive_data, self.node_selection.selected_node_ids)

        if not content.nodes:
            self.status_changed.emit(tr("No nodes selected"))
            return None

        return content

    @staticmethod
    def _count_text(count: int) -> str:
        return tr("1 node") if count == 1 else tr("{count} nodes", count=count)
