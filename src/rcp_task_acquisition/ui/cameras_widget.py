import numpy as np
from PySide6.QtCore import QRectF, QSize, Qt
from PySide6.QtGui import QColor, QFont, QImage, QPainter, QPen, QResizeEvent
from PySide6.QtWidgets import QFrame, QHBoxLayout, QSizePolicy, QWidget

from rcp_task_acquisition.models.Crop import Crop
from rcp_task_acquisition.ui.helpers import center_window_on_patient_screen
from rcp_task_acquisition.utils.camera_settings import CamSettings
from rcp_task_acquisition.utils.logger import get_logger

logger = get_logger(__name__)


class _SingleCameraPane(QWidget):
    """Lightweight native Qt renderer for a single camera feed + label + crop overlay."""

    def __init__(self, label: str, parent: QWidget | None = None):
        super().__init__(parent)
        self.label = label
        self._qimage: QImage | None = None
        self._frame_ref: np.ndarray | None = None
        self.crop_rect_norm: tuple[float, float, float, float] | None = None
        self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent, True)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

    def sizeHint(self) -> QSize:
        return QSize(320, 240)

    def minimumSizeHint(self) -> QSize:
        return QSize(80, 60)

    def set_frame(self, frame: np.ndarray | None) -> None:
        if frame is None:
            self._qimage = None
            self._frame_ref = None
            self.update()
            return

        if not frame.flags["C_CONTIGUOUS"] or frame.dtype != np.uint8:
            frame = np.ascontiguousarray(frame, dtype=np.uint8)
        self._frame_ref = frame

        h, w = frame.shape[:2]
        if frame.ndim == 2:
            self._qimage = QImage(frame.data, w, h, w, QImage.Format.Format_Grayscale8)
        else:
            self._qimage = QImage(frame.data, w, h, frame.strides[0], QImage.Format.Format_RGB888)

        self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        rect = self.rect()

        if self._qimage is not None and not self._qimage.isNull():
            painter.drawImage(rect, self._qimage)
        else:
            painter.fillRect(rect, Qt.GlobalColor.black)

        if self.crop_rect_norm is not None:
            nx, ny, nw, nh = self.crop_rect_norm
            painter.setPen(QPen(QColor(255, 0, 0), 1.5))
            painter.drawRect(
                QRectF(
                    nx * rect.width(),
                    ny * rect.height(),
                    nw * rect.width(),
                    nh * rect.height(),
                )
            )

        if self.label:
            font = QFont()
            font.setPointSize(8)
            painter.setFont(font)
            fm = painter.fontMetrics()
            pad = 4
            badge_rect = QRectF(4, 4, fm.horizontalAdvance(self.label) + pad * 2, fm.height() + pad)

            painter.fillRect(badge_rect, QColor(26, 26, 26, 190))
            painter.setPen(QColor(25, 25, 25))
            painter.drawRect(badge_rect)
            painter.setPen(QColor(230, 230, 230))
            painter.drawText(badge_rect, Qt.AlignmentFlag.AlignCenter, self.label)

        painter.end()


class CamerasWidget(QFrame):
    """2-cams viewer using native Qt QPainter instead of Matplotlib."""

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.crop = Crop()
        self.cams: list[CamSettings] = []
        self.setFrameStyle(QFrame.Shape.Panel | QFrame.Shadow.Sunken)
        self.setContentsMargins(0, 0, 0, 0)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

        layout = self.content_layout = QHBoxLayout(self)
        layout.setContentsMargins(2, 2, 2, 2)
        layout.setSpacing(4)

        self.panes: list[_SingleCameraPane] = [
            _SingleCameraPane("0", self),
            _SingleCameraPane("1", self),
        ]
        for pane in self.panes:
            layout.addWidget(pane, 1)

    def sizeHint(self) -> QSize:
        return QSize(640, 240)

    def minimumSizeHint(self) -> QSize:
        return QSize(160, 80)

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        self.update()

    def set_cameras(self, cams: list[CamSettings]) -> None:
        self.cams = cams
        self.crop = Crop()
        for pane in self.panes:
            pane.set_frame(None)
            pane.crop_rect_norm = None
        for cam in cams:
            self.crop.add_crop(cam.base_config.crop)
        self.update()

    def update_selected_cams(self, cams: list[CamSettings]) -> None:
        self.cams = cams
        for idx, pane in enumerate(self.panes):
            if idx < len(cams):
                cam = cams[idx]
                pane.label = cam.name
                c = cam.base_config.crop
                fw, fh = cam.frame_dims[3], cam.frame_dims[1]
                if c is not None and fw > 0 and fh > 0:
                    pane.crop_rect_norm = (c[0] / fw, c[1] / fh, c[2] / fw, c[3] / fh)
                else:
                    pane.crop_rect_norm = None
                pane.set_frame(cam.frame)
            else:
                pane.set_frame(None)

    def update_names(self, cam_name_list: list[str]) -> None:
        for pane, name in zip(self.panes, cam_name_list):
            pane.label = name
            pane.update()

    def draw(self) -> None:
        if not self.isVisible():
            return
        for idx, pane in enumerate(self.panes):
            if idx < len(self.cams):
                pane.set_frame(self.cams[idx].frame)
            else:
                pane.update()

    def reset_sizing(self) -> None:
        self.update()

    def onClick(self, event) -> None:
        pass


class PatientCamerasView(CamerasWidget):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)

    def show(self):
        self.content_layout.activate()
        self.adjustSize()
        center_window_on_patient_screen(self)
        super().show()
