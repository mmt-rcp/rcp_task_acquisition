import dataclasses

from rcp_task_acquisition.tasks.definitions import TaskTrialClassConfig, no_task_config
from rcp_task_acquisition.utils.config import CamerasDictConfig, HardwareDictConfig


@dataclasses.dataclass(kw_only=True)
class RcpTaskContext:
    """Task run context"""

    task_code: str = ""
    session: int = 0
    trial: int = 0
    cameras: CamerasDictConfig = dataclasses.field(default_factory=CamerasDictConfig)
    hardware: HardwareDictConfig = dataclasses.field(default_factory=HardwareDictConfig)
    task_class_config: TaskTrialClassConfig = dataclasses.field(
        default_factory=lambda: no_task_config
    )


_registered_stimuli_classes: list[type["StimulusBaseNew"]] = []


class StimulusBaseNew:
    def __init_subclass__(cls) -> None:
        super().__init_subclass__()
        _registered_stimuli_classes.append(cls)

    def __init__(
        self,
        # display: Window,  # this is the patient monitor window
        # frame: SharedInt,
        # timer: SharedInt,
        # video_lock: SharedEvent,
        # *,
        # video_status: SharedInt,
        # rcp_context: RcpRunContext,
        # check_commands: CheckCommandsHandler,
    ):
        pass
