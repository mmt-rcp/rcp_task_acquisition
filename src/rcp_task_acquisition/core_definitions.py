import enum


class CoreState(str, enum.Enum):
    IDLE = "idle"  # in launch window
    TASK_LAUNCHED = "task_launched"  # in task master window
    TASK_RUNNING = "task_running"  # task started
    TASK_TRIAL_RUNNING = "task_trial_running"  # trial started/running
    EXIT = "exit"


class StopTrialSource(str, enum.Enum):
    OPERATOR = "operator"
    STIMULUS = "stimulus"
