import enum

from PySide6 import QtWidgets, QtCore

from .helpers import center_window
from .ui_hardware_window import Ui_MainWindow
from ..core import RcpCore
from ..utils import config, constants
from ..utils.logger import get_logger

logger = get_logger(__name__)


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
        core = self._core
        ctx = core.context
        if ui.update_current_protocol_radio.isChecked():
            hard_names = []
            for name in hard_cfg.keys_as_str():
                hard_names.append(name)
            for name, cam_cfg in cams_cfg.items():
                if cam_cfg.in_use:
                    hard_names.append(name.value if isinstance(name, enum.Enum) else name)
            ctx.tasks_config[core.task_code].settings = hard_names
            config.save_rcp_tasks_config(
                ctx.tasks_config, ctx.config_dir / constants.DEFAULT_TASKS_CONFIG_FILE_NAME
            )

        ctx.user_config.hardware = hard_cfg
        ctx.user_config.cameras = cams_cfg
        config.save_rcp_user_config(
            ctx.user_config, ctx.config_dir / constants.DEFAULT_USER_CONFIG_FILE_NAME
        )
        QtWidgets.QMessageBox.information(None, "Notification", "Hardware settings saved!")

    def show(self):
        logger.notice("showing update hardware window")
        ui = self.ui
        core = self._core
        ui.tab_cameras.populate(core)
        ui.tab_labjack.populate(core)
        center_window(self)
        super().show()

    def closeEvent(self, event):
        if self.isVisible():
            event.ignore()
            self.hide()
        else:
            super().closeEvent(event)
