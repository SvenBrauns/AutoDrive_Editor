from collections.abc import Callable
from itertools import pairwise

from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QColor, QMouseEvent, QPen

from autodrive_editor.editing.operations.find_route import FindRouteOperation
from autodrive_editor.editing.operations.move_nodes import MoveNodesOperation
from autodrive_editor.i18n import tr
from autodrive_editor.model.autodrive_data import NodeData
from autodrive_editor.rendering.connections.connection_data import ConnectionData
from autodrive_editor.ui.tools.map_tool import DragGesture, MapTool
from autodrive_editor.ui.tools.preview_items import (
    BLOCKED_COLOR,
    GUIDE_COLOR,
    HANDLE_COLOR,
    HANDLE_GRAB_DISTANCE,
    PreviewHandles,
    PreviewLine,
    path_through,
)

# The waypoint under the pointer, which Delete removes.
HOVER_COLOR = QColor(230, 30, 30)
# The route is drawn faded while a newer one is searched.
OUTDATED_OPACITY = 0.45


class FindRouteTool(MapTool):
    """Left click on a node or free ground adds a waypoint; Shift+click on a node adds another
    start, Ctrl+click another end, for a route from every start to every end. Left dragging a
    free waypoint moves it, left dragging a node moves the node. Pressing on a route inserts a
    waypoint there into every route passing there, which a drag moves at once. Left dragging
    elsewhere pans. Right click on a waypoint or Delete on the waypoint under the pointer removes
    it, Backspace the one added last. Esc removes all waypoints, Ctrl+Z takes back the last
    waypoint change, Enter adds the routes to the plan and starts empty."""

    RIGHT_CLICK_CANCELS = False

    def __init__(
        self,
        view,
        operation: FindRouteOperation,
        move_nodes_operation: MoveNodesOperation,
        node_at: Callable[[QPoint], NodeData | None],
        connection_at: Callable[[QPoint], ConnectionData | None],
        color_provider: Callable[[], tuple[int, int, int]],
        z_value: float,
    ):
        super().__init__(view)

        self.operation = operation
        self.move_nodes_operation = move_nodes_operation
        self._node_at = node_at
        self._connection_at = connection_at
        self._color_provider = color_provider

        self._active = False
        # Keys of the dragged waypoint and of the one under the pointer, drawn highlighted;
        # Delete removes it.
        self._dragged_waypoint: int | None = None
        self._hovered: int | None = None
        self._node_drag = DragGesture()
        self._pressed_node_id: int | None = None
        # Shift or Ctrl held when the node was pressed: a click adds a start or an end.
        self._pressed_modifiers = Qt.NoModifier

        self.route_line = PreviewLine(view, z_value)
        self.blocked_line = PreviewLine(view, z_value)
        # Where no drivable connection was found, dashed.
        self.gap_line = PreviewLine(view, z_value)
        self._guide = PreviewLine(view, z_value)
        self.handles = PreviewHandles(view, z_value + 1)

        operation.preview_changed.connect(self._update_preview)

    def activate(self):
        self._active = True
        self._update_preview()

    def deactivate(self):
        super().deactivate()

        self._active = False
        self._hovered = None
        self.operation.reset()

    def mouse_press(self, event: QMouseEvent) -> bool:
        position = event.position().toPoint()

        if event.button() == Qt.RightButton:
            index = self._waypoint_at(position)

            if index is not None:
                self.operation.remove_waypoint(index)
            else:
                self.cancel()

            return True

        if event.button() != Qt.LeftButton:
            return False

        self._dragged_waypoint = self._waypoint_at(position, free_only=True)

        if self._dragged_waypoint is not None:
            self.operation.remember_waypoints()
            return True

        node = self._node_at(position)

        if node is not None and self.move_nodes_operation.begin_drag(position):
            self._pressed_node_id = node.node_id
            self._pressed_modifiers = event.modifiers()
            self._node_drag.press(Qt.LeftButton, position)
            return True

        scene_position = self.view.mapToScene(position)
        legs = self._legs_at(position)

        if legs:
            self._dragged_waypoint = self.operation.insert_waypoint(
                scene_position.x(), scene_position.y(), legs
            )
            return True

        self._begin_pan(event)

        return True

    def mouse_move(self, event: QMouseEvent) -> bool:
        position = event.position().toPoint()

        if self._dragged_waypoint is not None and event.buttons() & Qt.LeftButton:
            scene_position = self.view.mapToScene(position)
            self.operation.move_waypoint(
                self._dragged_waypoint, scene_position.x(), scene_position.y()
            )
            return True

        if self._node_drag.is_pressed:
            if self._node_drag.move(position) is not None:
                self.move_nodes_operation.update_drag(
                    position, axis_lock=bool(event.modifiers() & Qt.ShiftModifier)
                )
            return True

        if not event.buttons():
            self._set_hovered(self._waypoint_at(position))

        return self._continue_pan(event)

    def mouse_leave(self):
        self._set_hovered(None)

    def mouse_release(self, event: QMouseEvent) -> bool:
        if event.button() != Qt.LeftButton:
            return event.button() == Qt.RightButton

        if self._dragged_waypoint is not None:
            self._dragged_waypoint = None
            return True

        if self._node_drag.is_pressed:
            dragged = self._node_drag.is_dragging
            self._node_drag.reset()

            if dragged:
                self.move_nodes_operation.finish_drag()
            else:
                self.move_nodes_operation.cancel_drag()
                self._add_waypoint(node_id=self._pressed_node_id, modifiers=self._pressed_modifiers)

            self._pressed_node_id = None
            return True

        return super().mouse_release(event)

    def click(self, event: QMouseEvent):
        position = event.position().toPoint()
        x, z = self.view.mapToScene(position).toTuple()
        connection = self._connection_at(position)

        if event.modifiers() & (Qt.ShiftModifier | Qt.ControlModifier):
            self._add_waypoint(modifiers=event.modifiers())
        elif connection is not None and self.operation.missing_costmap_message() is None:
            self.operation.add_waypoint_on_connection(
                connection.source_id, connection.target_id, x, z
            )
        else:
            self._add_waypoint(x, z)

    def cancel(self) -> bool:
        if self._node_drag.is_pressed:
            self._node_drag.reset()
            self._pressed_node_id = None
            self.move_nodes_operation.cancel_drag()
            return True

        self._dragged_waypoint = None

        return self.operation.clear()

    def confirm(self) -> bool:
        return self.operation.apply()

    def remove_last(self) -> bool:
        return self.operation.remove_last()

    def remove_hovered(self) -> bool:
        if self._hovered not in self.operation.waypoints.points:
            return False

        index, self._hovered = self._hovered, None
        self.operation.remove_waypoint(index)

        return True

    def _set_hovered(self, index: int | None):
        if index != self._hovered:
            self._hovered = index
            self._update_handles()

    def status_hint(self) -> str | None:
        return self.operation.missing_costmap_message() or tr(
            "Click nodes, connections or free ground as waypoints, Shift+click or Ctrl+click "
            "nodes for more starts or ends; drag waypoints or nodes to change the routes. Delete "
            "or right-click removes the waypoint under the pointer, Backspace the last one, "
            "Ctrl+Z undoes a waypoint change, Enter adds the routes"
        )

    def hover_cursor(self, view_position: QPoint) -> Qt.CursorShape:
        if self._node_drag.is_dragging or self._dragged_waypoint is not None:
            return Qt.SizeAllCursor

        if self._waypoint_at(view_position, free_only=True) is not None:
            return Qt.SizeAllCursor

        if self.view.has_node_at(view_position):
            return Qt.PointingHandCursor

        if self._legs_at(view_position):
            return Qt.SizeAllCursor

        over_connection = self._connection_at(view_position) is not None

        return Qt.PointingHandCursor if over_connection else Qt.CrossCursor

    def _add_waypoint(
        self, x: float = 0.0, z: float = 0.0, node_id: int | None = None, modifiers=Qt.NoModifier
    ):
        message = self.operation.missing_costmap_message()

        if message is None and modifiers & (Qt.ShiftModifier | Qt.ControlModifier):
            if node_id is None:
                message = tr("Shift+click or Ctrl+click a node to add a start or an end")
            elif modifiers & Qt.ShiftModifier:
                self.operation.add_start(node_id)
                return
            else:
                self.operation.add_end(node_id)
                return

        if message is not None:
            self.operation.status_changed.emit(message)
            return

        self.operation.add_waypoint(x, z, node_id)

    def _legs_at(self, view_position: QPoint) -> dict[int, int]:
        scene_position = self.view.mapToScene(view_position)
        tolerance = HANDLE_GRAB_DISTANCE / max(self.view.zoom_level, 1e-6)

        return self.operation.legs_at(scene_position.x(), scene_position.y(), tolerance)

    def _waypoint_at(self, view_position: QPoint, free_only: bool = False) -> int | None:
        for key, waypoint in reversed(self.operation.waypoints.points.items()):
            if free_only and not waypoint.is_free:
                continue

            if self.handles.is_at((waypoint.x, waypoint.z), view_position):
                return key

        return None

    def _update_preview(self):
        if not self._active:
            for shown in (
                self.route_line,
                self.blocked_line,
                self.gap_line,
                self._guide,
                self.handles,
            ):
                shown.hide()

            return

        operation = self.operation
        clear, blocked, gaps = [], [], []

        for route in filter(None, operation.shown_routes):
            for leg, flags in zip(pairwise(route.points), pairwise(route.blocked), strict=False):
                (blocked if any(flags) else clear).append(leg)

            if route.gap:
                gaps.append(route.gap)

        current = operation.current_routes
        opacity = 1.0 if current and None not in current else OUTDATED_OPACITY
        self.route_line.show(
            path_through(clear), self._color_provider(), 2.5, Qt.SolidLine, opacity
        )
        self.blocked_line.show(path_through(blocked), BLOCKED_COLOR, 4.0, Qt.SolidLine, opacity)
        self.gap_line.show(path_through(gaps), BLOCKED_COLOR, 2.5, opacity=opacity)

        points = {key: (point.x, point.z) for key, point in operation.waypoints.points.items()}
        guides = [[points[key] for key in keys] for keys in operation.waypoints.routes]
        self._guide.show(path_through(guides), GUIDE_COLOR, 1.0, Qt.DotLine)
        self._update_handles()

    def _update_handles(self):
        keys = list(self.operation.waypoints.points)
        waypoints = list(self.operation.waypoints.points.values())

        def look(index: int) -> tuple[QPen, bool]:
            hovered = keys[index] == self._hovered
            pen = QPen(HOVER_COLOR if hovered else HANDLE_COLOR, 3.0 if hovered else 1.5)

            # Free waypoints are filled white, waypoints on nodes or connections only ringed.
            return pen, waypoints[index].is_free

        self.handles.show([(waypoint.x, waypoint.z) for waypoint in waypoints], look)
