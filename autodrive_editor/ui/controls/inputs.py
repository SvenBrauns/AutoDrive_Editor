"""Input fields, option rows and buttons shared by the option bars, toolbar menus and dialogs."""

from PySide6.QtCore import QSignalBlocker
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QMenu,
    QPushButton,
    QToolButton,
    QVBoxLayout,
    QWidget,
    QWidgetAction,
)

from autodrive_editor.i18n import tr
from autodrive_editor.model.autodrive_data import REGULAR_FLAG, SUBPRIO_FLAG


def number_box(
    value: float,
    minimum: float,
    maximum: float,
    tool_tip: str = "",
    *,
    suffix: str = " m",
    decimals: int = 1,
    step: float = 0.5,
) -> QDoubleSpinBox:
    box = QDoubleSpinBox()
    box.setRange(minimum, maximum)
    box.setDecimals(decimals)
    box.setSingleStep(step)
    box.setSuffix(suffix)
    box.setToolTip(tool_tip)
    box.setValue(value)
    return box


def choice_box(choices, current, tool_tip: str = "") -> QComboBox:
    """A combo box of (value, name) choices."""

    box = QComboBox()
    box.setToolTip(tool_tip)

    for value, name in choices:
        box.addItem(name, value)

    box.setCurrentIndex(box.findData(current))
    return box


def flag_box(flag: int = REGULAR_FLAG) -> QComboBox:
    return choice_box(
        ((REGULAR_FLAG, tr("Regular")), (SUBPRIO_FLAG, tr("Subprio"))),
        flag,
        tr("Type of the new nodes"),
    )


def show_value(box: QDoubleSpinBox, value: float):
    """Shows a value set elsewhere, without sending it back."""

    with QSignalBlocker(box):
        box.setValue(value)


def option_row(*items, parent: QWidget | None = None) -> QWidget:
    """Options side by side: widgets, or (title, widget) with a label before the widget. With a
    parent they fill it from the left."""

    row = parent or QWidget()
    layout = QHBoxLayout(row)
    layout.setContentsMargins(0, 0, 0, 0)

    for item in items:
        title, widget = item if isinstance(item, tuple) else (None, item)

        if title:
            layout.addWidget(QLabel(title, row))

        layout.addWidget(widget)

        if title:
            layout.addSpacing(8)

    if parent:
        layout.addStretch(1)

    return row


def note_label(text: str) -> QLabel:
    label = QLabel(text)
    label.setWordWrap(True)
    return label


def settings_menu(button: QToolButton, rows, reset_text: str) -> QMenu:
    """The menu of a toolbar button: rows of (title, input) or a widget, and a reset button that
    sends the button's reset_requested."""

    menu = QMenu(button)
    content = QWidget()
    content.setMinimumWidth(280)
    form = QFormLayout()

    for row in rows:
        form.addRow(*row) if isinstance(row, tuple) else form.addRow(row)

    reset_button = QPushButton(reset_text)
    reset_button.clicked.connect(lambda: (button.reset_requested.emit(), menu.close()))

    layout = QVBoxLayout(content)
    layout.addLayout(form)
    layout.addWidget(reset_button)

    action = QWidgetAction(menu)
    action.setDefaultWidget(content)
    menu.addAction(action)
    button.setMenu(menu)
    return menu


def angle_box(maximum: float, step: float, tool_tip: str = "") -> QDoubleSpinBox:
    """An angle in a toolbar menu; sent once typing is finished."""

    box = number_box(0.0, 0.0, maximum, tool_tip, suffix="°", decimals=2, step=step)
    box.setKeyboardTracking(False)
    return box


def ok_cancel_buttons(dialog: QDialog) -> QDialogButtonBox:
    buttons = QDialogButtonBox(
        QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel, dialog
    )
    buttons.accepted.connect(dialog.accept)
    buttons.rejected.connect(dialog.reject)
    return buttons
