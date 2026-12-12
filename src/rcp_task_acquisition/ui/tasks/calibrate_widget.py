from PySide6 import QtWidgets, QtGui

from rcp_task_acquisition.tasks.definitions import TaskTrialClassConfig
from rcp_task_acquisition.ui.task_trial_widget import TaskTrialWidget
from rcp_task_acquisition.ui.tasks.ui_void import Ui_VoidWidget


class CalibrateWidget(TaskTrialWidget[Ui_VoidWidget]):
    ui_class = Ui_VoidWidget


class CalibrateFaceWidget(CalibrateWidget):
    task_config = TaskTrialClassConfig("calibrate_face", "Calibrate Face", "calibrate_face")


class CalibrateTopWidget(CalibrateWidget):
    task_config = TaskTrialClassConfig("calibrate_top", "Calibrate Top", "calibrate_top")


class CalibrateTripodWidget(CalibrateWidget):
    task_config = TaskTrialClassConfig("calibrate_tripod", "Calibrate Tripod", "calibrate_tripod")
