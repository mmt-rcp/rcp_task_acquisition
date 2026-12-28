from pathlib import Path
from typing import Any

from rcp_task_acquisition.stimulus_frontend import StimulusBase


class NBackTask(StimulusBase):
    def __init__(self, runner):
        super().__init__(runner)
        self.is_real = False
        self.type = 0

    def exec_trial(self) -> None:
        runner = self._runner
        # runner.put_to_ui(
        #     lambda: self._window.play_video(
        #         Path("/home/rcp/Videos/simplescreenrecorder-2026-12-21_12.00.50.mkv")
        #     )
        # )
        while not runner.is_task_end_requested():
            runner.sleep_check_task_end(1)
            # TODO

    def set_state(self, state: dict[str, Any]) -> None:
        self.is_real = state["real"]
        self.type = state["type"]

    def get_results(self) -> dict[str, Any]:
        data: dict[str, Any] = {}
        return data


StimulusTask = NBackTask
