import queue
import sys
import threading
import time
from typing import Callable

from PySide6 import QtWidgets, QtGui, QtCore
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QVBoxLayout, QWidget, QGraphicsRectItem

import pyqtgraph as pg

from rcp_task_acquisition.algo import Algo, put_to_algo
from rcp_task_acquisition.ui.helpers import call_on_gui
from rcp_task_acquisition.utils.logger import get_logger
from rcp_task_acquisition.utils.multiprocess import ProcessWithCommands


logger = get_logger(__name__)


class StimulusWindow(QWidget):
    def __init__(self):
        super().__init__()

        # 1. Remove all Qt layout margins and widget borders
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        # 2. Create GraphicsLayoutWidget with a solid black background and zero padding
        self.graphics_layout = pg.GraphicsLayoutWidget()
        self.graphics_layout.setBackground("#000000")
        self.graphics_layout.ci.layout.setContentsMargins(0, 0, 0, 0)
        self.graphics_layout.ci.layout.setSpacing(0)
        layout.addWidget(self.graphics_layout)

        # 3. Add a PlotItem with zero padding and disable user interaction
        self.plot = self.graphics_layout.addPlot()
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
        self.top_left_square = self._add_top_left_square(size=200)

    def _add_top_left_square(self, size=80, margin=0):
        """
        Draws a fixed-pixel white square at the top-left corner of the widget.

        :param size: Width and height of the square in screen pixels.
        :param margin: Pixel offset from the top and left edges.
        """
        square = QGraphicsRectItem(0, 0, size, size)
        square.setBrush(pg.mkBrush("#ffffff"))
        square.setPen(pg.mkPen(None))
        square.setZValue(1000)

        self.graphics_layout.scene().addItem(square)
        square.setPos(margin, margin)
        square.hide()
        return square


class StimulusRunner:
    hardware_test_patch_delay = 5

    def __init__(self):
        self.window = StimulusWindow()
        self._stimulus = None
        self.task_stop_requested = threading.Event()
        self._actions_queue = queue.Queue(maxsize=4)
        self._exit_conditions = [
            (lambda: self.task_stop_requested.is_set()),
        ]

    def add_exit_condition(self, cond: Callable[[], bool]) -> None:
        self._exit_conditions.append(cond)

    def is_task_end_requested(self) -> bool:
        return any(cond() for cond in self._exit_conditions)

    def sleep_check_task_end(self, delay: float):
        p0 = time.perf_counter()
        p_end = p0 + delay
        while not self.is_task_end_requested():
            time.sleep(0.001)
            if time.perf_counter() > p_end:
                return False
        return True

    def put_to_ui(self, action, *, timeout=0.1):
        self._actions_queue.put(action, timeout=timeout)

    def run(self):

        app = QtGui.QGuiApplication.instance()
        if app is None:
            raise RuntimeError(f"app is None")

        q_get = self._actions_queue.get

        p_after = time.perf_counter()
        while not self.is_task_end_requested():
            p_before = time.perf_counter()
            try:
                action = q_get(timeout=0 if p_after - p_before > 0.001 else 0.001)
            except queue.Empty:
                pass
            else:
                if action is None:
                    break
                action()
            app.processEvents()
            p_after = time.perf_counter()

    @put_to_algo
    def start_hardware_test(self):
        self.task_stop_requested.clear()
        win = self.window
        logger.info("running hardware test")
        while not self.is_task_end_requested():
            self.put_to_ui(win.top_left_square.show)
            if self.sleep_check_task_end(self.hardware_test_patch_delay):
                break
            self.put_to_ui(win.top_left_square.hide)
            if self.sleep_check_task_end(self.hardware_test_patch_delay):
                break
        self.task_stop_requested.clear()
        self.put_to_ui(win.top_left_square.hide)
        logger.info("exiting hardware test")


is_cmd = ProcessWithCommands.relay_to


class StimulusFrontend(ProcessWithCommands):
    _runner: StimulusRunner

    def run(self) -> None:
        app = QApplication(sys.argv)
        # gui_app = QtGui.QGuiApplication()
        algo = Algo()
        algo.start_algo_thread()
        screens = sorted(app.screens(), key=lambda s: s.size().width(), reverse=True)
        patient_screen = screens[0]
        runner = self._runner = StimulusRunner()
        win = runner.window
        win.setWindowFlags(Qt.WindowType.Window | Qt.WindowType.FramelessWindowHint)
        win.setScreen(patient_screen)
        geo = patient_screen.availableGeometry()
        win.setGeometry(geo)
        win.showFullScreen()
        logger.info("running stimulus frontend: geo=%s", geo)
        if len(screens) <= 1:
            win.hide()

        while not self._exit_requested:
            runner.run()
        logger.debug("exiting stimulus frontend")

    @is_cmd
    @call_on_gui
    def hide(self):
        self._runner.window.hide()

    @is_cmd
    @call_on_gui
    def show(self):
        self._runner.window.show()

    @is_cmd
    def start_hardware_test(self):
        self._runner.start_hardware_test()

    @is_cmd
    def stop_hardware_test(self):
        before = self._runner.task_stop_requested.is_set()
        self._runner.task_stop_requested.set()
        after = self._runner.task_stop_requested.is_set()
        logger.debug("before=%s, after=%s", before, after)

    @is_cmd
    def set_task(self, task_code: str): ...

    @is_cmd
    def stop_task(self):
        self._runner.task_stop_requested.set()


def main():
    app = QtGui.QGuiApplication.instance()
    if app is None:
        app = QtGui.QGuiApplication(sys.argv)
    screens = sorted(app.screens(), key=lambda s: s.size().width(), reverse=True)
    patient_screen = screens[0]
    window = StimulusWindow()
    window.keyPressEvent = lambda e: window.close()
    # window.resize(800, 400)
    window.showFullScreen()
    window.show()
    ret = -1
    try:
        ret = app.exec()
    finally:
        app.closeAllWindows()
        app = None
    return ret


if __name__ == "__main__":
    main()
