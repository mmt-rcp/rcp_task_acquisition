import copy

from PySide6 import QtWidgets, QtCore

from . import helpers
from .helpers import signals_blocked, clear_grid_layout
from .ui_hardware_camera_tab import Ui_Form
from ..core import RcpCore
from ..utils import config


framerate_decrease_options = [1, 2]


class CameraItemRow:
    def __init__(
        self, name: str, cfg: config.CameraConfig, grid_layout: QtWidgets.QGridLayout, row: int
    ) -> None:
        self.name = name
        self.cfg = cfg
        self.in_use_checkbox = QtWidgets.QCheckBox()
        self.in_use_checkbox.setChecked(cfg.in_use)
        self.name_label = QtWidgets.QLabel(name)
        self.is_primary_checkbox = QtWidgets.QCheckBox()
        self.is_primary_checkbox.setChecked(cfg.ismaster)
        self.serial_combo = helpers.UnscrolleableQComboBox()
        self.frame_rate_dec_combo = helpers.UnscrolleableQComboBox()
        for ch in framerate_decrease_options:
            self.frame_rate_dec_combo.addItem(str(ch), userData=ch)
        self.frame_rate_dec_combo.setCurrentIndex(
            framerate_decrease_options.index(cfg.framerate_decrease_factor)
        )
        self.flip_image_checkbox = QtWidgets.QCheckBox()
        self.flip_image_checkbox.setChecked(cfg.flip)
        #
        for elem in self.serial_combo, self.frame_rate_dec_combo:
            elem.setSizePolicy(
                QtWidgets.QSizePolicy.Policy.Fixed, QtWidgets.QSizePolicy.Policy.Preferred
            )
        grid_layout.addWidget(
            self.in_use_checkbox, row, 0, alignment=QtCore.Qt.AlignmentFlag.AlignHCenter
        )
        grid_layout.addWidget(self.name_label, row, 1)
        grid_layout.addWidget(
            self.is_primary_checkbox, row, 2, alignment=QtCore.Qt.AlignmentFlag.AlignHCenter
        )
        grid_layout.addWidget(
            self.serial_combo, row, 3, alignment=QtCore.Qt.AlignmentFlag.AlignHCenter
        )
        grid_layout.addWidget(
            self.frame_rate_dec_combo, row, 4, alignment=QtCore.Qt.AlignmentFlag.AlignHCenter
        )
        grid_layout.addWidget(
            self.flip_image_checkbox, row, 5, alignment=QtCore.Qt.AlignmentFlag.AlignHCenter
        )
        self.set_enabled(cfg.in_use)
        self.serial_combo.setSizeAdjustPolicy(self.serial_combo.SizeAdjustPolicy.AdjustToContents)

    def set_enabled(self, enabled: bool):
        for widget in (
            self.is_primary_checkbox,
            self.serial_combo,
            self.frame_rate_dec_combo,
            self.flip_image_checkbox,
        ):
            widget.setEnabled(enabled)

    def to_config(self) -> config.CameraConfig:
        cfg = copy.deepcopy(self.cfg)
        cfg.in_use = self.in_use_checkbox.isChecked()
        cfg.serial = self.serial_combo.currentText()
        cfg.ismaster = self.is_primary_checkbox.isChecked()
        cfg.framerate_decrease_factor = self.frame_rate_dec_combo.currentData()
        cfg.flip = self.flip_image_checkbox.isChecked()
        if cfg.in_use and not cfg.serial:
            raise config.InvalidConfig(f"Please select a serial from {self.name}")
        return cfg


class HardwareCameraTab(QtWidgets.QWidget):
    def __init__(self) -> None:
        super().__init__()
        ui = self.ui = Ui_Form()
        ui.setupUi(self)
        ui.gridLayout.setAlignment(QtCore.Qt.AlignmentFlag.AlignTop)
        self._rows: list[CameraItemRow] = []
        self._all_serials: set[str] = set()
        self._available_serials: set[str] = set()
        self._core_available_serials: set[str] = set()

    @property
    def items(self) -> list[CameraItemRow]:
        return self._rows

    def to_config(self) -> config.CamerasDictConfig:
        cfg = config.CamerasDictConfig()
        for row in self._rows:
            cfg[row.name] = row.to_config()
        return cfg

    def populate(self, core: RcpCore):
        ctx = core.context
        ui = self.ui
        clear_grid_layout(ui.gridLayout, skip_header=True)
        self._rows.clear()
        self._core_available_serials = set(core.available_serials)
        self._all_serials.clear()
        self._all_serials.update(cfg.serial for cfg in ctx.user_config.cameras.values())
        self._available_serials.clear()
        self._available_serials.update(core.available_serials)
        for idx, (name, cfg) in enumerate(ctx.user_config.cameras.items()):
            idx += 1
            row = CameraItemRow(name, cfg, ui.gridLayout, idx)
            self._rows.append(row)
            row.is_primary_checkbox.toggled.connect(
                lambda toggled, r=row: self._on_primary_change(r)
            )
            row.in_use_checkbox.toggled.connect(lambda toggled, r=row: self._on_in_use_check(r))
            ser_combo = row.serial_combo
            if cfg.in_use:
                ser_combo.addItem(cfg.serial)
                ser_combo.setCurrentText(cfg.serial)
            else:
                ser_combo.setEnabled(False)
                row.is_primary_checkbox.setEnabled(False)
                row.flip_image_checkbox.setEnabled(False)
                row.serial_combo.setEnabled(False)
                if cfg.serial in core.available_serials:
                    ser_combo.addItem(cfg.serial)
                    ser_combo.setCurrentText(cfg.serial)
            if (
                cfg.serial
                and cfg.serial in self._core_available_serials
                and cfg.serial in self._available_serials
            ):
                self._available_serials.remove(cfg.serial)
            ser_combo.currentTextChanged.connect(lambda r=row: self._on_serial_change)

            def show_popup(r=row, orig=ser_combo.showPopup):
                self._on_show_serial_combo(r)
                orig()

            ser_combo.showPopup = show_popup  # type: ignore

    def _on_in_use_check(self, row: CameraItemRow):
        chk = row.in_use_checkbox.isChecked()
        row.set_enabled(chk)
        if not chk:
            with signals_blocked(row.serial_combo):
                row.serial_combo.addItem("")
                row.serial_combo.setCurrentText("")
            self._on_serial_change(row)

    def _on_primary_change(self, row: CameraItemRow):
        if not row.is_primary_checkbox.isChecked():
            return
        for r in self._rows:
            if r != row and r.is_primary_checkbox.isChecked():
                with signals_blocked(r.is_primary_checkbox):
                    r.is_primary_checkbox.setChecked(False)

    def _on_serial_change(self, row: CameraItemRow):
        ser = row.serial_combo.currentText()
        if ser != "":
            if ser in self._available_serials:
                self._available_serials.remove(ser)
        else:
            if row.cfg.serial in self._core_available_serials:
                self._available_serials.add(row.cfg.serial)

    def _on_show_serial_combo(self, row: CameraItemRow):
        combo = row.serial_combo
        available = self._core_available_serials - set(
            r.serial_combo.currentText() for r in self._rows
        )
        cur = combo.currentText()
        available.add(cur)
        available.add("")
        with signals_blocked(combo):
            combo.clear()
            combo.addItems(sorted(available))
            combo.setCurrentText(cur)

    def set_update_all_hardware_enabled(self, enabled):
        for row in self._rows:
            chk = enabled and row.in_use_checkbox.isChecked()
            row.set_enabled(chk)
