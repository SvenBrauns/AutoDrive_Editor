import pytest
from base_game_helpers import make_installation
from game_folder_helpers import make_game_folder
from PySide6.QtCore import QByteArray

from autodrive_editor.editing.junctions.junction_box import Style
from autodrive_editor.editing.junctions.road_lanes import (
    Stem,
)
from autodrive_editor.editing.parking.bunker_silo import DEFAULT_PATTERNS
from autodrive_editor.editing.parking.parking_layout import ParkingMode
from autodrive_editor.editing.path_shapes import PathOptions
from autodrive_editor.editing.routes.route_finder import Vehicle
from autodrive_editor.editing.stations.station_layout import (
    MarkerRule,
    StationSettings,
    default_marker_rules,
)
from autodrive_editor.file_io.savegame_buildings import BuildingGroup
from autodrive_editor.file_io.savegame_stations import StopKind
from autodrive_editor.game.game_folder import GameFolder
from autodrive_editor.game.game_installation import GameInstallation
from autodrive_editor.model.autodrive_data import SUBPRIO_FLAG
from autodrive_editor.model.connections import ConnectionType
from autodrive_editor.rendering.visibility import Visibility
from autodrive_editor.settings import app_settings
from autodrive_editor.settings.app_settings import AppSettings
from autodrive_editor.settings.recent_items import RecentItem, RecentKind
from autodrive_editor.settings.view_state import ViewState
from autodrive_editor.terrain.background_map import Background

pytestmark = pytest.mark.usefixtures("isolated_user_data")


def test_settings_live_in_the_user_data_folder(isolated_user_data):
    settings = AppSettings()

    assert settings.settings_path == isolated_user_data / "settings.ini"


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("path_options", PathOptions(7.5, ConnectionType.DUAL, SUBPRIO_FLAG, control_points=1)),
        ("rotate_snap_angle", 7.5),
        ("check_tolerances", (0.25, 3.0)),
        ("visibility", Visibility(nodes=False, node_ids=True, hidden_selectable=True)),
        ("theme", "dark"),
        ("shortcuts", {"save_xml": ["Ctrl+Alt+S"], "exit": []}),
        ("check_updates", True),
        ("hidden_building_types", {"b.xml", "a.xml"}),
        ("building_groups", {"a.xml": BuildingGroup.SHEDS}),
        ("background", Background.PICTURE),
        ("reopen_last", False),
        ("vehicle", Vehicle(width=3.5, margin=1.0)),
        ("curve_radius", 8.5),
        ("debug_log", True),
        ("junction_style", Style.CURVES),
        ("junction_stem", (Stem.TWO_LANES, 7.0)),
        ("picture_wait_ms", 300),
        ("window_layout", (QByteArray(b"geometry"), QByteArray(b"state"))),
    ],
)
def test_a_changed_setting_is_kept_between_sessions(name, value):
    assert getattr(AppSettings(), name) != value

    getattr(AppSettings(), f"set_{name}")(*(value if isinstance(value, tuple) else (value,)))

    assert getattr(AppSettings(), name) == value


def test_game_folder_is_kept_between_sessions(tmp_path):
    AppSettings().set_game_folder(tmp_path / "fs25")

    assert AppSettings().game_folder.path == tmp_path / "fs25"


def test_game_folder_can_be_cleared(tmp_path):
    settings = AppSettings()
    settings.set_game_folder(tmp_path)

    settings.set_game_folder(None)

    assert AppSettings().game_folder is None


def test_first_start_stores_detected_game_folder(tmp_path, monkeypatch):
    fake = make_game_folder(tmp_path / "FarmingSimulator2025")
    monkeypatch.setattr(GameFolder, "default_path", staticmethod(lambda: fake))

    folder = AppSettings().ensure_game_folder()

    assert folder.path == fake
    assert AppSettings().game_folder.path == fake


def test_configured_game_folder_is_not_replaced_by_detection(tmp_path, monkeypatch):
    fake = make_game_folder(tmp_path / "FarmingSimulator2025")
    monkeypatch.setattr(GameFolder, "default_path", staticmethod(lambda: fake))
    settings = AppSettings()
    settings.set_game_folder(tmp_path / "my_own_choice")

    assert settings.ensure_game_folder().path == tmp_path / "my_own_choice"


