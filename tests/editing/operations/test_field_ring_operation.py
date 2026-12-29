import os

import pytest
from costmap_helpers import make_costmap
from field_ground_helpers import ground_file_bytes

from autodrive_editor.editing.edit_context import EditContext
from autodrive_editor.editing.edit_history import EditHistory
from autodrive_editor.editing.fields.field_ring import FieldRingOptions
from autodrive_editor.editing.operations.field_ring import FieldRingOperation
from autodrive_editor.file_io.field_ground import GROUND_FILE_NAME
from autodrive_editor.file_io.ground_map import Field
from autodrive_editor.model.autodrive_data import SUBPRIO_FLAG, AutoDriveData

# On the savegame's map of 128 × 128 pixels, 64 × 64 m: from -27 to 13 m.
FIELD = (10, 10, 90, 90)
MAP_FIELD = Field(1, [(0, 0), (30, 0), (30, 30), (0, 30)])


class Fixture:
    def __init__(self, savegame):
        self.savegame = savegame
        self.costmap = None
        self.map_fields = []
        self.data = AutoDriveData()
        self.history = EditHistory()
        self.messages = []
        self.operation = FieldRingOperation(
            EditContext(edit_history=self.history, autodrive_data_provider=lambda: self.data),
            savegame_provider=lambda: self.savegame,
            costmap_provider=lambda: self.costmap,
            map_fields_provider=lambda: self.map_fields,
            height_for_new_node=lambda data, x, z: 42.0,
        )
        self.operation.status_changed.connect(self.messages.append)

    def write_fields(self, *fields, time=1):
        path = self.savegame / GROUND_FILE_NAME
        path.write_bytes(ground_file_bytes(fields))
        os.utime(path, (time, time))


@pytest.fixture
def setup(tmp_path):
    return Fixture(tmp_path)


def bounds(ring):
    xs, zs = zip(*ring, strict=True)
    return min(xs), min(zs), max(xs), max(zs)


def test_a_click_creates_a_closed_one_way_ring_in_one_undo_step(setup):
    setup.write_fields(FIELD)

    assert setup.operation.create_at(0, 0)

    nodes = setup.data.nodes
    assert len(nodes) > 8
    assert all(len(node.outgoing) == len(node.incoming) == 1 for node in nodes.values())
    assert {(node.y, node.flag) for node in nodes.values()} == {(42.0, SUBPRIO_FLAG)}

    # Following the connections leads once around.
    start = node_id = min(nodes)
    for _ in nodes:
        (node_id,) = nodes[node_id].outgoing
    assert node_id == start

    setup.history.undo()

    assert not setup.data.nodes


def test_a_field_enlarged_in_the_game_gets_its_new_edge(setup):
    setup.write_fields(FIELD)
    before = bounds(setup.operation.rings_at(0, 0)[0])

    setup.write_fields(FIELD, (90, 10, 120, 90), time=2)
    after = bounds(setup.operation.rings_at(0, 0)[0])

    assert after[2] == pytest.approx(before[2] + 15, abs=0.5)


def test_the_savegame_wins_over_the_outlines_of_the_map(setup):
    setup.map_fields = [MAP_FIELD]
    setup.write_fields(FIELD)

    # Field of the map only: it was removed in the game.
    assert setup.operation.rings_at(20, 20) == []
    assert setup.operation.rings_at(-20, -20)


@pytest.mark.parametrize("damaged", [False, True])
def test_without_readable_fields_of_a_savegame_the_map_outlines_are_used(setup, damaged):
    setup.map_fields = [MAP_FIELD]

    if damaged:
        (setup.savegame / GROUND_FILE_NAME).write_bytes(b"damaged")
    else:
        setup.savegame = None

    setup.operation.options = FieldRingOptions(offset=-2)

    assert bounds(setup.operation.rings_at(15, 15)[0]) == pytest.approx((2, 2, 28, 28), abs=0.1)
    assert setup.operation.create_at(15, 15)
    assert "without changes made in the game" in setup.messages[-1]


def test_the_drivability_map_tells_the_size_of_the_map(setup):
    setup.write_fields(FIELD)
    setup.costmap = make_costmap(128)

    # One metre per pixel: twice as large as without it.
    assert bounds(setup.operation.rings_at(0, 0)[0]) == pytest.approx((-52, -52, 24, 24), abs=1)


def test_beside_a_field_or_with_too_large_an_offset_nothing_is_created(setup):
    setup.write_fields(FIELD)

    assert not setup.operation.create_at(30, 30)

    setup.operation.options = FieldRingOptions(offset=-25)

    assert not setup.operation.create_at(0, 0)
    assert len(set(setup.messages)) == 2
    assert not setup.data.nodes
