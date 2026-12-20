import numpy as np

from PySide6 import QtWidgets, QtCore

from rcp_task_acquisition.core import RcpCore, CoreState
from rcp_task_acquisition.ui.helpers import center_window, call_on_gui, signals_blocked
from rcp_task_acquisition.ui.labjack_widget import LabJackWidget
from rcp_task_acquisition.ui.task_trial_widget import (
    TaskTrialWidget,
    get_task_widget_class,
    TrialInnerWidget,
)
from rcp_task_acquisition.ui.ui_task_master_window import Ui_task_master_window
from rcp_task_acquisition.ui.ui_task_trial_widget import Ui_task_trial_widget
from rcp_task_acquisition.utils import config, constants
from rcp_task_acquisition.utils.camera_settings import CamSettings
from rcp_task_acquisition.utils.logger import get_logger
from rcp_task_acquisition.utils.observable_object import (
    register_events_callbacks,
    unregister_events_callbacks,
)

logger = get_logger(__name__)


class TaskMasterWindow(QtWidgets.QMainWindow):
    def __init__(self, *, core: RcpCore):
        super().__init__()
        self._core = core
        self._task_widget: TaskTrialWidget = TaskTrialWidget(self, core=self._core)
        self._task_code: str | None = None
        ui = self.ui = Ui_task_master_window()
        ui.setupUi(self)
        #
        ui.start_task_button.toggled.connect(self._start_stop_task)
        ui.hardware_test_button.toggled.connect(self._start_stop_hardware_test)
        ui.toggle_cams_button.clicked.connect(self._toggle_cams)
        ui.tens_test_button.clicked.connect(self._tens_test)
        ui.patient_cams_view_button.toggled.connect(self._toggle_patient_cams)
        #
        ui.task_panel.close()
        ui.right_panel_layout.replaceWidget(ui.task_panel, self._task_widget)
        ui.task_panel = self._task_widget
        #
        timer = self._timer_cams_update = QtCore.QTimer(self)
        timer.timeout.connect(self._cams_update)
        timer.setInterval(100)

    @property
    def task_ui(self) -> Ui_task_trial_widget:
        return self._task_widget.ui

    @property
    def trial_widget(self) -> TrialInnerWidget:
        return self._task_widget.ui.trial_inner_widget

    def _events_callbacks(self, core: RcpCore):
        evt = core.events
        cams_evt = core.cams_frontend.events
        return (
            (evt.task_configured, self._on_task_configured),
            (evt.task_launched, self._on_task_launched),
            (evt.task_started, self._on_task_started),
            (evt.trial_started, self._on_trial_started),
            (evt.trial_stopped, self._on_trial_stopped),
            (evt.task_stopped, self._on_task_stopped),
            (evt.task_exited, self._on_task_exited),
            (evt.hardware_test_started, self._on_hardware_test_started),
            (evt.hardware_test_stopped, self._on_hardware_test_stopped),
        ) + (
            (cams_evt.cameras_configured, self._on_cams_configured),
            (cams_evt.selected_cams_updated, self._on_selected_cams_updated),
        )

    def register_core(self, core: RcpCore) -> None:
        register_events_callbacks(self._events_callbacks(core))
        self.ui.labjack_widget.register_core(core)

    def unregister_core(self, core: RcpCore):
        self.ui.labjack_widget.unregister_core(core)
        unregister_events_callbacks(self._events_callbacks(core))

    def _start_stop_task(self):
        if self.ui.start_task_button.isChecked():
            self._core.start_task()
        else:
            self._core.stop_task()

    def _start_stop_hardware_test(self):
        if self.ui.hardware_test_button.isChecked():
            self._core.start_hardware_test()
        else:
            self._core.stop_hardware_test()

    def _toggle_cams(self):
        self._core.cams_frontend.update_cameras_viewed()

    def _tens_test(self):
        self._core.tense_pulse()

    def _toggle_patient_cams(self):
        toggled = self.ui.patient_cams_view_button.isChecked()
        if toggled:
            self._core.show_patient_cameras()
        else:
            self._core.hide_patient_cameras()

    @call_on_gui
    def _on_cams_configured(self, cams: list[CamSettings]) -> None:
        self.ui.cameras_widget.set_cameras(cams)

    @call_on_gui
    def _on_selected_cams_updated(self, cams: list[CamSettings]) -> None:
        self.ui.cameras_widget.update_selected_cams(cams)

    def _set_task_panel(self, task_code: str | None) -> None:
        prev_code = self._task_code
        if prev_code == task_code:
            return
        logger.info("updating task panel to %r", task_code)
        self._task_code = task_code
        self._create_task_widget(task_code)

    def _remove_task_widget(self):
        self._task_code = None
        self._create_task_widget(None)
        self._task_widget.hide()

    def _create_task_widget(self, task_code: str | None) -> TaskTrialWidget:
        cls = get_task_widget_class(task_code)
        ui = self.ui
        ui.task_panel.close()
        task_widget = cls(self, core=self._core)
        task_widget.ui.task_name_label.setText(cls.task_config.name)
        logger.debug("created %s", task_widget)
        ui.right_panel_layout.replaceWidget(ui.task_panel, task_widget)
        ui.task_panel = task_widget
        self._task_code = task_code
        self._task_widget = task_widget
        task_widget.ui.begin_stop_trial_button.clicked.connect(self._begin_stop_trial)
        return task_widget

    @call_on_gui
    def _on_task_configured(self, cams: config.CamerasDictConfig, hard: config.HardwareDictConfig):
        ui = self.ui
        # ui.labjack_widget.update_graph(hard)
        ui.labjack_widget.plot_labjack_values()
        ui.labjack_widget.ui.labjack_panel.update_cam_names(30 * 2, cams.keys_as_str())

    @call_on_gui
    def _on_task_launched(self, task_code: str) -> None:
        self._set_task_panel(task_code)  # ensure good one
        task_widget = self._task_widget
        task_widget.ui.trial_inner_widget.hide()
        task_widget.ui.begin_stop_trial_button.hide()
        center_window(self)
        self.show()

    @call_on_gui
    def _on_task_started(self, task_code: str):
        # always ensure newly created widget
        self._create_task_widget(self._task_code)
        self.trial_widget.show()
        self.ui.start_task_button.setText("Stop Task")
        self.task_ui.begin_stop_trial_button.setEnabled(not self._core.hardware_test_running)

    @call_on_gui
    def _on_trial_started(self):
        self.setEnabled(True)
        self.task_ui.begin_stop_trial_button.setText("Stop Trial")
        self.ui.hardware_test_button.setEnabled(False)
        self._task_widget.on_trial_started()
        self._timer_cams_update.start()

    @call_on_gui
    def _on_trial_stopped(self):
        self._timer_cams_update.stop()
        self.setEnabled(True)
        self.task_ui.begin_stop_trial_button.setText("Begin Trial")
        self.ui.hardware_test_button.setEnabled(True)
        self._task_widget.on_trial_stopped()

    @call_on_gui
    def _on_task_stopped(self):
        ui = self.ui
        with signals_blocked(ui.start_task_button):
            ui.start_task_button.setChecked(False)
        self.task_ui.begin_stop_trial_button.hide()
        self.task_ui.trial_inner_widget.hide()
        ui.start_task_button.setText("Start Task")

    @call_on_gui
    def _on_task_exited(self):
        self._remove_task_widget()
        self.hide()

    @call_on_gui
    def _on_hardware_test_started(self):
        logger.debug("starting timer")
        self._timer_cams_update.start()
        ui = self.ui
        with signals_blocked(ui.hardware_test_button):
            ui.hardware_test_button.setChecked(True)
        self.task_ui.begin_stop_trial_button.setEnabled(False)

    @call_on_gui
    def _on_hardware_test_stopped(self):
        self._timer_cams_update.stop()
        ui = self.ui
        with signals_blocked(ui.hardware_test_button):
            ui.hardware_test_button.setChecked(False)
        self.task_ui.begin_stop_trial_button.setEnabled(True)

    def _begin_stop_trial(self):
        toggled = self._task_widget.ui.begin_stop_trial_button.isChecked()
        self.setEnabled(False)  # nb: must better be before start/stop trial calls()
        if toggled:

            @call_on_gui
            def cb(error):
                self.setEnabled(True)

            task_state = self._task_widget.get_state()
            self._core.start_trial(task_state, callback=cb)
        else:
            self._core.stop_trial()

    def _cams_update(self) -> None:
        # logger.debug("_cams_update: %s", event)
        cams = self._core.cams_frontend
        if cams.camaq.value == 2:
            return
        new_frames = False
        selected_cams = cams.selected_cams
        for cam in cams.cam_dict.values():
            if cam not in selected_cams:
                continue
            if cam.frmGrab.value == 1:  # or True:
                cam.frameBuff[:] = np.frombuffer(cam.array4feed.get_obj(), np.uint8, cam.size)
                # cam.frameBuff[:] = np.random.randint(0, 256, size=cam.size, dtype=self.dtype)
                cam.frmGrab.value = 0  # directly, so to get another one ASAP.
                cam.apply_new_dims(cam.frame_size)
                new_frames = True
        if new_frames:
            cams_widget = self.ui.cameras_widget
            for cam, frame in zip(selected_cams, cams_widget.frames):
                frame.set_data(cam.frame)
            cams_widget.draw()

    def closeEvent(self, event):
        if self.isVisible():
            event.ignore()
            self.hide()
            self._core.exit_task()
        else:
            super().closeEvent(event)
