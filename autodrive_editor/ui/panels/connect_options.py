from PySide6.QtWidgets import QWidget

from autodrive_editor.i18n import tr
from autodrive_editor.ui.controls.inputs import flag_box, option_row


class ConnectOptionsWidget(QWidget):
    """Type of the nodes the Connect tool adds on free ground or in a connection."""

    def __init__(self, set_flag, parent=None):
        super().__init__(parent)

        self.flag_box = flag_box()
        self.flag_box.currentIndexChanged.connect(lambda: set_flag(self.flag_box.currentData()))
        option_row((tr("Node type"), self.flag_box), parent=self)
