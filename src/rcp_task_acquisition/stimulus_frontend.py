import functools
import multiprocessing
import importlib
import os
import queue
import sys
import threading
import time
import warnings
from pathlib import Path
from typing import Callable, Any

from PySide6 import QtWidgets, QtGui, QtCore
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QVBoxLayout, QWidget, QGraphicsRectItem
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer

import pyqtgraph as pg
from pyqtgraph import PlotItem

from rcp_task_acquisition.algo import Algo, put_to_algo
from rcp_task_acquisition.models.StimulusThread import StimulusResponse
from rcp_task_acquisition.shared import RcpSharedState, RcpProcInterface
from rcp_task_acquisition.sound import play_wave
from rcp_task_acquisition.ui.helpers import (
    call_on_gui,
    center_window_on_patient_screen,
    get_patient_screen,
)
from rcp_task_acquisition.ui.video_play_widget import VideoWidget, VideoPGWidget
from rcp_task_acquisition.utils.logger import get_logger
from rcp_task_acquisition.utils.multiprocess import ProcessWithCommands

logger = get_logger(__name__)


def get_stimulus_task_class(task_code) -> type["StimulusBase"]:
    task_mod = importlib.import_module(f"rcp_task_acquisition.new_tasks.{task_code}.stimulus")
    return task_mod.StimulusTask


class StimulusBase:
    want_play_start_sound: bool = True
    start_beep_params = 440, 1.0, 44100  # frequency: float, duration: float, sample_rate
    want_play_stop_sound: bool = True
    stop_beep_params = 440, 1.0, 44100  # frequency: float, duration: float, sample_rate

    def __init__(self, runner: "StimulusRunner"):
        self._runner = runner
        self._window = runner.window
        self._done_event = threading.Event()
        self.log = get_logger(self.__class__.__module__)

    def exec_trial(self) -> None:
        """Main stimulus/trial action"""
        raise NotImplementedError()

    def set_state(self, state: dict[str, Any]) -> None:
        """Set the task trial state"""

    def get_results(self) -> dict[str, Any]:
        """Return the current task "full" results"""
        warnings.warn(f"{self.__class__.__name__} has no get_results", UserWarning)
        return {}

    def play_start_beep(self):
        play_wave(*self.start_beep_params)

    def play_stop_beep(self):
        play_wave(*self.stop_beep_params)


