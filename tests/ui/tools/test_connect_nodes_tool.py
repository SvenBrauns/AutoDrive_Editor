"""The three "Verbinden" tools, driven by real mouse and key input."""

import pytest
from mouse_helpers import click, cursor_shape, drag, hover, press_escape, view_pos
from PySide6.QtCore import QPoint, QRectF, Qt

from autodrive_editor.model.connections import (
    CONNECTION_STATES,
    NO_CONNECTION,
    ConnectionType,
    read_connection_state,
)
from autodrive_editor.ui.tools.interaction_mode import InteractionMode

# Test network from conftest: 1 -> 2 -> 3 (regular) on z=0 at x = 0, 10, 20.

MODES = {
    ConnectionType.REGULAR: InteractionMode.CONNECT_REGULAR,
    ConnectionType.DUAL: InteractionMode.CONNECT_DUAL,
    ConnectionType.REVERSE: InteractionMode.CONNECT_REVERSE,
}

EMPTY = (5, 20)


def data(window):
    return window.project_coordinator.autodrive_data


def state(window, source, target):
    return read_connection_state(data(window), source, target)


def tool(window):
    return window.view.active_tool


def connections_between(window, a, b):
    return [
        c
        for c in window.scene_renderer.connection_spatial_index.get_connections_in_rect(
            QRectF(-100, -100, 200, 200)
        )
        if {c.source_id, c.target_id} == {a, b}
    ]


@pytest.fixture
def connecting(zoomed_window):
    def use(connection_type):
        zoomed_window.set_interaction_mode(MODES[connection_type])
        return zoomed_window

    return use


@pytest.mark.parametrize("connection_type", list(ConnectionType))
def test_clicking_two_nodes_connects_them(connecting, connection_type):
    window = connecting(connection_type)

    click(window, view_pos(window, 0, 0))
    click(window, view_pos(window, 20, 0))

    assert state(window, 1, 3) == CONNECTION_STATES[connection_type]
    drawn = connections_between(window, 1, 3)
    assert [c.connection_type for c in drawn] == [connection_type]


def test_chain_continues_from_last_node(connecting):
    window = connecting(ConnectionType.DUAL)

    for x in (0, 10, 20):
        click(window, view_pos(window, x, 0))

    assert state(window, 1, 2) == CONNECTION_STATES[ConnectionType.DUAL]
    assert state(window, 2, 3) == CONNECTION_STATES[ConnectionType.DUAL]
    assert window.edit_history.undo_stack.count() == 2
    assert window.connect_nodes_operation.start_node.node_id == 3


def test_same_type_removes_existing_connection(connecting):
    window = connecting(ConnectionType.REGULAR)  # 1 -> 2 is regular already

    click(window, view_pos(window, 0, 0))
    click(window, view_pos(window, 10, 0))

    assert state(window, 1, 2) == NO_CONNECTION
    assert connections_between(window, 1, 2) == []
    assert window.status.text() == "Regular connection 1 → 2 removed"


def test_other_type_replaces_existing_connection(connecting):
    window = connecting(ConnectionType.REVERSE)

    click(window, view_pos(window, 0, 0))
    click(window, view_pos(window, 10, 0))

    assert state(window, 1, 2) == CONNECTION_STATES[ConnectionType.REVERSE]
    assert window.actions.undo_action.text() == "Undo: Change connection"


def test_clicking_opposite_direction_flips_regular_connection(connecting):
    window = connecting(ConnectionType.REGULAR)

    click(window, view_pos(window, 10, 0))
    click(window, view_pos(window, 0, 0))

    assert state(window, 2, 1) == CONNECTION_STATES[ConnectionType.REGULAR]


def test_undo_restores_connection_and_drawing(connecting):
    window = connecting(ConnectionType.DUAL)
    click(window, view_pos(window, 0, 0))
    click(window, view_pos(window, 10, 0))

    window.actions.undo_action.trigger()

    assert state(window, 1, 2) == CONNECTION_STATES[ConnectionType.REGULAR]
    assert [c.connection_type for c in connections_between(window, 1, 2)] == [
        ConnectionType.REGULAR
    ]


