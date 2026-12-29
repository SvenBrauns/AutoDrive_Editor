"""Distance and map angle calculations for the measuring tools."""

import math
from dataclasses import dataclass

from PySide6.QtCore import QPointF

from autodrive_editor.editing.geometry import normalized_angle
from autodrive_editor.i18n import tr
from autodrive_editor.measurement.mode import MeasurementMode


@dataclass(frozen=True)
class MeasurementResult:
    """A measured distance or angle."""

    mode: MeasurementMode
    value: float

    @property
    def display_text(self) -> str:
        return f"{self.value:.2f}" + ("°" if self.mode == MeasurementMode.ANGLE else " m")


def calculate_distance(start_position: QPointF, end_position: QPointF) -> float:
    delta = end_position - start_position

    return math.hypot(delta.x(), delta.y())


def calculate_map_angle(start_position: QPointF, end_position: QPointF) -> float:
    """0° is up on the map, 90° right."""

    delta = end_position - start_position

    if max(abs(delta.x()), abs(delta.y())) <= 0.000001:
        raise ValueError(tr("No direction angle can be calculated for identical points."))

    return normalized_angle(math.degrees(math.atan2(delta.x(), -delta.y())))


def calculate_horizontal_alignment_rotation(
    start_position: QPointF, end_position: QPointF
) -> float:
    return normalized_angle(90.0 - calculate_map_angle(start_position, end_position))


def calculate_measurement(
    measurement_mode: MeasurementMode, start_position: QPointF, end_position: QPointF
) -> MeasurementResult:
    if measurement_mode == MeasurementMode.INACTIVE:
        raise ValueError("No measurement can be calculated while measuring is inactive.")

    calculate = (
        calculate_distance if measurement_mode == MeasurementMode.DISTANCE else calculate_map_angle
    )

    return MeasurementResult(measurement_mode, calculate(start_position, end_position))
