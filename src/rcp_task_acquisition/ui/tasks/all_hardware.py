from rcp_task_acquisition.ui.task_trial_widget import TaskTrialWidget
from rcp_task_acquisition.ui.tasks.ui_void import Ui_VoidWidget

from rcp_task_acquisition.tasks_definitions import all_hardware


class AllHardware(TaskTrialWidget[Ui_VoidWidget]):
    ui_class = Ui_VoidWidget
    task_config = all_hardware.all_hardware_task_config
