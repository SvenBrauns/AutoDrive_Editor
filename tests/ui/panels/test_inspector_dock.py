from autodrive_editor.ui.panels.inspector_dock import InspectorDock


def test_shows_the_text_or_nothing_selected(qapp):
    dock = InspectorDock()

    assert dock.node_info_value.text() == "Nothing selected"

    dock.set_node_info("Node 3")
    assert dock.node_info_value.text() == "Node 3"

    dock.set_node_info(None)
    assert dock.node_info_value.text() == "Nothing selected"


def test_inspector_follows_the_selection(zoomed_window):
    window = zoomed_window
    inspector = window.inspector_dock

    window.node_selection.replace({2}, primary_node_id=2)
    assert inspector.node_info_value.text().startswith("Node 2")

    window.node_selection.clear()
    assert inspector.node_info_value.text() == "Nothing selected"
