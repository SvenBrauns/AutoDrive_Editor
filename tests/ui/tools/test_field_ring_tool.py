"""Generate → Field ring with the real window."""

import pytest
from field_ground_helpers import ground_file_bytes
from mouse_helpers import click, hover, view_pos

from autodrive_editor.file_io.field_ground import GROUND_FILE_NAME
from autodrive_editor.ui.tools.generate_tool import GenerateTask


@pytest.fixture
def window(zoomed_window, tmp_path):
    """The Field ring task over a savegame whose field reaches from -192 to 192 m."""

    (tmp_path / GROUND_FILE_NAME).write_bytes(ground_file_bytes([(128, 128, 896, 896)], chunks=32))
    zoomed_window.field_ring_operation.savegame_provider = lambda: tmp_path
    zoomed_window.set_generate_task(GenerateTask.FIELD_RING)
    zoomed_window.view.centerOn(190, 0)

    return zoomed_window


def ring_tool(window):
    return window.generators.tool.tools[GenerateTask.FIELD_RING]


def test_the_ring_is_shown_while_the_pointer_is_on_a_field(window):
    hover(window, view_pos(window, 185, 0))

    assert ring_tool(window).preview_path.boundingRect().right() == pytest.approx(190.3, abs=0.3)

    hover(window, view_pos(window, 195, 0))

    assert ring_tool(window).preview_path is None


def test_a_click_creates_the_ring_with_the_chosen_options_in_a_plan(window):
    window.generators.options.ring_offset_box.setValue(5)
    before = set(window._get_autodrive_data().nodes)

    click(window, view_pos(window, 185, 0))

    nodes = window._get_autodrive_data().nodes
    created = [nodes[node_id] for node_id in nodes.keys() - before]
    assert max(node.x for node in created) == pytest.approx(197, abs=0.3)
    assert window.planning.changes is not None


def test_the_preview_goes_with_the_task(window):
    hover(window, view_pos(window, 185, 0))
    window.set_generate_task(GenerateTask.ROUTE)

    assert ring_tool(window).preview_path is None
