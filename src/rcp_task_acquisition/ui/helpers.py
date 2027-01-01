import contextlib
import functools
import threading
from typing import TypeVar, Iterator

from PySide6.QtWidgets import QMainWindow, QFrame, QDialog
from PySide6.QtCore import QObject, Qt
from PySide6 import QtGui, QtWidgets, QtCore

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


def center_window(
    window: QMainWindow | QFrame | QDialog,
    *,
    screen=None,
    proportion: tuple[float, float] | None = None,
) -> None:
    if screen is None:
        screen = QtGui.QGuiApplication.primaryScreen()
    geo = screen.availableGeometry()
    if proportion is not None:
        geo.setWidth(int(geo.width() * proportion[0]))
        geo.setHeight(int(geo.height() * proportion[1]))
        window.setGeometry(geo)
        geo = screen.availableGeometry()
    cp = geo.center()
    window.move(cp - window.rect().center())


def get_patient_screen() -> QtGui.QScreen:
    screens = QtGui.QGuiApplication.screens()
    screens = sorted(screens, key=lambda s: s.size().width(), reverse=True)
    return screens[0]


def center_window_on_patient_screen(window: QMainWindow | QFrame, proportion=(0.5, 0.5)) -> None:
    patient_screen: QtGui.QScreen = get_patient_screen()
    window.setWindowFlags(Qt.WindowType.Window | Qt.WindowType.FramelessWindowHint)
    window.setScreen(patient_screen)
    geo = patient_screen.availableGeometry()
    geo.setWidth(int(geo.width() * proportion[0]))
    geo.setHeight(int(geo.height() * proportion[1]))
    window.setGeometry(geo)
    center_window(window, screen=patient_screen)


P = TypeVar("P", bound=QObject)


@contextlib.contextmanager
def signals_blocked(elem: P) -> Iterator[P]:
    elem.blockSignals(True)
    try:
        yield elem
    finally:
        elem.blockSignals(False)


def clear_grid_layout(grid: QtWidgets.QGridLayout, *, skip_header: bool = False):
    for ri in reversed(range(grid.rowCount())):
        if ri == 0 and skip_header:
            break
        for ci in reversed(range(grid.columnCount())):
            item = grid.itemAtPosition(ri, ci)
            if item is not None:
                w = item.widget()
                if w is not None:
                    w.setParent(None)


class UnscrolleableQComboBox(QtWidgets.QComboBox):
    # Adapted from:
    # // Source - https://stackoverflow.com/a/43467364
    # // Posted by Markus Dutschke, modified by community. See post 'Timeline' for change history
    # // Retrieved 2026-12-08, License - CC BY-SA 3.0
    # this combo box scrolls only if opend before.
    # if the mouse is over the combobox and the mousewheel is turned,
    # the mousewheel event of the scrollWidget is triggered

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.setFocusPolicy(QtCore.Qt.FocusPolicy.StrongFocus)

    def wheelEvent(self, *args, **kwargs):
        if self.hasFocus():
            QtWidgets.QComboBox.wheelEvent(self, *args, **kwargs)
        else:
            parent = self.parent()
            if parent is not None and hasattr(parent, "wheelEvent"):
                parent.wheelEvent(*args, **kwargs)


def call_on_gui(func, force_signal: bool = False):
    """Allow to decorate/wrap a function to invoke it in main UI thread"""

    @functools.wraps(func)
    def wrapped(*args, **kwargs):
        if threading.current_thread() is threading.main_thread() and not force_signal:
            func(*args, **kwargs)
            return

        app = RcpApplication.instance()
        if app is None:
            raise RuntimeError("GUI Application not initialized")
        assert isinstance(app, RcpApplication)
        app.ui_work_load.emit((func, args, kwargs))

    return wrapped


def ui_work_load_execute(raw):
    func, args, kwargs = raw
    func(*args, **kwargs)


class RcpApplication(QtWidgets.QApplication):
    """RCP Main Application"""

    ui_work_load = QtCore.Signal(object)

    def __init__(self, parent):
        super().__init__(parent)
        self.ui_work_load.connect(ui_work_load_execute)
