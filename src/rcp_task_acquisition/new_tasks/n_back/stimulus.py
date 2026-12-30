from __future__ import annotations

import copy
import os
from typing import Any, Callable

import pandas as pd
import pyqtgraph as pg

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QFont, QImage, QTextOption
from PySide6.QtWidgets import QApplication

import numpy as np

import rcp_task_acquisition.tasks.NBack.configs as cfg
from rcp_task_acquisition.stimulus_frontend import StimulusBase, StimulusRunner
from rcp_task_acquisition.tasks.NBack import (
    pull_stimuli_1back,
    pull_stimuli_2back,
    PARAMS,
    IMAGES_DIR,
)
from rcp_task_acquisition.utils.enums import Answer
from rcp_task_acquisition.utils.typing import TaskMetaData


"""
Select a sequence of stimuli file paths for presentation.

Rules:
- Stimuli live in ./resources/stimuli/ as attneave_1.png ... attneave_10.png.
- All public builders return List[Path] with length == trial_num, elements are absolute Paths.
- 1-back (pull_stimuli_1back):
    - Generates deterministic sequences with exactly 6 targets per block.
    - Ensures no more than 3 consecutive repetitions of the same stimulus.
    - Expected trials per block: 21 (14 non-targets + 6 targets + 1 for n-level).
- 2-back (pull_stimuli_2back):
    - Generates deterministic sequences with exactly 6 targets per block.
    - Ensures no more than 3 consecutive repetitions of the same stimulus.
    - Expected trials per block: 22 (14 non-targets + 6 targets + 2 for n-level).
- Logging: INFO when (re)setting targets; DEBUG for each trial's decision and chosen file name.
"""


# Parameters
# basedir = "/home/rcp/task-acquisition/tasks"
# nReps = 3 # Number of reps to do of all stimuli
# randomSeed = 0 # Random seed
# nBackDegree = 1 # What is the N in N-Back?
# ISITime = 2.5 # How long is ISI
# stimTime = 0.5 # time stimulus is on in seconds
# postStimBuffer = 0.1 # Time within stimulus to ignore keypresses


