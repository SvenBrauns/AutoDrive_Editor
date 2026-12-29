"""The Generators settings page: curve radius, node spacing, vehicle size, station lanes and the
names and groups of generated markers, also of the bunker silo lanes. Shown in the Settings
dialog and on its own from the generator dialogs."""

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QGroupBox,
    QHeaderView,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from autodrive_editor.editing.parking.bunker_silo import pattern_problem as silo_pattern_problem
from autodrive_editor.editing.parking.parking_layout import ParkingMode
from autodrive_editor.editing.routes.route_finder import Vehicle
from autodrive_editor.editing.stations.station_layout import (
    MarkerRule,
    StationSettings,
    pattern_problem,
)
from autodrive_editor.file_io.savegame_stations import StopKind
from autodrive_editor.i18n import tr
from autodrive_editor.settings.app_settings import AppSettings
from autodrive_editor.ui.controls.inputs import note_label, number_box, ok_cancel_buttons

KIND, PATTERN, GROUP = range(3)
SILO_MODES = {ParkingMode.BACK_IN: tr("Back in"), ParkingMode.DRIVE_THROUGH: tr("Drive through")}


class GeneratorSettingsWidget(QWidget):
    # Emitted when a value changes, so the dialog can check problem().
    changed = Signal()

    def __init__(self, settings: AppSettings, parent=None):
        super().__init__(parent)

        self.settings = settings
        vehicle = settings.vehicle
        stations = settings.station_settings

        self.curve_radius_input = number_box(settings.curve_radius, 4.0, 50.0)
        self.spacing_input = number_box(settings.generator_spacing, 1.0, 50.0)
        self.vehicle_width_input = number_box(vehicle.width, 1.0, 10.0)
        self.safety_margin_input = number_box(vehicle.margin, 0.1, 5.0)
        self.before_input = number_box(stations.before, 0.0, 100.0)
        self.marker_input = number_box(stations.marker, 0.0, 100.0)
        self.after_input = number_box(stations.after, 0.0, 100.0)

        rules = settings.marker_rules
        self.rules_table = self._pattern_table(
            tr("Stop type"),
            [(kind.label, rules[kind].pattern, rules[kind].group) for kind in StopKind],
        )
        patterns = settings.silo_patterns
        self.silo_table = self._pattern_table(
            tr("Mode"), [(label, *patterns[mode]) for mode, label in SILO_MODES.items()]
        )

        self.start_input = QSpinBox()
        self.start_input.setRange(0, 9999)
        self.start_input.setValue(settings.marker_start)
        self.problem_label = note_label("")

        layout = QVBoxLayout(self)

        for title, rows in (
            (
                tr("Roads"),
                (
                    note_label(
                        tr(
                            "Find route, Junction and the generators build curves as arcs of the "
                            "curve radius. Nodes lie at most the spacing apart on straights and "
                            "closer in curves, as AutoDrive records them."
                        )
                    ),
                    (tr("Curve radius:"), self.curve_radius_input),
                    (tr("Spacing on straights:"), self.spacing_input),
                ),
            ),
            (
                tr("Vehicle"),
                (
                    note_label(
                        tr(
                            "Routes keep half the vehicle width plus the safety margin away from "
                            "buildings, fences and trees."
                        )
                    ),
                    (tr("Vehicle width:"), self.vehicle_width_input),
                    (tr("Safety margin:"), self.safety_margin_input),
                ),
            ),
            (
                tr("Stations"),
                (
                    (tr("Lane before the stop:"), self.before_input),
                    (tr("Marker past the stop:"), self.marker_input),
                    (tr("Lane after the marker:"), self.after_input),
                ),
            ),
            (
                tr("Markers"),
                (
                    note_label(
                        tr(
                            "Placeholders: {building} the building's name, {type} the stop type, "
                            "{fill} its first fill type, {action} unload or load, {n} a number "
                            "counted per group ({n:03} with three digits). Groups may use them "
                            "too, except {n}."
                        )
                    ),
                    self.rules_table,
                    (tr("Numbers start at:"), self.start_input),
                    self.problem_label,
                ),
            ),
            (
                tr("Bunker silos"),
                (
                    note_label(
                        tr(
                            "Placeholders: {building} the building's name, {letter} the silo's "
                            "letter when several are picked (A, B, …), {n} the lane's number."
                        )
                    ),
                    self.silo_table,
                ),
            ),
        ):
            group = QGroupBox(title)
            form = QFormLayout(group)

            for row in rows:
                form.addRow(*row) if isinstance(row, tuple) else form.addRow(row)

            layout.addWidget(group)

        layout.addStretch(1)

        self.rules_table.itemChanged.connect(self._update)
        self.silo_table.itemChanged.connect(self._update)
        self._update()

    @property
    def rules(self) -> dict[StopKind, MarkerRule]:
        return {
            kind: MarkerRule(
                self.rules_table.item(row, PATTERN).text().strip(),
                self.rules_table.item(row, GROUP).text().strip(),
            )
            for row, kind in enumerate(StopKind)
        }

    @property
    def silo_patterns(self) -> dict[ParkingMode, tuple[str, str]]:
        return {
            mode: tuple(self.silo_table.item(row, column).text().strip() for column in (1, 2))
            for row, mode in enumerate(SILO_MODES)
        }

    def problem(self) -> str | None:
        for kind, rule in self.rules.items():
            problem = pattern_problem(rule.pattern)

            if problem is None and not rule.group:
                problem = tr("Every stop type needs a group.")

            if problem is None:
                problem = pattern_problem(rule.group, group=True)

            if problem is not None:
                return f"{kind.label}: {problem}"

        for mode, (name, group) in self.silo_patterns.items():
            problem = silo_pattern_problem(name) or silo_pattern_problem(group, group=True)

            if problem is not None:
                return f"{tr('Bunker silos')}, {SILO_MODES[mode]}: {problem}"

        return None

    def store(self):
        self.settings.set_curve_radius(self.curve_radius_input.value())
        self.settings.set_generator_spacing(self.spacing_input.value())
        self.settings.set_vehicle(
            Vehicle(width=self.vehicle_width_input.value(), margin=self.safety_margin_input.value())
        )
        self.settings.set_station_settings(
            StationSettings(
                before=self.before_input.value(),
                after=self.after_input.value(),
                marker=self.marker_input.value(),
            )
        )
        self.settings.set_marker_rules(self.rules)
        self.settings.set_silo_patterns(self.silo_patterns)
        self.settings.set_marker_start(self.start_input.value())

    def _update(self):
        self.problem_label.setText(self.problem() or "")
        self.changed.emit()

    @staticmethod
    def _pattern_table(first_title: str, rows: list[tuple[str, str, str]]) -> QTableWidget:
        """A table of (kind, name, group) rows, as high as its rows; the kind is fixed."""

        table = QTableWidget(len(rows), 3)
        table.setHorizontalHeaderLabels([first_title, tr("Name"), tr("Group")])
        table.verticalHeader().hide()
        table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)

        for row, texts in enumerate(rows):
            for column, text in enumerate(texts):
                item = QTableWidgetItem(text)

                if column == KIND:
                    item.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable)

                table.setItem(row, column, item)

        height = table.horizontalHeader().height() + 2 * table.frameWidth()
        table.setFixedHeight(height + sum(table.rowHeight(row) for row in range(len(rows))))
        return table


class GeneratorSettingsDialog(QDialog):
    """The Generators page on its own, opened from a generator's dialog."""

    def __init__(self, settings: AppSettings, parent=None):
        super().__init__(parent)

        self.setWindowTitle(tr("Generator settings"))
        self.page = GeneratorSettingsWidget(settings, self)

        buttons = ok_cancel_buttons(self)
        self.ok_button = buttons.button(QDialogButtonBox.StandardButton.Ok)
        self.page.changed.connect(lambda: self.ok_button.setEnabled(self.page.problem() is None))

        layout = QVBoxLayout(self)
        layout.addWidget(self.page)
        layout.addWidget(buttons)

    def accept(self):
        self.page.store()
        super().accept()
