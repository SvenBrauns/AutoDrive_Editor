from PySide6.QtCore import Signal
from PySide6.QtWidgets import QPushButton, QWidget

from autodrive_editor.editing.path_shapes import PathOptions
from autodrive_editor.i18n import tr
from autodrive_editor.model.connections import ConnectionType
from autodrive_editor.ui.controls.inputs import choice_box, flag_box, number_box, option_row


class PathOptionsWidget(QWidget):
    """Node spacing, connection type and node type of the line and curve
    tools, and a button that creates the pending curve. For the Bézier tool
    it also offers the number of control points."""

    options_changed = Signal(object)
    apply_requested = Signal()

    def __init__(self, options: PathOptions, parent=None):
        super().__init__(parent)

        self.spacing_box = number_box(options.spacing, 0.5, 100.0, tr("Spacing of the new nodes"))
        self.connection_box = choice_box(
            ((each.value, each.name.capitalize()) for each in ConnectionType),
            options.connection_type.value,
            tr("Connection type of the new path"),
        )
        self.flag_box = flag_box(options.flag)
        self.control_points_box = choice_box(
            ((1, "1"), (2, "2")), options.control_points, tr("1: quadratic curve, 2: cubic curve")
        )
        self.control_points = option_row((tr("Control points"), self.control_points_box))

        self.apply_button = QPushButton(tr("Apply"))
        self.apply_button.setToolTip(tr("Create curve (Enter)"))
        self.apply_button.clicked.connect(self.apply_requested)

        option_row(
            (tr("Spacing"), self.spacing_box),
            ("Connection", self.connection_box),
            (tr("Node type"), self.flag_box),
            self.control_points,
            self.apply_button,
            parent=self,
        )
        self.set_control_points_visible(False)

        for signal in (
            self.spacing_box.valueChanged,
            self.connection_box.currentIndexChanged,
            self.flag_box.currentIndexChanged,
            self.control_points_box.currentIndexChanged,
        ):
            signal.connect(lambda: self.options_changed.emit(self.options))

    @property
    def options(self) -> PathOptions:
        return PathOptions(
            spacing=self.spacing_box.value(),
            connection_type=ConnectionType(self.connection_box.currentData()),
            flag=self.flag_box.currentData(),
            control_points=self.control_points_box.currentData(),
        )

    def set_control_points_visible(self, visible: bool):
        self.control_points.setVisible(visible)
