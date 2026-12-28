import time
from typing import Any

from rcp_task_acquisition.stimulus_frontend import StimulusBase, StimulusRunner
from rcp_task_acquisition.tasks.Diadochokinesis.constants import (
    DDK_TRIAL_TIME,
    DDK_TRIALS_PER_SYLLABLE,
    DDK_TRIALS,
)


class DiadochokinesisTask(StimulusBase):
    def __init__(self, runner: StimulusRunner) -> None:
        super().__init__(runner)
        self.round = 0
        self.trial_count = 0
        self.syllable = ""
        self.index = 0
        self.repeat: str = ""
        self.rest = False
        self.trial_dict: dict[str, str] = {}  # key is trial_N, value is repeated word

    def set_state(self, state: dict[str, Any]) -> None:
        self.repeat = state["syllable"]

    def get_results(self) -> dict[str, Any]:
        params: dict[str, Any] = {
            "trials_per_syllable": DDK_TRIALS_PER_SYLLABLE,
            "syllable_list": DDK_TRIALS,
            "time_per_trial": DDK_TRIAL_TIME,
            "trials": self.trial_dict,
        }
        # logger.debug(self.trial_dict)
        return params

    def exec_trial(self) -> None:
        # self.timer.value = 0
        # self.trial_count += 1
        runner = self._runner
        window = runner.window
        self.trial_dict[f"trial_{runner.trial_number}"] = self.repeat

        window.top_left_square.show()
        runner.sleep_check_task_end(DDK_TRIAL_TIME)
        window.top_left_square.hide()


StimulusTask = DiadochokinesisTask
