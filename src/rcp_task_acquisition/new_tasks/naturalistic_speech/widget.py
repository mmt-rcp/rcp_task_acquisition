from typing import Any

from PySide6 import QtGui

from rcp_task_acquisition.ui.task_trial_widget import TaskTrialWidget

from rcp_task_acquisition.tasks.NaturalisticSpeech import constants
from rcp_task_acquisition.tasks_definitions import naturalistic_speech_task_config

from .ui_form import Ui_NaturalisticSpeechForm


class NaturalisticSpeechWidget(TaskTrialWidget[Ui_NaturalisticSpeechForm]):
    ui_class = Ui_NaturalisticSpeechForm

    task_config = naturalistic_speech_task_config

    def setup_ui(self) -> None:
        ui = self.trial_ui
        combo = ui.images_combo
        for path in constants.IMAGE_PATHS:
            combo.addItem(path.name, userData=(True, path.as_posix()))
        #
        for non_img in constants.NON_IMAGE_TASKS:
            combo.addItem(non_img, userData=(False, non_img))
        combo.setCurrentIndex(0)
        combo.currentIndexChanged.connect(self._on_image_selected)
        self._on_image_selected()

    def _on_image_selected(self):
        ui = self.trial_ui
        is_img, img_path = ui.images_combo.currentData()
        if is_img:
            pixmap = QtGui.QPixmap(img_path)
        else:
            pixmap = QtGui.QPixmap(100, 100)
            pixmap.fill(QtGui.Qt.GlobalColor.black)
        ui.image_label.setPixmap(pixmap.scaled(250, 150))
        self.update()

    def get_state(self) -> dict[str, Any]:
        is_img, photo = self.trial_ui.images_combo.currentData()
        return {
            "show_image": is_img,
            "photo": photo,
        }


Widget = NaturalisticSpeechWidget
