from PySide6 import QtWidgets, QtGui

from rcp_task_acquisition.tasks.definitions import TaskTrialClassConfig
from rcp_task_acquisition.ui.task_trial_widget import TaskTrialWidget
from rcp_task_acquisition.ui.tasks.ui_void import Ui_VoidWidget

from rcp_task_acquisition.tasks_definitions import calibrate


class CalibrateWidget(TaskTrialWidget[Ui_VoidWidget]):
    ui_class = Ui_VoidWidget


class CalibrateFaceWidget(CalibrateWidget):
    task_config = calibrate.calibrate_face_task_config


class CalibrateTopWidget(CalibrateWidget):
    task_config = calibrate.calibrate_top_task_config


class CalibrateTripodWidget(CalibrateWidget):
    task_config = calibrate.calibrate_tripod_task_config
