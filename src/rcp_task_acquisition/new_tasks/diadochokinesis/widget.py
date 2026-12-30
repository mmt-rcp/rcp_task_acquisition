import time
from pathlib import Path
from typing import Any

import numpy as np
from PySide6 import QtWidgets

from rcp_task_acquisition.tasks_definitions import diadochokinesis_task_config
from rcp_task_acquisition.ui.task_trial_widget import TaskTrialWidget

from .ui_form import Ui_DiadochokinesisForm
from ...core import RcpCore
from ...core_definitions import CoreState
from ...tasks.Diadochokinesis.constants import (
    DDK_TRIALS_PER_SYLLABLE,
    DDK_TRIALS,
    DDK_PATHS,
    DDK_TRIAL_TIME,
)
from ...ui.helpers import signals_blocked
from ...utils.logger import get_logger


logger = get_logger(__name__)


class DiadochokinesisWidget(TaskTrialWidget[Ui_DiadochokinesisForm]):
    ui_class = Ui_DiadochokinesisForm

    task_config = diadochokinesis_task_config

    param_list = np.repeat(np.array(DDK_TRIALS), DDK_TRIALS_PER_SYLLABLE).tolist()

    has_videos = True
    videos_instructions_names = [
        None,
        None,
    ]

    def __init__(self, parent: QtWidgets.QWidget | None = None, *, core: RcpCore):
        self.trial_number_ = 1
        self.syllable_count = 0
        self.syllable: str = self.param_list[0]
        self.trials: dict[str, str] = {
            "trial_0": self.syllable,
        }
        super().__init__(parent, core=core)

    def setup_ui(self) -> None:
        ui = self.trial_ui
        ui.next_trial_button.clicked.connect(self._handle_next_trial)

    def _handle_next_trial(self):
        # self._core.set_next_trial()
        ctx = self._core.task_run_ctx
        logger.verbose(
            "next_trial: trial_number=%s trial_number_=%s", ctx.trial_nbr, self.trial_number_
        )
        ui = self.trial_ui
        if self.trial_number_ < len(self.param_list):
            self.syllable = self.param_list[self.trial_number_]
            ui.syllable_label.setText(f"Syllable: {self.syllable}")
            self.ui.begin_stop_trial_button.setText("Begin Trial")
            self.trials[f"trial_{self.trial_number_}"] = self.syllable
            self.trial_number_ += 1
            ui.trial_num_label.setText(f"Trial # {self.trial_number_}")
            self.refresh_video_control_names()
        else:
            ui.syllable_label.setText("Task Finished! Press 'End Task' to save data.")
            ui.task_timer_label.setText("")
            ui.trial_num_label.setText("")
            self.ui.begin_stop_trial_button.setEnabled(False)
            ui.next_trial_button.setEnabled(False)

    def get_state(self) -> dict[str, Any]:
        return dict(
            syllable=self.syllable,
        )

    def on_trial_started(self) -> None:
        super().on_trial_started()
        self.trial_ui.trial_num_label.setText(f"Trial # {self.trial_number_}")

    def on_trial_stopped(self) -> None:
        super().on_trial_stopped()
        ui = self.ui
        with signals_blocked(ui.begin_stop_trial_button) as elem:
            elem.setText("Repeat Trial")
        self._task_elapsed_seconds = -1
        trial_ui = self.trial_ui
        trial_ui.task_timer_label.setText("Time: 0 secs")
        trial_ui.syllable_label.setText(f"Syllable: {self.syllable}")
        trial_ui.trial_num_label.setText(f"Trial # {self.trial_number_}")

    def on_task_started(self) -> None:
        super().on_task_started()
        self.trial_ui.syllable_label.setText(f"Syllable: {self.syllable}")

    def get_task_timer_label_duration(self) -> float:
        if self._core.state == CoreState.TASK_TRIAL_RUNNING:
            r = DDK_TRIAL_TIME - int(
                time.perf_counter() - self._core.task_run_ctx.trial_start_perf_c
            )
            return r if r >= 0 else 0
        return self._task_elapsed_seconds

    def get_video_control_name(self, index: int) -> str:
        if index == 0:
            return "Instructions Overview"
        return f"Syllable ({self.syllable}) Instructions"

    def get_video_path(self, index: int) -> Path:
        task_ctx = self._core.task_run_ctx
        if index == 0:
            # return Path("/home/rcp/Videos/simplescreenrecorder-2026-12-21_12.00.50.mkv")
            return Path(DDK_PATHS["introduction"])
        key_end = "_1" if task_ctx.step_nbr % 3 == 1 else ""
        value = f"{self.syllable}{key_end}"
        return Path(DDK_PATHS[value])

    def on_video_playing(self, path: Path, *, index: int = 0) -> None:
        super().on_video_playing(path, index=index)
        self.trial_ui.next_trial_button.setEnabled(False)

    def on_video_stopped(self, index: int) -> None:
        super().on_video_stopped(index)
        self.trial_ui.next_trial_button.setEnabled(not self._core.hardware_test_running)


Widget = DiadochokinesisWidget