class StimulusWindow(QtWidgets.QFrame):
    """Main Stimulus "window" class"""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)

        self.setWindowFlags(
            Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.Tool
            | Qt.WindowType.BypassWindowManagerHint
        )

        # 1. Remove all Qt layout margins and widget borders
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        # 2. Create GraphicsLayoutWidget with a solid black background and zero padding
        graphics_layout = self.graphics_layout = pg.GraphicsLayoutWidget()
        graphics_layout.setBackground("#000000")
        graphics_layout.ci.layout.setContentsMargins(0, 0, 0, 0)
        graphics_layout.ci.layout.setSpacing(0)
        layout.addWidget(graphics_layout)

        # 3. Add a PlotItem with zero padding and disable user interaction
        self.plot: PlotItem = graphics_layout.addPlot()

        self.plot.setContentsMargins(0, 0, 0, 0)
        self.plot.vb.setDefaultPadding(0.0)
        self.plot.setMenuEnabled(False)
        self.plot.setMouseEnabled(x=False, y=False)
        self.plot.hideButtons()

        # 4. Hide all four built-in axes
        for side in ("top", "bottom", "left", "right"):
            self.plot.showAxis(side, False)

        # 5. Lock exact coordinate bounds without auto-ranging
        self.plot.disableAutoRange()
        # self.plot.setXRange(0, 80000, padding=0)
        # self.plot.setYRange(-1.2, 1.2, padding=0)

        # 6. Plot the white square at the top-left corner
        self.top_left_square = self._add_top_left_square(size=150)
        self._video_item: VideoPGWidget | None = None

    @property
    def scene(self) -> QtWidgets.QGraphicsScene:
        scene = self.graphics_layout.scene()
        assert scene is not None
        return scene

    def _add_top_left_square(self, size=80, margin=0) -> QGraphicsRectItem:
        """
        Draws a fixed-pixel white square at the top-left corner of the widget.

        :param size: Width and height of the square in screen pixels.
        :param margin: Pixel offset from the top and left edges.
        """
        square = QGraphicsRectItem(0, 0, size, size)
        square.setBrush(pg.mkBrush("#ffffff"))
        square.setPen(pg.mkPen(None))
        square.setZValue(1000)
        self.scene.addItem(square)
        square.setPos(margin, margin)
        square.hide()
        return square

    def show(self, /) -> None:
        # center_window_on_patient_screen(self, proportion=(1, 1))

        # 1. Clear previous window state so Qt re-applies fullscreen cleanly
        self.setWindowState(Qt.WindowState.WindowNoState)

        # 2. Match exact screen geometry (covers taskbar even if DWM lags)
        screens = QtGui.QGuiApplication.screens()
        # screen = self.screen() or QApplication.primaryScreen()
        patient_screen: QtGui.QScreen = get_patient_screen()
        if len(screens) > 1:
            self.setGeometry(patient_screen.geometry())
            self.showFullScreen()
            # 3. Show fullscreen, raise, and force Windows focus/activation
        else:
            super().show()

    @property
    def video_item(self) -> VideoPGWidget | None:
        return self._video_item

    def remove_video_item(self):
        item = self._video_item
        if item is None:
            return
        logger.debug("removing video item %s", item)
        self.scene.removeItem(item)
        self._video_item = None

    def play_video(self, path: Path) -> VideoPGWidget:
        scene = self.scene
        if self._video_item is not None:
            raise RuntimeError("cannot play 2 videos")

        item = VideoPGWidget(path)
        item.setZValue(1000)
        item.setSize(self.size())
        scene.addItem(item)
        logger.debug("added play to %s", path)
        self._video_item = item
        return item

    def stop_video(self) -> None:
        item = self.video_item
        if item is None:
            return
        item.player.stop()


