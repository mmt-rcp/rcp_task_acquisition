from rcp_task_acquisition.ui.task_trial_widget import TaskTrialWidget
from rcp_task_acquisition.ui.tasks.ui_void import Ui_VoidWidget


class VoidWidget(TaskTrialWidget[Ui_VoidWidget]):
    ui_class = Ui_VoidWidget
