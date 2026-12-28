from typing import Any

from rcp_task_acquisition.stimulus_frontend import StimulusBase
from rcp_task_acquisition.tasks.UpdrsTap.constants import BASIC_TAPS_PATHS, BASIC_TAPS_TIME


class MotorFingerTapsTask(StimulusBase):
    def __init__(self, runner) -> None:
        super().__init__(runner)
        self.hand: str = ""
        self.type: str = ""
        self.hand_used: dict[str, dict[str, str]] = {}
        self.instructions_dict = BASIC_TAPS_PATHS

    def exec_trial(self) -> None:
        runner = self._runner
        self.hand_used[f"trial_{runner.trial_number}"] = {"hand": self.hand, "speed": self.type}
        self._window.top_left_square.show()
        self._runner.sleep_check_task_end(BASIC_TAPS_TIME)

    def set_state(self, state: dict[str, Any]) -> None:
        self.hand = state["hand"]
        self.type = state["speed"]

    def get_results(self) -> dict[str, Any]:
        data = {
            "time_per_trial": BASIC_TAPS_TIME,
            "number_of_trials": self._runner.trial_number,
            "hand_used": self.hand_used,
        }
        return data


StimulusTask = MotorFingerTapsTask
