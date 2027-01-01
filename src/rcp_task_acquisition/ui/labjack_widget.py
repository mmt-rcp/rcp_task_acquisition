import numpy as np

from PySide6 import QtWidgets, QtCore

from .helpers import signals_blocked, call_on_gui
from .labjack_stream_widget import LabJackStreamWidget
from .ui_labjack_widget import Ui_Form
from ..core import RcpCore
from ..core_definitions import CoreState
from ..utils.logger import get_logger
from ..utils.observable_object import unregister_events_callbacks, register_events_callbacks

logger = get_logger(__name__)


class LabJackWidget(QtWidgets.QWidget):
    def __init__(self, parent: QtWidgets.QWidget | None = None):
        super().__init__(parent)
        self._core: RcpCore | None = None
        ui = self.ui = Ui_Form()
        ui.setupUi(self)
        self._labjack_combos = (
            ui.labjack_combo1,
            ui.labjack_combo2,
            ui.labjack_combo3,
        )
        for combo in self._labjack_combos:
            combo.currentIndexChanged.connect(self._on_lj_combo_change)
        ui.labjack_stream_button.toggled.connect(self._on_labjack_stream_toggle)
        timer = self._timer = QtCore.QTimer(self)
        timer.timeout.connect(self._on_timer_refresh)
        timer.setInterval(50)

    @property
    def core(self) -> RcpCore:
        core = self._core
        if core is None:
            raise RuntimeError("not configured")
        return core

    def _events_callbacks(self, core: RcpCore):
        events = core.events
        labjack_events = core.labjack.events
        return (
            (events.hardware_test_started, self._on_hardware_test_started),
            (events.task_started, self._on_task_started),
            (events.task_stopped, self._on_task_stopped),
        ) + (
            (labjack_events.choice_streams_updated, self._on_choice_streams_updated),
            (labjack_events.proc_started, self._on_lj_started),
            (labjack_events.proc_stopped, self._on_lj_stopped),
        )

    def register_core(self, core: RcpCore):
        prev = self._core
        if prev is not None:
            unregister_events_callbacks(self._events_callbacks(prev))
        self._core = core
        register_events_callbacks(self._events_callbacks(core))

    def unregister_core(self, core: RcpCore):
        unregister_events_callbacks(self._events_callbacks(core))
        if core is self._core:
            self._core = None

    @call_on_gui
    def _on_hardware_test_started(self):
        self.plot_labjack_values()

    @call_on_gui
    def _on_task_started(self, task_code: str):
        self.ui.labjack_stream_button.setEnabled(False)
        self.plot_labjack_values()

    @call_on_gui
    def _on_task_stopped(self):
        if self.core.hardware_test_running:
            pass
        else:
            self.ui.labjack_stream_button.setEnabled(True)

    @call_on_gui
    def _on_choice_streams_updated(self, options: list[str], selections: list[str]):
        for combo in self._labjack_combos:
            with signals_blocked(combo):
                combo.clear()
                if "" not in options:
                    combo.addItem("")
                combo.setCurrentText("")
                combo.addItems(options)
        for idx, (combo, sel) in enumerate(zip(self._labjack_combos, selections)):
            with signals_blocked(combo):
                combo.setCurrentText(sel)
        all_labels = self.core.labjack.constants + selections
        self.ui.labjack_panel.update_all_labels(all_labels)

    @call_on_gui
    def _on_lj_started(self):
        self.ui.labjack_stream_button.setText("Stop Stream")
        core = self.core
        if core.hardware_test_running or core.state not in {
            CoreState.IDLE,
            CoreState.TASK_LAUNCHED,
        }:
            self.ui.labjack_stream_button.setEnabled(False)
        # self.plot_labjack_values()
        self._timer.start()

    @call_on_gui
    def _on_lj_stopped(self):
        with signals_blocked(self.ui.labjack_stream_button) as elem:
            elem.setText("Stream LabJack")
            if self.core.state in {CoreState.IDLE, CoreState.TASK_LAUNCHED}:
                elem.setEnabled(True)
            elem.setChecked(False)
        self._timer.stop()

    def _on_lj_combo_change(self, index):
        self.core.labjack.update_selected_streams(
            [choice.currentText() for choice in self._labjack_combos]
        )

    def _on_labjack_stream_toggle(self):
        toggled = self.ui.labjack_stream_button.isChecked()
        labjack = self.core.labjack
        if toggled:
            labjack.start_labjack()
        else:
            labjack.stop_labjack()

    def _on_timer_refresh(self) -> None:
        self.core.update_labjack_stream()
        self.plot_labjack_values()

    def plot_labjack_values(self, y_plot_points: np.ndarray | None = None) -> None:
        core = self.core
        if y_plot_points is None:
            y_plot_points = core.labjack.array_view

        arr_step = 0
        ljm = core.labjack
        arr_length = ljm.array_length
        lj_panel: LabJackStreamWidget = self.ui.labjack_panel
        nans: np.ndarray = np.full(arr_length, np.nan, dtype=np.float64)
        for index, idc in enumerate(ljm.hardware_indices):
            hw_idx = idc.value
            if hw_idx < 0 or hw_idx >= len(ljm.hardware):
                vr = (0, 0)
                vals = nans
            else:
                name = ljm.hardware[hw_idx]
                cfg = core.task_run_ctx.hardware[name]
                vr = cfg.voltage_range
                vals = y_plot_points[arr_step : arr_step + arr_length]
            lj_panel.update_yaxis(
                vals,
                index,
                *vr,
            )
            arr_step += arr_length

        for index, name in enumerate(ljm.constants):
            cfg = core.task_run_ctx.hardware[name]
            lj_panel.update_constants(
                y_plot_points[arr_step : arr_step + arr_length],
                index,
                *cfg.voltage_range,
            )
            lj_panel.set_visible_const(index)
            arr_step += arr_length

        # self.ui.labjack_panel.draw()
        self.ui.labjack_panel.draw()

        return
        if not self.hardware_test.value:
            for index, lj_input in enumerate(self.hardware_indices):
                if lj_input.value == -1:
                    self.graph_panel.update_yaxis(
                        [np.nan] * self.array_length, index, lj_input.value
                    )
                    y_plot_points[arr_step : arr_step + self.array_length] = np.nan
                    # arr_step+= self.array_length
                    self.graph_panel.set_visible(index, False)
                else:
                    if lj_input.value != self.prev_graph_list[index]:
                        self.prev_graph_list[index] = lj_input.value
                        y_plot_points[arr_step : arr_step + self.array_length] = np.nan
                        self.graph_panel.update_yaxis(
                            [np.nan] * self.array_length, index, lj_input.value
                        )
                    self.graph_panel.update_yaxis(
                        y_plot_points[arr_step : arr_step + self.array_length],
                        index,
                        lj_input.value,
                    )
                    self.graph_panel.set_visible(index)
                arr_step += self.array_length
        else:
            for index, lj_input in enumerate(self.hardware_indices):
                self.graph_panel.set_visible(index, False)
                arr_step += self.array_length

        for index, constants_input in enumerate(self.constants):
            self.graph_panel.update_constants(
                y_plot_points[arr_step : arr_step + self.array_length],
                index,
                self.constant_index[index],
            )
            self.graph_panel.set_visible_const(index)
            arr_step += self.array_length
        # if self.handshake.value == 1:
        flat = y_plot_points.flatten()
        np.frombuffer(self.labjack_arr.get_obj(), dtype=ctypes.c_double).reshape(  # type: ignore
            len(flat)
        )[:] = flat
        # self.handshake.value = 0
        self.graph_panel.draw()
