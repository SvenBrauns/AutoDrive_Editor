"""Changed shortcuts in the running editor."""

import pytest

from autodrive_editor.ui.dialogs.settings_dialog import SettingsDialog
from autodrive_editor.ui.tools.interaction_mode import InteractionMode


@pytest.fixture
def clean_window(isolated_user_data, window):
    return window


def test_a_changed_variant_key_shows_in_the_strip_tooltip(clean_window):
    clean_window.actions.apply_shortcuts({"tool_create_nodes": ["Q"]})
    strip = clean_window.actions.merged_tool_actions

    assert any("(Q)" in action.toolTip() for action in strip.values())


def test_settings_apply_changed_shortcuts_and_tooltips(clean_window, monkeypatch):
    clean_window.settings.set_shortcuts({"tool_move_nodes": ["M"], "save_xml": []})
    monkeypatch.setattr(SettingsDialog, "exec", lambda dialog: True)

    clean_window.open_settings()

    move = clean_window.actions.tool_actions[InteractionMode.MOVE_NODES]
    assert move.shortcut().toString() == "M"
    assert "(M)" in move.toolTip()
    assert clean_window.actions.save_xml_action.shortcut().isEmpty()
