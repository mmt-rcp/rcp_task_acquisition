import numpy as np

from rcp_task_acquisition.tasks_definitions import diadochokinesis_task_config
from rcp_task_acquisition.ui.task_trial_widget import TaskTrialWidget

from .ui_form import Ui_DiadochokinesisForm
from ...tasks.Diadochokinesis.constants import DDK_TRIALS_PER_SYLLABLE, DDK_TRIALS


class DiadochokinesisWidget(TaskTrialWidget[Ui_DiadochokinesisForm]):
    ui_class = Ui_DiadochokinesisForm

    task_config = diadochokinesis_task_config

    param_list = np.repeat(np.array(DDK_TRIALS), DDK_TRIALS_PER_SYLLABLE).tolist()

    def setup_ui(self) -> None:
        super().setup_ui()


Widget = DiadochokinesisWidget
