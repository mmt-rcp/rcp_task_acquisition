import dataclasses
import datetime
from pathlib import Path

import math

from rcp_task_acquisition.models.participant import Participant
from rcp_task_acquisition.tasks.definitions import TaskTrialClassConfig, no_task_config
from rcp_task_acquisition.utils.config import CamerasDictConfig, HardwareDictConfig


@dataclasses.dataclass(kw_only=True)
class RcpTaskContext:
    """Task run context"""

    patient: Participant
    task_code: str = ""
    notes: str = ""

    sessions_cnt: int = 0
    session_nbr: int = -1

    trials_cnt: int = 0
    trial_nbr: int = 1
    step_nbr: int = 1

    start_time: datetime.datetime = datetime.datetime.fromtimestamp(0)
    end_time: datetime.datetime = datetime.datetime.fromtimestamp(0)

    task_start_perf_c: float = math.nan
    task_stop_perf_c: float = math.nan

    trial_start_perf_c: float = math.nan
    trial_stop_perf_c: float = math.nan

    cameras: CamerasDictConfig = dataclasses.field(default_factory=CamerasDictConfig)
    hardware: HardwareDictConfig = dataclasses.field(default_factory=HardwareDictConfig)
    class_config: TaskTrialClassConfig = dataclasses.field(default_factory=lambda: no_task_config)

    date_string: str = ""
    base_dir: Path = Path()
    sess_dir: Path = Path()
    path_base: str = ""
    metapath: Path = Path()

    def is_calibration(self) -> bool:
        return self.task_code.startswith("calibrate_")

    def has_sessions(self) -> bool:
        return self.trials_cnt > 0
