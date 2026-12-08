from PySide6 import QtWidgets

from .helpers import call_on_gui, signals_blocked
from .ui_labjack_widget import Ui_Form
from ..core import RcpCore
from ..utils import config, constants
from ..utils.logger import get_logger

logger = get_logger(__name__)


class LabJackWidget(QtWidgets.QWidget):
    def __init__(self, parent: QtWidgets.QWidget | None = None):
        super().__init__(parent)
        self._core: RcpCore | None = None
        self._current_hard = config.HardwareDictConfig()
        self.default_index: list[int] = []
        self.hardware: list[str] = []
        ui = self.ui = Ui_Form()
        ui.setupUi(self)
        self._labjack_combos = (
            ui.labjack_combo1,
            ui.labjack_combo2,
            ui.labjack_combo3,
        )
        for combo in self._labjack_combos:
            combo.currentIndexChanged.connect(self._on_lj_combo_change)

    def register_core(self, core: RcpCore):
        prev, self._core = self._core, core
        if prev is not None:
            prev.labjack.events.streams_updated -= self._on_streams_updated
        core.labjack.events.streams_updated += self._on_streams_updated

    @call_on_gui
    def _on_streams_updated(self, streams: list[str]):
        ui = self.ui
        for idx, stream in enumerate(streams):
            ui.labjack_panel.update_label(idx, stream)

    @property
    def core(self) -> RcpCore:
        core = self._core
        if core is None:
            raise RuntimeError("not configured")
        return core

    def _on_lj_combo_change(self, index):
        self.core.labjack.update_streams([choice.currentText() for choice in self._labjack_combos])

    def update_graph(self, hard: config.HardwareDictConfig):
        ui = self.ui
        choices = self._labjack_combos
        self._current_hard = hard
        self.default_index = []
        options: list[str] = hard.keys_as_str()
        options.insert(0, "")
        for default in constants.DEFAULTS:
            try:
                item_idx = options.index(default)
            except ValueError:
                pass
            else:
                self.default_index.append(item_idx)
        # set text choices:
        for choice in choices:
            with signals_blocked(choice):
                choice.clear()
                choice.addItems(options)
        # set defaults
        choice_idx = 0
        for option_idx in self.default_index:
            if choice_idx >= len(choices):
                break
            choice = choices[choice_idx]
            with signals_blocked(choice):
                choice.setCurrentIndex(option_idx)
            ui.labjack_panel.update_label(choice_idx, options[option_idx])
            choice_idx += 1

        for choice in choices[choice_idx:]:
            if choice_idx >= len(options):
                break
            with signals_blocked(choice):
                choice.setCurrentIndex(options[choice_idx])
            ui.labjack_panel.update_label(choice_idx, options[choice_idx])
            choice_idx += 1
