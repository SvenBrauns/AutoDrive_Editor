from PySide6.QtCore import Signal
from PySide6.QtWidgets import QPushButton, QWidget

from autodrive_editor.editing.parallel_lane import ParallelLaneOptions
from autodrive_editor.i18n import tr
from autodrive_editor.ui.controls.inputs import (
    choice_box,
    flag_box,
    number_box,
    option_row,
    show_value,
)


class ParallelLaneOptionsWidget(QWidget):
    """Distance, direction, node spacing and node type of the parallel lane, and a button that
    creates it. The pointer also sets the distance; set_distance() shows it here."""

    options_changed = Signal(object)
    apply_requested = Signal()

    def __init__(self, options: ParallelLaneOptions, parent=None):
        super().__init__(parent)

        self.distance_box = number_box(options.distance, 0.5, 100.0, tr("Distance of the new lane"))
        self.direction_box = choice_box(
            ((False, tr("Same")), (True, tr("Opposite"))),
            options.opposite,
            tr("Driving direction of the new lane"),
        )
        self.spacing_box = number_box(options.spacing, 0.5, 100.0, tr("Spacing of the new nodes"))
        self.flag_box = flag_box(options.flag)

        apply_button = QPushButton(tr("Apply"))
        apply_button.setToolTip(tr("Create the lane (Enter)"))
        apply_button.clicked.connect(self.apply_requested)

        option_row(
            (tr("Lane distance"), self.distance_box),
            (tr("Direction"), self.direction_box),
            (tr("Spacing"), self.spacing_box),
            (tr("Node type"), self.flag_box),
            apply_button,
            parent=self,
        )

        for signal in (
            self.distance_box.valueChanged,
            self.spacing_box.valueChanged,
            self.direction_box.currentIndexChanged,
            self.flag_box.currentIndexChanged,
        ):
            signal.connect(lambda: self.options_changed.emit(self.options))

    @property
    def options(self) -> ParallelLaneOptions:
        return ParallelLaneOptions(
            distance=self.distance_box.value(),
            opposite=self.direction_box.currentData(),
            spacing=self.spacing_box.value(),
            flag=self.flag_box.currentData(),
        )

    def set_distance(self, distance: float):
        """Shows the distance the pointer set, without sending it back."""

        show_value(self.distance_box, distance)
