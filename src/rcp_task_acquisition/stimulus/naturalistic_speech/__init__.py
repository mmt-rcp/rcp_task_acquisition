from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image

import pyqtgraph as pg
from PySide6.QtCore import QRectF

from rcp_task_acquisition.shared import RcpSharedState
from rcp_task_acquisition.stimulus_frontend import StimulusBase, StimulusRunner
from rcp_task_acquisition.tasks.NaturalisticSpeech.constants import NON_IMAGE_TASKS, IMG_DIR


class StimulusTask(StimulusBase):
    def __init__(self, runner: StimulusRunner) -> None:
        super().__init__(runner)
        self.photo: Path = Path()
        self.photo_dict: dict[str, Any] = {}
        self.show_image: bool = False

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
                img = np.flipud(img.convert("RGBA"))  # , dtype=np.uint8)

                def f(img=img):
                    (x_min, x_max), (y_min, y_max) = plot.viewRange()
                    item = pg.ImageItem(img, axisOrder="row-major", levels=(0, 255))
                    item.setZValue(-10)
                    item.setRect(QRectF(x_min, y_min, x_max - x_min, y_max - y_min))
                    plot.addItem(item)
                    logger.debug("added item %s", item)
                    # self._window.view_box.autoRange()

        else:

            def f():
                pass

        self.photo_dict[f"trial_{runner.trial_number}"] = self.photo

        # switch the photodiode patch to be "On" while the photo is being shown
        runner.put_to_ui(f)
        runner.window.top_left_square.show()

        while not runner.is_task_end_requested():
            runner.sleep_check_task_end(1)
        # self._runner.put_to_ui()

    def set_state(self, state: dict[str, Any]) -> None:
        photo = state["photo"]
        self.log.debug("photo: %s, nonimage_tasks: %s", photo, NON_IMAGE_TASKS)
        if photo in NON_IMAGE_TASKS:
            self.photo = photo
            self.show_image = False
        else:
            self.photo = photo
            self.show_image = True
