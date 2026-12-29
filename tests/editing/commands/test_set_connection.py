import pytest

from autodrive_editor.editing.commands.set_connection import SetConnectionCommand
from autodrive_editor.model.autodrive_data import AutoDriveData, NodeData
from autodrive_editor.model.connections import (
    CONNECTION_STATES,
    NO_CONNECTION,
    ConnectionType,
    get_connection_type,
    read_connection_state,
)


@pytest.fixture
def data():
    autodrive_data = AutoDriveData()
    autodrive_data.add_node(NodeData(1, 0, 0, 0))
    autodrive_data.add_node(NodeData(2, 10, 0, 0))
    return autodrive_data


def connect(data, connection_type, source=1, target=2):
    command = SetConnectionCommand(data, source, target, CONNECTION_STATES[connection_type])
    command.redo()
    return command


@pytest.mark.parametrize("connection_type", list(ConnectionType))
def test_created_connection_has_the_requested_type(data, connection_type):
    connect(data, connection_type)

    assert get_connection_type(data.nodes[1], data.nodes[2]) == connection_type
    assert data.validate_connections() == []


@pytest.mark.parametrize(
    ("connection_type", "source", "target"),
    [
        (ConnectionType.REGULAR, ({2}, set()), (set(), {1})),
        (ConnectionType.REVERSE, ({2}, set()), (set(), set())),
        (ConnectionType.DUAL, ({2}, {2}), ({1}, {1})),
    ],
)
def test_outgoing_and_incoming_of_each_type(data, connection_type, source, target):
    connect(data, connection_type)

    assert (data.nodes[1].outgoing, data.nodes[1].incoming) == source
    assert (data.nodes[2].outgoing, data.nodes[2].incoming) == target


def test_changing_type_replaces_connection(data):
    connect(data, ConnectionType.DUAL)

    connect(data, ConnectionType.REGULAR)

    assert read_connection_state(data, 1, 2) == CONNECTION_STATES[ConnectionType.REGULAR]


def test_undo_restores_previous_state(data):
    connect(data, ConnectionType.REVERSE)
    command = connect(data, ConnectionType.DUAL)

    command.undo()

    assert read_connection_state(data, 1, 2) == CONNECTION_STATES[ConnectionType.REVERSE]


def test_remove_connection(data):
    connect(data, ConnectionType.REGULAR)

    command = SetConnectionCommand(data, 1, 2, NO_CONNECTION)
    command.redo()

    assert read_connection_state(data, 1, 2) == NO_CONNECTION


def test_other_connections_are_untouched(data):
    data.add_node(NodeData(3, 20, 0, 0, incoming={1}))
    data.nodes[1].outgoing.add(3)

    connect(data, ConnectionType.DUAL)

    assert 3 in data.nodes[1].outgoing
    assert data.nodes[3].incoming == {1}


def test_unchanged_state_is_obsolete(data):
    connect(data, ConnectionType.REGULAR)

    command = SetConnectionCommand(data, 1, 2, CONNECTION_STATES[ConnectionType.REGULAR])

    assert command.isObsolete()


def test_reports_both_nodes(data):
    changes = []
    command = SetConnectionCommand(data, 1, 2, CONNECTION_STATES[ConnectionType.DUAL])
    command.set_change_listener(changes.append)

    command.redo()

    assert changes[0].connection_node_ids == {1, 2}


def test_rejects_self_connection_and_unknown_nodes(data):
    with pytest.raises(ValueError):
        SetConnectionCommand(data, 1, 1, NO_CONNECTION)

    with pytest.raises(ValueError):
        SetConnectionCommand(data, 1, 99, NO_CONNECTION)
