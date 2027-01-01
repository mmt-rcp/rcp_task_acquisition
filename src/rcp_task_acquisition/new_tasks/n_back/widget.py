from typing import Any


from rcp_task_acquisition.tasks_definitions import nback_task_config
from rcp_task_acquisition.ui.task_trial_widget import TaskTrialWidget

from .ui_form import Ui_NBackForm
from ...tasks.NBack.configs import NBACK_TYPES


class NBackWidget(TaskTrialWidget[Ui_NBackForm]):
    ui_class = Ui_NBackForm

    task_config = nback_task_config

    def setup_ui(self) -> None:
        ui = self.trial_ui
        ui.type_combo.addItems(NBACK_TYPES)

    def get_state(self) -> dict[str, Any]:
        ui = self.trial_ui
        trial_type = "practice" if ui.practice_radio.isChecked() else "real"
        return {
            "mode": trial_type,
            "type": ui.type_combo.currentText(),
        }


Widget = NBackWidget
