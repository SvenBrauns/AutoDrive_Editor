"""Creates the window's map tools and their options in the options bar."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QToolButton

from autodrive_editor.editing.path_shapes import PathShape
from autodrive_editor.i18n import tr
from autodrive_editor.model.autodrive_data import REGULAR_FLAG, SUBPRIO_FLAG
from autodrive_editor.model.connections import ConnectionType
from autodrive_editor.ui.actions.tool_catalog import CONNECT_TOOL, MEASURE_TOOL, MERGED_TOOLS
from autodrive_editor.ui.panels.connect_options import ConnectOptionsWidget
from autodrive_editor.ui.panels.parallel_lane_options import ParallelLaneOptionsWidget
from autodrive_editor.ui.panels.path_options import PathOptionsWidget
from autodrive_editor.ui.panels.rotate_options import RotateOptionsWidget
from autodrive_editor.ui.tools.connect_nodes_tool import ConnectNodesTool
from autodrive_editor.ui.tools.create_node_tool import CreateNodeTool
from autodrive_editor.ui.tools.delete_nodes_tool import DeleteNodesTool
from autodrive_editor.ui.tools.interaction_mode import InteractionMode
from autodrive_editor.ui.tools.measure_tool import MeasureTool
from autodrive_editor.ui.tools.move_nodes_tool import MoveNodesTool
from autodrive_editor.ui.tools.node_click_tool import NodeClickTool
from autodrive_editor.ui.tools.parallel_lane_tool import ParallelLaneTool
from autodrive_editor.ui.tools.path_tool import PathTool
from autodrive_editor.ui.tools.rotate_selection_tool import RotateSelectionTool
from autodrive_editor.ui.tools.select_tool import SelectTool

DRAW_SHAPES = {
    InteractionMode.DRAW_LINE: PathShape.LINE,
    InteractionMode.DRAW_ARC: PathShape.ARC,
    InteractionMode.DRAW_BEZIER: PathShape.BEZIER,
}


def register_map_tools(window):
    """Every tool but Generate, which the generator controller creates."""

    view = window.view
    renderer = window.scene_renderer
    preview_z = renderer.display_style.selected_node_z + 1
    node_diameter = renderer.display_style.node_diameter

    def connection_color(connection_type: ConnectionType):
        return getattr(renderer.display_style, f"{connection_type.value}_connection_color")

    def connect_tool(connection_type: ConnectionType) -> ConnectNodesTool:
        return ConnectNodesTool(
            view,
            window.connect_nodes_operation,
            connection_type,
            color_provider=lambda: connection_color(connection_type),
            z_value=preview_z,
        )

    # One tool for the three shapes, so switching the shape keeps a half drawn path.
    path_tool = PathTool(
        view,
        window.create_path_operation,
        DRAW_SHAPES,
        color_provider=connection_color,
        node_diameter=node_diameter,
        z_value=preview_z,
    )
    measure_tool = MeasureTool(view, window.measurement_coordinator, window.end_measuring)

    tools = {
        InteractionMode.SELECT: SelectTool(view, window.selection_coordinator),
        InteractionMode.CREATE_NODES: CreateNodeTool(
            view, window.create_nodes_operation, REGULAR_FLAG
        ),
        InteractionMode.CREATE_SUBPRIO_NODES: CreateNodeTool(
            view, window.create_nodes_operation, SUBPRIO_FLAG
        ),
        InteractionMode.MOVE_NODES: MoveNodesTool(view, window.move_nodes_operation),
        InteractionMode.ROTATE_SELECTION: RotateSelectionTool(
            view, window.rotate_selection_operation, z_value=preview_z
        ),
        InteractionMode.DELETE_NODES: DeleteNodesTool(view, window.delete_nodes_operation),
        InteractionMode.DELETE_RECONNECT: DeleteNodesTool(
            view, window.delete_nodes_operation, reconnect=True
        ),
        InteractionMode.CONNECT_REGULAR: connect_tool(ConnectionType.REGULAR),
        InteractionMode.CONNECT_DUAL: connect_tool(ConnectionType.DUAL),
        InteractionMode.CONNECT_REVERSE: connect_tool(ConnectionType.REVERSE),
        InteractionMode.DRAW_PARALLEL: ParallelLaneTool(
            view,
            window.selection_coordinator,
            window.parallel_lane_operation,
            color_provider=lambda: connection_color(ConnectionType.REGULAR),
            node_diameter=node_diameter,
            z_value=preview_z,
        ),
        **dict.fromkeys(DRAW_SHAPES, path_tool),
        **dict.fromkeys(MEASURE_TOOL.modes, measure_tool),
        **_node_click_tools(window),
    }

    for mode, tool in tools.items():
        view.register_tool(mode, tool)


def _node_click_tools(window) -> dict[InteractionMode, NodeClickTool]:
    """The tools that only click a node or connection."""

    view = window.view
    align = window.align_nodes_operation
    markers = window.marker_operation
    align_hint = tr("Select nodes, then click the reference node")
    marker_hint = tr("Click a node with a marker")

    def move_hint():
        if markers.move_source_id is None:
            return tr("Click a node with a marker to pick up the marker")

        return tr("Click the target node (right-click or Esc cancels)")

    return {
        InteractionMode.TOGGLE_NODE_TYPE: NodeClickTool(
            view,
            window.node_type_operation.toggle_at,
            tr("Click a node to switch between regular and subprio"),
        ),
        InteractionMode.REVERSE_DIRECTION: NodeClickTool(
            view,
            window.reverse_direction_operation.reverse_at,
            tr("Click a connection to reverse its direction"),
            is_target=lambda view_position: window.connection_at(view_position) is not None,
        ),
        InteractionMode.EDIT_NODE_POSITION: NodeClickTool(
            view, window.node_position_operation.edit_at, tr("Click a node to enter its position")
        ),
        InteractionMode.ALIGN_HORIZONTAL: NodeClickTool(
            view, align.align_horizontal_at, align_hint
        ),
        InteractionMode.ALIGN_VERTICAL: NodeClickTool(view, align.align_vertical_at, align_hint),
        InteractionMode.ALIGN_HEIGHT: NodeClickTool(view, align.align_height_at, align_hint),
        InteractionMode.HEIGHT_FROM_TERRAIN: NodeClickTool(
            view, align.height_from_terrain_at, tr("Select nodes, then click one of them")
        ),
        InteractionMode.ADD_MARKER: NodeClickTool(
            view, markers.add_at, tr("Click a node without a marker")
        ),
        InteractionMode.EDIT_MARKER: NodeClickTool(view, markers.edit_at, marker_hint),
        InteractionMode.MOVE_MARKER: NodeClickTool(
            view, markers.move_click, move_hint, cancel=markers.cancel_move
        ),
        InteractionMode.DELETE_MARKER: NodeClickTool(view, markers.delete_at, marker_hint),
    }


def create_tool_options(window):
    """The variant buttons of the merged tools and the options of the Rotate, Connect, Measure,
    Generate and Draw tools."""

    bar = window.options_bar
    settings = window.settings

    for tool in MERGED_TOOLS:
        bar.add_variants({mode: window.actions.tool_actions[mode] for mode in tool.modes})

    rotate = window.rotate_selection_operation
    rotate_options = RotateOptionsWidget(rotate.snap_angle)
    rotate_options.snap_angle_changed.connect(lambda angle: setattr(rotate, "snap_angle", angle))
    rotate_options.snap_angle_changed.connect(settings.set_rotate_snap_angle)
    bar.add_options([InteractionMode.ROTATE_SELECTION], rotate_options)

    align_button = QToolButton()
    align_button.setDefaultAction(window.actions.align_measurement_action)
    align_button.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
    align_button.setAutoRaise(True)
    bar.add_options(MEASURE_TOOL.modes, align_button)

    bar.add_options([InteractionMode.GENERATE], window.generators.create_options(window.actions))

    window.connect_options = ConnectOptionsWidget(
        lambda flag: setattr(window.connect_nodes_operation, "node_flag", flag)
    )
    bar.add_options(CONNECT_TOOL.modes, window.connect_options)

    # One options widget for the three shapes.
    path = window.create_path_operation
    window.path_options = path_options = PathOptionsWidget(path.options)
    path_options.options_changed.connect(path.set_options)
    path_options.options_changed.connect(settings.set_path_options)
    path_options.apply_requested.connect(path.apply)
    path_options.apply_button.setEnabled(path.is_adjusting)
    path.preview_changed.connect(lambda: path_options.apply_button.setEnabled(path.is_adjusting))
    bar.add_options(DRAW_SHAPES, path_options)

    lane = window.parallel_lane_operation
    window.parallel_lane_options = lane_options = ParallelLaneOptionsWidget(lane.options)
    lane_options.options_changed.connect(lane.set_options)
    lane_options.apply_requested.connect(lane.apply)
    lane.distance_changed.connect(lane_options.set_distance)
    bar.add_options([InteractionMode.DRAW_PARALLEL], lane_options)

    def show_tool(mode):
        bar.show_tool(mode)
        path_options.set_control_points_visible(mode == InteractionMode.DRAW_BEZIER)

    window.view.interaction_mode_changed.connect(show_tool)
    show_tool(window.view.interaction_mode)
