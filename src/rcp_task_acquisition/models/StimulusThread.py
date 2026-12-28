import math
import multiprocessing
import queue
import threading
import time
from enum import Enum
from queue import Empty
from typing import Any, Callable

import wx

from rcp_task_acquisition.utils.logger import get_logger
from rcp_task_acquisition.utils.multiprocess import ProcessWithLogging
from rcp_task_acquisition.utils.run_context import RcpRunContext
from rcp_task_acquisition.utils.typing import SharedBool, SharedEvent, SharedFloat, SharedInt

logger = get_logger(__name__)


class StimulusMessage(str, Enum):
    INITIALIZE = "init_stimulus"
    UPDATE_TASK = "update_task"
    RUN_TASK_TRIAL = "run_stimulus"  # begin trial
    END_TASK_TRIAL = "end_stimulus"  # end trial
    ADD_INSTRUCTIONS = "create_instructions"  # unused
    PLAY_INSTRUCTIONS = "play_instructions"
    UPDATE_DATA = "update_data"
    RESET_TASK = "reset_task"
    HARDWARE_TEST = "hardware_test"
    STOP_HARDWARE_TEST = "stop_hardware_test"
    SHOW_WINDOW = "show"
    HIDE_WINDOW = "hide"
    CLOSE_WINDOW = "close"
    VOWEL_SPACE = "vowel_space"
    SEND_METADATA = "send_metadata"


class StimulusResponse(str, Enum):
    STIMULUS_SELF_EXITED = "stimulus_self_exited"

    VIDEO_ERROR = "video_error"
    VIDEO_STOPPED = "video_stopped"


