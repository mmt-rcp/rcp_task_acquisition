from PySide6 import QtWidgets

from .ui_video_control import Ui_VideoControlForm


class VideoControlWidget(QtWidgets.QWidget):
    def __init__(self) -> None:
        super().__init__()
        ui = self.ui = Ui_VideoControlForm()
        ui.setupUi(self)
