import dataclasses

from rcp_task_acquisition.utils.config import CamerasDictConfig, HardwareDictConfig


@dataclasses.dataclass(kw_only=True)
class RcpTaskContext:
    task_code: str = ""
    session: int = 0
    trial: int = 0
    cameras: CamerasDictConfig = dataclasses.field(default_factory=CamerasDictConfig)
    hardware: HardwareDictConfig = dataclasses.field(default_factory=HardwareDictConfig)