class StimulusThread(ProcessWithLogging):
    # window: Window  # NB: this is the patient monitor window

    def __init__(
        self,
        msgq: multiprocessing.Queue,
        frame: SharedInt,
        screen_config: int,
        task: str,
        button: SharedBool,
        press_count: SharedInt,
        video_status: SharedInt,
        resultsq: multiprocessing.Queue,
        stimulus_timer: SharedInt,
        event_lock: SharedEvent,
        grasp_ready: tuple[SharedBool, SharedFloat],
        grasp_count: SharedInt,
        *,
        rcp_context: RcpRunContext,
        child_message_queue: multiprocessing.Queue,
    ):
        super().__init__(name="StimulusThread")
        self._rcp_context = rcp_context
        self.msgq = msgq
        self.screenConfig = screen_config
        self.frame = frame
        self.button = button
        self.child_message_queue = child_message_queue
        self.totalStimFrames = 0
        # from rcp_task_acquisition.tasks.bases import StimulusBase
        self.stimulus: "rcp_task_acquisition.tasks.bases.StimulusBase | None" = None  # type: ignore
        # from rcp_task_acquisition.tasks.HardwareTest import HardwareTest
        self._hardware_test: "rcp_task_acquisition.tasks.HardwareTest.HardwareTest | None" = None  # type: ignore
        self.resultsq = resultsq
        self.press_count = press_count
        self.video_status = video_status
        self.timer = stimulus_timer
        self.alive = True
        self.task = task
        self.video_lock = event_lock
        self.grasp_ready = grasp_ready
        self.grasp_count = grasp_count
        self._msg_handlers: dict[StimulusMessage, Callable] = {
            StimulusMessage.INITIALIZE: self._handle_initialize,
            StimulusMessage.SEND_METADATA: self._handle_send_metadata,
            StimulusMessage.UPDATE_TASK: self._handle_update_task,
            StimulusMessage.UPDATE_DATA: self._handle_update_data,
            StimulusMessage.RUN_TASK_TRIAL: self._handle_run_task,
            StimulusMessage.RESET_TASK: self._handle_reset_task,
            StimulusMessage.END_TASK_TRIAL: self._handle_end_task,
            StimulusMessage.VOWEL_SPACE: self._handle_vowel_space,
            StimulusMessage.CLOSE_WINDOW: self._handle_close_window,
            StimulusMessage.PLAY_INSTRUCTIONS: self._handle_play_instructions,
            StimulusMessage.ADD_INSTRUCTIONS: self._handle_add_instructions,  # UNUSED
            StimulusMessage.HARDWARE_TEST: self._handle_hardware_test,
            StimulusMessage.STOP_HARDWARE_TEST: self._handle_stop_hardware_test,
            StimulusMessage.SHOW_WINDOW: self._handle_show_window,
            StimulusMessage.HIDE_WINDOW: self._handle_hide_window,
        }
        self._reentrant_check_commands = 0
        # eventually later
        # thread = threading.Thread(target=self._handle_messages, daemon=True, name="messages_handler")
        # thread.start()
        # self._message_handler_thread = thread

    def _handle_messages(self):
        while self.alive:
            self.check_command(0.5)

    def _send_to_main_proc(self, data, *, timeout=3):
        self.resultsq.put(data, timeout=timeout)

    def _get_from_command_queue(self, *, timeout: float = 3):
        return self.msgq.get(timeout=timeout)

    def _handle_show_window(self):
        self.window.winHandle.set_visible(True)
        self.window.flip()

    def _handle_hide_window(self):
        self.window.winHandle.set_visible(False)
        self.window.flip()

    def _handle_initialize(self) -> None:
        self.init_stimuli()

    def _handle_send_metadata(self) -> None:
        stimuli = self.stimulus
        if stimuli is None:
            logger.warning("No stimuli received")
            self._send_to_main_proc(None)
            return
        results = stimuli.saveMetadata()
        self._send_to_main_proc(results)

    def _handle_update_task(self) -> None:
        msg = self._get_from_command_queue()
        self.task = msg
        if "calibrate" in self.task:
            self._handle_initialize()

    def _handle_update_data(self) -> None:
        trial_data = self._get_from_command_queue()
        logger.debug("stim: update_data: %s", trial_data)
        if self.stimulus is not None:
            self.stimulus.update_data(trial_data)

    def _handle_run_task(self) -> None:
        stimulus = self.stimulus
        logger.info(f"Presenting {self.task} ; stimu=%s", stimulus)
        if stimulus is None:
            raise RuntimeError("stimulus not initialised")
        # Main loop for presenting stimulus
        tStart = time.perf_counter()
        stimulus.prepare_run_task_trial(first_frame=self.frame.value)
        self.window.reset_stimulus_frame()
        try:
            stimulus.present()
        except Exception as err:
            logger.exception("stimulus present failed: %s ; but continuing", err)

        self.window.idle(time_list=[])
        self.window.flip()
        self.totalStimFrames += self.window.stimulus_frame
        self.window.reset_stimulus_frame()

        tEnd = time.perf_counter()
        tElapsed = tEnd - tStart
        minutes = math.floor(tElapsed / 60)
        seconds = tElapsed % 60
        min_string = f"{math.floor(tElapsed / 60)} minutes, " if minutes > 0 else ""
        logger.info("Stimulus protocol completed in %s%.2f seconds", min_string, seconds)
        if not stimulus.is_trial_end_requested():
            self.child_message_queue.put(StimulusResponse.STIMULUS_SELF_EXITED)

    def _handle_reset_task(self) -> None:
        if self.stimulus is not None:
            self.stimulus.reset_task()

    def _handle_end_task(self) -> None:
        self.end_stimulus()

    def _handle_vowel_space(self) -> None:
        stimulus = self.stimulus
        from rcp_task_acquisition.tasks.Diadochokinesis.Diadochokinesis import Diadochokinesis
        from rcp_task_acquisition.tasks.VerbalFluency.VerbalFluency import VerbalFluency
        from rcp_task_acquisition.tasks.VowelSpace.VowelSpace import VowelSpace

        if not isinstance(stimulus, (VowelSpace, Diadochokinesis, VerbalFluency)):
            logger.error("unexpected stimulus instance for vowel space: %s", stimulus)
            return
        results = stimulus.get_trial()
        logger.debug("vowel_space result: %s", results)
        self._send_to_main_proc(results)

    def _handle_play_instructions(self) -> None:
        msg = self._get_from_command_queue()
        logger.debug("play instructions: %r", msg)
        self.play_video(msg)

    def _handle_add_instructions(self) -> None:  # UNUSED
        msg = self._get_from_command_queue()
        self.setup_videos(msg)
        # self.setup_videos(video_filename_dict)

    def _handle_hardware_test(self) -> None:
        base_vars = {
            "display": self.window,
            "frame": self.frame,
            "timer": self.timer,
            "video_lock": self.video_lock,
            "video_status": self.video_status,
            "rcp_context": self._rcp_context,
            "check_commands": self.check_command,
        }
        hwtest = self._hardware_test
        if hwtest is None:
            from rcp_task_acquisition.tasks.HardwareTest import HardwareTest

            hwtest = self._hardware_test = HardwareTest(base_vars)
        hwtest.present()
        self.window.idle(time_list=[])
        self.window.flip()
        logger.info("hwtest exited")

    def _handle_stop_hardware_test(self):
        hwtest = self._hardware_test
        if hwtest is None:
            return
        hwtest.end_stimulus()
        self._hardware_test = None

    def _handle_close_window(self) -> None:
        self.close_window()

    def run(self) -> None:
        from rcp_task_acquisition.utils.displays import Window

        self.window = Window(screen=self.screenConfig, fullScreen=True)
        # import pyglet.window.xlib  # delayed on purpose
        win_handle: "pyglet.window.xlib.XlibWindow" = self.window.winHandle  # type: ignore
        logger.info("entering main loop")
        while self.alive:
            # self.window.flip()
            win_handle.flip()
            # not sure which to use but the inner win_handle seems more appropriate.
            try:
                self.check_command(0.1)
            except Exception as err:
                logger.exception("Error during main loop: %s ; but continuing", err)
                self.end_stimulus()
                break
        logger.verbose("exiting")

    def check_command(self, timeout: float):
        self._reentrant_check_commands += 1
        if self._reentrant_check_commands > 2:
            raise RuntimeError("refusing too many reentrant check_commands")
        try:
            msg = self._get_from_command_queue(timeout=timeout)
            logger.debug("msg: %s", msg)
        except Empty:
            self._reentrant_check_commands -= 1
            wx.Yield()
            return

        handler = self._msg_handlers.get(msg, None)
        if handler is None:
            self._reentrant_check_commands -= 1
            logger.warning("Unhandled msg: %s", msg)
            return
        try:
            handler()
        except SystemExit:
            # don't see which part of the code is supposed to raise SystemExit to reach here
            # also SystemExit is meant to exit the process. but this is continuing the main loop...
            logger.debug("interrupted stimulus")
            self.end_stimulus()
        except Exception as err:
            logger.exception("%s failed: %s", handler.__name__, err)
        finally:
            wx.Yield()
            self._reentrant_check_commands -= 1

    def init_stimuli(self) -> None:
        from rcp_task_acquisition.tasks.bases import StimulusBase
        from rcp_task_acquisition.tasks.Calibration.task import CalibrationTask
        from rcp_task_acquisition.tasks.Diadochokinesis.Diadochokinesis import Diadochokinesis
        from rcp_task_acquisition.tasks.NaturalisticSpeech.NaturalisticSpeech import (
            NaturalisticSpeech,
        )
        from rcp_task_acquisition.tasks.NBack.NBack import N_back
        from rcp_task_acquisition.tasks.ReachGrasp.ReachGrasp import ReachGrasp
        from rcp_task_acquisition.tasks.Sara.Sara import Sara
        from rcp_task_acquisition.tasks.ToneTaps.ToneTaps import ToneTapsClosed
        from rcp_task_acquisition.tasks.UpdrsTap.BasicTaps import BasicTaps
        from rcp_task_acquisition.tasks.VerbalFluency.VerbalFluency import VerbalFluency
        from rcp_task_acquisition.tasks.VerbGeneration.VerbGeneration import VerbGeneration
        from rcp_task_acquisition.tasks.VowelSpace.VowelSpace import VowelSpace

        base_vars = {
            "display": self.window,
            "frame": self.frame,
            "timer": self.timer,
            "video_lock": self.video_lock,
            "video_status": self.video_status,
            "rcp_context": self._rcp_context,
            "check_commands": self.check_command,
        }
        base_cls = dict(
            n_back=N_back,
            motor_task_finger_taps=BasicTaps,
            naturalistic_speech=NaturalisticSpeech,
            sara=Sara,
            diadochokinesis=Diadochokinesis,
            verbal_fluency=VerbalFluency,
            vowel_space=VowelSpace,
            reach_grasp=ReachGrasp,
            tone_taps_closed=ToneTapsClosed,
            verb_generation=VerbGeneration,
            all_hardware=StimulusBase,
        ).get(self.task, None)
        if base_cls is None or base_cls is StimulusBase:
            if base_cls is None and "calibrate" in self.task:
                base_cls = CalibrationTask
            else:
                logger.debug("Using StimulusBase for %s", self.task)
                self.stimulus = StimulusBase(**base_vars)  # type: ignore
                return
        extra_args: list[Any] = []
        if issubclass(base_cls, N_back):
            extra_args.append(self.button)
        elif issubclass(base_cls, ToneTapsClosed):
            extra_args.append(self.press_count)
        elif issubclass(base_cls, ReachGrasp):
            extra_args.append(self.grasp_ready)
            extra_args.append(self.grasp_count)
        prev = self.stimulus
        if prev is not None:
            prev.end_stimulus()
        self.stimulus = base_cls(base_vars, *extra_args)
        logger.info("stimulus: %s", self.stimulus)

    def end_stimulus(self) -> None:
        if self.stimulus is not None:
            self.stimulus.end_stimulus()
            # NB: keep stimulus active on self.
        self.window.idle(time_list=[])

    def close_window(self) -> None:
        self.alive = False
        self._handle_stop_hardware_test()
        self.end_stimulus()
        self.window.close()

    def setup_videos(self, video_filename_dict) -> None:  # UNUSED
        pass

    def play_video(self, trial: str) -> None:
        if self.stimulus is not None:
            self.stimulus.play_instructional_video(trial)
