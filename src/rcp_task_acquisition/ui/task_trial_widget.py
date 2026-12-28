import importlib
from typing import Generic, TypeVar, Generator, Any

from PySide6 import QtWidgets, QtCore

from rcp_task_acquisition.core import RcpCore
from rcp_task_acquisition.helpers import format_delay
from rcp_task_acquisition.tasks_definitions import (
    calibrate,
    naturalistic_speech_task_config,
    diadochokinesis_task_config,
    motor_task_finger_taps_task_config,
)
from rcp_task_acquisition.tasks.definitions import no_task_config
from rcp_task_acquisition.ui.helpers import enabling_control_widgets, signals_blocked
from rcp_task_acquisition.ui.tasks.ui_void import Ui_VoidWidget
from rcp_task_acquisition.ui.ui_task_trial_widget import Ui_task_trial_widget
from rcp_task_acquisition.utils.logger import get_logger

logger = get_logger(__name__)


class TrialInnerWidget(QtWidgets.QWidget):
    def __init__(self, parent, ui_cls):
        super().__init__(parent)
        ui = self.ui = ui_cls()
        ui.setupUi(self)
        sp = self.sizePolicy()
        sp.setRetainSizeWhenHidden(True)
        self.setSizePolicy(sp)


TrialUiType = TypeVar("TrialUiType")


class TaskTrialWidget(QtWidgets.QWidget, Generic[TrialUiType]):
    # both must be redefined by subclasses:
    ui_class: type[TrialUiType] = Ui_VoidWidget  # type: ignore
    task_config = no_task_config
    has_videos: bool = False

    def __init__(self, parent: QtWidgets.QWidget | None = None, *, core: RcpCore):
        super().__init__(parent)
        self._core = core
        self._trial_started_disabled_items: list[QtWidgets.QWidget] = []
        ui = self.ui = Ui_task_trial_widget()
        ui.setupUi(self)
        ui.task_name_label.setText(self.task_config.name)
        ui.video_instruction_groupbox.setVisible(False)
        trial_widget = TrialInnerWidget(ui.outer_widget, self.ui_class)
        ui.outer_layout.replaceWidget(ui.trial_inner_widget, trial_widget)
        ui.outer_widget.setContentsMargins(0, 0, 0, 0)
        ui.trial_inner_widget.close()
        ui.trial_inner_widget = trial_widget
        trial_widget.setContentsMargins(0, 0, 0, 0)
        layout = trial_widget.layout()
        if layout is not None:
            layout.setContentsMargins(0, 0, 0, 0)
            trial_widget.setLayout(layout)
        trial_widget.update()
        self._timer_1s = QtCore.QTimer()
        self._timer_1s.setInterval(1000)
        self._timer_1s.timeout.connect(self.on_1s_timer)
        self._trial_elapsed_seconds: float = 0
        self.register_core(core, force=True)
        self.setup_ui()
        self.update()

    def setup_ui(self) -> None:
        """For subclasses"""

    def get_trial_timer_label_duration(self) -> float:
        return self._trial_elapsed_seconds

    def register_core(self, core: RcpCore, *, force: bool = False):
        if core == self._core and not force:
            return
        evt = core.events
        # evt.trial_started += self._on_trial_started
        # evt.trial_stopped += self._on_trial_stopped

    @property
    def trial_ui(self) -> TrialUiType:
        return self.ui.trial_inner_widget.ui

    @property
    def trial_controls(self) -> Generator[QtWidgets.QWidget, None, None]:
        for child in self.ui.trial_inner_widget.children():
            if isinstance(child, enabling_control_widgets):
                if child == self.ui.begin_stop_trial_button:
                    continue
                assert isinstance(child, QtWidgets.QWidget)
                yield child

    def _set_trial_num_label_value(self, value: int) -> None:
        trial_num_label: QtWidgets.QLabel | None = getattr(self.trial_ui, "trial_num_label", None)
        if trial_num_label is not None:
            trial_num_label.setText(f"Trial #{value}")

    def _set_trial_timer_label_value(self, value: float) -> None:
        timer_label: QtWidgets.QLabel | None = getattr(self.trial_ui, "timer_label", None)
        if timer_label is not None:
            timer_label.setText(f"Time: {format_delay(value)}")

    def on_task_launched(self) -> None:
        pass

    def on_task_started(self) -> None:
        self.ui.begin_stop_trial_button.setEnabled(not self._core.hardware_test_running)

    def on_trial_started(self) -> None:
        self._trial_elapsed_seconds = 0
        ui = self.trial_ui
        task_ctx = self._core.task_run_ctx
        self._set_trial_num_label_value(task_ctx.trial_nbr)
        self._set_trial_timer_label_value(self.get_trial_timer_label_duration())
        add = self._trial_started_disabled_items.append
        for child in self.trial_controls:
            if child.isVisible():
                child.setEnabled(False)
                add(child)
        self._timer_1s.start()
        with signals_blocked(self.ui.begin_stop_trial_button) as elem:
            elem.setText("Stop Trial")
            elem.setChecked(True)

    def on_trial_stopped(self) -> None:
        self._timer_1s.stop()
        task_ctx = self._core.task_run_ctx
        for child in self._trial_started_disabled_items:
            child.setEnabled(True)
        self._trial_started_disabled_items.clear()
        with signals_blocked(self.ui.begin_stop_trial_button) as elem:
            elem.setText("Begin Trial")
            elem.setChecked(False)
        self._set_trial_num_label_value(task_ctx.trial_nbr)

    def on_task_stopped(self) -> None:
        self.ui.begin_stop_trial_button.hide()
        self.ui.trial_inner_widget.hide()

    def on_task_exited(self) -> None:
        pass

    def get_state(self) -> dict[str, Any]:  # type: ignore
        """The task trial state as a dict."""

    def on_1s_timer(self):
        self._trial_elapsed_seconds += 1
        self._set_trial_timer_label_value(self.get_trial_timer_label_duration())


def get_task_widget_class(task_code) -> type[TaskTrialWidget]:

    try:
        # pkg = importlib.import_module(f"rcp_task_acquisition.new_tasks.{task_code}")
        widget_mod = importlib.import_module(f"rcp_task_acquisition.new_tasks.{task_code}.widget")
        return widget_mod.Widget
    except ModuleNotFoundError:
        pass

    match task_code:
        case calibrate.calibrate_face_task_config.code:
            from .tasks.calibrate_widget import CalibrateFaceWidget

            return CalibrateFaceWidget

        case calibrate.calibrate_top_task_config.code:
            from .tasks.calibrate_widget import CalibrateTopWidget

            return CalibrateTopWidget

        case calibrate.calibrate_tripod_task_config.code:
            from .tasks.calibrate_widget import CalibrateTripodWidget

            return CalibrateTripodWidget

    logger.verbose("using TaskTrialWidget for %s", task_code)

    return TaskTrialWidget
