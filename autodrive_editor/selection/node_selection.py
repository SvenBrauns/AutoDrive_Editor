from PySide6.QtCore import QObject, Signal


class NodeSelection(QObject):
    """Which nodes are selected and which of them is the primary one, shown in the info panel."""

    selection_changed = Signal(object, object)

    def __init__(self):
        super().__init__()

        self._selected_node_ids: set[int] = set()
        self._primary_node_id: int | None = None

    @property
    def selected_node_ids(self) -> set[int]:
        return set(self._selected_node_ids)

    @property
    def primary_node_id(self) -> int | None:
        return self._primary_node_id

    def replace(self, node_ids, primary_node_id=None):
        self._apply(_valid_ids(node_ids), primary_node_id)

    def add(self, node_ids, primary_node_id=None):
        if added := _valid_ids(node_ids):
            self._apply(self._selected_node_ids | added, primary_node_id)

    def toggle(self, node_ids, primary_node_id=None):
        """Selects the nodes that are not selected and deselects the others. The primary node
        stays unless another selected one is given."""

        if toggled := _valid_ids(node_ids):
            self._apply(self._selected_node_ids ^ toggled, primary_node_id, self._primary_node_id)

    def remove(self, node_ids):
        """Deselects the given nodes, e.g. after they were deleted."""

        self._apply(self._selected_node_ids - _valid_ids(node_ids), self._primary_node_id)

    def clear(self):
        self._apply(set())

    def _apply(self, node_ids: set[int], *primary_candidates: int | None):
        """The primary node is the first candidate that is selected, else the lowest id."""

        primary = next(
            (node_id for node_id in primary_candidates if node_id in node_ids),
            min(node_ids, default=None),
        )

        if node_ids == self._selected_node_ids and primary == self._primary_node_id:
            return

        self._selected_node_ids = node_ids
        self._primary_node_id = primary
        self.selection_changed.emit(self.selected_node_ids, primary)


def _valid_ids(node_ids) -> set[int]:
    return {int(node_id) for node_id in node_ids if int(node_id) > 0}
