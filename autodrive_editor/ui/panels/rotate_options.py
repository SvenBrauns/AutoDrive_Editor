from PySide6.QtCore import Signal
from PySide6.QtWidgets import QWidget

from autodrive_editor.i18n import tr
from autodrive_editor.ui.controls.inputs import number_box, option_row


class RotateOptionsWidget(QWidget):
    """The snap step of the Rotate tool, shown in the options bar."""

    snap_angle_changed = Signal(float)

    def __init__(self, snap_angle: float, parent=None):
        super().__init__(parent)

        self.snap_angle_box = number_box(
            snap_angle,
            0.1,
            180.0,
            tr("Step while Shift is held during rotating"),
            suffix="°",
            step=1.0,
        )
        self.snap_angle_box.valueChanged.connect(self.snap_angle_changed)
        option_row((tr("Snap step (Shift):"), self.snap_angle_box), parent=self)