def test_without_game_folder_nothing_is_stored(tmp_path, monkeypatch):
    monkeypatch.setattr(GameFolder, "default_path", staticmethod(lambda: tmp_path / "none"))

    assert AppSettings().ensure_game_folder() is None


def test_install_folder_is_detected_and_kept(tmp_path, isolated_user_data, monkeypatch):
    install = make_installation(tmp_path / "FS25")
    monkeypatch.setattr(
        GameInstallation, "detect", classmethod(lambda cls: GameInstallation(install))
    )

    assert AppSettings().ensure_install_folder().path == install
    assert AppSettings().install_folder.path == install


def test_install_folder_can_be_cleared(tmp_path, isolated_user_data):
    settings = AppSettings()
    settings.set_install_folder(tmp_path)
    settings.set_install_folder(None)

    assert AppSettings().install_folder is None


def test_setup_is_needed_until_marked_done(tmp_path, isolated_user_data):
    settings = AppSettings()
    assert settings.needs_setup

    settings.mark_setup_done()

    assert not AppSettings().needs_setup


def test_setup_is_needed_again_when_a_folder_is_gone(tmp_path, isolated_user_data):
    settings = AppSettings()
    settings.set_game_folder(make_game_folder(tmp_path / "fs25"))
    settings.set_install_folder(make_installation(tmp_path / "install"))
    settings.mark_setup_done()
    assert not settings.needs_setup

    settings.set_install_folder(tmp_path / "moved")

    assert settings.needs_setup


def test_invalid_stored_path_options_fall_back_to_defaults():
    settings = AppSettings()
    settings.set_path_options(PathOptions(7.5, ConnectionType.DUAL, SUBPRIO_FLAG))
    settings._settings.setValue(AppSettings.PATH_CONNECTION_KEY, "nonsense")

    assert AppSettings().path_options == PathOptions()


def test_invalid_stored_control_points_fall_back_to_defaults():
    AppSettings()._settings.setValue(AppSettings.PATH_CONTROL_POINTS_KEY, 3)

    assert AppSettings().path_options == PathOptions()


def test_language_follows_windows_until_one_is_chosen(monkeypatch):
    monkeypatch.setattr(app_settings, "system_language", lambda: "de")
    assert AppSettings().language == "de"

    AppSettings().set_language("en")

    assert AppSettings().language == "en"


def test_unknown_stored_language_falls_back_to_windows(monkeypatch):
    monkeypatch.setattr(app_settings, "system_language", lambda: "de")
    AppSettings().set_language("fr")

    assert AppSettings().language == "de"


def test_unknown_theme_falls_back_to_windows():
    AppSettings().set_theme("purple")

    assert AppSettings().theme == "system"


def test_unreadable_shortcuts_are_left_out():
    settings = AppSettings()
    settings._settings.setValue(AppSettings.SHORTCUTS_KEY, "not json")
    assert settings.shortcuts == {}

    settings.set_shortcuts({"save_xml": "Ctrl+S", "exit": [1], "copy": ["Ctrl+C"]})
    assert settings.shortcuts == {"copy": ["Ctrl+C"]}


def test_parking_templates_are_kept_per_shed_type():
    AppSettings().save_parking_template("a.xml", "Big", {"bays": 2})
    AppSettings().save_parking_template("a.xml", "Small", {"bays": 5})
    AppSettings().save_parking_template("b.xml", "Other", {"bays": 1})

    settings = AppSettings()

    assert settings.parking_templates("a.xml") == {"Big": {"bays": 2}, "Small": {"bays": 5}}
    assert settings.last_parking_template("a.xml") == "Small"
    assert settings.parking_templates("c.xml") == {}
    assert settings.last_parking_template("c.xml") is None


def test_last_parking_template_follows_loading_and_deleting():
    settings = AppSettings()
    settings.save_parking_template("a.xml", "Big", {})
    settings.save_parking_template("a.xml", "Small", {})

    settings.set_last_parking_template("a.xml", "Big")
    assert settings.last_parking_template("a.xml") == "Big"

    settings.delete_parking_template("a.xml", "Big")
    assert settings.parking_templates("a.xml") == {"Small": {}}
    assert settings.last_parking_template("a.xml") is None


