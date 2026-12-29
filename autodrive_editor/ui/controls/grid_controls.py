from PySide6.QtCore import QSignalBlocker, Signal
from PySide6.QtWidgets import QCheckBox, QToolButton

from autodrive_editor.i18n import tr
from autodrive_editor.ui.controls.inputs import angle_box, number_box, settings_menu, show_value


class GridControls(QToolButton):
    """Toolbar menu for grid visibility, spacing and rotation."""

    visibility_requested = Signal(bool)
    spacing_requested = Signal(float)
    rotation_requested = Signal(float)
    reset_requested = Signal()

    def __init__(
        self,
        grid_visible: bool = True,
        grid_spacing: float = 10.0,
        grid_rotation: float = 0.0,
        parent=None,
    ):
        super().__init__(parent)

        self.setText(tr("Grid"))
        self.setToolTip(tr("Show or hide the grid; the arrow opens the grid settings"))

        # Clicking toggles the grid, the arrow opens the settings menu.
        self.setCheckable(True)
        self.setPopupMode(QToolButton.MenuButtonPopup)

        self.visibility_input = QCheckBox(tr("Show grid"))
        self.toggled.connect(self.visibility_input.setChecked)
        self.visibility_input.toggled.connect(self._emit_visibility)

        self.spacing_input = number_box(grid_spacing, 0.1, 10000.0, decimals=2, step=1.0)
        self.spacing_input.setKeyboardTracking(False)
        self.spacing_input.editingFinished.connect(self._emit_spacing)

        self.rotation_input = angle_box(360.0, step=1.0)
        self.rotation_input.setWrapping(True)
        self.rotation_input.editingFinished.connect(self._emit_rotation)

        settings_menu(
            self,
            (
                self.visibility_input,
                (tr("Grid spacing:"), self.spacing_input),
                (tr("Grid rotation:"), self.rotation_input),
            ),
            tr("Reset grid"),
        )
        self.set_grid_visible(grid_visible)
        self.set_grid_rotation(grid_rotation)

    def set_grid_visible(self, visible: bool):
        with QSignalBlocker(self), QSignalBlocker(self.visibility_input):
            self.visibility_input.setChecked(visible)
            self.setChecked(visible)

    def set_grid_spacing(self, spacing: float):
        show_value(self.spacing_input, spacing)

    def set_grid_rotation(self, rotation_angle: float):
        show_value(self.rotation_input, rotation_angle % 360.0)

    def _emit_visibility(self, visible: bool):
        self.set_grid_visible(visible)
        self.visibility_requested.emit(visible)

    def _emit_spacing(self):
        self.spacing_input.interpretText()
        self.spacing_requested.emit(self.spacing_input.value())

    def _emit_rotation(self):
        self.rotation_input.interpretText()
        self.set_grid_rotation(self.rotation_input.value())
        self.rotation_requested.emit(self.rotation_input.value())
