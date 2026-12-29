from collections.abc import Callable

from PySide6.QtCore import QObject, Signal
from PySide6.QtWidgets import QGraphicsView

from autodrive_editor.editing.geometry import normalized_angle
from autodrive_editor.i18n import tr


class ViewRotationController(QObject):
    """Rotates the view around its center, optionally in fixed steps."""

    rotation_changed = Signal(float)

    rotation_step_changed = Signal(float)

    ROTATION_DEGREES_PER_PIXEL = 0.3
    ROTATION_COMPARISON_TOLERANCE = 0.000001
    DEFAULT_ROTATION_STEP = 1.0

    MAXIMUM_ROTATION_STEP = 90.0

    def __init__(self, view: QGraphicsView, viewport_update_callback: Callable, parent=None):
        super().__init__(parent)

        self.view = view

        self._viewport_update_callback = viewport_update_callback

        self._rotation_angle = 0.0
        self._raw_rotation_angle = 0.0

        self._rotation_step = self.DEFAULT_ROTATION_STEP

    @property
    def rotation_angle(self) -> float:
        return self._rotation_angle

    @property
    def rotation_step(self) -> float:
        return self._rotation_step

    def set_rotation_angle(self, rotation_angle: float):
        self._raw_rotation_angle = normalized_angle(rotation_angle)
        self._apply_rotation_angle(self._snapped(self._raw_rotation_angle))

    def set_exact_rotation_angle(self, rotation_angle: float):
        self._raw_rotation_angle = normalized_angle(rotation_angle)
        self._apply_rotation_angle(self._raw_rotation_angle)

    def set_rotation_step(self, rotation_step: float):
        rotation_step = float(rotation_step)

        if rotation_step < 0.0:
            raise ValueError(tr("The rotation step must not be negative."))

        if rotation_step > self.MAXIMUM_ROTATION_STEP:
            raise ValueError(tr("The rotation step must be at most 90 degrees."))

        if abs(rotation_step - self._rotation_step) < self.ROTATION_COMPARISON_TOLERANCE:
            return

        self._rotation_step = rotation_step
        self._apply_rotation_angle(self._snapped(self._raw_rotation_angle))
        self.rotation_step_changed.emit(self._rotation_step)

    def rotate_by_horizontal_pixels(self, horizontal_pixel_delta: float):
        self.set_rotation_angle(
            self._raw_rotation_angle + horizontal_pixel_delta * self.ROTATION_DEGREES_PER_PIXEL
        )

    def _apply_rotation_angle(self, target_angle: float):
        rotation_delta = (target_angle - self._rotation_angle + 180.0) % 360.0 - 180.0

        if abs(rotation_delta) < self.ROTATION_COMPARISON_TOLERANCE:
            return

        scene_center = self.view.mapToScene(self.view.viewport().rect().center())

        self.view.rotate(rotation_delta)
        self._rotation_angle = target_angle
        self.view.centerOn(scene_center)

        self.rotation_changed.emit(self._rotation_angle)
        self._viewport_update_callback()

    def _snapped(self, rotation_angle: float) -> float:
        if self._rotation_step <= self.ROTATION_COMPARISON_TOLERANCE:
            return rotation_angle

        return normalized_angle(round(rotation_angle / self._rotation_step) * self._rotation_step)