def test_unknown_building_groups_are_ignored():
    settings = AppSettings()
    settings._settings.setValue(
        settings.BUILDING_GROUPS_KEY, '{"a.xml": "garages", "b.xml": "other"}'
    )

    assert settings.building_groups == {"b.xml": BuildingGroup.OTHER}


def test_old_ground_map_switch_becomes_the_ground_map_background():
    settings = AppSettings()
    settings._settings.setValue(settings.GROUND_MAP_KEY, True)

    assert AppSettings().background == Background.GROUND


def test_unknown_background_falls_back_to_the_map_image():
    settings = AppSettings()
    settings._settings.setValue(settings.BACKGROUND_KEY, "satellite")

    assert AppSettings().background == Background.OVERVIEW


def test_invalid_vehicle_values_fall_back_to_the_defaults():
    settings = AppSettings()
    settings.set_vehicle(Vehicle(0, 3, 0.5))

    assert settings.vehicle == Vehicle()


def test_station_settings_are_kept():
    settings = AppSettings()
    assert settings.station_settings == StationSettings()

    settings.set_station_settings(StationSettings(8.0, 12.0, 4.0, 3.0))
    settings.set_generator_spacing(6.0)

    assert AppSettings().station_settings == StationSettings(8.0, 12.0, 6.0, 3.0)


def test_marker_rules_are_kept_and_invalid_ones_fall_back():
    settings = AppSettings()
    rules = settings.marker_rules
    assert rules == default_marker_rules()

    rules[StopKind.PRODUCTION] = MarkerRule("VK-{building}", "VK")
    settings.set_marker_rules(rules)
    settings.set_marker_start(5)

    assert AppSettings().marker_rules == rules
    assert AppSettings().marker_start == 5

    rules[StopKind.PRODUCTION] = MarkerRule("VK-{name}", "VK")
    settings.set_marker_rules(rules)

    assert AppSettings().marker_rules == default_marker_rules()


def test_silo_patterns_are_kept_and_invalid_ones_fall_back():
    settings = AppSettings()
    assert settings.silo_patterns == DEFAULT_PATTERNS

    patterns = dict(DEFAULT_PATTERNS) | {ParkingMode.BACK_IN: ("{letter}{n}", "{building} silos")}
    settings.set_silo_patterns(patterns)

    assert AppSettings().silo_patterns == patterns

    settings.set_silo_patterns(patterns | {ParkingMode.BACK_IN: ("KS-{n}", "{building}-{n}")})

    assert AppSettings().silo_patterns == DEFAULT_PATTERNS


def test_map_chosen_for_a_file_is_remembered(tmp_path):
    AppSettings().set_file_map(tmp_path / "a.xml", "LS25_Testkarte")

    assert AppSettings().file_map(tmp_path / "a.xml") == "LS25_Testkarte"
    assert AppSettings().file_map(tmp_path / "b.xml") is None


def recent(path) -> RecentItem:
    return RecentItem(RecentKind.XML, str(path), path.name)


def test_view_of_a_recent_file_is_kept(tmp_path):
    settings = AppSettings()
    settings.set_recent_items([recent(tmp_path / "a.xml")])
    view = ViewState(10.0, -20.0, 2.5, 45.0)

    settings.set_file_view(tmp_path / "a.xml", view)

    assert AppSettings().file_view(tmp_path / "a.xml") == view
    assert AppSettings().file_view(tmp_path / "b.xml") is None


def test_views_are_kept_only_for_files_in_the_recent_list(tmp_path):
    settings = AppSettings()
    settings.set_recent_items([recent(tmp_path / "a.xml")])
    settings.set_file_view(tmp_path / "a.xml", ViewState(1, 2, 3, 4))

    settings.set_file_view(tmp_path / "b.xml", ViewState(1, 2, 3, 4))
    assert settings.file_view(tmp_path / "b.xml") is None

    settings.set_recent_items([recent(tmp_path / "b.xml")])
    settings.set_file_view(tmp_path / "b.xml", ViewState(1, 2, 3, 4))
    assert settings.file_view(tmp_path / "a.xml") is None
