# NB: using for now on purposed imports in this __init__.py
# given that registers the tasks in/with TaskTrialClassConfig.

from . import calibrate, all_hardware
from ..tasks.definitions import TaskTrialClassConfig


__all__ = [
    "calibrate",
    "all_hardware",
    "naturalistic_speech_task_config",
    "diadochokinesis_task_config",
    "motor_task_finger_taps_task_config",
    "nback_task_config",
    "reach_grasp_task_config",
]


#

skeleton_task_config = TaskTrialClassConfig("skeleton", "Skeleton", "skeleton")


naturalistic_speech_task_config = TaskTrialClassConfig(
    "naturalistic_speech",
    "Naturalistic Speech",
    "naturalisticspeech",
)


diadochokinesis_task_config = TaskTrialClassConfig("diadochokinesis", "Diadochokinesis", "ddk")


motor_task_finger_taps_task_config = TaskTrialClassConfig(
    "motor_task_finger_taps",
    "Motor Task Finger Taps",
    "fingertapmotor",
)


nback_task_config = TaskTrialClassConfig("n_back", "Nback", "n_back")


reach_grasp_task_config = TaskTrialClassConfig("reach_grasp", "Reach Grasp", "reachgrasp")
