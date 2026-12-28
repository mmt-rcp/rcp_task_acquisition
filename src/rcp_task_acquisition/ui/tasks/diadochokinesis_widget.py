from rcp_task_acquisition.tasks_definitions import diadochokinesis_task_config
from rcp_task_acquisition.ui.task_trial_widget import TaskTrialWidget
from rcp_task_acquisition.ui.tasks.ui_diadochokinesis import Ui_Form


class DiadochokinesisWidget(TaskTrialWidget[Ui_Form]):
    ui_class = Ui_Form

    task_config = diadochokinesis_task_config
