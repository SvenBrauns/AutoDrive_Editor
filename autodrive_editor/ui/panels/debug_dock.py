from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDockWidget, QFormLayout, QGroupBox, QLabel, QVBoxLayout, QWidget

from autodrive_editor.i18n import tr
from autodrive_editor.rendering.scene_renderer import SceneRenderer
from autodrive_editor.ui.map_view.map_view import MapView


class DebugDock(QDockWidget):
    """Dock with view and renderer numbers for debugging, up to date while it is visible."""

    TITLES = {
        "interaction_mode": tr("Interaction mode:"),
        "zoom": "Zoom:",
        "rotation": tr("Rotation:"),
        "visible_rect": tr("Visible area:"),
        "total_nodes": tr("Total nodes:"),
        "total_connections": tr("Total connections:"),
        "selected_nodes": tr("Selected nodes:"),
        "drawn_markers": tr("Visible markers:"),
        "drawn_arrows": tr("Drawn arrows:"),
        "cached_tiles": tr("Cached map tiles:"),
    }

    def __init__(self, view: MapView, scene_renderer: SceneRenderer, parent=None):
        super().__init__(tr("Debug info"), parent)

        self.view = view
        self.scene_renderer = scene_renderer

        self.setObjectName("debug_dock")
        self.setAllowedAreas(Qt.LeftDockWidgetArea | Qt.RightDockWidgetArea)
        self.setMinimumWidth(280)

        self.values = {name: QLabel("-") for name in self.TITLES}
        group = QGroupBox(tr("Runtime"))
        form = QFormLayout(group)

        for name, title in self.TITLES.items():
            form.addRow(title, self.values[name])

        content = QWidget()
        layout = QVBoxLayout(content)
        layout.addWidget(group)
        layout.addStretch(1)
        self.setWidget(content)

        for signal in (
            view.zoom_changed,
            view.rotation_changed,
            view.visible_scene_rect_changed,
            view.interaction_mode_changed,
            self.visibilityChanged,
        ):
            signal.connect(self.refresh)

    def refresh(self, *args):
        if not self.isVisible():
            return

        rect = self.view.get_visible_scene_rect()
        values = {
            "interaction_mode": self.view.interaction_mode.display_name,
            "zoom": f"{self.view.zoom_level:.4f}",
            "rotation": f"{self.view.rotation_angle:.2f}°",
            "visible_rect": tr(
                "X {left:.1f} to {right:.1f}\nZ {top:.1f} to {bottom:.1f}",
                left=rect.left(),
                right=rect.right(),
                top=rect.top(),
                bottom=rect.bottom(),
            ),
            **self.scene_renderer.get_debug_state(),
        }

        for name, value in values.items():
            self.values[name].setText(str(value))
