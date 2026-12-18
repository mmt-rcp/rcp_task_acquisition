import numpy as np

from PySide6 import QtWidgets, QtCore

from .helpers import call_on_gui, signals_blocked
from .labjack_stream_widget import LabJackStreamWidget
from .ui_labjack_widget import Ui_Form
from ..core import RcpCore
from ..utils import config, constants
from ..utils.logger import get_logger
from ..utils.observable_object import unregister_events_callbacks, register_events_callbacks

logger = get_logger(__name__)


class LabJackWidget(QtWidgets.QWidget):
    def __init__(self, parent: QtWidgets.QWidget | None = None):
        super().__init__(parent)
        self._core: RcpCore | None = None
        self._current_hard = config.HardwareDictConfig()
        self._hard_name_by_idx: dict[int, str] = {}
        self.default_index: list[int] = []
        self.hardware: list[str] = []
        ui = self.ui = Ui_Form()
        ui.setupUi(self)
        self._labjack_combos = (
            ui.labjack_combo1,
            ui.labjack_combo2,
            ui.labjack_combo3,
        )
        for combo in self._labjack_combos:
            combo.currentIndexChanged.connect(self._on_lj_combo_change)
        timer = self._timer = QtCore.QTimer(self)
        timer.timeout.connect(self._on_timer_refresh)
        timer.setInterval(200)

    def _events_callbacks(self, core: RcpCore):
        events = core.events
        labjack_events = core.labjack.events
        return (
            (events.hardware_test_started, self._on_hardware_test_started),
            (events.task_started, self._on_task_started),
        ) + (
            (labjack_events.streams_updated, self._on_streams_updated),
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

    @call_on_gui
    def _on_hardware_test_started(self):
        self.plot_labjack_values()

    @call_on_gui
    def _on_task_started(self, task_code: str):
        self.plot_labjack_values()

    @call_on_gui
    def _on_streams_updated(self, streams: list[str]):
        ui = self.ui
        for idx, stream in enumerate(streams):
            ui.labjack_panel.update_label(idx, stream)
        ui.labjack_panel.hardware = streams

    @call_on_gui
    def _on_lj_started(self):
        self.plot_labjack_values()
        self._timer.start()

    @call_on_gui
    def _on_lj_stopped(self):
        self._timer.stop()

    @property
    def core(self) -> RcpCore:
        core = self._core
        if core is None:
            raise RuntimeError("not configured")
        return core

    def _on_lj_combo_change(self, index):
        self.core.labjack.update_streams([choice.currentText() for choice in self._labjack_combos])

    def update_graph(self, hard: config.HardwareDictConfig):
        ui = self.ui
        choices = self._labjack_combos
        self._current_hard = hard
        self._hard_name_by_idx = {idx: name for idx, name in enumerate(hard)}
        self.default_index = []
        options: list[str] = hard.keys_as_str()
        logger.verbose("updating graph to %s", options)
        options.insert(0, "")
        for default in constants.DEFAULTS:
            try:
                item_idx = options.index(default)
            except ValueError:
                pass
            else:
                self.default_index.append(item_idx)
        # set text choices:
        for choice in choices:
            with signals_blocked(choice):
                choice.clear()
                choice.addItems(options)
        # set defaults
        choice_idx = 0
        for option_idx in self.default_index:
            if choice_idx >= len(choices):
                break
            choice = choices[choice_idx]
            with signals_blocked(choice):
                choice.setCurrentIndex(option_idx)
            ui.labjack_panel.update_label(choice_idx, options[option_idx])
            choice_idx += 1

        for choice in choices[choice_idx:]:
            # if choice_idx >= len(options):
            #     break
            with signals_blocked(choice):
                choice.setCurrentIndex(choice_idx)  # options[choice_idx])
            ui.labjack_panel.update_label(choice_idx, options[choice_idx])
            choice_idx += 1

    def _on_timer_refresh(self) -> None:
        self.core.update_labjack_stream()
        self.plot_labjack_values()

    def plot_labjack_values(self) -> None:
        arr_step = 0
        # if self.handshake.value == 1:
        y_plot_points = self.core.labjack.array_view
        # else:
        #     return
        # ser_dev = self._serial_dev
        #     self.serial_state += 1
        #     if self.serial_state > 0:
        #         self._serial_dev = None
        #         ser_dev.write(self.msg)
        #         time.sleep(2)
        #         ser_dev.write("A")

        core = self.core
        ljm = core.labjack
        arr_length = ljm.array_length
        lj_panel: LabJackStreamWidget = self.ui.labjack_panel
        for index, idc in enumerate(ljm.hardware_indices):
            name = self._hard_name_by_idx[index]
            cfg = self._current_hard[name]
            lj_panel.update_yaxis(
                y_plot_points[arr_step : arr_step + arr_length],
                index,
                *cfg.voltage_range,
            )
            arr_step += arr_length

        for index, name in enumerate(ljm.constants):
            cfg = self._current_hard[name]
            vals = y_plot_points[arr_step : arr_step + arr_length]
            # logger.debug("constant %s: %s -> %s", index, name, vals)
            lj_panel.update_constants(
                vals,
                index,
                *cfg.voltage_range,
            )
            lj_panel.set_visible_const(index)
            arr_step += arr_length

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
