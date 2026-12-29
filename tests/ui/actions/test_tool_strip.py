import pytest
from PySide6.QtTest import QTest

from autodrive_editor.measurement.mode import MeasurementMode
from autodrive_editor.ui.actions.tool_catalog import (
    CONNECT_TOOL,
    CREATE_TOOL,
    DRAW_TOOL,
    MEASURE_TOOL,
)
from autodrive_editor.ui.tools.interaction_mode import InteractionMode


def strip_buttons(window):
    strip = window.actions.tool_strip
    return {
        action: strip.widgetForAction(action)
        for action in strip.actions()
        if not action.isSeparator()
    }


def tool_button(window, text):
    for action, button in strip_buttons(window).items():
        if action.text() == text:
            return button
    raise AssertionError(f"no tool button {text!r}")


def checked_tools(window):
    return {mode for mode, action in window.actions.tool_actions.items() if action.isChecked()}


def test_clicking_move_tool_activates_it(window):
    tool_button(window, "Move").click()

    assert window.view.interaction_mode == InteractionMode.MOVE_NODES
    assert checked_tools(window) == {InteractionMode.MOVE_NODES}
    assert window.view.active_tool.status_hint() in window.status.text()


def test_measure_is_a_tool_and_another_tool_ends_measuring(window):
    tool_button(window, "Move").click()

    tool_button(window, "Measure").click()
    assert window.view.interaction_mode == InteractionMode.MEASURE_DISTANCE
    assert window.measurement_coordinator.mode == MeasurementMode.DISTANCE
    assert checked_tools(window) == {InteractionMode.MEASURE_DISTANCE}

    tool_button(window, "Move").click()
    assert window.view.interaction_mode != InteractionMode.MEASURE_DISTANCE
    assert window.measurement_coordinator.mode == MeasurementMode.INACTIVE
    assert checked_tools(window) == {InteractionMode.MOVE_NODES}


def test_debug_dock_shows_move_tool_name(window, qapp):
    window.debug_dock.show()
    tool_button(window, "Move").click()
    qapp.processEvents()

    assert window.debug_dock.values["interaction_mode"].text() == "Move nodes"


def test_tool_buttons_follow_mode_changes_from_code(window):
    window.set_interaction_mode(InteractionMode.CONNECT_DUAL)

    assert checked_tools(window) == {InteractionMode.CONNECT_DUAL}


# --- merged tools: one strip button, variants in the options bar ----


def strip_action(window, tool):
    return window.actions.merged_tool_actions[tool]


def test_merged_tool_button_shows_the_current_variant(window):
    create = strip_action(window, CREATE_TOOL)

    window.set_interaction_mode(InteractionMode.CREATE_SUBPRIO_NODES)
    subprio = window.actions.tool_actions[InteractionMode.CREATE_SUBPRIO_NODES]

    assert create.isChecked()
    assert create.icon().cacheKey() == subprio.icon().cacheKey()
    assert create.toolTip() == subprio.toolTip()


def test_merged_tool_button_activates_the_last_variant(window):
    window.set_interaction_mode(InteractionMode.CONNECT_DUAL)
    window.set_interaction_mode(InteractionMode.MOVE_NODES)

    assert not strip_action(window, CONNECT_TOOL).isChecked()

    tool_button(window, "Connect").click()

    assert window.view.interaction_mode == InteractionMode.CONNECT_DUAL
    assert strip_action(window, CONNECT_TOOL).isChecked()


def test_clicking_the_active_merged_tool_keeps_it_checked(window):
    tool_button(window, "Draw").click()
    tool_button(window, "Draw").click()

    assert window.view.interaction_mode == InteractionMode.DRAW_LINE
    assert strip_action(window, DRAW_TOOL).isChecked()


def test_switching_the_measure_variant_changes_the_measurement(window):
    window.set_interaction_mode(InteractionMode.MEASURE_DISTANCE)
    window.actions.tool_actions[InteractionMode.MEASURE_ANGLE].trigger()

    assert window.measurement_coordinator.mode == MeasurementMode.ANGLE
    assert strip_action(window, MEASURE_TOOL).isChecked()
    assert window.options_bar.stack.currentWidget().defaultAction() is (
        window.actions.align_measurement_action
    )


@pytest.mark.parametrize("mode", list(InteractionMode))
def test_the_shortcut_of_each_tool_picks_it(window, qapp, mode):
    other = InteractionMode.SELECT if mode != InteractionMode.SELECT else InteractionMode.MOVE_NODES
    window.set_interaction_mode(other)
    window.activateWindow()
    window.view.setFocus()

    QTest.keySequence(window.view, window.actions.tool_actions[mode].shortcut())
    qapp.processEvents()

    assert window.view.interaction_mode == mode
    assert checked_tools(window) == {mode}
