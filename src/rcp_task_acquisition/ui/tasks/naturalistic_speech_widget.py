from PySide6 import QtWidgets, QtGui

from rcp_task_acquisition.core import RcpCore
from rcp_task_acquisition.ui.task_trial_widget import TaskTrialWidget
from rcp_task_acquisition.ui.tasks.ui_naturalistic_speech import Ui_naturalistic_speech_widget

from rcp_task_acquisition.tasks.NaturalisticSpeech import constants
from rcp_task_acquisition.tasks_definitions import naturalistic_speech_task_config


class NaturalisticSpeechWidget(TaskTrialWidget[Ui_naturalistic_speech_widget]):
    ui_class = Ui_naturalistic_speech_widget

    task_config = naturalistic_speech_task_config

    def __init__(self, parent: QtWidgets.QWidget | None = None, *, core: RcpCore):
        super().__init__(parent, core=core)
        ui = self.trial_ui
        combo = ui.images_combo
        for path in constants.IMAGE_PATHS:
            combo.addItem(path.name, userData=path)
        combo.setCurrentIndex(0)
        combo.currentIndexChanged.connect(self._on_image_selected)
        self._on_image_selected()

    def _on_image_selected(self):
        ui = self.trial_ui
        img_path = ui.images_combo.currentData()
        pixmap = QtGui.QPixmap(img_path)
        ui.image_label.setPixmap(pixmap.scaled(250, 150))
        self.update()

    def on_trial_started(self):
        super().on_trial_started()
        print("boo")


Widget = NaturalisticSpeechWidget
