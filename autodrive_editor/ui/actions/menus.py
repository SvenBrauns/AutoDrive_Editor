"""The menu bar: which action is in which menu."""

from PySide6.QtWidgets import QMenu

from autodrive_editor.i18n import tr

# Entries of View → Show by Visibility field, in groups. "marker_names" is its own setting.
SHOW_GROUPS = (
    (("nodes", tr("Nodes")), ("node_ids", tr("Node IDs"))),
    (
        ("regular_connections", tr("Regular connections")),
        ("dual_connections", tr("Dual connections")),
        ("reverse_connections", tr("Reverse connections")),
    ),
    (
        ("markers", tr("Markers")),
        ("marker_names", tr("Marker names")),
        ("parking", tr("Parking positions")),
        ("sheds", tr("Sheds")),
        ("silos", tr("Bunker silos")),
        ("stations", tr("Stations")),
        ("drivability", tr("Drivability map")),
    ),
    (("scale_bar", tr("Scale bar")),),
    (("hidden_selectable", tr("Hidden items can be selected")),),
)


def create_menu_bar(actions) -> QMenu:
    """Fills the window's menu bar with the actions of MainWindowActions.
    Returns the menu File → Open recent, which is filled each time it opens."""

    a, window = actions, actions.window
    recent_menu = QMenu(tr("Open recent"), window)
    recent_menu.aboutToShow.connect(lambda: fill_recent_menu(recent_menu, window.files))

    background_menu = QMenu(tr("Background"), window)
    background_menu.addActions(
        [*a.background_actions.values(), a.capture_picture_action, a.refresh_picture_action]
    )

    show_menu = QMenu(tr("Show"), window)
    shown = a.show_actions | {"marker_names": a.marker_names_action}
    _fill(show_menu, [[shown[name] for name, _ in group] for group in SHOW_GROUPS])

    menus = {
        tr("File"): [
            [a.open_action, recent_menu.menuAction(), a.reload_action]
            + [a.save_xml_action, a.save_xml_as_action, a.load_route_action],
            [a.settings_action],
            [a.exit_action],
        ],
        tr("Edit"): [
            [a.undo_action, a.redo_action],
            [a.copy_action, a.cut_action, a.paste_action, a.paste_at_original_action]
            + [a.keep_heights_action],
            [a.select_all_action, a.select_road_piece_action],
            [a.delete_selection_action, a.delete_reconnect_action],
            [a.find_action],
            [a.grid_snap_action],
            [a.planning_mode_action],
            [a.vehicle_parking_action],
        ],
        tr("View"): [
            [a.display_options_action, background_menu.menuAction()],
            [
                dock.toggleViewAction()
                for dock in (window.inspector_dock, window.marker_dock, window.check_dock)
            ],
            [show_menu.menuAction()],
            [a.zoom_in_action, a.zoom_out_action, a.zoom_to_selection_action]
            + [a.show_whole_map_action, a.reset_rotation_action],
        ],
        tr("Check"): [[a.check_network_action]],
        tr("Generate"): [[*a.generate_task_actions.values()], [a.building_types_action]],
        tr("Help"): [
            [a.manual_action, a.version_history_action, a.check_updates_action],
            [window.debug_dock.toggleViewAction(), a.debug_log_action, a.open_log_folder_action],
            [a.about_action],
        ],
    }

    for title, groups in menus.items():
        _fill(window.menuBar().addMenu(title), groups)

    return recent_menu


def _fill(menu: QMenu, groups):
    """Adds the groups of actions with a separator between them."""

    for index, group in enumerate(groups):
        if index:
            menu.addSeparator()

        menu.addActions(group)


def fill_recent_menu(menu: QMenu, files):
    """Fills File → Open recent from the settings."""

    items = files.settings.recent_items
    menu.clear()

    for item in items:
        action = menu.addAction(item.label)
        action.setStatusTip(item.path)
        action.triggered.connect(lambda checked=False, item=item: files.open_recent(item))

    if not items:
        menu.addAction(tr("No recent files")).setEnabled(False)

    menu.addSeparator()
    clear_action = menu.addAction(tr("Clear list"))
    clear_action.setEnabled(bool(items))
    clear_action.triggered.connect(files.clear_recent_items)
