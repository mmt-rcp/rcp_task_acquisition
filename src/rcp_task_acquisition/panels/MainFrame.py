"""
file_utils toolbox
https://github.com/wryanw/file_utils
W Williamson, wallace.williamson@ucdenver.edu

"""

import ctypes
import datetime
import multiprocessing
import multiprocessing as mp
import os
import queue
import shutil
import threading
import time
import typing

from pathlib import Path
from typing import Any

import wx
import wx.lib.dialogs
import numpy as np
import matplotlib as mpl
import matplotlib.backend_bases

from rcp_task_acquisition.gui import call_in_gui
from rcp_task_acquisition.models.CameraFrontend import CamerasFrontend
from rcp_task_acquisition.models.Crop import Crop
from rcp_task_acquisition.models.LabjackFrontend import LabjackFrontend
from rcp_task_acquisition.models.SerialDevice import SerialDevice
from rcp_task_acquisition.models.StimulusThread import (
    StimulusMessage,
    StimulusThread,
    StimulusResponse,
)
from rcp_task_acquisition.models.Warnings import WarnCat, WarningHandler
from rcp_task_acquisition.models.participant import Participant, no_participant
from rcp_task_acquisition.panels.ControlsPanel import ControlsPanel
from rcp_task_acquisition.panels.GraphPanel import GraphPanel
from rcp_task_acquisition.panels.ImagePanel import ImagePanel
from rcp_task_acquisition.panels.MetadataPanel import MetadataPanel
from rcp_task_acquisition.panels.TrialPanel import TrialPanel
from rcp_task_acquisition.panels.patient_cams_view import CamerasView
from rcp_task_acquisition.tasks.Calibration.panel import CalibrationPanel
from rcp_task_acquisition.tasks.Diadochokinesis.panel import DdkPanel
from rcp_task_acquisition.tasks.NaturalisticSpeech.panel import NaturalisticSpeechPanel
from rcp_task_acquisition.tasks.ReachGrasp.panel import ReachGraspPanel
from rcp_task_acquisition.tasks.Sara.panel import SaraPanel
from rcp_task_acquisition.tasks.VerbalFluency.panel import VerbalFluencyPanel
from rcp_task_acquisition.tasks.VowelSpace.panel import VowelSpacePanel
from rcp_task_acquisition.tasks.utils import get_task_panel_class
from rcp_task_acquisition.utils import config, file_utils
from rcp_task_acquisition.utils.constants import PLOT_LENGTH, VideoStatus
from rcp_task_acquisition.utils.deidentify_dates import DateDeidentification
from rcp_task_acquisition.utils.logger import get_logger
from rcp_task_acquisition.utils.run_context import RcpRunContext
from rcp_task_acquisition.utils.task_acquisistion_version import __version__
from rcp_task_acquisition.utils.typing import HardwareListsType, MaybeOkCallback

logger = get_logger(__name__)


