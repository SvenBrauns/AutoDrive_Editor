from dataclasses import replace

from PySide6.QtCore import Qt
from PySide6.QtGui import QAction, QActionGroup, QGuiApplication, QKeySequence
from PySide6.QtWidgets import QMainWindow

from autodrive_editor.error_log import set_debug_logging
from autodrive_editor.i18n import tr
from autodrive_editor.terrain.background_map import Background
from autodrive_editor.ui.actions.menus import SHOW_GROUPS, create_menu_bar
from autodrive_editor.ui.actions.shortcuts import ShortcutRegistry
from autodrive_editor.ui.actions.tool_catalog import (
    GENERATE_TASKS,
    GENERATE_TOOL,
    MERGED_TOOLS,
    TOOL_GROUPS,
    MergedTool,
    ToolDefinition,
    history_icon,
    merged_tool_of,
    tool_icon,
    tool_tooltip,
    variant_text,
)
from autodrive_editor.ui.actions.toolbars import TopToolbar, create_tool_strip
from autodrive_editor.ui.dialogs.help_dialogs import (
    open_log_folder,
    show_about,
    show_manual,
    show_version_history,
)
from autodrive_editor.ui.tools.generate_tool import GenerateTask
from autodrive_editor.ui.tools.interaction_mode import InteractionMode


