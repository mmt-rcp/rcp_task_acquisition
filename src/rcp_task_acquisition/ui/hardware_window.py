from PySide6 import QtWidgets, QtCore

from .helpers import center_window
from .ui_hardware_window import Ui_MainWindow
from ..core import RcpCore
from ..utils import config


class HardwareWindow(QtWidgets.QMainWindow):
    def __init__(self, parent, *, core: RcpCore):
        super().__init__(parent)
        self._core = core
        ui = self.ui = Ui_MainWindow()
        ui.setupUi(self)
        ui.update_all_hardware_radio.toggled.connect(self._on_toggled)
        ui.update_current_protocol_radio.toggled.connect(self._on_toggled)
        ui.save_hardware_button.clicked.connect(self._on_save_hardware)
        ui.tabWidget.currentChanged.connect(self._on_tab_changed)

    def _on_tab_changed(self, index: int):
        ui = self.ui

    def _on_toggled(self, toggled: bool):
        ui = self.ui
        update_all_hard_enabled = ui.update_all_hardware_radio.isChecked()
        for tab in ui.tab_labjack, ui.tab_cameras:
            tab.set_update_all_hardware_enabled(update_all_hard_enabled)

    def _on_save_hardware(self):
        ui = self.ui
        try:
            hard_cfg = ui.tab_labjack.to_config()
            cams_cfg = ui.tab_cameras.to_config()
        except config.InvalidConfig as err:
            QtWidgets.QMessageBox.information(None, "Invalid config", str(err))
            return
        if ui.update_all_hardware_radio.isChecked():
            ...
        else:
            ...

    def show(self):
        ui = self.ui
        core = self._core
        ui.tab_cameras.populate(core)
        ui.tab_labjack.populate(core)
        super().show()
        center_window(self)

    def closeEvent(self, event):
        if self.isVisible():
            event.ignore()
            self.hide()
        else:
            super().closeEvent(event)