class NBackTask(StimulusBase):
    def __init__(
        self,
        runner: StimulusRunner,  # StimulusRunner
    ) -> None:
        super().__init__(runner)
        self._items: list[pg.TextItem | pg.ImageItem] = []  # graphics items owned by this task
        self.trial = 0
        self.is_real: bool = False
        self.type: int = -1
        self.button_press = False
        self.instructions: dict[str, str] = {}
        # letter -> (x, y) offset in pixels, taken from the PsychoPy version
        positions = {
            "D": (-100, 0),
            "F": (-50, 0),
            "H": (-100, 0),
            "J": (0, 150),
            "K": (-50, 0),
            "L": (-50, 0),
            "M": (-200, 0),
            "S": (-50, 0),
            "T": (-100, 0),
            "V": (-100, 0),
        }
        self.letter_positions = positions
        self.letters: dict[str, pg.TextItem] = {}
        self._params: dict[str, Any] = copy.deepcopy(PARAMS)
        self.button = runner.shared.button_pressed

    # ---- drawing helpers ------------------------------------------------
    def _add(self, item: pg.TextItem | pg.ImageItem):
        item.setVisible(False)
        self._window.plot.addItem(item, ignoreBounds=True)
        self._items.append(item)
        return item

    def _text(self, text, height=50, pos=(0, 0), wrap_width=None) -> pg.TextItem:
        item = pg.TextItem(color="w", anchor=(0.5, 0.5))
        font = QFont("Arial")
        font.setPixelSize(height)
        item.setFont(font)
        item.setText(text)
        if wrap_width:
            item.setTextWidth(wrap_width)
            option = QTextOption(Qt.AlignmentFlag.AlignHCenter)
            item.textItem.document().setDefaultTextOption(option)
            item.updateTextPos()
        item.setPos(*pos)
        return self._add(item)

    def _image(self, path, size=(300, 300)):
        img = QImage(path)
        if img.isNull():
            raise FileNotFoundError(f"Cannot load image: {path}")
        img = img.convertToFormat(QImage.Format.Format_RGBA8888)
        data = np.frombuffer(img.constBits(), np.uint8)
        data = data.reshape(img.height(), img.bytesPerLine() // 4, 4)
        data = data[::-1, : img.width()].copy()  # flip: y points up
        item = pg.ImageItem(data, axisOrder="row-major")
        w, h = size
        item.setRect(QRectF(-w / 2, -h / 2, w, h))
        return self._add(item)

    def _set_pixel_coords(self):
        """Origin at the centre, y up, 1 unit = 1 pixel (PsychoPy 'pix')."""
        vb = self._window.plot.vb
        w, h = vb.width(), vb.height()
        vb.setRange(QRectF(-w / 2, -h / 2, w, h), padding=0)

    def _draw(self, stim=None, patch=False):
        """Show one stimulus (or a blank screen), repaint now"""
        for item in self._items:
            item.setVisible(item is stim)
        self._window.top_left_square.setVisible(patch)  # photodiode patch
        self._window.graphics_layout.viewport().repaint()
        return self._runner.get_trial_clock_value()

    def _cleanup(self):
        self._window.top_left_square.hide()
        for item in self._items:
            self._window.plot.removeItem(item)
        self._items.clear()
        self.is_real = False
        self.button_press = False

    # Creates the fixation cross, letters and feedback images
    def setupWinStims(self, imdir: str):
        fixation = self._text("+", height=50)
        self.letters = {
            letter: self._text(letter, height=1000, pos=pos)
            for letter, pos in self.letter_positions.items()
        }
        correct_img = self._image(os.path.join(imdir, cfg.CORRECT_IMG))
        incorrect_img = self._image(os.path.join(imdir, cfg.INCORRECT_IMG))
        return fixation, correct_img, incorrect_img

    # Show and log a stimulus
    def showAndLog(self, timeData, triali, stim, dur, name, draw_patch=False):
        self.log.debug("showAndLog %s %s %s %s", name, dur, triali, draw_patch)
        onset = self._draw(stim, patch=draw_patch)
        timeData.loc[len(timeData)] = [name, triali, onset]
        runner = self._runner
        while runner.get_trial_clock_value() - onset < dur and not runner.is_task_end_requested():
            runner.sleep_check_task_end(0.001)
            if self.button.value:
                self.button_press = True
        return [timeData, onset]

    def exec_trial(self) -> None:
        try:
            self._done_event.clear()
            self._runner.put_to_ui(self._run_trial)
        finally:
            self._done_event.wait()
            self._cleanup()

    def _run_trial(self):
        try:
            self.__run_trial()
        finally:
            self._done_event.set()

    def __run_trial(self) -> None:
        self.trial += 1
        runner = self._runner
        self._set_pixel_coords()
        self.instructions = cfg.ONE_BACK_DISPLAY if self.type == 1 else cfg.TWO_BACK_DISPLAY
        self.log.debug(self.type)
        self.log.debug(self.is_real)
        # Initialize the display window
        fixation, correct_ims, incorrect_ims = self.setupWinStims(IMAGES_DIR)
        # Set up a dataframe to hold time data
        timeDataColumns = ["Event_Name", "Trial_Num", "Time_Since_Start"]
        timeData = pd.DataFrame(columns=timeDataColumns)
        end_text = self._text("Task Finished. Thank you.", height=50)

        trial_list = []
        answer_list = []
        intertrial_text = self.intertrial_instructions()

        # show intro based on data:
        if self.is_real:
            text = self.real_instructions()
            for i in range(3):
                trials, answers = (
                    pull_stimuli_1back(21) if self.type == 1 else pull_stimuli_2back(22)
                )
                trial_list.append(trials)
                answer_list.append(answers)
        else:
            text = self.practice_instructions()
            for i in range(2):
                trials, answers = (
                    pull_stimuli_1back(10) if self.type == 1 else pull_stimuli_2back(10)
                )
                trial_list.append(trials)
                answer_list.append(answers)

        self._params[f"trial_{self.trial}"] = {
            "trials": list(trial_list),
            "reps_per_trial": len(list(trial_list)),
            "n_back_type": self.type,
            "real": self.is_real,
        }
        for index, _ in enumerate(text):
            while not self.button.value and not runner.is_task_end_requested():
                self._draw(text[index])
                runner.sleep_check_task_end(0.05)
            while self.button.value and not runner.is_task_end_requested():
                runner.sleep_check_task_end(0.05)
        if runner.is_task_end_requested():
            self._draw()
            return
        # start
        self.play_start_beep()
        runner.sleep_check_task_end(0.05)
        timeData, fixFlipTime = self.showAndLog(
            timeData, 0, fixation, self._params["ISITime"], "Initial_Fixation_Shown"
        )

        for index, trial_set in enumerate(trial_list):
            if runner.is_task_end_requested():
                break
            self.log.debug("%s: %s", index, trial_set)
            for t_index, trial in enumerate(trial_set):
                if runner.is_task_end_requested():
                    break
                trial_vis = self.letters[trial]
                self.button_press = False
                timeData, fixFlipTime = self.showAndLog(
                    timeData,
                    0,
                    trial_vis,
                    self._params["stimTime"],
                    "Trial_Shown",
                    True,
                )
                timeData, fixFlipTime = self.showAndLog(
                    timeData,
                    0,
                    fixation,
                    self._params["ISITime"],
                    "Initial_Fixation_Shown",
                )
                if not self.is_real:
                    cur_ans = answer_list[index][t_index]
                    if self.button_press:
                        if cur_ans == Answer.DIFFERENT:
                            timeData, fixFlipTime = self.showAndLog(
                                timeData,
                                0,
                                incorrect_ims,
                                2,
                                "Initial_Fixation_Shown",
                            )
                        elif cur_ans in {Answer.SAME, Answer.NOGO}:
                            timeData, fixFlipTime = self.showAndLog(
                                timeData, 0, correct_ims, 2, "Initial_Fixation_Shown"
                            )
                    elif cur_ans in {Answer.DIFFERENT, Answer.NOGO}:
                        timeData, fixFlipTime = self.showAndLog(
                            timeData, 0, correct_ims, 2, "Initial_Fixation_Shown"
                        )
                    elif cur_ans == Answer.SAME:
                        timeData, fixFlipTime = self.showAndLog(
                            timeData, 0, incorrect_ims, 2, "Initial_Fixation_Shown"
                        )
                    self.button_press = False

            if runner.is_task_end_requested():
                break

            if index < len(trial_list) - 1:
                timeData, fixFlipTime = self.showAndLog(
                    timeData, 0, intertrial_text[0], 10, "intertrial_text"
                )
                if runner.is_task_end_requested():
                    break

                self.play_start_beep()
                runner.sleep_check_task_end(0.05)
                timeData, fixFlipTime = self.showAndLog(
                    timeData,
                    0,
                    fixation,
                    self._params["ISITime"],
                    "Initial_Fixation_Shown",
                )
                if runner.is_task_end_requested():
                    break

        timeData, _fixFlipTime = self.showAndLog(timeData, 0, end_text, 2, "Trial_Shown")
        self.log.debug("RUN PARAMS: %s", self._params)

    def get_results(self) -> TaskMetaData:
        self.log.debug("PARAMS: %s", self._params)
        return self._params

    def set_state(self, state: dict[str, Any]) -> None:
        # assumed keys: {"mode": "real" | "practice", "n_back": "1-back" | "2-back"}
        self.is_real = state["mode"] == "real"
        self.type = 1 if state["type"] == "1-back" else 2

    def intertrial_instructions(self) -> list:
        texts = []
        string = (
            "You will now have a 10 second break.\n"
            f"Remember: If the letter matches the {self.instructions['instruction']}, press the button.\n"
            "If the letter is different, do nothing.\n"
            "Respond as quickly and accurately as possible.\n"
        )
        texts.append(self._text(string, height=50, wrap_width=1000))
        return texts

    def practice_instructions(self) -> list:
        texts = []
        str_list = []
        str_list.append(
            f"This is the {self.instructions['name']} practice task.\n"
            f"If the letter matches the {self.instructions['instruction']}, press the button.\n"
            "If the letter is different, do nothing.\n"
            "For each letter, you must decide if it matches the target letter.\n"
            "Press the button to advance."
        )
        str_list.append(
            "We are measuring your speed, so respond as quickly as possible.\n"
            "Keep your index finger on the button, so you are always ready.\n"
            "Please use whichever hand you are more comfortable using.\n"
            "Press the button to advance"
        )
        str_list.append(
            "You will complete several practice trials.\n"
            "After each trial you will see if you were correct, incorrect or too slow.\n"
            "You will have a limited time to respond to each letter.\n"
            "Respond as quickly and accurately as possible.\n"
            "Press the button to advance."
        )
        str_list.append(
            f"Remember: If the letter matches the {self.instructions['instruction']}, press the button.\n"
            "If the letter is different, do nothing.\n"
            "Respond as quickly and accurately as possible\n"
            "Press the button to begin the practice trials"
        )
        for string in str_list:
            texts.append(self._text(string, height=50, wrap_width=1000))
        return texts

    def real_instructions(self) -> list:
        texts = []
        str_list = []
        str_list.append(
            f"You will now begin the {self.instructions['name']} task which will last about 3 minutes.\n"
            "You will not recieve feedback.\n"
            "Respond as quickly and accurately as possible.\n"
            "Press the button to advance."
        )
        str_list.append(
            f"Remember: If the letter matches the {self.instructions['instruction']}, press the button.\n"
            "If the letter is different, do nothing.\n"
            "Respond as quickly and accurately as possible.\n"
            "Press the button to begin the trials "
        )
        for string in str_list:
            texts.append(self._text(string, height=50, wrap_width=1000))

        return texts


StimulusTask = NBackTask
