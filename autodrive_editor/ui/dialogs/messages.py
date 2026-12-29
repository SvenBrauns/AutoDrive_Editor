from PySide6.QtWidgets import QMessageBox, QWidget

APP_TITLE = "AutoDrive FS25 Editor"


def inform(parent: QWidget, message: str):
    QMessageBox.information(parent, APP_TITLE, message)


def confirm(
    parent: QWidget,
    message: str,
    *,
    title: str = APP_TITLE,
    yes=QMessageBox.Yes,
    no=QMessageBox.No,
    default=QMessageBox.No,
) -> bool:
    """Asks a question with the two buttons; True for the first one."""

    return QMessageBox.question(parent, title, message, yes | no, default) == yes
