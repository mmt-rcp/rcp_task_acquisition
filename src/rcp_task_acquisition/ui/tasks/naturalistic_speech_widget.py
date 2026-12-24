from typing import Any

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

    def on_1s_timer(self):
        super().on_1s_timer()
        mins = self._trial_elapsed_seconds // 60
        secs = self._trial_elapsed_seconds % 60
        self.trial_ui.timer_label.setText(f"Time: {mins} mins, {secs} secs")

    def on_trial_started(self) -> None:
        super().on_trial_started()
        task_ctx = self._core.task_run_ctx
        trial_ui = self.trial_ui
        trial_ui.trial_num_label.setText(f"Trial #{task_ctx.trial_nbr}")
        trial_ui.timer_label.setText("Time: 0 mins, 0 secs")


Widget = NaturalisticSpeechWidget
