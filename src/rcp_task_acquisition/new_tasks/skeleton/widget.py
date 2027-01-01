import time
from pathlib import Path
from typing import Any

import numpy as np
from PySide6 import QtWidgets

from rcp_task_acquisition.ui.task_trial_widget import TaskTrialWidget
from ...core import RcpCore
from ...tasks_definitions import skeleton_task_config

from ...ui.helpers import signals_blocked
from ...utils.logger import get_logger

from .ui_form import Ui_SkeletonForm

logger = get_logger(__name__)


class SkeletonWidget(TaskTrialWidget[Ui_SkeletonForm]):
    ui_class = Ui_SkeletonForm

    task_config = skeleton_task_config

    has_videos = False
    videos_instructions_names = []

    def __init__(self, parent: QtWidgets.QWidget | None = None, *, core: RcpCore):
        super().__init__(parent, core=core)

    def setup_ui(self) -> None:
        ui = self.trial_ui

    def get_state(self) -> dict[str, Any]:
        return {}

    def on_trial_started(self) -> None:
        super().on_trial_started()

    def on_trial_stopped(self) -> None:
        super().on_trial_stopped()
        ui = self.ui

    def on_task_started(self) -> None:
        super().on_task_started()


Widget = SkeletonWidget
