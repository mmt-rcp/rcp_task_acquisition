import copy

from PySide6 import QtWidgets, QtCore

from . import helpers
from .helpers import clear_grid_layout, signals_blocked
from .ui_hardware_labjack_tab import Ui_Form
from ..core import RcpCore
from ..utils import config, constants


class HardwareItemRow:
    def __init__(
        self,
        name: str,
        cfg: config.HardwareItemConfig,
        in_use: bool,
        is_user: bool,
        grid_layout: QtWidgets.QGridLayout,
        row: int,
    ) -> None:
        self.name = name
        self.cfg = cfg
        self.in_use = in_use
        self.is_user = is_user
        self.in_use_checkbox = QtWidgets.QCheckBox()
        self.in_use_checkbox.setChecked(in_use)
        name_widget: QtWidgets.QWidget
        if is_user:
            name_widget = QtWidgets.QLineEdit(name)
            name_widget.setMaximumWidth(172)
        else:
            name_widget = QtWidgets.QLabel(name)
        self.name_widget = name_widget
        #
        combo = self.labjack_pin_combo = helpers.UnscrolleableQComboBox()
        combo.setSizeAdjustPolicy(combo.SizeAdjustPolicy.AdjustToContents)
        combo.addItem("", userData=None)
        for idx, pin in enumerate(constants.LABJACK_PIN_LIST):
            idx += 1
            combo.addItem(pin, userData=pin)
            if pin == cfg.labjack_input:
                combo.setCurrentIndex(idx)
        #
        combo = self.voltage_range_combo = helpers.UnscrolleableQComboBox()
        combo.setSizeAdjustPolicy(combo.SizeAdjustPolicy.AdjustToContents)
        set_idx = -1
        for idx, vr in enumerate(constants.ANALOG_RANGES):
            combo.addItem(str(vr), userData=vr)
            if cfg.voltage_range[1] == vr:
                set_idx = idx
        if set_idx == -1:
            combo.hide()
        else:
            combo.setCurrentIndex(set_idx)
        #
        for elem in self.labjack_pin_combo, self.voltage_range_combo:
            elem.setSizePolicy(
                QtWidgets.QSizePolicy.Policy.Fixed, QtWidgets.QSizePolicy.Policy.Preferred
            )
        grid_layout.addWidget(
            self.in_use_checkbox, row, 0, alignment=QtCore.Qt.AlignmentFlag.AlignHCenter
        )
        grid_layout.addWidget(self.name_widget, row, 1)
        grid_layout.addWidget(
            self.labjack_pin_combo, row, 2, alignment=QtCore.Qt.AlignmentFlag.AlignHCenter
        )
        grid_layout.addWidget(
            self.voltage_range_combo, row, 3, alignment=QtCore.Qt.AlignmentFlag.AlignHCenter
        )
        self.set_enabled(in_use)

    def set_enabled(self, enabled: bool):
        if not isinstance(self.name_widget, QtWidgets.QLabel):
            self.name_widget.setEnabled(enabled)
        self.voltage_range_combo.setEnabled(enabled)
        self.labjack_pin_combo.setEnabled(enabled)

    def to_config(self) -> config.HardwareItemConfig | None:
        in_use = self.in_use_checkbox.isChecked()
        labjack_input: str = self.labjack_pin_combo.currentData()
        voltage: float = self.voltage_range_combo.currentData()
        name = self.name_widget.text()
        if not in_use:
            return None
        if not labjack_input:
            raise config.InvalidConfig(f"{name} is missing a LabJack Pin")
        voltage_range: tuple[float, float]
        voltage_range = (0, 1)
        if "A" in labjack_input:
            voltage_range = (voltage * -1, voltage)
        cfg = copy.deepcopy(self.cfg)
        cfg.labjack_input = labjack_input
        cfg.voltage_range = voltage_range
        return cfg


class HardwareLabJackTab(QtWidgets.QWidget):
    def __init__(self) -> None:
        super().__init__()
        ui = self.ui = Ui_Form()
        ui.setupUi(self)
        ui.gridLayout.setAlignment(QtCore.Qt.AlignmentFlag.AlignTop)
        self._rows: list[HardwareItemRow] = []
        self._hardware_list: set[str] = set()

    @property
    def items(self) -> list[HardwareItemRow]:
        return self._rows

    def to_config(self) -> config.HardwareDictConfig:
        hard_cfg = config.HardwareDictConfig()
        for row in self._rows:
            row_cfg = row.to_config()
            if row_cfg is not None:
                hard_cfg[row.name] = row_cfg
        return hard_cfg  # type: ignore

    def populate(self, core: RcpCore):
        ctx = core.context
        ui = self.ui
        clear_grid_layout(ui.gridLayout, skip_header=True)
        self._rows.clear()

        # all possible "pre-defined" hardwares:
        hardwares_list = list(map(lambda e: e.value, config.HardwareItem))
        # and all possible "user-defined" hardwares:
        user_input_count = 0
        first_user_idx = len(hardwares_list)
        while len(hardwares_list) < len(constants.LABJACK_PIN_LIST) + 1:
            hardwares_list.append(f"userInput{user_input_count}")
            user_input_count += 1

        self._hardware_list.clear()
        self._hardware_list.update(hardwares_list)

        for idx, name in enumerate(hardwares_list):
            idx += 1
            is_user = idx > first_user_idx
            cfg = ctx.user_config.hardware.get(name, None)
            if cfg is None:
                in_use = False
                cfg = config.HardwareItemConfig()
            else:
                in_use = True
            row = HardwareItemRow(name, cfg, in_use, is_user, ui.gridLayout, idx)
            self._rows.append(row)
            row.in_use_checkbox.checkStateChanged.connect(
                lambda chk, r=row: self._on_in_use_check(r)
            )
            # labjack pin
            combo = row.labjack_pin_combo

            def show_popup(r=row, orig=combo.showPopup):
                self._on_show_labjack_pin(r)
                orig()

            combo.showPopup = show_popup  # type: ignore
            combo.currentIndexChanged.connect(lambda _, r=row: self._on_jabjack_pin_change(r))

    def _on_in_use_check(self, row: HardwareItemRow):
        chk = row.in_use_checkbox.isChecked()
        row.set_enabled(chk)
        if not chk:
            combo = row.labjack_pin_combo
            with signals_blocked(combo):
                if combo.currentText():
                    row.labjack_pin_combo.addItem("")
                    row.labjack_pin_combo.setCurrentText("")

    def _on_jabjack_pin_change(self, row: HardwareItemRow):
        pin = row.labjack_pin_combo.currentText()

    def _on_show_labjack_pin(self, row: HardwareItemRow) -> None:
        combo = row.labjack_pin_combo
        available = set(constants.LABJACK_PIN_LIST) - set(
            r.labjack_pin_combo.currentData() for r in self._rows
        )
        cur = combo.currentData()
        if cur is not None:
            available.add(cur)
        available.add("")
        with signals_blocked(combo):
            combo.clear()
            for value in sorted(available, key=lambda v: (-1, v) if v is None else (1, v)):
                combo.addItem("" if value is None else value, userData=value)
            combo.setCurrentText(cur or "")

    def set_update_all_hardware_enabled(self, enabled: bool) -> None:
        for row in self._rows:
            chk = enabled and row.in_use_checkbox.isChecked()
            row.set_enabled(chk)
