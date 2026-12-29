import logging
from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QPolygonF

from autodrive_editor.editing.edit_context import EditContext, EditOperation
from autodrive_editor.editing.fields.field_outline import FieldOutlines
from autodrive_editor.editing.fields.field_ring import FieldRingOptions, field_rings
from autodrive_editor.editing.path_shapes import Point
from autodrive_editor.editing.planned_piece import PlannedPiece, push_piece
from autodrive_editor.file_io.field_ground import (
    GROUND_FILE_NAME,
    FieldGroundError,
    read_field_ground,
)
from autodrive_editor.file_io.ground_map import Field
from autodrive_editor.file_io.navigation_costmap import NavigationCostmap
from autodrive_editor.i18n import tr
from autodrive_editor.model.autodrive_data import AutoDriveData

logger = logging.getLogger(__name__)

# Of the ground map where the savegame has no drivability map that tells the size of the map.
METRES_PER_PIXEL = 0.5


class FieldRingOperation(EditOperation):
    """Creates a one-way ring along the edge of a field. The fields are those of the savegame as
    last saved, with every change made in the game; without a savegame the outlines of the map
    itself."""

    def __init__(
        self,
        context: EditContext,
        savegame_provider: Callable[[], Path | None],
        costmap_provider: Callable[[], NavigationCostmap | None],
        map_fields_provider: Callable[[], list[Field]],
        height_for_new_node: Callable[[AutoDriveData, float, float], float],
        parent=None,
    ):
        super().__init__(context, parent)

        self.savegame_provider = savegame_provider
        self.costmap_provider = costmap_provider
        self.map_fields_provider = map_fields_provider
        self.height_for_new_node = height_for_new_node
        self.options = FieldRingOptions()
        # The savegame's fields and the state of the file they were read from.
        self._outlines: FieldOutlines | None = None
        self._read_state = None
        # The last rings with the outline and options they belong to.
        self._rings: tuple[list[Point], FieldRingOptions, list[list[Point]]] | None = None

    def rings_at(self, x: float, z: float) -> list[list[Point]]:
        """The rings of the field at the map position; empty where there is none."""

        outline = self._outline_at(x, z)

        if outline is None:
            return []

        if self._rings is None or self._rings[:2] != (outline, self.options):
            self._rings = outline, self.options, field_rings(outline, self.options)

        return self._rings[2]

    def create_at(self, x: float, z: float) -> bool:
        """Creates the ring of the field at the map position as one undo step."""

        autodrive_data = self.autodrive_data_provider()

        if autodrive_data is None or self.edit_history.history_locked:
            return False

        rings = self.rings_at(x, z)

        if not rings:
            self.status_changed.emit(
                tr("There is no field here")
                if self._outline_at(x, z) is None
                else tr("The field is too small for a ring with this offset")
            )
            return False

        piece = PlannedPiece()

        for ring in rings:
            nodes = [
                piece.add(
                    px, self.height_for_new_node(autodrive_data, px, pz), pz, flag=self.options.flag
                )
                for px, pz in ring
            ]
            piece.chain([*nodes, nodes[0]])

        push_piece(self.edit_history, autodrive_data, piece, tr("Create field ring"))
        message = tr("Field ring created with {count} nodes", count=len(piece.points))

        if self._outlines is None:
            message += tr(" – from the map's own field outline, without changes made in the game")

        self.status_changed.emit(message)

        return True

    def hint(self) -> str:
        self._read_fields()

        if self._outlines is not None:
            return tr("Click a field to create a ring along its edge, as the field was last saved")

        if self.map_fields_provider():
            return tr(
                "Click a field to create a ring along its edge. These are the map's own fields: "
                "changes made in the game need a savegame"
            )

        return tr("No fields known: open a savegame")

    def _outline_at(self, x: float, z: float) -> list[Point] | None:
        self._read_fields()

        if self._outlines is not None:
            return self._outlines.outline_at(x, z)

        return next(
            (
                field.points
                for field in self.map_fields_provider()
                if QPolygonF([QPointF(*point) for point in field.points]).containsPoint(
                    QPointF(x, z), Qt.OddEvenFill
                )
            ),
            None,
        )

    def _read_fields(self):
        """Reads the savegame's fields unless the file is the one already read."""

        savegame, costmap = self.savegame_provider(), self.costmap_provider()
        path = savegame / GROUND_FILE_NAME if savegame is not None else None

        try:
            status = path.stat() if path is not None else None
        except OSError:
            status = None

        state = (path, status.st_mtime_ns, status.st_size, costmap) if status else None

        if state == self._read_state:
            return

        self._read_state, self._outlines = state, None

        if state is None:
            return

        try:
            ground = read_field_ground(path)
        except (OSError, FieldGroundError) as error:
            logger.warning("The fields of the savegame could not be read: %s", error)
            return

        # The drivability map has one cell per metre.
        scale = costmap.width / ground.size if costmap is not None else METRES_PER_PIXEL
        self._outlines = FieldOutlines(ground, scale)