class MainFrame(wx.Frame):
    """Contains the main GUI and button boxes"""

    base_dir: Path  # RawData/participant_id/YYYYMMDD/
    metapath: Path
    sess_dir: Path
    sess_string: str
    session: (
        int  # "session" count ; i.e: counter from 1 -> N, used with %3d format in output paths.
    )
    path_base: str
    date_string: str
    start_time: str = ""
    start_time_utc: str = ""

    trial_panel: TrialPanel

    cameras_live_timer_refresh_delay_ms = 150
    patient_monitor_view_refresh_delay_ms = 150

    def __init__(self, parent: wx.Window | None = None, *, rcp_context: RcpRunContext) -> None:
        self._rcp_context = rcp_context
        self.task: str = ""
        self.launch_args: dict[str, Any] = {}
        self.button_pressed = mp.Value(ctypes.c_bool, False)
        self.grasp_ready = (
            mp.Value(ctypes.c_bool, False),
            mp.Value(ctypes.c_float, 0),
        )
        self.grasp_count = mp.Value(ctypes.c_int, 0)
        self.recording = False
        self.calibrate = False
        self.press_count = mp.Value(ctypes.c_int, 0)
        self.stimulus_timer = mp.Value(ctypes.c_int, 0)
        self.stimulus_panel = mp.Value(ctypes.c_bool, False)
        self.count = 0  # current trial count
        self.main_framerate: float = 0  # ~framerate
        self.serial_device = SerialDevice()
        self.cam_crop = Crop()
        # setting up screen for stimulus thread
        # screen_settings = self.user_cfg["screen_settings"]
        self.labjack_scan_rate: float | None = None
        self.hardware_test = False
        self.exit_stimulus = False
        self.participant = None

        self.warning = WarningHandler()

        # Setting the GUI size and panels design
        displays = tuple(
            wx.Display(i) for i in range(wx.Display.GetCount())
        )  # Gets the number of displays
        screenSizes = [
            display.GetGeometry().GetSize() for display in displays
        ]  # Gets the size of each display
        logger.debug("screenSizes: %s", screenSizes)
        # index = 1 # For display 1.
        if len(screenSizes) != 2:
            self.warning.update_error(WarnCat.DISPLAY).display()
            # sys.exit()
        index = 0
        psychopy_monitor = 1
        if screenSizes[0][0] > screenSizes[1][0]:
            logger.debug("Fist monitor is patient monitor")
            index = 1
            psychopy_monitor = 0
        screenW = screenSizes[index][0]
        self.gui_size = (int(screenW * 0.9), int(screenW * 0.45))
        # self.gui_size = (screenW-90, screenH-55)
        super().__init__(
            parent,
            id=wx.ID_ANY,
            title="Task Master Aquisition",
            size=wx.Size(self.gui_size),
            pos=wx.DefaultPosition,
            style=wx.RESIZE_BORDER | wx.DEFAULT_FRAME_STYLE | wx.TAB_TRAVERSAL,
        )

        self.video_start: wx.ToggleButton | None = None
        self.video_pause: wx.ToggleButton | None = None

        # self.Maximize(True)
        self.statusbar = self.CreateStatusBar()
        self.statusbar.SetStatusText("")
        self.SetSizeHints(
            wx.Size(self.gui_size)
        )  #  This sets the minimum size of the GUI. It can scale now!

        # Spliting the frame into top and bottom panels. Bottom panels contains the widgets. The top panel is for showing images and plotting!
        topSplitter = wx.SplitterWindow(self)
        vSplitter = wx.SplitterWindow(topSplitter)

        self.image_panel = ImagePanel(vSplitter)
        self.image_panel.updateImage()
        self.image_panel.canvas.mpl_connect("button_press_event", self.onClick)

        graph_panel = self.graph_panel = GraphPanel(vSplitter, self.gui_size)
        controls_panel = self.controls_panel = ControlsPanel(
            topSplitter, graph_panel, psychopy_monitor, screenSizes[psychopy_monitor]
        )

        vSplitter.SplitHorizontally(
            self.image_panel, graph_panel, sashPosition=int(self.gui_size[1] * 0.6)
        )
        topSplitter.SplitVertically(
            vSplitter, controls_panel, sashPosition=int(self.gui_size[0] * 0.78)
        )

        topSplitter.SetSashGravity(1)
        vSplitter.SetSashGravity(1)
        sizer = wx.BoxSizer(wx.VERTICAL)
        sizer.Add(topSplitter, 1, wx.EXPAND)
        self.SetSizer(sizer)

        # Add Buttons to the WidgetPanel and bind them to their respective functions.

        graph_panel.focus_test.Bind(wx.EVT_TOGGLEBUTTON, lambda _: self.set_focus())
        graph_panel.contrast_test.Bind(wx.EVT_TOGGLEBUTTON, lambda _: self.set_contrast())
        graph_panel.labjack_stream_button.Bind(wx.EVT_TOGGLEBUTTON, self.disable_gui)

        self.participant_monitor = controls_panel.get_monitor()
        self.cams = CamerasFrontend(
            self.serial_device,
            self.graph_panel,
            self.image_panel,
            self.participant_monitor,
            rcp_context=rcp_context,
        )

        self.patient_cams_view = CamerasView(patient_monitor=psychopy_monitor)
        self.patient_cams_view.frame.Hide()

        self.trial_panel = controls_panel.get_task_panel("")  # to have smth to start with

        cam_panel = controls_panel.cam_panel
        cam_panel.init.Bind(wx.EVT_TOGGLEBUTTON, lambda _: self.initCams())
        cam_panel.update_settings.Bind(wx.EVT_BUTTON, lambda _: self.cams.updateSettings())
        cam_panel.play.Bind(wx.EVT_TOGGLEBUTTON, lambda _: self.liveFeed())
        cam_panel.rec.Bind(wx.EVT_TOGGLEBUTTON, lambda _: self.recordCam())
        cam_panel.exposure_button.Bind(wx.EVT_BUTTON, lambda _: self.cams.get_exposure())

        def handle_hardware_test(event: wx.Event) -> None:
            toggled = controls_panel.hardware_button.GetValue()
            if isinstance(self.trial_panel, CalibrationPanel):
                if toggled:
                    self._show_patient_cams(True)
            else:
                controls_panel.show_patient_cams_button.Show(toggled)
                if not toggled:
                    self._show_patient_cams(False)
                controls_panel.Fit()  # need it otherwise the button appears on top before drawn at correct place
                controls_panel.Update()
            self.disable_gui(event)

        controls_panel.hardware_button.Bind(wx.EVT_TOGGLEBUTTON, handle_hardware_test)
        controls_panel.session_button.Bind(wx.EVT_TOGGLEBUTTON, self.disable_gui)
        controls_panel.tens_button.Bind(wx.EVT_BUTTON, self.tens_pulse)
        self.cam_test = mp.Value(ctypes.c_bool, False)
        self.liveTimer = wx.Timer(self, wx.ID_ANY)  # 150 ms timer
        controls_panel.show_patient_cams_button.Bind(
            wx.EVT_TOGGLEBUTTON,
            lambda _: self._show_patient_cams(controls_panel.show_patient_cams_button.GetValue()),
        )

        # labjack setup
        graph_panel.create_plot(PLOT_LENGTH)

        self.labjack_timer = wx.Timer(self, wx.ID_ANY)
        self.lj = LabjackFrontend(
            PLOT_LENGTH,
            graph_panel,
            self.labjack_timer,
            self.button_pressed,
            self.press_count,
            self.cam_test,
            self.grasp_ready,
        )

        self.Bind(wx.EVT_TIMER, self.lj.labjack_event, self.labjack_timer)

        # set up cam things
        self.x1 = 0
        self.y1 = 0
        self.frmDims = [0, 1080, 0, 1440]
        self.frmaq = self.cams.frmaq

        self.dtype = "uint8"
        self.size = self.frmDims[1] * self.frmDims[3] * 3
        self.shape = [self.frmDims[1], self.frmDims[3], 3]

        self.Bind(wx.EVT_CHAR_HOOK, self.OnKeyPressed)
        self.Bind(wx.EVT_CHECKBOX, self.update_crop)
        # check the display is correct
        # check the correct monitors are displayed
        # if wx.Display.GetCount() < 2:

        self.video_timer = wx.Timer(
            self, wx.ID_ANY
        )  # dedicated timer to refresh patient screen view in main task

        def video_timer_handle(event: wx.Event):
            if self.liveTimer.IsRunning():
                return
            self.participant_monitor.update_screen()

        self.Bind(wx.EVT_TIMER, video_timer_handle, self.video_timer)

        def on_update_cameras_viewed(evt: wx.Event) -> None:
            self.cams.update_cameras_viewed(evt)
            ptr = self.cams.cam_pointer
            cam0, cam1 = self.cams.camera_settings[ptr : ptr + 2]
            self.patient_cams_view.update_cams_viewed([cam0, cam1])

        controls_panel.camera_toggle.Bind(wx.EVT_BUTTON, on_update_cameras_viewed)
        # set up stimulus thread

        self.video_status = mp.Value(ctypes.c_int, 0)

        self.finish = mp.Value(ctypes.c_byte, 0)
        self.msgq: mp.Queue[Any] = mp.Queue(maxsize=8)  # command queue towards stimulus
        self.resultsq: mp.Queue[Any] = mp.Queue(
            maxsize=8
        )  # output from stimulus patient window process
        # read in response to command sent to msgq.
        self._childs_message_queue: mp.Queue[Any] = mp.Queue(maxsize=32)

        self.video_lock = mp.Event()
        self.thread = StimulusThread(
            self.msgq,
            self.frmaq,
            psychopy_monitor,  # screen_settings,
            self.task,
            self.button_pressed,
            self.press_count,
            self.video_status,
            self.resultsq,
            self.stimulus_timer,
            self.video_lock,
            self.grasp_ready,
            self.grasp_count,
            rcp_context=rcp_context,
            child_message_queue=self._childs_message_queue,
        )
        self.rest_timer = wx.Timer(
            self
        )  # 800ms recurrent timer, started/stopped when trial is begin/ended
        self.Bind(wx.EVT_TIMER, lambda _: self.update_intertrial(), self.rest_timer)
        self.Bind(wx.EVT_TIMER, self._cams_update, self.liveTimer)
        self.thread.start()
        self.task_active = False
        self.disable_timer = wx.Timer(self, wx.ID_ANY)
        self.Bind(wx.EVT_SIZE, self.on_resize)
        self._timer_task_start_end = wx.Timer(self, wx.ID_ANY)
        self.Bind(wx.EVT_TIMER, self._on_timer_task_start_end, self._timer_task_start_end)
        self._stimulus_self_exited = False
        thread = threading.Thread(
            target=self._handle_child_messages_queue,
            name="handle_child_messages",
            daemon=True,
        )
        thread.start()
        self._thread_handle_child_messages_queue = thread

    def _handle_child_messages_queue(self):
        q_get = self._childs_message_queue.get
        while True:
            try:
                raw = q_get(timeout=0.1)
            except queue.Empty:
                continue
            if raw is None:
                break
            if isinstance(raw, StimulusResponse):
                if raw == StimulusResponse.STIMULUS_SELF_EXITED:
                    self._stimulus_self_exited = True
                    wx.CallAfter(self.update_intertrial)
                else:
                    logger.warning("unhandled stimulus response: %s", raw)
            else:
                logger.warning("unhandled stimulus response type: %s ; %s", type(raw), raw)

    def _on_timer_task_start_end(self, event: wx.Event) -> None:
        logger.debug("timer_task_start_end: enabling session_button")
        self.controls_panel.session_button.Enable()

    def put_to_stimulus(self, data, *, timeout=3) -> None:
        self.msgq.put(data, timeout=timeout)

    def flush_stimulus_input(self):
        while True:
            try:
                lost = self.get_from_stimulus(timeout=0)
            except queue.Empty:
                break
            logger.debug("missed stimulus result: %r", lost)

    def get_from_stimulus(self, *, timeout=3):
        return self.resultsq.get(timeout=timeout)

    def _show_patient_cams(self, show: bool = True) -> None:
        controls_panel = self.controls_panel
        if show:
            self.put_to_stimulus(StimulusMessage.HIDE_WINDOW)
            self.patient_cams_view.frame.Show()
        else:
            self.put_to_stimulus(StimulusMessage.SHOW_WINDOW)
            self.patient_cams_view.frame.Hide()
        with wx.EventBlocker(controls_panel.show_patient_cams_button):
            controls_panel.show_patient_cams_button.SetValue(show)

    def _update_task(self, task) -> None:
        self.put_to_stimulus(StimulusMessage.UPDATE_TASK)
        self.put_to_stimulus(task)

    def _update_data(self, data) -> None:
        self.put_to_stimulus(StimulusMessage.UPDATE_DATA)
        self.put_to_stimulus(data)

    def _cams_update(self, event: wx.Event) -> None:
        # logger.debug("_cams_update: %s", event)
        cams = self.cams
        if cams.camaq.value == 2:
            return
        self.cams.vidPlayer(event)  # should it be better after the following code block ?
        show_cams_patient = self.controls_panel.show_patient_cams_button.GetValue()
        for cam in cams.cam_dict.values():
            if cam.frmGrab.value == 1:  # or True:
                cam.frameBuff[:] = np.frombuffer(cam.array4feed.get_obj(), self.dtype, cam.size)
                # cam.frameBuff[:] = np.random.randint(0, 256, size=cam.size, dtype=self.dtype)
                cam.frmGrab.value = 0  # directly, so to get another one ASAP.
                cam.apply_new_dims(cam.frame_size)
                self.cams.on_cam_update(cam, cam.frame)
                if show_cams_patient:
                    if cam.idx == cams.cam_pointer:
                        self.patient_cams_view.on_camera_frame_update(0, cam.frame)
                    elif cam.idx == cams.cam_pointer + 1:
                        self.patient_cams_view.on_camera_frame_update(1, cam.frame)
        #
        self.participant_monitor.update_screen()  # after, to have latest refresh state/view

    def on_resize(self, event: wx.Event) -> None:
        wx.CallAfter(self.image_panel.reset_sizing)
        event.Skip()

    def run_task(self) -> None:
        """Start/Stop New Task (not trial)"""
        graph_panel = self.graph_panel
        controls_panel = self.controls_panel
        logger.verbose("run_task called task_but=%s", controls_panel.session_button.GetValue())
        self.Enable()
        # disable task button (start/stop),
        # for 1.5s:
        controls_panel.session_button.Disable()
        self.Update()
        self._timer_task_start_end.StartOnce(1500)
        #
        if controls_panel.session_button.GetValue():
            self._start_new_task_trial_panel(self.task)
            trial_panel = self.trial_panel
            self.put_to_stimulus(StimulusMessage.INITIALIZE)
            # this recreates a new stimulus instance in the stimulus process.
            self.start_time = str(f"{datetime.datetime.now().strftime('%Y%m%d%H%M%S')}Z")
            self.start_time_utc = str(f"{datetime.datetime.utcnow().strftime('%Y%m%d%H%M%S')}Z")
            self.task_active = True
            self.count = 0
            is_success = self.lj.start_labjack()
            if not is_success:
                controls_panel.session_button.SetValue(False)
                return
            graph_panel.labjack_stream_button.SetValue(True)
            graph_panel.labjack_stream_button.Enable(False)
            graph_panel.labjack_stream_button.SetLabel("Stop Labjack")
            self.prepare_file(self.task, self.participant)
            self.create_metadata()
            lj_path = os.path.join(self.sess_dir, self.path_base + "_labjack.txt")
            msg = f"P{self.path_base}x"
            self.lj.add_csv(lj_path, self.serial_device, msg)
            controls_panel.session_button.SetLabel("End Task")
            # self.hardware_button.Enable(False)
            if isinstance(trial_panel, VowelSpacePanel):
                self.put_to_stimulus(StimulusMessage.VOWEL_SPACE)
                trial_info = self.get_from_stimulus()
                trial, syllable, finish = trial_info
                trial_panel.repeat = True
                trial_panel.update_trial(trial, syllable)
            trial_panel.start_new_task()
            trial_panel.show()
            trial_panel.set_begin_trial_enabled(not controls_panel.hardware_button.GetValue())
            # if not self.rest_timer.IsRunning():
            #     self.rest_timer.Start(1000)
        else:
            trial_panel = self.trial_panel
            self.task_active = False
            self.serial_device.write("A")
            #
            self.video_status.value = VideoStatus.STOP
            controls_panel.session_button.SetLabel("Start Task")
            controls_panel.hardware_button.Enable()
            if trial_panel.continue_button.GetValue():
                # end the trial if it was running
                with wx.EventBlocker(trial_panel.continue_button):
                    trial_panel.continue_button.SetValue(False)
                self.trial_event()
            if controls_panel.hardware_button.GetValue():
                # end hardware test if it was running
                with wx.EventBlocker(controls_panel.hardware_button):
                    controls_panel.hardware_button.SetValue(False)
                self.hardwareFeed()
            if self.recording:
                self.cams.stop_recording()
            trial_panel.end_task()
            self.put_to_stimulus(StimulusMessage.END_TASK_TRIAL)
            self.labjack_scan_rate = self.lj.stop_labjack()
            graph_panel.labjack_stream_button.Enable(True)
            if graph_panel.labjack_stream_button.GetValue():
                graph_panel.labjack_stream_button.SetValue(False)
                graph_panel.labjack_stream_button.SetLabel("Stream Labjack")
            graph_panel.labjack_stream_button.Enable(True)
            self.end_time = str(f"{datetime.datetime.now().strftime('%Y%m%d%H%M%S')}Z")
            self.end_time_utc = str(f"{datetime.datetime.utcnow().strftime('%Y%m%d%H%M%S')}Z")
            self.finalize_metadata()
            self.put_to_stimulus(StimulusMessage.RESET_TASK)
            self.labjack_timer.Start(200)
            self.rest_timer.Stop()

    def trial_event(self) -> None:
        """called on start/stop of single trial"""
        trial_panel = self.trial_panel
        vid_stat_val = self.video_status.value
        vid_stat: str | VideoStatus
        try:
            vid_stat = VideoStatus(vid_stat_val)
        except ValueError:
            vid_stat = f"Unknown ({vid_stat_val}"
        logger.debug(
            "trial_event(): trial_but=%s video_status=%s",
            trial_panel.continue_button.GetValue(),
            vid_stat,
        )
        if trial_panel.continue_button.GetValue():
            logger.debug("starting new trial execution")
            self._stimulus_self_exited = False  # to be sure
            self.controls_panel.hardware_button.Disable()
            self.count += 1
            self.cams.trial = self.count
            self.cams.session = self.session
            if vid_stat == VideoStatus.PAUSED:
                self.video_lock.clear()
                self.video_status.value = VideoStatus.STOP
                if not self.video_lock.wait(2):
                    logger.warning("timeout wait video lock")
                self.video_lock.clear()
            if vid_stat == VideoStatus.FINISHED:
                logger.debug("ending video")
                self.video_status.value = VideoStatus.NOT_PLAYING
                trial_panel.stop_video()

            if not self.rest_timer.IsRunning():
                logger.debug("in trial_event starting rest_timer")
                self.rest_timer.Start(800)
            self.finish.value = 0
            logger.debug("started timer")

            if isinstance(trial_panel, VerbalFluencyPanel) and trial_panel.first:
                # special case
                self.count = 0
                trial_panel.continue_button.SetLabel("Start Trial")
                trial_panel.switch_panel()
                data = trial_panel.get_trials()
                self._update_data(data)
                logger.debug("verbal_ fluency first panel")
                return

            try:
                data = trial_panel.get_result()
                self._update_data(data)
            except Exception as err:
                logger.exception("Error requesting update data and get result: %s", err)

            trial_panel.run_trial(self.count)
            trial_panel.continue_button.SetLabel("Stop Trial")
            self.cams.start_recording(self.base_dir, self.sess_dir, self.path_base, self.count)
            self.liveTimer.Start(self.cameras_live_timer_refresh_delay_ms)
            self.put_to_stimulus(StimulusMessage.RUN_TASK_TRIAL)
        else:
            logger.debug("stopping episode")
            self.controls_panel.hardware_button.Enable()
            self.put_to_stimulus(StimulusMessage.END_TASK_TRIAL)
            self.rest_timer.Stop()
            if isinstance(trial_panel, SaraPanel):
                trial_panel.show_scoring()
            elif isinstance(trial_panel, VerbalFluencyPanel):
                trial_panel.update_values()
                logger.debug("ending verbal fluency")
            elif isinstance(trial_panel, VowelSpacePanel):
                trial_panel.set_begin_trial_enabled(True)
                trial_panel.continue_button.SetLabel("Repeat Trial")
                self.cams.stop_recording()
                self.liveTimer.Stop()
                # self.rest_timer.Stop()
                self.update_task_metadata()
                return
            self.participant_monitor.update_screen()
            self.cams.stop_recording()
            trial_panel.continue_button.SetLabel("Begin Trial")
            trial_panel.reset(self.count)
            trial_panel.end_trial()
            self.liveTimer.Stop()
            self.update_task_metadata()
            logger.debug("ending entire trial")

    def next_trial(self, event: wx.Event) -> None:
        assert isinstance(self.trial_panel, VowelSpacePanel)
        self._update_data(False)
        self.flush_stimulus_input()
        self.put_to_stimulus(StimulusMessage.VOWEL_SPACE)
        trial_info = self.get_from_stimulus()
        trial, syllable, finish = trial_info
        self.trial_panel.continue_button.SetLabel("Begin Trial")
        self.trial_panel.update_trial(trial, syllable)
        if finish:
            self.trial_panel.is_finish()

    def repeat_event(self, event: wx.Event) -> None:
        # looks unused
        assert isinstance(self.trial_panel, VowelSpacePanel)
        self.trial_panel.repeat_event()
        self.trial_event()

    _prev_vid_status = None

    def update_intertrial(self) -> None:
        """Called by rest_timer recurrent timer (800ms)"""
        new_vid_stat = self.video_status.value
        if new_vid_stat != self._prev_vid_status:
            logger.verbose(
                "update_intertrial: finish=%s, video=%s",
                self._stimulus_self_exited,
                self.video_status.value,
            )
            self._prev_vid_status = new_vid_stat
        if new_vid_stat == VideoStatus.FINISHED:
            logger.debug("update_intertrial: video finished")
            self.trial_panel.stop_video()
            self.video_status.value = VideoStatus.NOT_PLAYING
            self.rest_timer.Stop()
        elif new_vid_stat == VideoStatus.ERROR:
            logger.verbose("update_intertrial: video error")
            self.trial_panel.stop_video()
            self.video_status.value = VideoStatus.NOT_PLAYING
            self.warning.update_error(WarnCat.VIDEO).display()
        elif self._stimulus_self_exited and not isinstance(
            self.controls_panel.task_panel, (NaturalisticSpeechPanel, VowelSpacePanel)
        ):
            self._stimulus_self_exited = False
            logger.info("update_intertrial: stimulus self exited")
            self.participant_monitor.update_screen()
            self.cams.stop_recording()
            self.trial_panel.reset(self.count)
            self.trial_panel.end_trial()
            self.stimulus_panel.value = False
            self.liveTimer.Stop()
            self.trial_panel.update_values()
            self.trial_panel.continue_button.SetLabel("Begin Trial")
            self.rest_timer.Stop()
            self.update_task_metadata()

    def play_instructions(self, event: wx.Event) -> None:
        geo = event.GetEventObject()
        assert isinstance(geo, wx.ToggleButton)
        if geo.GetValue():
            if isinstance(self.trial_panel, VerbalFluencyPanel):
                data = self.trial_panel.get_trials()
                self._update_data(data)
            result = self.trial_panel.get_instruction(self.count)
            logger.debug("putting PLAY_INSTRUCTIONS %r to process", result)
            # self.thread.play_video()
            self.put_to_stimulus(StimulusMessage.PLAY_INSTRUCTIONS)
            self.put_to_stimulus(result)
            self.video_status.value = VideoStatus.PLAY
            self.trial_panel.start_video()
            if not self.rest_timer.IsRunning():
                self.rest_timer.Start(800)
        else:
            logger.debug("stopping_video")
            self.video_status.value = VideoStatus.STOP
            self.trial_panel.stop_video()
            self.rest_timer.Stop()
            logger.debug("done stopping: %s", self.video_status.value)

    def pause_instructions(self, event: wx.Event) -> None:
        toggle = event.GetEventObject()
        assert isinstance(toggle, wx.ToggleButton)
        if toggle.GetValue():
            self.video_status.value = VideoStatus.PAUSED
            self.trial_panel.pause_video()
        else:
            self.video_status.value = VideoStatus.START_FROM_PAUSE
            self.trial_panel.resume_video()

    def set_focus(self) -> None:
        graph_panel = self.graph_panel
        if graph_panel.focus_test.GetValue():
            graph_panel.contrast_test.Enable(False)
            self.cam_test.value = True
            self.cams.update_focus()
            graph_panel.setup_test_legend()
        else:
            graph_panel.remove_hardware()
            graph_panel.contrast_test.Enable(True)
            self.cams.update_focus(False)
            self.cam_test.value = False

    def set_contrast(self) -> None:
        graph_panel = self.graph_panel
        if graph_panel.contrast_test.GetValue():
            graph_panel.focus_test.Enable(False)
            self.cam_test.value = True
            graph_panel.setup_test_legend()
            self.cams.update_contrast()
        else:
            graph_panel.remove_hardware()
            graph_panel.focus_test.Enable(True)
            self.cams.update_contrast(False)
            self.cam_test.value = False

    def _set_cam_panel_enable(self, enabled: bool) -> None:
        cam_panel = self.controls_panel.cam_panel
        cam_panel.set_crop.Enable(enabled)
        cam_panel.rec.Enable(enabled)
        cam_panel.minRec.Enable(enabled)
        cam_panel.secRec.Enable(enabled)
        cam_panel.update_settings.Enable(enabled)

    def _set_to_live(self) -> None:
        if not self.liveTimer.IsRunning():
            logger.info("starting camera live and liveTimer for camera update")
            self.cams.live_start()
            self.liveTimer.Start(self.cameras_live_timer_refresh_delay_ms)
            self.controls_panel.cam_panel.play.SetLabel("Stop")
        self._set_cam_panel_enable(False)

    def _stop_hardware_test(self) -> None:
        self._show_patient_cams(False)
        self.put_to_stimulus(StimulusMessage.STOP_HARDWARE_TEST)
        self.cam_test.value = False
        self.hardware_test = False
        graph_panel = self.graph_panel
        graph_panel.focus_test.Enable(True)
        graph_panel.focus_test.SetValue(False)
        graph_panel.contrast_test.SetValue(False)
        graph_panel.contrast_test.Enable(True)
        self.set_focus()
        self.set_contrast()
        graph_panel.hardware_panel.Hide()
        self.controls_panel.show_patient_cams_button.Hide()
        self.controls_panel.hardware_button.SetLabel("Hardware Test")

    def liveFeed(self) -> None:
        cam_panel = self.controls_panel.cam_panel
        graph_panel = self.graph_panel
        button_label = cam_panel.play.GetLabel()
        if button_label == "Abort":
            logger.debug("liveFeed->Abort")
            with wx.EventBlocker(cam_panel.rec):
                cam_panel.rec.SetValue(False)
            self.recordCam()
            if wx.MessageBox(
                "Are you sure?", caption="Abort", style=wx.YES_NO | wx.NO_DEFAULT | wx.ICON_QUESTION
            ):
                shutil.rmtree(self.sess_dir)
                # time.sleep(5)
            with wx.EventBlocker(cam_panel.play):
                cam_panel.play.SetValue(False)
        elif cam_panel.play.GetValue() or button_label == "Hardware Test":
            logger.debug(
                "liveFeed->Hardware test: play=%s button=%r",
                cam_panel.play.GetValue(),
                button_label,
            )
            if button_label == "Hardware Test":
                self.Enable()
                self.hardware_test = True
                graph_panel.hardware_panel.Show()
                if self.task_active:
                    is_success = True
                else:
                    is_success = self.lj.start_labjack()
                self.put_to_stimulus(StimulusMessage.HARDWARE_TEST)
                if not is_success:
                    logger.error("Error loading labjack_stream")
                else:
                    graph_panel.labjack_stream_button.SetValue(True)
                    graph_panel.labjack_stream_button.Enable(False)
                    graph_panel.labjack_stream_button.SetLabel("Stop Labjack")
            self._set_to_live()

        else:
            logger.debug("liveFeed->stop")
            if self.liveTimer.IsRunning():
                self.liveTimer.Stop()
            self.cams.live_stop()
            cam_panel.play.SetLabel("Live")
            self.controls_panel.hardware_button.SetLabel("Hardware Test")
            if self.hardware_test:
                self._stop_hardware_test()
                if self.task_active:
                    self.labjack_scan_rate = self.lj.stop_labjack()
                    graph_panel.labjack_stream_button.Enable(True)
                    if graph_panel.labjack_stream_button.GetValue():
                        graph_panel.labjack_stream_button.SetValue(False)
                        graph_panel.labjack_stream_button.SetLabel("Stream Labjack")
                    graph_panel.labjack_stream_button.Enable(True)
            buttons = [
                cam_panel.set_crop,
                cam_panel.rec,
                cam_panel.minRec,
                cam_panel.secRec,
                cam_panel.update_settings,
            ]
            self.enable_group(buttons, False)

    def hardwareFeed(self) -> None:
        controls_panel = self.controls_panel
        cam_panel = controls_panel.cam_panel
        graph_panel = self.graph_panel
        self.Enable()
        if controls_panel.hardware_button.GetValue():
            self.controls_panel.hardware_button.SetLabel("End Test")
            self.hardware_test = True
            self.graph_panel.hardware_panel.Show()
            self.put_to_stimulus(StimulusMessage.HARDWARE_TEST)
            if not self.task_active:
                is_success = self.lj.start_labjack()
                if not is_success:
                    logger.error("Error loading labjack_stream")
                else:
                    graph_panel.labjack_stream_button.SetValue(True)
                    graph_panel.labjack_stream_button.Enable(False)
                    graph_panel.labjack_stream_button.SetLabel("Stop Labjack")
            self._set_to_live()
            self.trial_panel.set_begin_trial_enabled(False)  # always when hardware test
            if isinstance(self.trial_panel, CalibrationPanel):
                controls_panel.session_button.Disable()
        else:
            self.trial_panel.set_begin_trial_enabled(True)
            controls_panel.session_button.Enable()
            if self.liveTimer.IsRunning():
                self.liveTimer.Stop()
            self.cams.live_stop()
            cam_panel.play.SetLabel("Live")
            controls_panel.hardware_button.SetLabel("Hardware Test")
            if self.hardware_test:
                self._stop_hardware_test()
                if not self.task_active:
                    self.labjack_scan_rate = self.lj.stop_labjack()
                    graph_panel.labjack_stream_button.Enable(True)
                    if graph_panel.labjack_stream_button.GetValue():
                        graph_panel.labjack_stream_button.SetValue(False)
                        graph_panel.labjack_stream_button.SetLabel("Stream Labjack")
                        graph_panel.labjack_stream_button.Enable(True)
            cam_panel.set_crop.Enable(True)
            cam_panel.rec.Enable(True)
            cam_panel.minRec.Enable(True)
            cam_panel.secRec.Enable(True)
            cam_panel.update_settings.Enable(True)

    def create_metadata(self) -> None:
        logger.verbose("create_metadata called")
        if not self.sess_dir.exists():
            self.sess_dir.mkdir(parents=True, exist_ok=True)
        meta = file_utils.metadata_template()
        self._update_metadata(meta)

    def update_metadata(self):
        meta = file_utils.read_metadata(self.metapath)
        self._update_metadata(meta)

    def _update_metadata(self, meta: dict) -> None:
        user_cfg = self._rcp_context.user_config
        # self.meta['screen_settings'] = self.user_cfg['screen_settings']
        # meta_name = f"{self.path_base}_metadata.yaml"
        # self.metapath = Path(self.sess_dir, meta_name)
        cameras_meta = {}
        meta["version"] = str(__version__)
        meta["actual_scan_rate"] = self.labjack_scan_rate
        meta["framerate"] = user_cfg.cam_config.framerate
        meta["framerate_decrease_factor"] = user_cfg.cam_config.framerate_decrease_factor

        for cam_d in self.cams.cam_dict.values():
            cfg = user_cfg.cameras[cam_d.name]
            cameras_meta[cam_d.name] = {
                "serial": cfg.serial,
                "ismaster": cfg.ismaster,
                "crop": cfg.crop,
                "bin": cfg.bin,
                "nickname": cam_d.name,
                "actual_framerate": cam_d.actual_framerate,
                "actual_exposure": cam_d.exposure,
                "framerate_decrease_factor": cfg.framerate_decrease_factor,
            }
        meta["cameras"] = config.to_raw_recursive(cameras_meta)
        meta["unitRef"] = user_cfg.unitRef
        meta["Collection"] = "info"
        meta["hardware"] = config.to_raw_recursive(user_cfg.hardware)

        meta["StartTime_Local"] = self.start_time
        meta["StartTime_UTC"] = self.start_time_utc
        meta["administrator_id"] = self.launch_args["administrator_id"]
        meta["participant_id"] = self.launch_args["participant_id"]
        meta["participant_details"] = self.launch_args["participant_detail"]

        meta["task"] = self.task
        task_settings = self._rcp_context.tasks_config.get(self.task)
        if task_settings is None:
            logger.warning("no task settings for task %r", self.task)
        meta["task_settings"] = None if task_settings is None else task_settings.settings

        # if self.task == "verbal_fluency":
        #     self.meta["trial_data"]["categories"] = self.trial_panel.add_metadata()
        # if self.task == "sara":
        #     self.meta["trial_data"] = self.trial_panel.add_metadata()

        file_utils.write_metadata(meta, self.metapath)

    def finalize_metadata(self) -> None:
        logger.verbose("finalize_metadata called")
        metadata_panel = MetadataPanel()
        user_cfg = self._rcp_context.user_config
        res = metadata_panel.show()
        metadata_panel.dialog.Close()
        if res == wx.ID_OK:
            self.update_metadata()  # to ensure have all as it is right now,
            # notably cameras actual frame rates.
            metadata = file_utils.read_metadata(self.metapath)
            metadata["actual_scan_rate"] = self.labjack_scan_rate
            for key, value in metadata_panel.metadata.items():
                prev = metadata.get(key)
                if prev is not None:
                    logger.debug("replacing metadata key %s: %s -> %s", key, prev, value)
                metadata[key] = value
            metadata["EndTime_Local"] = self.end_time
            metadata["EndTime_UTC"] = self.end_time_utc
            if isinstance(self.trial_panel, SaraPanel):
                metadata["trial_data"] = self.trial_panel.add_metadata()

            file_utils.write_metadata(metadata, self.metapath)

            deidentify = DateDeidentification(user_cfg)
            deidentify.deidentify_one_session(self.sess_dir, self.date_string)
        else:
            # remove entire directory
            logger.verbose("removing session dir %s", self.sess_dir)
            shutil.rmtree(self.sess_dir, ignore_errors=True)

    def update_task_metadata(self) -> None:
        self.put_to_stimulus(StimulusMessage.SEND_METADATA)
        skip = object()
        try:
            trial_data = self.get_from_stimulus()
            logger.verbose("got task trial data: %r", trial_data)
        except queue.Empty:
            logger.warning("timeout get task trial data")
            trial_data = skip
        metadata = file_utils.read_metadata(self.metapath)
        logger.debug("%s yaml loaded sections: %r", self.metapath, tuple(metadata))
        if trial_data is not skip:
            metadata["trial_data"] = trial_data
        self.trial_panel.populate_metadata(metadata)
        file_utils.write_metadata(metadata, self.metapath)

    def prepare_file(self, task: str, participant: Participant | None) -> None:
        logger.verbose("prepare_file called: task=%s part=%s", task, participant)
        part = participant
        if part is None:
            logger.verbose("setting no_participant for prepare_file")
            part = no_participant
            # what todo ?
        task_panel_cls = get_task_panel_class(self.task)
        task_item_cfg = task_panel_cls.task_trial_item_config
        if task_item_cfg is None:
            code_path_part = task
            if not issubclass(task_panel_cls, CalibrationPanel):
                logger.warning("unexpected task with None task_trial_item_config: %s", task)
        else:
            code_path_part = task_item_cfg.path_part
        ctx = self._rcp_context
        user_cfg = ctx.user_config
        unit_ref = user_cfg.unitRef
        date_string = datetime.datetime.now(tz=datetime.timezone.utc).strftime("%Y%m%d")
        self.date_string = date_string

        if issubclass(task_panel_cls, CalibrationPanel):
            calibrate_path = Path(user_cfg.RawDataDir).parent
            base_dir = self.base_dir = Path(calibrate_path, "CalibrationData", date_string)
            prev_expt_list = [p for p in base_dir.glob("*")]
            file_count = len(prev_expt_list) + 1
            self.session = file_count
            self.sess_string = "%s_%03d" % (self.task, file_count)
            self.sess_dir = Path(self.base_dir, self.sess_string)
            if not self.sess_dir.exists():
                self.sess_dir.mkdir(parents=True, exist_ok=True)
            self.date_string = datetime.datetime.utcnow().strftime("%Y%m%d")
            self.path_base = f"{self.date_string}_{user_cfg.unitRef}_{self.sess_string}"
            meta_name = f"{self.path_base}_metadata.yaml"
            self.metapath = Path(self.sess_dir, meta_name)
        else:
            base_dir = self.base_dir = Path(ctx.user_config.RawDataDir, part.id, date_string)
            prev_expt_list = (
                [v for v in base_dir.glob("*") if v.is_dir()] if base_dir.exists() else []
            )
            file_count = len(prev_expt_list) + 1
            self.session = file_count
            self.sess_string = f"{code_path_part}{file_count:03d}"
            self.sess_dir = Path(base_dir, self.sess_string)
            self.path_base = f"{part.id}_{date_string}_{self.sess_string}_{unit_ref}"
            meta_name = f"{self.path_base}_metadata.yaml"
            self.metapath = Path(self.sess_dir, meta_name)
        logger.notice("prepared new metapath: %s", self.metapath)

    def initCams(
        self, *, callback: MaybeOkCallback = None
    ) -> bool:  # NB: but return value unused/unchecked in all callers
        logger.verbose("initCams()")
        # self.trial_panel.Show()
        cam_panel = self.controls_panel.cam_panel
        if cam_panel.init.GetValue():
            cam_panel.init.SetLabel("Release")
            cam_panel.exposure_button.Enable(True)
            cam_panel.play.Enable(True)
            cam_panel.rec.Enable(True)
            cam_panel.minRec.Enable(True)
            cam_panel.secRec.Enable(True)
            cam_panel.update_settings.Enable(True)
            cam_panel.crop.Enable(False)
            cam_panel.reset.Enable(False)
            self.Enable(True)

            # self.controls_panel.session_button.Enable(True)
            @call_in_gui
            def cb(error: BaseException | None) -> None:
                if error is None:
                    first_two_cams = self.cams.camera_settings[:2]
                    self.patient_cams_view.update_cams_viewed(first_two_cams)
                    self.image_panel.draw()
                if callback is not None:
                    callback(error)

            self.cams.initialize(callback=cb)
            # if not success:
            #     logger.error("cams initialize failed")
            #     return False

        else:
            cam_panel.init.SetLabel("Enable")
            self.cams.deinitialize()
            # if self.serSuccess:
            #     self.ser.close()
            if cam_panel.rec.GetValue():
                cam_panel.rec.SetValue(False)
                self.recordCam()
            if cam_panel.play.GetValue():
                cam_panel.play.SetValue(False)
                self.liveFeed()
            if cam_panel.set_crop.GetValue():
                cam_panel.set_crop.SetValue(False)

            self.image_panel.draw()
            self._set_cam_panel_enable(False)
            cam_panel.crop.Enable(True)
            cam_panel.reset.Enable(True)
            cam_panel.update_settings.Enable(False)
            # self.cams.deinitThreads()
        return True

    def tens_pulse(self, event: wx.Event) -> None:
        self.serial_device.write("A")

    def quitButton(self) -> None:
        """
        Quits the GUI
        """
        logger.info("Close event called")
        try:
            self._childs_message_queue.put_nowait(None)
        except queue.Full:
            logger.warning("child messages handler queue full")
        else:
            self._thread_handle_child_messages_queue.join(1)

        self.statusbar.SetStatusText("closing..")
        if self.thread.is_alive():
            try:
                self.put_to_stimulus(StimulusMessage.CLOSE_WINDOW)
                self.thread.join(2)
                if self.thread.is_alive():
                    logger.warning("Stimulus still active after close")
                    if isinstance(self.thread, multiprocessing.Process):
                        self.thread.terminate()
                        self.thread.join(1)
            except Exception as err:
                logger.error("Error request close_window to stimulus: %s", err)
        else:
            logger.debug("Stimulus not alive")

        try:
            self.controls_panel.Close(True)
        except Exception as err:
            logger.debug("error close task panel: %s", err, exc_info=True)
        self.graph_panel.Close(True)
        self.statusbar.SetStatusText("")
        self.Close()

    def Hide(self) -> bool:
        logger.debug("MainFrame.Hide()")
        self._show_patient_cams(False)  # always
        self.lj.stop_labjack()
        self.video_timer.Stop()
        self.rest_timer.Stop()
        self.video_status.value = VideoStatus.STOP
        if self.recording:
            self.cams.stop_recording()
        controls_p = self.controls_panel
        cams_p = controls_p.cam_panel
        if cams_p.play.GetValue():
            with wx.EventBlocker(cams_p.play):
                cams_p.play.SetValue(False)
            self.liveFeed()
        if cams_p.rec.GetValue():
            with wx.EventBlocker(cams_p.rec):
                cams_p.rec.SetValue(False)
            self.recordCam()
        # If running a task
        if controls_p.hardware_button.GetValue():
            with wx.EventBlocker(controls_p.hardware_button):
                controls_p.hardware_button.SetValue(False)
            self.liveFeed()
        if controls_p.session_button.GetValue():
            with wx.EventBlocker(controls_p.session_button):
                controls_p.session_button.SetValue(False)
            self.run_task()
        if cams_p.init.GetValue():
            with wx.EventBlocker(cams_p.init):
                controls_p.cam_panel.init.SetValue(False)
            self.initCams()
        self.trial_panel.Hide()
        return super().Hide()

    def update_crop(self, event):
        value = bool(self.controls_panel.cam_panel.crop.GetValue())
        self.cams.update_crop(value)

    def _set_cam_p_for_record_enabled(self, enabled: bool) -> None:
        cam_panel = self.controls_panel.cam_panel
        cam_panel.set_crop.Enable(enabled)
        cam_panel.minRec.Enable(enabled)
        cam_panel.exposure_button.Enable(enabled)
        cam_panel.secRec.Enable(enabled)
        cam_panel.update_settings.Enable(enabled)

    def recordCam(self) -> None:
        trial_panel = self.trial_panel
        controls_panel = self.controls_panel
        cam_panel = controls_panel.cam_panel
        is_rec = cam_panel.rec.GetValue()
        is_task = controls_panel.session_button.GetValue()
        logger.verbose("recordCam(): rec=%s task_button=%s", is_rec, is_task)
        if is_rec or is_task:
            if self.recording:
                logger.debug("already recording")
                return
            self.recording = True
            if self.calibrate:
                controls_panel.session_button.SetLabel("Stop Recording")
                trial_panel.reset(0)
                trial_panel.show()
                self.prepare_file(self.task, self.participant)
                trial_panel.continue_button.Hide()
                controls_panel.hardware_button.Disable()
            if self.task == "all_hardware":
                self.prepare_file(self.task, self.participant)
            self.cams.start_recording(self.base_dir, self.sess_dir, self.path_base, self.count)
            cam_panel.set_crop.Enable(False)
            self._set_cam_p_for_record_enabled(False)
            cam_panel.rec.SetLabel("Stop")
            cam_panel.play.SetLabel("Abort")
            self.liveTimer.Start(self.cameras_live_timer_refresh_delay_ms)
        else:
            if not self.recording:
                return
            self.recording = False
            self.cams.stop_recording()
            cam_panel.rec.SetLabel("Record")
            cam_panel.play.SetLabel("Live")
            self.liveTimer.Stop()
            self._set_cam_p_for_record_enabled(True)
            if self.calibrate:
                controls_panel.hardware_button.Enable()
                controls_panel.session_button.SetLabel("Record Cameras")
                self.trial_panel.rest_timer.Stop()
                # self.trial_panel.hide()  # this also cancel the task/trial 1s timer
                if "face" not in self.task:
                    for p in self.sess_dir.glob("*"):
                        if "Face" in p.name:
                            logger.debug("removing %s", p)
                            p.unlink(missing_ok=True)
                # remove any files that aren't the calibrated files

    def onClick(self, event: mpl.backend_bases.Event) -> None:
        if self.controls_panel.cam_panel.set_crop.GetValue():
            cameras = self._rcp_context.user_config.cameras
            event = typing.cast(mpl.backend_bases.LocationEvent, event)
            self.cam_crop.adjust_crop(
                event, self.image_panel.axes, [cam_item.value for cam_item in cameras], cameras
            )
            self.cam_crop.drawROI(self.image_panel.axes)
            self.image_panel.draw()

    def OnKeyPressed(self, event: wx.KeyEvent) -> None:
        keyCode = event.GetKeyCode()
        # Save the new ROI parameters
        if keyCode in (wx.WXK_RETURN, wx.WXK_NUMPAD_ENTER):
            pass
            # Write the new parameters to the user config file
            # TODO: dead: refering to attributes never assigned
            # if self.controls_panel.cam_panel.set_crop.GetValue():
            #     self.cam_crop.create_crop(self.cam_config, self.camStrList, self.cam_config)
            # file_utils.write_config(self.user_cfg)
            # self.controls_panel.cam_panel.set_crop.SetValue(False)
            # self.widget_panel.Enable(True)
            # self.controls_panel.cam_panel.play.SetFocus()
        # Modify existing ROI parameters
        elif self.controls_panel.cam_panel.set_crop.GetValue() and keyCode in (
            wx.WXK_UP,
            wx.WXK_DOWN,
            wx.WXK_LEFT,
            wx.WXK_RIGHT,
            ord("A"),
            ord("S"),
            wx.WXK_DELETE,
        ):
            self.cam_crop.set_key_crop(self.image_panel.axes, keyCode)
            self.cam_crop.drawROI(self.image_panel.axes)
            self.image_panel.draw()
        # Any other case
        else:
            event.Skip()

    def _start_new_task_trial_panel(self, task: str) -> None:
        controls_panel = self.controls_panel
        controls_panel.update_task(task)
        trial_panel = self.trial_panel = controls_panel.get_trial_panel()
        trial_panel.continue_button.Bind(wx.EVT_TOGGLEBUTTON, lambda _: self.trial_event())
        trial_panel.repeat_trial_button.Bind(wx.EVT_TOGGLEBUTTON, lambda _: self.trial_event())
        trial_panel.add_timer(self.stimulus_timer)
        # first_two_cams = self.cams.camera_settings[:2]
        # if len(first_two_cams) >= 2:
        #     self.patient_cams_view.update_cams_viewed(first_two_cams)
        self.image_panel.draw()
        start_task_but = controls_panel.session_button
        if isinstance(trial_panel, CalibrationPanel):
            self.calibrate = True
            start_task_but.Bind(wx.EVT_TOGGLEBUTTON, lambda _: self.recordCam())
            start_task_but.SetLabel("Record Cameras")
            self._show_patient_cams(True)
        else:
            self.calibrate = False
            start_task_but.Bind(wx.EVT_TOGGLEBUTTON, lambda _: self.run_task())
            start_task_but.SetLabel("Start Task")
        self.video_start, self.video_pause = trial_panel.get_video_buttons()
        if self.video_start is not None:
            self.video_start.Bind(wx.EVT_TOGGLEBUTTON, self.play_instructions)
            assert self.video_pause is not None
            self.video_pause.Bind(wx.EVT_TOGGLEBUTTON, self.pause_instructions)
            if isinstance(trial_panel, (DdkPanel, VowelSpacePanel)):
                trial_panel.syllable_start_video_button.Bind(
                    wx.EVT_TOGGLEBUTTON, self.play_instructions
                )
                trial_panel.syllable_pause_video_button.Bind(
                    wx.EVT_TOGGLEBUTTON, self.pause_instructions
                )
            if isinstance(trial_panel, VowelSpacePanel):
                trial_panel.next_button.Bind(wx.EVT_BUTTON, self.next_trial)

    def init_and_show(self, launch_args: dict[str, Any]) -> None:
        logger.verbose("show(): launch_args=%s", launch_args)
        controls_panel = self.controls_panel
        controls_panel.show_patient_cams_button.Hide()
        self.labjack_scan_rate = None
        self.cams.reset_variables()
        if self.hardware_test:
            # in case of.
            self.put_to_stimulus(StimulusMessage.STOP_HARDWARE_TEST)
            self.hardware_test = False
        self.cam_test.value = False
        self._stimulus_self_exited = False
        self.launch_args = launch_args
        task = self.task = launch_args["task"].strip()
        self.participant = launch_args["participant"]
        self.video_status.value = VideoStatus.NOT_PLAYING
        tasks_cfg = self._rcp_context.tasks_config
        user_cfg = self._rcp_context.user_config
        cams_cfg: config.CamerasDictConfig
        if not self.task or self.task not in tasks_cfg:
            logger.debug("task %r not in tasks_cfg (%s)", self.task, tuple(tasks_cfg))
            args = user_cfg.hardware
            cams_cfg = user_cfg.cameras
            controls_panel.show_cams()
            self.main_framerate = user_cfg.cam_config.framerate
        else:
            logger.debug("populating cameras and hardware configs")
            cams_cfg = config.CamerasDictConfig()
            args = config.HardwareDictConfig()
            self.main_framerate = 0
            task_cfg = tasks_cfg[self.task]
            controls_panel.hide_cams()
            for hard_name in task_cfg.settings:
                if hard_name in user_cfg.hardware:
                    args[hard_name] = user_cfg.hardware[hard_name]
                elif hard_name in user_cfg.cameras:
                    cams_cfg[hard_name] = user_cfg.cameras[hard_name]
                else:
                    logger.warning(
                        "Task %s: unknown hardware name in task settings: %s", task, hard_name
                    )
        hard_gen = ((arg.value, v.labjack_input, "", v.voltage_range) for arg, v in args.items())
        sorted_hardware: tuple[tuple[str, str, str, tuple[float, float]], ...] = tuple(
            sorted(hard_gen, key=lambda item: item[1])
        )
        hardware_lists: HardwareListsType = typing.cast(
            HardwareListsType, tuple(zip(*sorted_hardware))
        )
        self.cams.setup(cams_cfg, user_cfg.cam_config.is_unconnected, self.main_framerate)
        with wx.EventBlocker(controls_panel.cam_panel.init):
            controls_panel.cam_panel.init.SetValue(True)

        self._start_new_task_trial_panel(task)
        trial_panel = self.trial_panel

        self.lj.update_hardware(
            hardware_lists,
            is_grasp=isinstance(trial_panel, ReachGraspPanel),
        )
        self.press_count.value = 0

        start_task_but = controls_panel.session_button
        # will be enabled when cameras are initialized:
        start_task_but.Disable()
        controls_panel.hardware_button.Disable()
        #
        self.participant_monitor.update_screen()
        self._update_task(task)
        self.put_to_stimulus(StimulusMessage.INITIALIZE)

        def cb(error: BaseException | None):
            start_task_but.Enable(self.task != "all_hardware")
            controls_panel.hardware_button.Enable()
            controls_panel.session_button.Enable()
            controls_panel.Enable()
            self.graph_panel.Enable()
            self.Enable()

        # will be enabled when cameras are initialized:
        start_task_but.Disable()
        controls_panel.hardware_button.Disable()
        controls_panel.session_button.Disable()
        controls_panel.Disable()
        self.graph_panel.Disable()
        self.Disable()

        self.initCams(callback=cb)
        self.video_timer.Start(self.patient_monitor_view_refresh_delay_ms)
        self.Show()

    def disable_gui(self, event: wx.Event) -> None:
        handle = event.GetEventObject()
        if handle == self.controls_panel.session_button:
            self.Bind(wx.EVT_TIMER, lambda _: self.run_task(), self.disable_timer)
        if handle == self.controls_panel.hardware_button:
            self.Bind(wx.EVT_TIMER, lambda _: self.hardwareFeed(), self.disable_timer)
        if handle == self.graph_panel.labjack_stream_button:
            self.Bind(wx.EVT_TIMER, self.labjack_stream, self.disable_timer)
        self.Disable()
        self.disable_timer.StartOnce(80)

    def labjack_stream(self, event: wx.Event) -> None:
        self.lj.labjack_stream(event)
        self.Enable()

    def enable_group(self, buttons: list[wx.ToggleButton], value: bool):
        for button in buttons:
            button.Enable(value)
