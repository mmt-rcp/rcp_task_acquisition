import dataclasses


registered: dict[str, "TaskTrialClassConfig"] = {}


@dataclasses.dataclass
class TaskTrialClassConfig:
    code: str  # current internal code name still used also hard-coded at few places
    name: str  # human displayable name
    path_part: str  # path name part for use in output data

    def __post_init__(self):
        prev = registered.setdefault(self.code, self)
        if prev is not self:
            raise RuntimeError(f"{self.code} is already registered for {prev} ; current={self}")

    @classmethod
    def get_task_trial_config(cls, code: str) -> "TaskTrialClassConfig | None":
        return registered.get(code)

    def is_calibration(self) -> bool:
        return self.code.startswith("calibrate")


no_task_config = TaskTrialClassConfig("code", "Task", "path")
