"""The markers a savegame's vehicles drive to and park at.

vehicles.xml names them by their number, which changes when markers are added, deleted or moved."""

from pathlib import Path

from autodrive_editor.file_io.savegame_vehicles import (
    read_park_destinations,
    vehicles_losing_markers,
)
from autodrive_editor.model.autodrive_data import AutoDriveData, MarkerData


class VehicleMarkers:
    """Knows the marker order of the file on disk and of the running game, and what the numbers
    there are now."""

    def __init__(self, data: AutoDriveData, vehicles_path: Path | None):
        self.data = data

        # vehicles.xml of the loaded savegame, None for a route. Only saving into that
        # savegame updates it, not saving a copy elsewhere.
        self.vehicles_path = vehicles_path

        # Markers in the order of the file on disk, to renumber vehicle targets on save.
        self._in_file = self._markers()

        # Markers in the order the running game has them: those of the file it loaded or of the
        # last reload. The reload moves the game's vehicle targets by them.
        self._in_game = self._in_file

        # Markers the game's vehicles park at after Vehicle parking positions changed them in the
        # running game, which writes vehicles.xml only on its next save; None: read the file.
        self._game_parking = None

    def _markers(self) -> list[MarkerData]:
        return list(self.data.markers.values())

    def file_saved(self):
        """The file on disk now has the markers as they are."""

        self._in_file = self._markers()

    def game_has_network(self):
        """The game now has the network as it is: reloaded, or it loads the saved file."""

        self._in_game = self._markers()

    def file_numbers(self) -> dict[int, int | None]:
        """Number in the file on disk → number now (None: deleted)."""

        return self._numbers(self._in_file)

    def game_numbers(self) -> dict[int, int | None]:
        """Number in the running game → number now (None: deleted), for a reload."""

        return self._numbers(self._in_game)

    def _numbers(self, before: list) -> dict[int, int | None]:
        """Markers are recognised by object, so moved and renamed markers keep their identity. A
        marker that is gone, e.g. after Load route into savegame, is matched by name and group if
        exactly one marker has them."""

        positions = {}
        by_key: dict[tuple[str, str], list[int]] = {}

        for number, marker in enumerate(self._markers(), start=1):
            positions[id(marker)] = number
            by_key.setdefault((marker.name, marker.group), []).append(number)

        numbers = {}

        for number, marker in enumerate(before, start=1):
            new = positions.get(id(marker))

            # Placeholders of an autosave stand for markers deleted before it.
            if new is None and isinstance(marker, MarkerData):
                matches = by_key.get((marker.name, marker.group), [])
                new = matches[0] if len(matches) == 1 else None

            numbers[number] = new

        return numbers

    def _has_vehicles(self) -> bool:
        return self.vehicles_path is not None and self.vehicles_path.is_file()

    def changed_numbers(self) -> dict[int, int | None]:
        """file_numbers if vehicles.xml has to follow them, else empty."""

        numbers = self.file_numbers()

        return numbers if self._has_vehicles() and any(o != n for o, n in numbers.items()) else {}

    def vehicles_losing_markers(self) -> list[str]:
        """The vehicles of the loaded savegame whose marker would be deleted by saving."""

        if not self._has_vehicles():
            return []

        return vehicles_losing_markers(self.vehicles_path, self.file_numbers())

    def set_game_parking(self, numbers: set[int]):
        """The markers the running game's vehicles park at, by their numbers now."""

        markers = self._markers()
        self._game_parking = [markers[n - 1] for n in numbers if 0 < n <= len(markers)]

    def parked(self) -> list[MarkerData]:
        """The markers the vehicles park at. After the network was replaced the matching new
        markers are among them too."""

        markers = self._markers()

        if self._game_parking is not None:
            present = {id(marker) for marker in markers}
            return [marker for marker in self._game_parking if id(marker) in present]

        numbers = read_park_destinations(self.vehicles_path) if self._has_vehicles() else set()
        now = self.file_numbers()
        parked = [m for number, m in enumerate(self._in_file, start=1) if number in numbers]
        parked += [markers[now[number] - 1] for number in numbers if now.get(number)]

        return list({id(marker): marker for marker in parked}.values())

    def for_autosave(self) -> tuple[list[int | None], int]:
        """Per marker its number in the file on disk, and how many markers that file has."""

        numbers = {id(marker): number for number, marker in enumerate(self._in_file, start=1)}

        return [numbers.get(id(marker)) for marker in self._markers()], len(self._in_file)

    def restore_autosave(self, numbers: list[int | None], file_marker_count: int):
        """Takes the marker order of the file on disk from an autosave (see for_autosave)."""

        # Placeholders stand for markers deleted before the autosave.
        in_file = [object() for _ in range(file_marker_count)]

        for marker, number in zip(self._markers(), numbers, strict=False):
            if number is not None and number <= len(in_file):
                in_file[number - 1] = marker

        self._in_file = self._in_game = in_file
