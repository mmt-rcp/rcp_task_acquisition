import time

from PySide6 import QtWidgets, QtCore, QtGui, Qt
from PySide6.QtGui import Qt

from rcp_task_acquisition.utils.logger import get_logger
from rcp_task_acquisition.utils.multiprocess import ProcessWithCommands


logger = get_logger(__name__)


class App(QtWidgets.QApplication):
    pass


class Window(QtWidgets.QWidget):
    pass


class StimulusFrontend(ProcessWithCommands):
    _window: Window

    is_cmd = ProcessWithCommands.relay_to

    def __init__(self):
        super().__init__()

    def run(self) -> None:
        app = App()
        logger.info("running stimulus frontend: %s", app)
        screens = sorted(app.screens(), key=lambda s: s.size().width(), reverse=True)
        patient_screen = screens[0]
        win = Window()
        self._window = win
        win.setWindowFlags(Qt.WindowType.Window | Qt.WindowType.FramelessWindowHint)
        win.setScreen(patient_screen)
        win.setGeometry(patient_screen.availableGeometry())
        win.showFullScreen()
        # win.show()

        while not self._exit_requested:
            QtWidgets.QApplication.processEvents()
            time.sleep(0.03)

    @is_cmd
    def hide(self):
        self._window.hide()

    @is_cmd
    def show(self):
        self._window.show()

    def start_hardware_test(self):
        pass

    def stop_hardware_test(self):
        pass
