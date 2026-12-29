from collections.abc import Callable

from PySide6.QtCore import QPoint
from PySide6.QtGui import QPainterPath

from autodrive_editor.ui.tools.area_drag_tool import AreaDragTool
from autodrive_editor.ui.tools.node_click_tool import NodeClickTool


class StationPickTool(AreaDragTool, NodeClickTool):
    """Picks station buildings: a click picks the building at the pointer, right dragging all
    stops in a box (Shift: a lasso). Left dragging pans."""

    def __init__(
        self,
        view,
        click: Callable[[QPoint], bool],
        pick_area: Callable[[QPainterPath], bool],
        hint: str | Callable[[], str],
        is_target: Callable[[QPoint], bool],
        hover_text: Callable[[QPoint], str],
    ):
        super().__init__(view, click, hint, is_target=is_target, hover_text=hover_text)

        self._pick_area = pick_area

    def area_selected(self, path: QPainterPath, modifiers):
        self._pick_area(path)