class MainWindowActions:
    """Creates the window's actions and keeps the tool buttons in sync with the active tool. The
    menus and toolbars that show them are in menus.py and toolbars.py."""

    def __init__(self, window: QMainWindow):
        self.window = window

        self._create_actions()
        self._create_show_actions()
        self.tool_strip = create_tool_strip(self)
        self.recent_menu = create_menu_bar(self)
        self.top_toolbar = TopToolbar(self)
        self._create_shortcut_registry()
        self.apply_shortcuts(window.settings.shortcuts)

    def _create_shortcut_registry(self):
        """All actions whose shortcut can be changed, grouped like the menus. The names are
        stored in the settings, so they must not change."""

        self.shortcuts = ShortcutRegistry()
        tools = tr("Tools")

        for mode, action in self.tool_actions.items():
            self.shortcuts.add(f"tool_{mode.name.lower()}", tools, action)

        self.shortcuts.add(
            "align_measurement",
            tools,
            self.align_measurement_action,
            self.align_measurement_action.toolTip(),
        )

        groups = (
            (
                tr("File"),
                ("open", "reload", "save_xml", "save_xml_as", "load_route", "settings", "exit"),
            ),
            (
                tr("Edit"),
                ("undo", "redo", "copy", "cut", "paste", "paste_at_original")
                + ("select_all", "select_road_piece")
                + ("delete_selection", "delete_reconnect", "find", "grid_snap", "planning_mode")
                + ("vehicle_parking",),
            ),
            (
                tr("View"),
                (
                    "display_options",
                    "background_overview",
                    "background_ground",
                    "background_picture",
                )
                + ("zoom_in", "zoom_out", "zoom_to_selection", "show_whole_map", "reset_rotation"),
            ),
            (tr("Check"), ("check_network",)),
            (tr("Generate"), ("building_types",)),
            (
                tr("Help"),
                ("manual", "version_history", "check_updates", "open_log_folder", "about"),
            ),
        )

        for group, names in groups:
            for name in names:
                self.shortcuts.add(name, group, getattr(self, f"{name}_action"))

        view = tr("View")
        docks = (self.window.inspector_dock, self.window.marker_dock, self.window.check_dock)

        for dock in docks:
            self.shortcuts.add(f"panel_{dock.objectName()}", view, dock.toggleViewAction())

        self.shortcuts.add(
            "panel_debug_dock", tr("Help"), self.window.debug_dock.toggleViewAction()
        )

        self.shortcuts.add("show_marker_names", view, self.marker_names_action)

        for name, action in self.show_actions.items():
            self.shortcuts.add(f"show_{name}", view, action)

    def apply_shortcuts(self, changed: dict[str, list[str]]):
        """Sets the stored shortcuts and shows them in the tool tooltips."""

        self.shortcuts.apply(changed)

        for mode, definition in self.tool_definitions.items():
            action = self.tool_actions[mode]
            shortcut = action.shortcut().toString(QKeySequence.NativeText)
            action.setToolTip(tool_tooltip(action.text(), shortcut, definition.description))

        for tool in MERGED_TOOLS:
            self._show_current_variant(tool)

        self.show_generate_task(self.current_generate_task)

    def _create_actions(self):
        # One exclusive group for all map tools, so exactly one tool
        # is active. The measuring tools un-check it while measuring.
        self.tool_actions: dict[InteractionMode, QAction] = {}
        self.tool_definitions: dict[InteractionMode, ToolDefinition] = {}

        for group in TOOL_GROUPS:
            for entry in group:
                if isinstance(entry, MergedTool):
                    for variant in entry.variants:
                        self._create_tool_action(variant, variant_text(entry, variant))

                else:
                    self._create_tool_action(entry)

        self.selection_action = self.tool_actions[InteractionMode.SELECT]
        self.generate_action = self.tool_actions[InteractionMode.GENERATE]

        self.interaction_action_group = QActionGroup(self.window)

        for interaction_mode, action in self.tool_actions.items():
            self.interaction_action_group.addAction(action)

            action.triggered.connect(
                lambda checked, mode=interaction_mode: self._activate_tool(mode, checked)
            )

        self.selection_action.setChecked(True)

        # One strip button per merged tool: it shows the current variant and activates it.
        # The variant actions themselves are the buttons in the options bar.
        self.merged_tool_actions: dict[MergedTool, QAction] = {}
        self.current_variants: dict[MergedTool, InteractionMode] = {}

        for tool in MERGED_TOOLS:
            action = QAction(tool.text, self.window)
            action.setCheckable(True)
            action.triggered.connect(lambda checked, tool=tool: self._activate_merged_tool(tool))
            self.merged_tool_actions[tool] = action
            self.current_variants[tool] = tool.modes[0]

        # The tasks of the Generate tool: buttons in its options bar and entries of the
        # Generate menu.
        self.generate_task_actions: dict[GenerateTask, QAction] = {}
        self.current_generate_task = GenerateTask.ROUTE
        task_group = QActionGroup(self.window)

        for task, (icon, description) in GENERATE_TASKS.items():
            action = QAction(tool_icon(icon), task.display_name, self.window)
            action.setCheckable(True)
            action.setToolTip(tool_tooltip(self._generate_task_text(task), "", description))
            action.setStatusTip(description)
            action.triggered.connect(lambda checked, task=task: self.window.set_generate_task(task))
            task_group.addAction(action)
            self.generate_task_actions[task] = action

        window, files = self.window, self.window.files

        self.align_measurement_action = self._action(
            tr("Align view to line"),
            window.align_view_to_measurement,
            icon="measure_align",
            tip=tr("Rotate the view so that point A is on the left and point B on the right"),
            enabled=False,
        )
        self.align_measurement_action.setToolTip(tr("Align the measuring line horizontally"))

        self.open_action = self._action(
            tr("Open…"),
            files.open,
            QKeySequence.Open,
            icon="open",
            tip=tr("Open a route, a savegame or an AutoDrive XML file"),
        )
        self.reload_action = self._action(
            tr("Reload"),
            files.reload,
            "F5",
            tip=tr("Load the open file again from disk, e.g. after the game saved it"),
            enabled=False,
        )
        self.save_xml_action = self._action(
            tr("Save"),
            files.save_xml,
            QKeySequence.Save,
            icon="save",
            tip=tr("Save the AutoDrive data into the loaded file"),
            enabled=False,
        )
        # Named save_xml_as, so shortcuts stored for "Save as…" still apply.
        self.save_xml_as_action = self._action(
            tr("Save as route…"),
            files.save_as_route,
            "Ctrl+Shift+S",
            tip=tr("Keep a version of the network as a route in the RoutesManager"),
            enabled=False,
        )
        self.load_route_action = self._action(
            tr("Load route into savegame…"),
            files.load_route_into_savegame,
            tip=tr("Replace the savegame's network with a route of the RoutesManager"),
            enabled=False,
        )
        self.settings_action = self._action(tr("Settings…"), window.open_settings)
        self.exit_action = self._action(tr("Exit"), window.close)

        self.about_action = self._action(
            tr("About AutoDrive FS25 Editor"), lambda: show_about(window)
        )
        self.manual_action = self._action(tr("Manual"), lambda: show_manual(window), "F1")
        self.version_history_action = self._action(
            tr("Version history"), lambda: show_version_history(window)
        )
        self.check_updates_action = self._action(tr("Check for updates"), window.updates.check_now)
        self.open_log_folder_action = self._action(
            tr("Open log folder"), open_log_folder, tip=tr("Show the editor's log file in Explorer")
        )
        self.debug_log_action = self._switch(
            tr("Debug log"),
            self._set_debug_log,
            window.settings.debug_log,
            tip=tr("Write detailed entries to the log file, e.g. for each route search"),
        )

        self.display_options_action = self._action(
            tr("Display options…"), window.open_display_options
        )
        self.vehicle_parking_action = self._action(
            tr("Vehicle parking positions…"),
            window.vehicle_parking.open,
            tip=tr("Set the parking marker of each vehicle and implement of the savegame"),
        )
        self.building_types_action = self._action(
            tr("Building types…"),
            window.open_building_types,
            tip=tr("Choose the group of each building type and which ones are shown"),
        )

        self.background_action_group = QActionGroup(self.window)
        self.background_overview_action = self._background_action(
            Background.OVERVIEW, tr("Overview"), tr("Show the map image of the map mod")
        )
        self.background_ground_action = self._background_action(
            Background.GROUND,
            tr("Ground map"),
            tr(
                "Show the map drawn from its ground textures, with the fields, instead of the "
                "map image. Maps imported with an older version need to be imported again."
            ),
        )
        self.background_picture_action = self._background_action(
            Background.PICTURE,
            tr("Game picture"),
            tr("Show the map as the game draws it from above, captured with the companion mod"),
        )
        self.background_actions = {
            Background.OVERVIEW: self.background_overview_action,
            Background.GROUND: self.background_ground_action,
            Background.PICTURE: self.background_picture_action,
        }

        self.show_whole_map_action = self._action(
            tr("Show whole map"),
            window.project_coordinator.show_whole_map,
            "Home",
            enabled=False,
        )
        self.find_action = self._action(
            tr("Find marker or node…"), window.marker_dock.start_search, QKeySequence.Find
        )
        self.zoom_in_action = self._action(
            tr("Zoom in"), lambda: window.view.zoom_step(True), "+", "Num++", enabled=False
        )
        self.zoom_out_action = self._action(
            tr("Zoom out"), lambda: window.view.zoom_step(False), "-", "Num+-", enabled=False
        )
        self.zoom_to_selection_action = self._action(
            tr("Zoom to selection"), window.zoom_to_selection, "F", enabled=False
        )
        self.reset_rotation_action = self._action(
            tr("Reset rotation"), window.reset_view_rotation, enabled=False
        )
        self.capture_picture_action = self._action(
            tr("Capture game picture…"),
            window.picture_capture.open_dialog,
            tip=tr("Let the game render the whole map from above, with the companion mod"),
        )
        self.refresh_picture_action = self._switch(
            tr("Refresh game picture tiles"),
            window.picture_capture.set_refresh_active,
            icon="picture_refresh",
            tip=tr("Mark tiles of the game picture and let the game render them again"),
            enabled=False,
        )
        self.check_network_action = self._action(
            tr("Check network"),
            window.network_check.run,
            tip=tr(
                "Find overlapping nodes, nodes outside the map, wrong heights and bad connections"
            ),
        )

        self._create_undo_actions()
        self._create_selection_actions()
        self._create_clipboard_actions()

        self.grid_snap_action = self._switch(
            tr("Snap to grid"),
            lambda enabled: window.grid_coordinator.set_grid_snap_enabled(enabled),
            False,
            "S",
            icon="grid_snap",
        )
        self.planning_mode_action = self.window.planning.action

    def _action(self, text, trigger, *shortcuts, icon="", tip="", enabled=True) -> QAction:
        action = QAction(text, self.window)
        action.setShortcuts([QKeySequence(shortcut) for shortcut in shortcuts])
        action.setStatusTip(tip)
        action.setEnabled(enabled)

        if icon:
            action.setIcon(tool_icon(icon))

        if trigger is not None:
            action.triggered.connect(trigger)

        return action

    def _switch(self, text, toggled, checked=False, *shortcuts, **options) -> QAction:
        action = self._action(text, None, *shortcuts, **options)
        action.setCheckable(True)
        action.setChecked(checked)
        action.toggled.connect(toggled)

        return action

    def _background_action(self, background: Background, label: str, tip: str) -> QAction:
        action = self._switch(
            label,
            lambda checked: self.window.set_background(background) if checked else None,
            background == self.window.settings.background,
            tip=tip,
            # The others are enabled once a map that has them is loaded.
            enabled=background == Background.OVERVIEW,
        )
        self.background_action_group.addAction(action)

        return action

    def _set_keep_heights(self, keep: bool):
        self.window.settings.set_keep_paste_heights(keep)
        self.window.clipboard_operation.keep_heights = keep

    def _set_debug_log(self, enabled: bool):
        self.window.settings.set_debug_log(enabled)
        set_debug_logging(enabled)

    UNDO_TEXT = tr("Undo")
    REDO_TEXT = tr("Redo")

    def _create_tool_action(self, definition: ToolDefinition, text: str | None = None) -> QAction:
        action = QAction(tool_icon(definition.icon), text or definition.text, self.window)

        action.setCheckable(True)

        # The tooltip with the shortcut is set by apply_shortcuts.
        action.setShortcut(QKeySequence(definition.shortcut))

        action.setStatusTip(definition.description)

        # Added to the window so the shortcut also works while the
        # tool panel is hidden.
        self.window.addAction(action)

        self.tool_actions[definition.interaction_mode] = action
        self.tool_definitions[definition.interaction_mode] = definition

        return action

    def _create_undo_actions(self):
        edit_history = self.window.edit_history
        undo_group = edit_history.undo_group

        self.undo_action = self._create_history_action(
            icon="undo",
            base_text=self.UNDO_TEXT,
            shortcut=QKeySequence.Undo,
            trigger=self.window.undo,
            can_run_changed=undo_group.canUndoChanged,
            text_changed=undo_group.undoTextChanged,
        )

        # A junction being drawn and Find route waypoints can be undone even with nothing in the
        # history.
        junction = self.window.junction_operation
        find_route = self.window.find_route_operation

        def update_undo():
            self.undo_action.setEnabled(
                undo_group.canUndo()
                or junction.preview is not None
                or find_route.can_undo_waypoints
            )

        undo_group.canUndoChanged.connect(update_undo)
        junction.preview_changed.connect(update_undo)
        find_route.preview_changed.connect(update_undo)

        self.redo_action = self._create_history_action(
            icon="redo",
            base_text=self.REDO_TEXT,
            shortcut=QKeySequence.Redo,
            trigger=edit_history.redo,
            can_run_changed=undo_group.canRedoChanged,
            text_changed=undo_group.redoTextChanged,
        )

        style_hints = QGuiApplication.styleHints()
        style_hints.colorSchemeChanged.connect(self._update_history_icons)
        self._update_history_icons(style_hints.colorScheme())

    def _update_history_icons(self, color_scheme: Qt.ColorScheme):
        dark = color_scheme == Qt.ColorScheme.Dark
        self.undo_action.setIcon(history_icon("undo", dark))
        self.redo_action.setIcon(history_icon("redo", dark))

    def _create_selection_actions(self):
        window = self.window

        self.delete_selection_action = self._action(
            tr("Delete selection"), window.delete_selection, QKeySequence.Delete, enabled=False
        )
        self.delete_reconnect_action = self._action(
            tr("Delete selection and reconnect"),
            lambda: window.delete_selection_and_reconnect(),
            "Shift+Del",
            enabled=False,
        )
        self.select_all_action = self._action(
            tr("Select all"),
            lambda: window.selection_coordinator.select_all(),
            QKeySequence.SelectAll,
        )
        self.select_road_piece_action = self._action(
            tr("Select road piece"),
            lambda: window.selection_coordinator.grow_to_road_pieces(),
            tip=tr("Extend the selection to the whole road pieces, up to the next junctions"),
            enabled=False,
        )

    def set_selection_actions_enabled(self, enabled: bool):
        self.delete_selection_action.setEnabled(enabled)
        self.delete_reconnect_action.setEnabled(enabled)
        self.select_road_piece_action.setEnabled(enabled)

    def _create_clipboard_actions(self):
        clipboard = self.window.clipboard_operation

        self.copy_action = self._action(tr("Copy"), clipboard.copy, QKeySequence.Copy, icon="copy")
        self.cut_action = self._action(tr("Cut"), clipboard.cut, QKeySequence.Cut, icon="cut")
        self.paste_action = self._action(
            tr("Paste"), clipboard.paste, QKeySequence.Paste, icon="paste"
        )
        self.paste_at_original_action = self._action(
            tr("Paste at original position"),
            lambda: clipboard.paste(at_original_position=True),
            "Ctrl+Shift+V",
            icon="paste",
        )

        clipboard.keep_heights = self.window.settings.keep_paste_heights
        self.keep_heights_action = self._switch(
            tr("Keep heights when pasting"),
            self._set_keep_heights,
            clipboard.keep_heights,
            tip=tr("Pasted nodes keep their copied heights, e.g. on a bridge or ramp"),
        )

    def _create_history_action(
        self, icon: str, base_text: str, shortcut, trigger, can_run_changed, text_changed
    ) -> QAction:
        action = QAction(history_icon(icon), base_text, self.window)

        action.setShortcuts(shortcut)

        action.setEnabled(False)

        action.triggered.connect(trigger)

        can_run_changed.connect(action.setEnabled)

        # Shows e.g. "Undo: Move node".
        text_changed.connect(
            lambda command_text: action.setText(
                f"{base_text}: {command_text}" if command_text else base_text
            )
        )

        return action

    def _create_show_actions(self):
        self.marker_names_action = self._switch(
            tr("Marker names"),
            self.window.set_marker_names_visible,
            self.window.settings.marker_names_visible,
        )
        visibility = self.window.scene_renderer.visibility
        self.show_actions = {
            name: self._switch(
                label,
                lambda checked, name=name: self._set_shown(name, checked),
                getattr(visibility, name),
            )
            for group in SHOW_GROUPS
            for name, label in group
            if name != "marker_names"
        }

    def _set_shown(self, name: str, shown: bool):
        visibility = self.window.scene_renderer.visibility

        self.window.set_visibility(replace(visibility, **{name: shown}))

    def _check_tool_action(self, interaction_mode: InteractionMode | None):
        """Checks the action of the given tool, or none for None,
        without triggering it."""

        self.interaction_action_group.setExclusive(False)

        for mode, action in self.tool_actions.items():
            action.blockSignals(True)

            action.setChecked(mode == interaction_mode)

            action.blockSignals(False)

        self.interaction_action_group.setExclusive(True)

        for tool, action in self.merged_tool_actions.items():
            action.setChecked(interaction_mode in tool.modes)

    def sync_tool_actions(self):
        """Checks the button of the active tool."""

        mode = self.window.view.interaction_mode
        tool = merged_tool_of(mode)

        if tool is not None:
            self.current_variants[tool] = mode
            self._show_current_variant(tool)

        self._check_tool_action(mode)

    def set_measurement_alignment_enabled(self, enabled: bool):
        self.align_measurement_action.setEnabled(bool(enabled))

    def _show_current_variant(self, tool: MergedTool):
        """The strip button of a merged tool shows the icon and tooltip of its current variant."""

        variant = self.tool_actions[self.current_variants[tool]]
        action = self.merged_tool_actions[tool]
        action.setIcon(variant.icon())
        action.setToolTip(variant.toolTip())
        action.setStatusTip(variant.statusTip())

    @staticmethod
    def _generate_task_text(task: GenerateTask) -> str:
        return f"{GENERATE_TOOL.text} – {task.display_name}"

    def show_generate_task(self, task: GenerateTask):
        """Checks the task's button; the Generate button shows the task's icon and tooltip."""

        self.current_generate_task = task
        self.generate_task_actions[task].setChecked(True)
        shortcut = self.generate_action.shortcut().toString(QKeySequence.NativeText)
        self.generate_action.setIcon(self.generate_task_actions[task].icon())
        self.generate_action.setToolTip(
            tool_tooltip(self._generate_task_text(task), shortcut, GENERATE_TASKS[task][1])
        )

    def _activate_merged_tool(self, tool: MergedTool):
        self._activate_tool(self.current_variants[tool], True)
        # A click on the active tool un-checks its button; check it again.
        self.sync_tool_actions()

    def _activate_tool(self, interaction_mode: InteractionMode, checked: bool):
        if not checked:
            return

        self.window.set_interaction_mode(interaction_mode)
