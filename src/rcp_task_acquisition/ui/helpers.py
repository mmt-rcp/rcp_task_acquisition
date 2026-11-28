import contextlib
import functools
import threading
from typing import Callable

from PySide6.QtCore import QObject, Signal, Slot
from PySide6.QtGui import QGuiApplication
from PySide6 import QtGui, QtWidgets


enabling_control_widgets = (
    QtWidgets.QPushButton,
    QtWidgets.QRadioButton,
    QtWidgets.QComboBox,
    QtWidgets.QCheckBox,
    QtWidgets.QLineEdit,
    QtWidgets.QTextEdit,
    # ...
)


def set_enable_group(enabled: bool, parent: QtWidgets.QWidget):
    acted = []
    for child in parent.children():
        if isinstance(child, enabling_control_widgets) and child.isVisible():
            child.setEnabled(enabled)
            acted.append(child)
    return acted


def center_window(window: QtWidgets.QMainWindow, screen=None):
    if screen is None:
        screen = QtGui.QGuiApplication.primaryScreen()
    cp = screen.availableGeometry().center()
    window.move(cp - window.rect().center())


@contextlib.contextmanager
def signals_blocked(elem: QObject):
    elem.blockSignals(True)
    try:
        yield
    finally:
        elem.blockSignals(False)


class CallOnGui(QObject):
    def __init__(self, method: Callable, *args, **kwargs):
        """
        Invokes a method on the main thread. Taking care of garbage collection "bugs".
        """
        super().__init__()

        if threading.current_thread() is threading.main_thread():
            method(*args, **kwargs)
            return

        app = QGuiApplication.instance()
        if app is None:
            raise RuntimeError("gui thread not alive")
        main_qthread = app.thread()
        self.moveToThread(main_qthread)
        self.setParent(app)
        self.method = method
        self.args = args
        self.kwargs = kwargs
        self.called.connect(self.execute)
        self.called.emit()

    called = Signal()

    @Slot()
    def execute(self):
        try:
            self.method(*self.args, **self.kwargs)
        finally:
            # ensure we don't keep a ref to any of these:
            self.args = self.kwargs = self.method = None
            # then trigger garbage collector
            self.setParent(None)


def call_on_gui(func):
    """Allow to decorate/wrap a function to invoke it in main UI thread"""

    @functools.wraps(func)
    def wrapped(*args, **kwargs):
        CallOnGui(func, *args, **kwargs)

    return wrapped
