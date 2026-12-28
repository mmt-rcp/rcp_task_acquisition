from typing import Any

import time

from rcp_task_acquisition.tasks_definitions import motor_task_finger_taps_task_config
from rcp_task_acquisition.ui.task_trial_widget import TaskTrialWidget

from .ui_form import Ui_MotorFingerTapsForm
from ...helpers import format_delay
from ...tasks.UpdrsTap.constants import BASIC_TAPS_TIME

task_type_list = ["Slow and methodical", "Faster", "Fast as possible"]


class MotorTaskFingerTapsWidget(TaskTrialWidget[Ui_MotorFingerTapsForm]):
    ui_class = Ui_MotorFingerTapsForm

    task_config = motor_task_finger_taps_task_config

    has_videos: bool = True

    def setup_ui(self) -> None:
        ui = self.trial_ui
        ui.speed_combo.addItems(task_type_list)
        ui.timer_label.setText(f"Time: {format_delay(BASIC_TAPS_TIME)}")

    def get_state(self) -> dict[str, Any]:
        ui = self.trial_ui
        speed = ui.speed_combo.currentText()
        hand = "left" if ui.left_radio_button.isChecked() else "right"
        return {"speed": speed, "hand": hand}

    def get_trial_timer_label_duration(self) -> float:
        dur = BASIC_TAPS_TIME - self._trial_elapsed_seconds
        return dur if dur >= 0 else 0


Widget = MotorTaskFingerTapsWidget
