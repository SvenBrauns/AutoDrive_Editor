from collections.abc import Callable

from autodrive_editor.editing.edit_context import EditContext, EditOperation
from autodrive_editor.editing.parking.bunker_silo import plan_silos
from autodrive_editor.editing.parking.parking_layout import ParkingSettings, plan_sheds
from autodrive_editor.editing.planned_piece import push_piece
from autodrive_editor.file_io.savegame_sheds import IndoorArea
from autodrive_editor.i18n import tr
from autodrive_editor.model.autodrive_data import AutoDriveData

# Asks for the parking spots of the picked sheds; None if cancelled.
SettingsRequest = Callable[[list[IndoorArea], AutoDriveData], ParkingSettings | None]

MIXED_TYPES_TEXT = tr("The sheds are of different types: pick sheds of one type")


class ParkingSpotOperation(EditOperation):
    """Creates the parking spots of picked sheds of one type in one undo step."""

    def __init__(self, context: EditContext, ask_settings: SettingsRequest, parent=None):
        super().__init__(context, parent)

        self.ask_settings = ask_settings

    def create_for(self, areas: list[IndoorArea]) -> bool:
        autodrive_data = self.editable_data()

        if autodrive_data is None or not areas:
            return False

        if problem := self._problem(areas):
            self.status_changed.emit(problem)
            return False

        settings = self.ask_settings(areas, autodrive_data)

        if settings is None:
            return False

        piece, text, message = self._plan(areas, settings)
        push_piece(self.edit_history, autodrive_data, piece, text)
        self.status_changed.emit(message)

        return True

    def _problem(self, areas: list[IndoorArea]) -> str | None:
        return MIXED_TYPES_TEXT if len({area.building_file for area in areas}) > 1 else None

    def _plan(self, areas: list[IndoorArea], settings: ParkingSettings):
        piece = plan_sheds(areas, settings)
        message = tr(
            "{count} parking spots created; the line ends still need to be connected to the "
            "network",
            count=len(piece.markers),
        )

        return piece, tr("Create parking spots"), message


class BunkerSiloOperation(ParkingSpotOperation):
    """Creates the lanes of picked bunker silos in one undo step."""

    def _problem(self, areas: list[IndoorArea]) -> None:
        return None

    def _plan(self, areas: list[IndoorArea], settings: ParkingSettings):
        piece = plan_silos(areas, settings)
        message = tr(
            "{count} silo lanes created; the line ends still need to be connected to the network",
            count=len(piece.markers),
        )

        return piece, tr("Create silo lanes"), message