class StimulusRunner:
    hardware_test_patch_delay = 5

    def __init__(
        self,
        app: QApplication,
        window: StimulusWindow,
        shared: RcpSharedState,
        core_iface: RcpProcInterface,
        exit_requested: Callable[[], bool],
    ) -> None:
        self.window = window
        self._shared = shared
        self._core_iface = core_iface
        self._app = app
        self._trial_running = False
        self._stimulus: StimulusBase | None = None
        self.task_number = 0
        self.trial_number = 0
        self.task_code: str = ""
        self.trial_stop_event = threading.Event()
        self.exit_requested = exit_requested
        self._ui_actions_queue = queue.Queue[Any](maxsize=8)
        self.task_end_was_requested = False
        self._trial_start_perf_c = time.perf_counter()

    @property
    def shared(self) -> RcpSharedState:
        return self._shared

    @property
    def stimulus(self) -> StimulusBase:
        stim = self._stimulus
        if stim is None:
            raise RuntimeError("stimulus not set")
        return stim

    def sleep_check_task_end(self, delay: float) -> bool:
        """Return True if thread must exit current task/action"""
        p0 = time.perf_counter()
        p_end = p0 + delay
        is_ui = threading.current_thread() is threading.main_thread()
        check_delay = 0.001
        while True:
            if is_ui:
                self._check_ui_actions(timeout=check_delay)
            else:
                time.sleep(check_delay)
            if self.is_task_end_requested(check_ui=False):
                break
            if time.perf_counter() > p_end:
                return False
        return True

    def is_task_end_requested(self, check_ui: bool = True) -> bool:
        if check_ui and threading.current_thread() is threading.main_thread():
            self._check_ui_actions(timeout=0)
        return self.trial_stop_event.is_set() or self.exit_requested()

    def put_to_ui(self, action, *, timeout=0.1):
        if threading.current_thread() is threading.main_thread():
            action()
        else:
            self._ui_actions_queue.put(action, timeout=timeout)

    def _check_ui_actions(self, *, timeout=0.001):
        try:
            action = self._ui_actions_queue.get(timeout=timeout)
        except queue.Empty:
            pass
        else:
            if action is None:
                # self._exit_conditions.append(lambda: False)
                return
            try:
                action()
            except Exception as err:
                name = getattr(action, "__name__", action)
                logger.warning("action %s failed: %s ; but continuing", name, err, exc_info=True)
        self._app.processEvents()

    def run(self):
        app = QtGui.QGuiApplication.instance()
        if app is None:
            raise RuntimeError(f"app is None")

        p_after = time.perf_counter()
        while not self.exit_requested():
            p_before = time.perf_counter()
            self._check_ui_actions(timeout=0 if p_after - p_before > 0.002 else 0.001)
            p_after = time.perf_counter()
            if p_after - p_before < 0.002:
                time.sleep(0.001)

    def run_hardware_test(self) -> None:
        if self._trial_running:
            raise RuntimeError("refusing start hardware test when trial running")

        win = self.window
        logger.info("running hardware test")
        self.trial_stop_event.clear()
        while not self.is_task_end_requested():
            self.put_to_ui(win.top_left_square.show)
            if self.sleep_check_task_end(self.hardware_test_patch_delay):
                break
            self.put_to_ui(win.top_left_square.hide)
            if self.sleep_check_task_end(self.hardware_test_patch_delay):
                break
        self.trial_stop_event.clear()
        self.put_to_ui(win.top_left_square.hide)
        logger.info("exiting hardware test")

    def update_task(self, task_code) -> None:
        self.task_code = task_code

    def start_task(self) -> None:
        task_cls = get_stimulus_task_class(self.task_code)
        stim = task_cls(self)
        self._stimulus = stim
        logger.notice("initialized stimulus %s", task_cls.__name__)
        self.trial_number = 0

    def get_trial_clock_value(self):
        return time.perf_counter() - self._trial_start_perf_c

    def run_trial(self, state: dict[str, Any]) -> None:
        if self._trial_running:
            raise RuntimeError("refusing run trial when trial running")
        self.task_end_was_requested = False
        stim = self.stimulus
        logger.info("starting trial %s", self.trial_number)
        self.trial_number += 1
        self._trial_running = True
        stim.set_state(state)
        if stim.want_play_start_sound:
            stim.play_start_beep()
        plot = self.window.plot
        save_err = None
        self._trial_start_perf_c = time.perf_counter()
        try:
            stim.exec_trial()
        except Exception as err:
            save_err = err
            logger.exception("trial run error: %r", err)
        finally:
            logger.info("trial ended: err = %r", save_err)

            def finally_f():
                logger.debug("task_end_was_requested: %s", self.task_end_was_requested)
                self.window.top_left_square.hide()
                for item in list(plot.items):  # need list
                    logger.debug("removing plot item: %s", item)
                    plot.removeItem(item)
                if stim.want_play_stop_sound:
                    stim.play_stop_beep()
                self._trial_running = False
                if not self.task_end_was_requested:
                    self._core_iface.stimulus_self_exited()

            self.put_to_ui(finally_f)


is_cmd = ProcessWithCommands.relay_to


def relay_to_ui(func):
    @functools.wraps(func)
    def wrapper(self: "StimulusFrontend", *args, **kwargs):
        self._runner.put_to_ui(lambda: func(self, *args, **kwargs))

    return wrapper


