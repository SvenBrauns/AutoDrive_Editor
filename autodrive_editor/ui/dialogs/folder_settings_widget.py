"""The two FS25 folders the editor needs, shared by the settings dialog
and the first-start dialog."""

from pathlib import Path

from PySide6.QtWidgets import (
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from autodrive_editor.game.game_folder import GameFolder
from autodrive_editor.game.game_installation import GAME_EXECUTABLE, GameInstallation
from autodrive_editor.i18n import tr
from autodrive_editor.settings.app_settings import AppSettings
from autodrive_editor.ui.controls.inputs import note_label


class FolderInput(QGroupBox):
    """A folder with its status, and buttons to browse for it or to detect it. The folder type
    (GameFolder or GameInstallation) says whether a folder is valid and finds the usual one."""

    def __init__(
        self,
        folder_type,
        folder: GameFolder | GameInstallation | None,
        title: str,
        label: str,
        note: str,
        browse_title: str,
        valid_text: str,
        invalid_text: str,
        not_found_text: str,
        usual_path: Path | None = None,
        parent=None,
    ):
        super().__init__(title, parent)

        self._folder_type = folder_type
        self._browse_title = browse_title
        self._texts = {True: valid_text, False: invalid_text}
        self._not_found_text = not_found_text
        self._usual_path = usual_path

        self.path_input = QLineEdit(str(folder.path) if folder else "")
        self.path_input.setPlaceholderText(str(usual_path or ""))
        self.path_input.textChanged.connect(self._update_status)
        self.status_label = QLabel()

        browse_button = QPushButton(tr("Browse…"))
        browse_button.clicked.connect(self._browse)
        detect_button = QPushButton(tr("Detect automatically"))
        detect_button.clicked.connect(self.detect)

        folder_row = QHBoxLayout()
        folder_row.addWidget(self.path_input, 1)
        folder_row.addWidget(browse_button)
        folder_row.addWidget(detect_button)

        form = QFormLayout(self)
        form.addRow(label, folder_row)
        form.addRow("", self.status_label)
        form.addRow(note_label(note))
        self._update_status()

    @property
    def folder(self) -> GameFolder | GameInstallation | None:
        text = self.path_input.text().strip()

        return self._folder_type(text) if text else None

    @property
    def path(self) -> Path | None:
        return self.folder.path if self.folder else None

    def detect(self):
        detected = self._folder_type.detect()

        if detected is not None:
            self.path_input.setText(str(detected.path))
        else:
            self.status_label.setText(self._not_found_text)

    def _browse(self):
        start = self.path or (self._usual_path.parent if self._usual_path else "")
        chosen = QFileDialog.getExistingDirectory(self, self._browse_title, str(start))

        if chosen:
            self.path_input.setText(str(Path(chosen)))

    def _update_status(self):
        folder = self.folder

        self.status_label.setText(
            tr("No folder chosen") if folder is None else self._texts[folder.is_valid]
        )


class FolderSettingsWidget(QWidget):
    """Input fields with status for the FS25 user folder (AutoDrive routes,
    savegames, map mods) and the FS25 install folder (base game maps).
    Nothing is stored until store() is called."""

    def __init__(self, settings: AppSettings, parent=None):
        super().__init__(parent)

        self.settings = settings
        usual_path = GameFolder.default_path()

        self.game = FolderInput(
            GameFolder,
            settings.game_folder,
            tr("Game folder"),
            tr("FS25 folder:"),
            tr(
                "The FS25 user folder contains the savegames, the mods folder and the "
                "AutoDrive routes (modSettings\\FS25_AutoDrive\\routesManager)."
            ),
            tr("Choose the FS25 user folder"),
            tr("✔ FS25 folder found"),
            tr("✖ Not an FS25 user folder (game.xml is missing)"),
            tr("✖ Not found at {path}. Please choose it with “Browse…”.", path=usual_path),
            usual_path,
            parent=self,
        )
        self.installation = FolderInput(
            GameInstallation,
            settings.install_folder,
            tr("Installation folder"),
            tr("FS25 installation:"),
            tr(
                "The folder FS25 is installed in (on Steam e.g. "
                "steamapps\\common\\Farming Simulator 25). It contains the base game maps "
                "Riverbend Springs, Zielonka and Hutan Pantai."
            ),
            tr("Choose the FS25 installation folder"),
            tr("✔ FS25 installation found"),
            tr(
                "✖ Not an FS25 installation ({executable} or data\\maps is missing)",
                executable=GAME_EXECUTABLE,
            ),
            tr("✖ Not found. Please choose it with “Browse…”."),
            parent=self,
        )

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.game)
        layout.addWidget(self.installation)

    def store(self):
        self.settings.set_game_folder(self.game.path)
        self.settings.set_install_folder(self.installation.path)
