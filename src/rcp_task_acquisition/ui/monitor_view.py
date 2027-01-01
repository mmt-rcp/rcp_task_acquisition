import sys

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from rcp_task_acquisition.ui.helpers import get_patient_screen
from rcp_task_acquisition.utils.logger import get_logger


logger = get_logger(__name__)


class MonitorView(QFrame):
    def __init__(
        self,
        parent=None,
    ):
        super().__init__(parent)
        self._pixmap = QPixmap()

        self.setFrameShape(QFrame.Shape.StyledPanel)
        self.setFrameShadow(QFrame.Shadow.Sunken)

        label = QLabel(self)
        label.setText("Patient Monitor")
        label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._screenshot_content = QLabel(alignment=Qt.AlignmentFlag.AlignCenter)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(label)
        layout.addWidget(self._screenshot_content, 1)

        self._timer = QTimer(self)
        self._timer.timeout.connect(self.refresh)

        self.refresh()

    def refresh(self):
        """Captures a fresh screenshot from the configured screen and updates the display."""
        screen = get_patient_screen()
        self._pixmap = screen.grabWindow(0)
        self._update_scaled_pixmap()

    def start_auto_refresh(self, interval_ms: int):
        self._timer.start(interval_ms)

    def stop_auto_refresh(self):
        self._timer.stop()

    def pixmap(self) -> QPixmap:
        """Returns the full-resolution captured screenshot."""
        return self._pixmap

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._update_scaled_pixmap()

    def _update_scaled_pixmap(self):
        if self._pixmap.isNull():
            return
        scaled = self._pixmap.scaled(
            self.contentsRect().size(),
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        self._screenshot_content.setPixmap(scaled)


def main():

    app = QApplication(sys.argv)

    window = QWidget()
    window.resize(800, 500)
    layout = QVBoxLayout(window)

    # Pass auto_refresh_ms=500 for continuous capture, or omit for manual refresh
    frame = MonitorView(window)
    frame.start_auto_refresh(50)
    refresh_btn = QPushButton("Refresh Screenshot")
    refresh_btn.clicked.connect(frame.refresh)

    layout.addWidget(frame)
    layout.addWidget(refresh_btn)

    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