class StimulusFrontend(ProcessWithCommands):
    """Main Stimulus Frontend, this is what's handling the patient monitor view itself"""

    _algo: Algo
    _runner: StimulusRunner
    _cmd_handler_wait_event: threading.Event

    def __init__(
        self,
        *,
        shared: RcpSharedState,
        core_iface: RcpProcInterface,
    ):
        self._shared = shared
        self._core_iface = core_iface
        super().__init__()

    def _pre_run(self) -> None:
        super()._pre_run()
        sys.argv[0] = "RcpPatientMonitor"
        self._cmd_handler_wait_event = threading.Event()
        app = QApplication(sys.argv)
        algo = self._algo = Algo()
        algo.start_algo_thread()
        window = StimulusWindow()
        window.setWindowFlags(Qt.WindowType.Window | Qt.WindowType.FramelessWindowHint)
        #
        self._runner = StimulusRunner(
            app,
            window,
            self._shared,
            self._core_iface,
            lambda: self._exit_requested,
        )
        #
        screens = QtGui.QGuiApplication.screens()
        if len(screens) > 1:
            window.show()

    def run(self) -> None:
        runner = self._runner
        self._core_iface.ping()
        try:
            runner.run()
        finally:
            logger.info("exiting stimulus frontend")
            self._algo.stop_algo_thread()

    def wait_algo(self, *, timeout: float = 5):
        if os.getpid() != self.pid:
            raise RuntimeError(f"invalid usage")

        self._cmd_handler_wait_event.clear()

        @put_to_algo
        def wait():
            logger.debug("setting algo available")
            self._cmd_handler_wait_event.set()

        logger.debug("waiting algo available")
        wait()

        if not self._cmd_handler_wait_event.wait(timeout):
            raise RuntimeError("timeout wait algo available")

    @property
    def window(self):
        return self._runner.window

    @is_cmd
    @relay_to_ui
    def hide(self):
        self.window.hide()

    @is_cmd
    @relay_to_ui
    def show(self):
        self.window.show()

    @is_cmd
    @put_to_algo
    def start_hardware_test(self):
        self._runner.run_hardware_test()

    @is_cmd
    def stop_hardware_test(self):
        self._runner.trial_stop_event.set()

    @is_cmd
    def set_task(self, task_code: str):
        self._runner.update_task(task_code)

    @is_cmd
    def start_task(self):
        self._runner.start_task()

    @is_cmd
    @put_to_algo
    def start_trial(self, state) -> None:
        self._runner.trial_stop_event.clear()
        try:
            self._runner.run_trial(state)
        finally:
            self._runner.trial_stop_event.clear()

    @is_cmd
    def stop_trial(self):
        self._runner.task_end_was_requested = True
        self._runner.trial_stop_event.set()

    @is_cmd(get_result=True, timeout=3)
    def get_task_results(self):
        self.wait_algo(timeout=2)
        return self._runner.stimulus.get_results()

    def _media_status_changed(self, status):
        logger.debug("media status changed to %s", status)
        meds = QMediaPlayer.MediaStatus
        iface = self._core_iface
        if status == meds.EndOfMedia:
            iface.video_stopped()
        elif status == meds.InvalidMedia:
            iface.video_error("InvalidMedia")
            iface.video_stopped()
        else:
            return
        self.window.remove_video_item()

    @is_cmd
    @relay_to_ui
    def play_video(self, path: Path) -> None:
        item = self._runner.window.play_video(path)
        item.player.mediaStatusChanged.connect(self._media_status_changed)
        item.player.play()

    @is_cmd
    @relay_to_ui
    def stop_video(self) -> None:
        self.window.stop_video()
        self.window.remove_video_item()
        self._core_iface.video_stopped()

    @is_cmd
    @relay_to_ui
    def set_video_pause(self, pause: bool = True) -> None:
        item = self.window.video_item
        if item is None:
            return
        player = item.player
        logger.debug("setting pause=%s to %s", pause, player)
        (player.pause if pause else player.play)()


def main():
    app = QtGui.QGuiApplication.instance()
    if app is None:
        app = QtWidgets.QApplication(sys.argv)
    window = StimulusWindow()
    window.setWindowFlags(Qt.WindowType.Window | Qt.WindowType.FramelessWindowHint)
    timer = QtCore.QTimer()
    timer.setSingleShot(True)
    timer.setInterval(2000)
    timer.timeout.connect(lambda: window.show())

    def key_pressed(event: QtGui.QKeyEvent, orig=window.keyPressEvent):
        match event.key():
            case Qt.Key.Key_Escape:
                window.close()
            case _ as key:
                match event.text():
                    case "h":
                        if window.isVisible():
                            window.hide()
                            timer.start()
                        else:
                            window.show()

    window.keyPressEvent = key_pressed
    window.show()

    try:
        ret = app.exec()
    except BaseException as err:
        logger.exception("Fatal error: %s", err)
        ret = -1
    finally:
        app.closeAllWindows()
        app = None
    return ret


if __name__ == "__main__":
    main()
