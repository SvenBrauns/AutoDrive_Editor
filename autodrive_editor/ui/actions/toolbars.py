"""The toolbar above the map and the tool strip at its left."""

from PySide6.QtCore import QSize, Qt
from PySide6.QtWidgets import QMenu, QSizePolicy, QToolBar, QToolButton, QWidget

from autodrive_editor.i18n import tr
from autodrive_editor.ui.actions.tool_catalog import TOOL_GROUPS, MergedTool, tool_icon
from autodrive_editor.ui.controls.grid_controls import GridControls
from autodrive_editor.ui.controls.rotation_controls import RotationControls

ICON_SIZE = QSize(28, 28)
GAP_WIDTH = 8


def _create_toolbar(title: str, name: str, window) -> QToolBar:
    """A fixed toolbar with icons only."""

    toolbar = QToolBar(title, window)
    toolbar.setObjectName(name)
    toolbar.setMovable(False)
    toolbar.setFloatable(False)
    toolbar.setToolButtonStyle(Qt.ToolButtonIconOnly)
    toolbar.setIconSize(ICON_SIZE)

    return toolbar


def create_tool_strip(actions) -> QToolBar:
    """The one-column strip of all tools."""

    strip = _create_toolbar(tr("Tools"), "tool_strip", actions.window)
    strip.setOrientation(Qt.Vertical)
    # Not listed in the toolbar context menu, so it cannot be hidden.
    strip.toggleViewAction().setVisible(False)

    for index, group in enumerate(TOOL_GROUPS):
        if index:
            strip.addSeparator()

        for entry in group:
            if isinstance(entry, MergedTool):
                strip.addAction(actions.merged_tool_actions[entry])
            else:
                strip.addAction(actions.tool_actions[entry.interaction_mode])

    actions.window.addToolBar(Qt.LeftToolBarArea, strip)

    return strip


class TopToolbar:
    def __init__(self, actions):
        window = actions.window
        background_map = window.background_map
        self.toolbar = toolbar = _create_toolbar(tr("Quick access"), "quick_access_toolbar", window)
        window.addToolBar(Qt.TopToolBarArea, toolbar)

        # The three backgrounds, as in View → Background.
        self.background_button = QToolButton(toolbar)
        self.background_button.setToolTip(tr("Background"))
        self.background_button.setPopupMode(QToolButton.InstantPopup)
        background_menu = QMenu(self.background_button)
        background_menu.addActions(list(actions.background_actions.values()))
        self.background_button.setMenu(background_menu)

        self.rotation_controls = RotationControls(
            rotation_angle=window.view.rotation_angle,
            rotation_step=window.view.rotation_step,
            parent=toolbar,
        )
        self.rotation_controls.rotation_angle_requested.connect(window.set_view_rotation)
        self.rotation_controls.rotation_step_requested.connect(window.set_view_rotation_step)
        self.rotation_controls.reset_requested.connect(window.reset_view_rotation)

        self.grid_controls = GridControls(
            grid_visible=background_map.grid_visible,
            grid_spacing=background_map.grid_spacing,
            grid_rotation=background_map.grid_rotation,
            parent=toolbar,
        )

        toolbar.addActions([actions.open_action, actions.save_xml_action])
        self._add_gap()

        # Buttons of their own, so the growing action text, e.g. "Undo: Move 3 nodes", is only
        # their tooltip.
        for action in (actions.undo_action, actions.redo_action):
            button = QToolButton(toolbar)
            button.setDefaultAction(action)
            self._add_button(button)

        self._add_gap()
        toolbar.addActions([actions.copy_action, actions.cut_action, actions.paste_action])

        spacer = QWidget(toolbar)
        spacer.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        toolbar.addWidget(spacer)

        self._add_button(self.background_button, "background")
        self._add_button(self.grid_controls, "grid")
        toolbar.addAction(actions.grid_snap_action)
        self._add_button(self.rotation_controls, "view_rotation")
        toolbar.addAction(actions.refresh_picture_action)

        # A mode, not a tool: at the far right, apart from the tools.
        toolbar.addSeparator()
        toolbar.addAction(actions.planning_mode_action)

    def _add_button(self, button: QToolButton, icon: str = ""):
        if icon:
            button.setIcon(tool_icon(icon))

        button.setIconSize(ICON_SIZE)
        button.setToolButtonStyle(Qt.ToolButtonIconOnly)
        button.setAutoRaise(True)
        self.toolbar.addWidget(button)

    def _add_gap(self):
        """A separator with some free space on both sides, between button groups."""

        for is_separator in (False, True, False):
            if is_separator:
                self.toolbar.addSeparator()
            else:
                gap = QWidget(self.toolbar)
                gap.setFixedWidth(GAP_WIDTH)
                self.toolbar.addWidget(gap)
