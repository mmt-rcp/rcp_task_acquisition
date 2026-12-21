import matplotlib as mpl
import matplotlib.axes
import matplotlib.image
import matplotlib.text
import matplotlib.backend_bases
import numpy as np
from PySide6 import QtWidgets
from PySide6.QtCore import Qt

from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg as FigureCanvas
from matplotlib.figure import Figure

from PySide6.QtGui import QResizeEvent
from PySide6.QtWidgets import QFrame, QVBoxLayout, QWidget

from rcp_task_acquisition.cameras_frontend import CamerasFrontend
from rcp_task_acquisition.models.Crop import Crop
from rcp_task_acquisition.panels.patient_cams_view import CamerasView
from rcp_task_acquisition.ui.helpers import center_window, center_window_on_patient_screen
from rcp_task_acquisition.utils.camera_settings import CamSettings
from rcp_task_acquisition.utils.logger import get_logger

logger = get_logger(__name__)


class CamerasWidget(QFrame):
    """2-cams viewer"""

    def __init__(self, parent: QWidget | None = None):
        self.axes: list[matplotlib.axes.Axes] = []
        self.texts: list[matplotlib.text.Text] = []
        self.frames: list[matplotlib.image.AxesImage] = []
        self.crop = Crop()
        super().__init__(parent)
        # equivalent of wx.SUNKEN_BORDER
        self.setFrameStyle(QFrame.Shape.Panel | QFrame.Shadow.Sunken)

        self.figure = Figure()
        self.canvas = FigureCanvas(self.figure)
        self.canvas.setParent(self)
        # figure.patch facecolor is "none" (see updateImage), so let the
        # widget background show through as well
        self.canvas.setStyleSheet("background-color: transparent;")

        # equivalent of sizer.Add(canvas, 1, wx.GROW)
        self.layout_ = QVBoxLayout(self)
        self.layout_.setContentsMargins(0, 0, 0, 0)
        self.layout_.addWidget(self.canvas, 1)
        self.setContentsMargins(0, 0, 0, 0)
        """
        Switching to a toggle method so there will always be only 2 cameras at a time
        """
        column_count = 2
        row_pos = 0.005
        row_inc = 0.5
        # self.figure.clear()
        self.figure.patch.set_facecolor("none")
        props = {
            "boxstyle": "square",
            "facecolor": (0.8, 0.8, 0.8),
            "edgecolor": (0.1, 0.1, 0.1),
            "alpha": 0.75,
        }
        for idx in range(column_count):
            axis = self.figure.add_subplot(1, column_count, idx + 1, frameon=True)
            self.axes.append(axis)
            axis.set_position((row_pos, 0.005, 0.49, 0.99))
            row_pos += row_inc
            axis.xaxis.set_visible(False)
            axis.yaxis.set_visible(False)
            self.texts.append(
                axis.text(
                    0.01,  # 5,
                    0.98,  # 5,
                    str(idx),
                    fontsize=8,
                    color=(0.9, 0.9, 0.9),
                    verticalalignment="top",
                    transform=axis.transAxes,
                    bbox=props,
                )
            )
        self.update()
        # self._redraw()

    # ------------------------------------------------------------------
    # Qt events (replace EVT_PAINT / EVT_SIZE bindings)
    # ------------------------------------------------------------------
    def resizeEvent(self, event: QResizeEvent) -> None:
        # The layout resizes the canvas, and the canvas redraws itself;
        # we only need to make sure a redraw is scheduled.
        super().resizeEvent(event)
        self.draw()

    # ------------------------------------------------------------------
    # Drawing helpers
    # ------------------------------------------------------------------
    def _redraw(self) -> None:
        """Replacement for on_paint: draw only when both axes exist."""
        if len(self.axes) < 2:
            logger.debug("axes<2: %s", self.axes)
            return
        try:
            self.canvas.draw_idle()
        except AttributeError as err:
            logger.debug("redraw: skipping %s", err)

    def set_cameras(self, cams: list[CamSettings]) -> None:
        for prev in self.frames:
            prev.remove()
        self.frames.clear()
        self.crop = Crop()
        for cam in cams:
            self.crop.add_crop(cam.base_config.crop)
        self._redraw()

    def update_selected_cams(self, cams: list[CamSettings]) -> None:
        for frame in self.frames:
            frame.remove()
        frames = []
        for rec in self.crop.croprec:
            rec.remove()
        self.crop.croprec.clear()
        for idx, (cam, axis) in enumerate(zip(cams, self.axes)):
            black_frame = np.zeros(shape=[cam.frame_dims[1], cam.frame_dims[3], 3])
            im = axis.imshow(black_frame, aspect="auto")
            im.set_clim(0, 255)
            im.set_data(cam.frame)
            frames.append(im)
            self.crop.update_crop(idx, axis, cam.frame_dims)
            logger.debug("%s: configured view with shape %s", cam.name, cam.frame.shape)
        self.frames = frames
        self.update_names([cam.name for cam in cams])
        self.canvas.update()
        self.draw()
        self.update()

    def update_names(self, cam_name_list: list[str]) -> None:
        for index, (cam_name, axis) in enumerate(zip(cam_name_list, self.axes)):
            self.texts[index].remove()
            props = {
                "boxstyle": "square",
                "facecolor": (0.1, 0.1, 0.1),
                "edgecolor": (0.1, 0.1, 0.1),
                "alpha": 0.75,
            }
            self.texts[index] = axis.text(
                0.01,  # 5,
                0.98,  # 5,
                cam_name,
                fontsize=8,
                color=(0.9, 0.9, 0.9),
                verticalalignment="top",
                transform=axis.transAxes,
                bbox=props,
            )
        self._redraw()

    def draw(self) -> None:
        # wx's Refresh() + Update() collapse into a single scheduled redraw
        self._redraw()

    def reset_sizing(self) -> None:
        logger.debug("reset_resizing called")
        # wx's ClearBackground() has no direct Qt equivalent; repainting the
        # canvas widget fills its background again.
        self.canvas.update()
        self._redraw()

    def onClick(self, event: mpl.backend_bases.Event) -> None:
        pass
        # TODO
        # if self._crop_enabled:
        #     cameras = self._rcp_context.user_config.cameras
        #     event = typing.cast(mpl.backend_bases.LocationEvent, event)
        #     self.cam_crop.adjust_crop(
        #         event, self.image_panel.axes, [cam_item.value for cam_item in cameras], cameras
        #     )
        #     self.cam_crop.drawROI(self.image_panel.axes)
        #     self.image_panel.draw()


class PatientCamerasView(CamerasWidget):
    def show(self):
        center_window_on_patient_screen(self)
        super().show()
