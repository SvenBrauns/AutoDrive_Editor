from PySide6.QtCore import Signal
from PySide6.QtWidgets import QToolButton

from autodrive_editor.i18n import tr
from autodrive_editor.ui.controls.inputs import angle_box, settings_menu, show_value


class RotationControls(QToolButton):
    """Toolbar menu for the view rotation angle and rotation step."""

    rotation_angle_requested = Signal(float)
    rotation_step_requested = Signal(float)
    reset_requested = Signal()

    def __init__(self, rotation_angle: float = 0.0, rotation_step: float = 1.0, parent=None):
        super().__init__(parent)

        self.setToolTip(tr("Set the rotation and the rotation step"))
        self.setPopupMode(QToolButton.InstantPopup)

        self.rotation_angle_input = angle_box(360.0, step=1.0)
        self.rotation_angle_input.setWrapping(True)
        self.rotation_angle_input.editingFinished.connect(self._emit_rotation_angle)

        self.rotation_step_input = angle_box(90.0, 0.1, tr("0° means free rotation"))
        self.rotation_step_input.editingFinished.connect(self._emit_rotation_step)

        settings_menu(
            self,
            (
                (tr("Angle:"), self.rotation_angle_input),
                (tr("Rotation step:"), self.rotation_step_input),
            ),
            tr("Reset rotation"),
        )
        self.set_rotation_step(rotation_step)
        self.set_rotation_angle(rotation_angle)

    def set_rotation_angle(self, rotation_angle: float):
        show_value(self.rotation_angle_input, rotation_angle % 360.0)
        self.setText(tr("Rotation {angle:.2f}°", angle=rotation_angle % 360.0))

    def set_rotation_step(self, rotation_step: float):
        show_value(self.rotation_step_input, rotation_step)
        self.rotation_angle_input.setSingleStep(rotation_step if rotation_step > 0.0 else 0.1)

    def _emit_rotation_angle(self):
        self.rotation_angle_input.interpretText()
        self.set_rotation_angle(self.rotation_angle_input.value())
        self.rotation_angle_requested.emit(self.rotation_angle_input.value())

    def _emit_rotation_step(self):
        self.rotation_step_input.interpretText()
        self.rotation_step_requested.emit(self.rotation_step_input.value())
