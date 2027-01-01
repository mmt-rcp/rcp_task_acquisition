import time
from typing import Any

from rcp_task_acquisition.stimulus_frontend import StimulusBase, StimulusRunner


class SkeletonTask(StimulusBase):
    def __init__(self, runner: StimulusRunner) -> None:
        super().__init__(runner)

    def set_state(self, state: dict[str, Any]) -> None: ...

    def get_results(self) -> dict[str, Any]:
        return {}

    def exec_trial(self) -> None:
        raise NotImplementedError


StimulusTask = SkeletonTask
