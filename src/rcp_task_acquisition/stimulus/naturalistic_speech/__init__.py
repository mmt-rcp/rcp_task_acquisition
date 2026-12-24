from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image

import pyqtgraph as pg
from PySide6 import QtCore
from PySide6.QtCore import QRectF

from rcp_task_acquisition.stimulus_frontend import StimulusBase, StimulusRunner
from rcp_task_acquisition.tasks.NaturalisticSpeech.constants import NON_IMAGE_TASKS


class StimulusTask(StimulusBase):
    def __init__(self, runner: StimulusRunner) -> None:
        super().__init__(runner)
        self.photo: Path = Path()
        self.photo_dict: dict[str, Any] = {}
        self.show_image: bool = False

    def get_results(self) -> dict[str, Any]:
        return self.photo_dict

    def set_state(self, state: dict[str, Any]) -> None:
        self.photo = state["photo"]
        self.show_image = state["show_image"]
        self.log.debug("photo: %r, show: %s", self.photo, self.show_image)

    def exec_trial(self) -> None:
        logger = self.log
        runner = self._runner

        photo = self.photo
        if self.show_image:
            if not photo:
                logger.warning("No Photo is selected")
                return

            logger.debug("photo=%s", self.photo)

            plot = self._window.plot

            with Image.open(self.photo) as img:
                width, height = img.size
                logger.debug("Width: %s, Height: %s", width, height)
                img = img.convert("RGBA")
                img = np.flipud(img)

                def f(img=img):
                    item = self._img_item = pg.ImageItem(axisOrder="row-major", levels=(0, 255))
                    item.setZValue(-10)
                    # h, w = img.shape[:2]
                    # item.setRect(QRectF(x_min, y_min, x_max - x_min, y_max - y_min))
                    plot.addItem(item)
                    # item.setRect(QRectF(-w / 2.0, -h / 2.0, w, h))
                    # plot.autoRange()
                    self._set_image(img)
                    logger.debug("added item %s", item)
                    plot.getViewBox().sigRangeChanged.connect(self._update_image_rect)
        else:

            def f(img=None):
                pass

        self.photo_dict[f"trial_{runner.trial_number}"] = self.photo

        # switch the photodiode patch to be "On" while the photo is being shown
        runner.put_to_ui(f)
        runner.put_to_ui(runner.window.top_left_square.show)

        while not runner.is_task_end_requested():
            runner.sleep_check_task_end(1)
        runner.put_to_ui(lambda: plot.getViewBox().sigRangeChanged.connect(self._update_image_rect))

    def _set_image(self, img_array: np.ndarray, scale_fraction: float = 1):
        """Sets the image and locks its intrinsic aspect ratio."""
        h, w = img_array.shape[:2]
        self._img_aspect = w / float(h)
        self._scale_fraction = scale_fraction

        # Flip vertically if Y-axis increases upwards (standard plot orientation)
        # if not self._window.plot.getViewBox().yInverted():
        #     img_array = np.flipud(img_array)

        self._img_item.setImage(img_array)
        self._update_image_rect()

    def _update_image_rect(self):
        """Centers the image in the current view while preserving pixel aspect ratio."""
        if self._img_aspect is None:
            return

        plot = self._window.plot
        vb = plot.getViewBox()
        (xmin, xmax), (ymin, ymax) = vb.viewRange()
        data_w = xmax - xmin
        data_h = ymax - ymin

        # Get actual screen pixel dimensions of the ViewBox
        pixel_rect = vb.sceneBoundingRect()
        px_w = pixel_rect.width()
        px_h = pixel_rect.height()

        if px_w <= 0 or px_h <= 0 or data_w <= 0 or data_h <= 0:
            return

        # Calculate how many screen pixels correspond to 1 data unit on X and Y
        px_per_data_x = px_w / data_w
        px_per_data_y = px_h / data_h

        # Target bounding box in screen pixels (fit inside available viewport)
        max_px_w = px_w * self._scale_fraction
        max_px_h = px_h * self._scale_fraction

        if max_px_w / max_px_h > self._img_aspect:
            # Viewport is wider than image: constrain by height
            target_px_h = max_px_h
            target_px_w = target_px_h * self._img_aspect
        else:
            # Viewport is taller than image: constrain by width
            target_px_w = max_px_w
            target_px_h = target_px_w / self._img_aspect

        # Convert target screen pixel size back into data coordinates
        target_data_w = target_px_w / px_per_data_x
        target_data_h = target_px_h / px_per_data_y

        # Center inside the visible data range
        cx = (xmin + xmax) / 2.0
        cy = (ymin + ymax) / 2.0

        rect = QtCore.QRectF(
            cx - target_data_w / 2.0,
            cy - target_data_h / 2.0,
            target_data_w,
            target_data_h,
        )
        self._img_item.setRect(rect)
