import ctypes
import multiprocessing as mp
from pathlib import Path
from typing import Protocol, Any, Callable

import numpy as np

from rcp_task_acquisition.algo import put_to_algo
from rcp_task_acquisition.models.LabjackProcess import LabJackDataStream
from rcp_task_acquisition.utils import config, constants
from rcp_task_acquisition.utils.logger import get_logger
from rcp_task_acquisition.utils.observable_object import ObservableObject, EventHandler
from rcp_task_acquisition.utils.typing import (
    SharedBool,
    SharedInt,
    SharedArray,
    SharedFloat,
)

logger = get_logger(__name__)


class StreamUpdatedEvent(EventHandler):
    def __call__(self, options: list[str], selections: list[str]):
        """When LabJack streams option and selection are updated"""


class LabJackEvents(ObservableObject):
    proc_started: EventHandler[Callable[[], None]]
    choice_streams_updated: StreamUpdatedEvent
    proc_stopped: EventHandler[Callable[[], None]]


class LabJackFrontend:
    def __init__(
        self,
        array_length: int,
        *,
        button_pressed: SharedBool,
        press_count: SharedInt,
        grasp_ready: tuple[SharedBool, SharedFloat],
    ):
        self.events = LabJackEvents()
        #
        self._cams_cfg = config.CamerasDictConfig()
        self._hard_cfg = config.HardwareDictConfig()
        #
        self.constants: list[str] = []
        self.constant_index: list[int] = []
        self.hardware: list[str] = []  # names of hardware currently streamed
        self.labjack_list: list[str] = []  # corresponding labjack pin name
        self.voltage_ranges: tuple[tuple[float, float], ...] = ()
        #
        self.array_length: int = array_length
        self.digital_list: list[int] = []
        self.analog_list: list[str] = []
        self.button_list: list[tuple[int, str]] = []
        self.extended_list: list[int] = []
        # self.array_length: int = array_length
        self.inputs_list: tuple[list[str], list[int], list[int]] = (
            self.analog_list,
            self.digital_list,
            self.extended_list,
        )
        #
        self.hardware_indices = (
            mp.Value(ctypes.c_int, -1),
            mp.Value(ctypes.c_int, -1),
            mp.Value(ctypes.c_int, -1),
        )
        self._hardware_indices_name = [""] * len(self.hardware_indices)
        self.labjack_is_csv = mp.Value(ctypes.c_bool, False)
        self.stream_started = mp.Event()
        self.labjack_is_finished = mp.Value(ctypes.c_bool, True)
        self._scan_rate = mp.Value(ctypes.c_float, 0)
        self.handshake = mp.Value(ctypes.c_int, False)
        # self.hardware_test = hardware_test
        #
        self.labjack_queue: mp.Queue[Any] = mp.Queue()
        self.labjack_arr: SharedArray[int] = mp.Array(  # type: ignore
            "d", array_length * (len(self.hardware_indices) + 3)
        )
        self.press_count = mp.Value(ctypes.c_int, 0)
        self.stimulus_timer = mp.Value(ctypes.c_int, 0)
        self.stimulus_panel = mp.Value(ctypes.c_bool, False)
        #
        self.button_pressed = button_pressed
        self.press_count = press_count
        #
        self.grasp_ready = grasp_ready
        self.is_grasp = False
        #
        self._labjack_process: LabJackDataStream | None = None  # type: ignore

    def _ensure_proc(self) -> LabJackDataStream:
        proc = self._labjack_process
        if proc is None:
            raise RuntimeError("labjack process not running")
        return proc

    @property
    def array_view(self) -> np.ndarray:
        labjack_arr = self.labjack_arr.get_obj()
        return np.frombuffer(labjack_arr, np.float64, len(labjack_arr))

    @property
    def scan_rate(self) -> float:
        return self._scan_rate.value

    def is_active(self) -> bool:
        proc = self._labjack_process
        return proc is not None and proc.is_alive()

    def set_array_value(self, value: float) -> None:
        new_arr = np.empty(constants.PLOT_LENGTH * (3 + len(self.hardware_indices)))
        new_arr.fill(value)
        flat = new_arr.flatten()
        self.array_view[:] = flat
        # labjack_arr = self.labjack_arr.get_obj()
        # np.frombuffer(labjack_arr, dtype=ctypes.c_double).reshape(  # type: ignore
        #     len(flat)
        # )[:] = flat

    def update_hardware(self, cams: config.CamerasDictConfig, hard: config.HardwareDictConfig):
        self.set_array_value(np.nan)
        self._cams_cfg = cams
        self._hard_cfg = hard
        self.hardware = hard.keys_as_str()
        self.labjack_list = [hard_cfg.labjack_input for hard_cfg in hard.values()]
        self.voltage_ranges = tuple(hard_cfg.voltage_range for hard_cfg in hard.values())
        self.constants.clear()
        self.constant_index.clear()
        #
        for ind in self.hardware_indices:
            ind.value = -1
        #
        #
        lj_pins = []
        for index, constant in enumerate(constants.PLOT_CONSTANTS):
            hardware_index = self.hardware.index(constant)
            cfg = hard[constant]
            lj_pins.append(cfg.labjack_input)
            self.constants.append(constant)
            self.constant_index.append(hardware_index)
        logger.debug(
            "constants=%s / %s ; index=%s ; hardware=%s",
            lj_pins,
            self.constants,
            self.constant_index,
            self.hardware,
        )
        #
        self.digital_list = []
        self.analog_list = []
        self.button_list = []
        self.extended_list = []  # nothing append to it, but it's fed in an output list,
        #
        for index, (name, hard_cfg) in enumerate(hard.items()):
            ljin = hard_cfg.labjack_input
            if "F" in ljin:
                digit_input = int(ljin[-1])
                self.digital_list.append(digit_input)
                if "Accessory" in name:
                    self.button_list.append((digit_input, "f"))
            elif "E" in ljin:
                digit_input = int(ljin[-1]) + 8
                self.digital_list.append(digit_input)
                if "Accessory" in name:
                    self.button_list.append((digit_input, "e"))
            # elif "E" in item:
            #     self.extended_list.append(int(item[-1]))
            #     if "Button" in self.all_hardware[0][index]:
            #         self.button_list.append((int(item[-1]), "e"))
            else:
                self.analog_list.append(ljin)
        logger.info(
            "digital: %s, extended: %s, Analog: %s, button: %s",
            self.digital_list,
            self.extended_list,
            self.analog_list,
            self.button_list,
        )
        self.inputs_list = (self.analog_list, self.digital_list, self.extended_list)
        #
        defaults = []
        for default in constants.DEFAULTS:
            if default in hard:
                defaults.append(default)
        for idx, hard_idc in enumerate(self.hardware_indices):
            hard_idc.value = -1 if idx >= len(defaults) else self.hardware.index(defaults[idx])
        self.events.choice_streams_updated(self.hardware, defaults)

    def update_selected_streams(self, streams: list[str]):
        options = self.hardware
        selections = []
        for stream, hard_idc in zip(streams, self.hardware_indices):
            try:
                option_idx = options.index(stream)
                selections.append(stream)
            except ValueError:
                selections.append("")
                option_idx = -1
            hard_idc.value = option_idx
        self.events.choice_streams_updated(options, selections)

    def start_labjack(self) -> bool:
        self.set_array_value(np.nan)
        proc = self._labjack_process
        if proc is not None and proc.is_alive():
            logger.info("labjack is currently running")
            return True
        if proc is not None:
            self._close_labjack()
        self._scan_rate.value = 0
        self.labjack_is_finished.value = False
        proc = self._labjack_process = LabJackDataStream(
            self.array_length,
            self.labjack_arr,
            [hard_cfg.labjack_input for hard_cfg in self._hard_cfg.values()],
            self.hardware_indices,
            self.button_pressed,
            self.inputs_list,
            self.button_list,
            self.press_count,
            self.constant_index,
            self.voltage_ranges,
            self.stream_started,
            self._scan_rate,
            self.handshake,
            self.grasp_ready,
            self.is_grasp,
        )
        proc.start()
        self.events.proc_started()
        return True

    def put_csv(self, path: Path):
        proc = self._ensure_proc()
        proc.add_csv(path)

    def stop_labjack(self) -> float:
        if self._labjack_process is not None:
            self._close_labjack()
        self.events.proc_stopped()
        return self._scan_rate.value

    def _close_labjack(self) -> None:
        proc = self._labjack_process
        if proc is not None:
            self.__close_labjack(proc)
            scan_rate = self._scan_rate.value
            logger.info("labjack stopped ; scan_rate=%s", scan_rate)

    def __close_labjack(self, proc: LabJackDataStream) -> None:
        self._labjack_process = None
        proc.request_stop()
        proc.wait_stopped()
        self.stream_started.clear()

    #

    # def add_csv(self, labjack_file: str, serial: SerialDevice, msg: str) -> None:
    #     proc = self.labjack_process
    #     if proc is not None:
    #         proc.add_csv(labjack_file)
    #     self.serial_state = 0
    #     self._serial_dev = serial
    #     self.msg = msg
