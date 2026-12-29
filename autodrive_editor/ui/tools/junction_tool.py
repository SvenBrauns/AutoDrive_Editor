from collections.abc import Callable

from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QColor, QMouseEvent, QPen

from autodrive_editor.editing.junctions.junction_curves import (
    lane_poses,
)
from autodrive_editor.editing.operations.junction import JunctionOperation
from autodrive_editor.i18n import tr
from autodrive_editor.rendering.connections.connection_data import ConnectionData
from autodrive_editor.ui.tools.map_tool import MapTool
from autodrive_editor.ui.tools.preview_items import (
    BLOCKED_COLOR,
    PreviewHandles,
    PreviewLine,
    path_through,
)


class JunctionTool(MapTool):
    """Junction task in two steps. Step 1: pressing on a road connection and dragging previews
    a junction; moving along the road moves it. Step 2, after release: a handle at the stem's
    tip bends the stem when dragged and joins a node it is dropped on. Enter or a click away
    from the handle adds the junction to the plan, Esc cancels. Dragging elsewhere in step 1
    pans. After Undo back to step 1 the junction follows the mouse; a click fixes it."""

    def __init__(
        self,
        view,
        operation: JunctionOperation,
        connection_at: Callable[[QPoint], ConnectionData | None],
        node_at: Callable[[QPoint], int | None],
        color_provider: Callable[[], tuple[int, int, int]],
        missing_costmap_message: Callable[[], str | None],
        z_value: float,
    ):
        super().__init__(view)

        self.operation = operation
        self._connection_at = connection_at
        self._node_at = node_at
        self._color_provider = color_provider
        self._missing_costmap_message = missing_costmap_message
        self._dragging = False
        self._dragging_tip = False
        self.preview = PreviewLine(view, z_value)
        # Pieces that do not fit, dashed.
        self.gaps = PreviewLine(view, z_value)
        self.tip = PreviewHandles(view, z_value + 0.1)

        operation.preview_changed.connect(self._update_preview)

    def deactivate(self):
        super().deactivate()
        self._dragging = self._dragging_tip = False

    def mouse_press(self, event: QMouseEvent) -> bool:
        if event.button() != Qt.LeftButton:
            return False

        position = event.position().toPoint()

        if self.operation.is_bending:
            if self._is_on_handle(position):
                self._dragging_tip = True
            else:
                self.operation.finish()

            return True

        if self.operation.is_following:
            self._dragging = True
            scene_position = self.view.mapToScene(position)
            self.operation.drag_to(scene_position.x(), scene_position.y())
            return True

        connection = self._connection_at(position)

        if connection is not None:
            scene_position = self.view.mapToScene(position)
            self._dragging = self.operation.start(
                connection.source_id, connection.target_id, scene_position.x(), scene_position.y()
            )

            if self._dragging:
                return True

        self._begin_pan(event)

        return True

    def mouse_move(self, event: QMouseEvent) -> bool:
        position = event.position().toPoint()
        scene_position = self.view.mapToScene(position)

        if self.operation.is_following:
            self.operation.drag_to(scene_position.x(), scene_position.y())
            return True

        if not event.buttons() & Qt.LeftButton:
            return self._continue_pan(event)

        if self._dragging:
            self.operation.drag_to(scene_position.x(), scene_position.y())
            return True

        if self._dragging_tip:
            self.operation.bend_to(scene_position.x(), scene_position.y(), self._node_at(position))
            return True

        return self._continue_pan(event)

    def mouse_release(self, event: QMouseEvent) -> bool:
        if event.button() != Qt.LeftButton:
            return False

        if self._dragging:
            self._dragging = False
            self.operation.release()
            self._update_preview()
            return True

        if self._dragging_tip:
            self._dragging_tip = False
            return True

        return super().mouse_release(event)

    def cancel(self) -> bool:
        self._dragging = self._dragging_tip = False

        return self.operation.cancel()

    def confirm(self) -> bool:
        if not self.operation.is_bending:
            return False

        self._dragging_tip = False
        self.operation.finish()

        return True

    def status_hint(self) -> str | None:
        if self.operation.is_bending:
            return tr(
                "Drag the handle to bend the stem, drop it on a node to join it; Enter or a click "
                "elsewhere adds the junction, Esc cancels"
            )

        return self._missing_costmap_message() or tr(
            "Press on a road and drag towards the yard to place a junction, Esc cancels"
        )

    def hover_cursor(self, view_position: QPoint) -> Qt.CursorShape:
        if self.operation.is_bending:
            return Qt.SizeAllCursor if self._is_on_handle(view_position) else Qt.ArrowCursor

        if self._dragging or self.operation.is_following:
            return Qt.CrossCursor

        return Qt.CrossCursor if self._connection_at(view_position) else Qt.OpenHandCursor

    def _is_on_handle(self, view_position: QPoint) -> bool:
        preview = self.operation.preview

        return preview is not None and self.tip.is_at(preview.stem[-1][:2], view_position)

    def _update_preview(self):
        preview = self.operation.preview
        gaps = self.operation.gaps

        if gaps:
            self.gaps.show(path_through(gaps), BLOCKED_COLOR, 2.5)
        else:
            self.gaps.hide()

        if preview is None:
            self.preview.hide()
            self.tip.hide()
            return

        if preview.gap > 0:
            stems = zip(*(lane_poses(pose, preview.gap) for pose in preview.stem), strict=True)
        else:
            stems = [preview.stem]

        color = QColor(*self._color_provider())
        path = path_through([*preview.plan.paths(), *stems])
        self.preview.show(path, color, 2.5, Qt.SolidLine)
        tips = [preview.stem[-1][:2]] if self.operation.is_bending else []
        self.tip.show(tips, lambda _: (QPen(color, 2.5), False))
