from PySide6.QtCore import QSize, Signal
from PySide6.QtGui import QAction
from PySide6.QtWidgets import QHBoxLayout, QPushButton, QToolButton, QWidget

from autodrive_editor.editing.fields.field_ring import FieldRingOptions
from autodrive_editor.editing.junctions.junction_box import Style
from autodrive_editor.editing.junctions.road_lanes import (
    Stem,
)
from autodrive_editor.editing.operations.road_network import RoadLanes, RoadMode, RoadSettings
from autodrive_editor.i18n import tr
from autodrive_editor.ui.controls.inputs import choice_box, flag_box, number_box, option_row
from autodrive_editor.ui.tools.generate_tool import GenerateTask


class GenerateOptionsWidget(QWidget):
    """The task buttons of the Generate tool in the options bar, the Route task's waypoint buttons,
    and the options of the Junction, Roads and Field ring tasks, each shown only for its task."""

    TASK_ICON_SIZE = QSize(24, 24)

    # The Junction task's stem kind and lane gap.
    stem_changed = Signal(object, float)
    # The Junction task's style (see Style).
    style_changed = Signal(object)
    # The Route task's buttons.
    remove_last_requested = Signal()
    clear_requested = Signal()
    # The Roads task's settings (RoadSettings) and its Create button (whole map).
    road_settings_changed = Signal(object)
    create_roads_requested = Signal()
    # The Field ring task's options (FieldRingOptions).
    field_ring_options_changed = Signal(object)

    def __init__(
        self,
        task_actions: dict[GenerateTask, QAction],
        task: GenerateTask,
        stem: Stem,
        gap: float,
        style: Style = Style.BOX,
        roads: RoadSettings | None = None,
        field_ring: FieldRingOptions | None = None,
        parent=None,
    ):
        super().__init__(parent)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        tasks = QHBoxLayout()
        tasks.setSpacing(2)
        layout.addLayout(tasks)
        self.task_buttons: dict[GenerateTask, QToolButton] = {}

        for each, action in task_actions.items():
            button = QToolButton(self)
            button.setDefaultAction(action)
            button.setIconSize(self.TASK_ICON_SIZE)
            button.setAutoRaise(True)
            self.task_buttons[each] = button
            tasks.addWidget(button)

        self.route_options = self._create_route_options()
        self.junction_options = self._create_junction_options(stem, gap, style)
        self.road_options = self._create_road_options(roads or RoadSettings())
        self.ring_options = self._create_ring_options(field_ring or FieldRingOptions())
        self._task_options = {
            GenerateTask.ROUTE: self.route_options,
            GenerateTask.JUNCTION: self.junction_options,
            GenerateTask.ROADS: self.road_options,
            GenerateTask.FIELD_RING: self.ring_options,
        }

        for options in self._task_options.values():
            layout.addSpacing(8)
            layout.addWidget(options)

        layout.addStretch(1)
        self.set_task(task)

    def set_task(self, task: GenerateTask):
        for each, options in self._task_options.items():
            options.setHidden(each != task)

    @property
    def road_settings(self) -> RoadSettings:
        return RoadSettings(
            self.road_mode_box.currentData(),
            self.road_existing_box.currentData(),
            self.road_lanes_box.currentData(),
        )

    @property
    def field_ring_options(self) -> FieldRingOptions:
        return FieldRingOptions(
            offset=self.ring_offset_box.value(),
            clockwise=self.ring_direction_box.currentData(),
            spacing=self.ring_spacing_box.value(),
            flag=self.ring_flag_box.currentData(),
        )

    def _create_route_options(self) -> QWidget:
        self.remove_last_button = QPushButton(tr("Remove last (Backspace)"))
        self.remove_last_button.clicked.connect(self.remove_last_requested)
        self.clear_button = QPushButton(tr("Clear (Esc)"))
        self.clear_button.clicked.connect(self.clear_requested)
        return option_row(self.remove_last_button, self.clear_button)

    def _create_junction_options(self, stem: Stem, gap: float, style: Style) -> QWidget:
        self.style_box = choice_box(
            ((Style.BOX, tr("Box")), (Style.CURVES, tr("Curves"))),
            style,
            tr("Box: a box where two lanes cross two lanes, otherwise turn curves"),
        )
        self.style_box.currentIndexChanged.connect(
            lambda: self.style_changed.emit(self.style_box.currentData())
        )
        self.stem_box = choice_box(
            (
                (Stem.AUTO, tr("Auto")),
                (Stem.TWO_WAY, tr("Two-way")),
                (Stem.TWO_LANES, tr("Two lanes")),
                (Stem.IN_ONLY, tr("One way in")),
                (Stem.OUT_ONLY, tr("One way out")),
            ),
            stem,
            tr("Auto: two lanes on a road of two one-way lanes, two-way on a two-way road"),
        )
        self.gap_box = number_box(gap, 2.0, 20.0, tr("Distance between the two lanes of the stem"))

        for signal in (self.stem_box.currentIndexChanged, self.gap_box.valueChanged):
            signal.connect(
                lambda: self.stem_changed.emit(self.stem_box.currentData(), self.gap_box.value())
            )

        return option_row(
            (tr("Style:"), self.style_box),
            (tr("Stem:"), self.stem_box),
            (tr("Lane gap:"), self.gap_box),
        )

    def _create_road_options(self, roads: RoadSettings) -> QWidget:
        self.road_mode_box = choice_box(
            (
                (RoadMode.BOX, tr("Box")),
                (RoadMode.WHOLE_MAP, tr("Whole map")),
                (RoadMode.CLICK_ROAD, tr("Click road")),
            ),
            roads.mode,
            tr("Box: right-drag a box; Whole map: Create; Click road: from junction to junction"),
        )
        self.road_existing_box = choice_box(
            ((False, tr("Skip and connect")), (True, tr("Replace"))),
            roads.replace,
            tr("Roads already in the network: leave them and connect to them, or replace them"),
        )
        self.road_lanes_box = choice_box(
            (
                (RoadLanes.AUTO, tr("Auto")),
                (RoadLanes.PAIRS, tr("Two one-way")),
                (RoadLanes.TWO_WAY, tr("Two-way")),
            ),
            roads.lanes,
            tr("Auto: as most of the existing network; the lane gap is the Junction task's"),
        )
        self.create_roads_button = QPushButton(tr("Create"))
        self.create_roads_button.setToolTip(tr("Build the roads of the whole map"))
        self.create_roads_button.clicked.connect(self.create_roads_requested)
        self._update_create_button()

        for box in (self.road_mode_box, self.road_existing_box, self.road_lanes_box):
            box.currentIndexChanged.connect(self._emit_road_settings)

        return option_row(
            (tr("Mode:"), self.road_mode_box),
            (tr("Existing:"), self.road_existing_box),
            (tr("Lanes:"), self.road_lanes_box),
            self.create_roads_button,
        )

    def _create_ring_options(self, options: FieldRingOptions) -> QWidget:
        self.ring_offset_box = number_box(
            options.offset,
            -50.0,
            50.0,
            tr("Distance from the field edge: negative into the field, positive outside it"),
        )
        self.ring_direction_box = choice_box(
            ((False, tr("Counterclockwise")), (True, tr("Clockwise"))),
            options.clockwise,
            tr("Driving direction of the ring"),
        )
        self.ring_spacing_box = number_box(
            options.spacing,
            1.0,
            50.0,
            tr("Largest spacing of the nodes; they are closer in bends"),
        )
        self.ring_flag_box = flag_box(options.flag)

        for signal in (
            self.ring_offset_box.valueChanged,
            self.ring_spacing_box.valueChanged,
            self.ring_direction_box.currentIndexChanged,
            self.ring_flag_box.currentIndexChanged,
        ):
            signal.connect(lambda: self.field_ring_options_changed.emit(self.field_ring_options))

        return option_row(
            (tr("Offset:"), self.ring_offset_box),
            (tr("Direction:"), self.ring_direction_box),
            (tr("Spacing:"), self.ring_spacing_box),
            (tr("Node type:"), self.ring_flag_box),
        )

    def _emit_road_settings(self):
        self._update_create_button()
        self.road_settings_changed.emit(self.road_settings)

    def _update_create_button(self):
        self.create_roads_button.setEnabled(self.road_mode_box.currentData() == RoadMode.WHOLE_MAP)