def test_clicks_on_free_ground_draw_a_connected_road(connecting):
    window = connecting(ConnectionType.DUAL)
    click(window, view_pos(window, 20, 0))

    click(window, view_pos(window, 20, 20))
    click(window, view_pos(window, 30, 20))

    nodes = data(window).nodes
    assert (nodes[4].x, nodes[4].z) == pytest.approx((20, 20), abs=0.3)
    assert state(window, 3, 4) == state(window, 4, 5) == CONNECTION_STATES[ConnectionType.DUAL]
    assert window.connect_nodes_operation.start_node.node_id == 5
    assert window.actions.undo_action.text() == "Undo: Add connected node"


def test_click_on_a_connection_inserts_a_node_and_connects_it(connecting):
    window = connecting(ConnectionType.REGULAR)
    window.connect_options.flag_box.setCurrentIndex(1)  # Subprio
    click(window, view_pos(window, 5, 20))

    click(window, view_pos(window, 15, 0.5))
    window.actions.undo_action.trigger()
    window.actions.redo_action.trigger()

    nodes = data(window).nodes
    assert nodes[5].is_subprio
    assert nodes[2].outgoing == {5} and nodes[5].outgoing == {3}
    assert state(window, 4, 5) == CONNECTION_STATES[ConnectionType.REGULAR]


def test_escape_ends_chain(connecting):
    window = connecting(ConnectionType.REGULAR)
    click(window, view_pos(window, 0, 0))

    press_escape(window)
    click(window, view_pos(window, 20, 0))

    assert state(window, 1, 3) == NO_CONNECTION


def test_clicking_start_node_again_does_nothing(connecting):
    window = connecting(ConnectionType.REGULAR)

    click(window, view_pos(window, 0, 0))
    click(window, view_pos(window, 0, 0))

    assert window.edit_history.undo_stack.count() == 0
    assert window.connect_nodes_operation.start_node.node_id == 1


def test_dragging_pans_without_connecting(connecting):
    window = connecting(ConnectionType.REGULAR)
    click(window, view_pos(window, 0, 0))
    start = view_pos(window, 20, 0)

    drag(window, start, start + QPoint(60, 0))

    assert state(window, 1, 3) == NO_CONNECTION
    assert window.connect_nodes_operation.start_node.node_id == 1


def test_preview_line_follows_mouse(connecting):
    window = connecting(ConnectionType.DUAL)
    assert tool(window).preview.path is None

    click(window, view_pos(window, 0, 0))
    hover(window, view_pos(window, 5, 20))

    line = tool(window).preview.path
    start, end = (line.elementAt(index) for index in range(2))

    assert (start.x, start.y) == (0, 0)
    assert (end.x, end.y) == pytest.approx((5, 20), abs=0.5)
    assert cursor_shape(window) == Qt.CrossCursor

    press_escape(window)
    assert tool(window).preview.path is None


def test_switching_tool_ends_chain(connecting):
    window = connecting(ConnectionType.REGULAR)
    click(window, view_pos(window, 0, 0))

    window.set_interaction_mode(InteractionMode.CONNECT_DUAL)

    assert window.connect_nodes_operation.start_node is None


def test_chain_ends_when_start_node_is_deleted(connecting):
    window = connecting(ConnectionType.REGULAR)
    click(window, view_pos(window, 0, 0))

    window.delete_nodes_operation.delete_nodes({1})

    assert window.connect_nodes_operation.start_node is None


def test_loading_data_ends_chain(connecting, write_xml):
    window = connecting(ConnectionType.REGULAR)
    click(window, view_pos(window, 0, 0))

    window.project_coordinator.load_xml_file(write_xml())

    assert window.connect_nodes_operation.start_node is None
    hover(window, QPoint(100, 100))  # must not touch the deleted preview item


@pytest.mark.parametrize("connection_type", list(ConnectionType))
def test_chaining_keeps_previous_connection_drawn(connecting, connection_type):
    # Reported bug: reverse A -> B disappeared after connecting B -> C,
    # because B does not list A for a reverse connection.
    window = connecting(connection_type)
    click(window, view_pos(window, 0, 0))
    click(window, view_pos(window, 20, 0))  # 1 -> 3
    click(window, view_pos(window, 10, 0))  # 3 -> 2

    assert state(window, 1, 3) == CONNECTION_STATES[connection_type]
    assert [c.connection_type for c in connections_between(window, 1, 3)] == [connection_type]
