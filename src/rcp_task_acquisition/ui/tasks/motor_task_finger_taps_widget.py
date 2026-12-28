from rcp_task_acquisition.tasks_definitions import motor_task_finger_taps_task_config
from rcp_task_acquisition.ui.task_trial_widget import TaskTrialWidget
from rcp_task_acquisition.ui.tasks.ui_motor_task_finger_taps import Ui_Form


task_type_list = ["Slow and methodical", "Faster", "Fast as possible"]


class MotorTaskFingerTapsWidget(TaskTrialWidget[Ui_Form]):
    ui_class = Ui_Form

    task_config = motor_task_finger_taps_task_config

    has_videos: bool = True

    def setup_ui(self) -> None:
        ui = self.trial_ui
        ui.speed_combo.addItems(task_type_list)
