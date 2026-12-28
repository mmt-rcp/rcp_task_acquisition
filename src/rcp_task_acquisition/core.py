import datetime
import enum
import functools
import importlib
import multiprocessing as mp
import queue
import shutil
import threading
import time
from collections.abc import Callable
from datetime import timezone
from pathlib import Path
from typing import Protocol, ParamSpec, TypeVar, Generic, Concatenate, Any

import math

import numpy as np

from rcp_task_acquisition.algo import put_to_algo
from rcp_task_acquisition.cameras_frontend import CamerasFrontend
from rcp_task_acquisition.labjack_frontend import LabJackFrontend
from rcp_task_acquisition.models.ParticipantDatabase import ParticipantDatabase
from rcp_task_acquisition.models.SerialDevice import SerialDevice
from rcp_task_acquisition.models.StimulusThread import StimulusResponse
from rcp_task_acquisition.models.participant import Participant, ParticipantIdType, no_participant
from rcp_task_acquisition.shared import RcpSharedState
from rcp_task_acquisition.stimulus_frontend import StimulusFrontend
from rcp_task_acquisition.task_context import RcpTaskContext
from rcp_task_acquisition.tasks.definitions import TaskTrialClassConfig
from rcp_task_acquisition.utils import config, constants, file_utils
from rcp_task_acquisition.utils.task_acquisistion_version import __version__
from rcp_task_acquisition.utils.logger import get_logger
from rcp_task_acquisition.utils.observable_object import EventHandler, ObservableObject
from rcp_task_acquisition.utils.run_context import RcpRunContext
from rcp_task_acquisition.utils.typing import OkCallback, void_ok_callback, SharedEvent
from rcp_task_acquisition.utils.with_handler import ExceptionCatcher

logger = get_logger(__name__)


def _import_for_side_effect():
    importlib.import_module("rcp_task_acquisition.tasks_definitions")


_import_for_side_effect()


class TaskHandlerT(Protocol):
    def __call__(self, task_code: str) -> None:
        """Signature for task related handler"""


class ParticipantHandlerT(Protocol):
    def __call__(self, patient: Participant) -> None:
        """Signature for patient related handler"""


class TaskConfiguredT(Protocol):
    def __call__(self, cams: config.CamerasDictConfig, hard: config.HardwareDictConfig) -> None:
        """When task is launched"""


class VideoStartedT(Protocol):
    def __call__(self, video: Path, index: int = 0) -> None:
        """When video playing is started"""


class RcpCoreEvents(ObservableObject):
    app_exited: EventHandler

    admin_id_changed: EventHandler[Callable[[str], None]]
    task_selected: EventHandler[Callable[[str | None], None]]

    # patients_updated: EventHandler[Callable[[], None]]
    patient_selected: EventHandler[Callable[[Participant | None], None]]
    patient_added: ParticipantHandlerT
    patient_removed: ParticipantHandlerT

    task_configured: TaskConfiguredT
    task_launched: TaskHandlerT
    task_started: TaskHandlerT

    trial_started: EventHandler
    trial_stopped: EventHandler

    task_stopped: EventHandler
    task_exited: EventHandler

    hardware_test_started: EventHandler
    hardware_test_stopped: EventHandler

    patient_cams_hidden: EventHandler
    patient_cams_shown: EventHandler

    video_playing: VideoStartedT
    video_stopped: Callable[[int], None]


class CoreState(str, enum.Enum):
    IDLE = "idle"  # in launch window
    TASK_LAUNCHED = "task_launched"  # in task master window
    TASK_RUNNING = "task_running"  # task started
    TASK_TRIAL_RUNNING = "task_trial_running"  # trial started/running
    EXIT = "exit"


class StopTrialSource(str, enum.Enum):
    OPERATOR = "operator"
    STIMULUS = "stimulus"


err_catcher = ExceptionCatcher(logger=logger)


P = ParamSpec("P")
R = TypeVar("R")


def perform_with_callback(
    func: Callable[P, None],
):
    @functools.wraps(func)
    def wrapped(self: "RcpCore", *args, callback: OkCallback = void_ok_callback, **kwargs) -> None:
        try:
            func(self, *args, **kwargs)  # type: ignore
        except BaseException as err:
            logger.exception("%s failed: %s", func.__name__, err)
            callback(err)
        else:
            callback(None)

    return wrapped


class RcpCore:
    def __init__(self, rcp_context: RcpRunContext):
        self.events = RcpCoreEvents()
        self._ctx = rcp_context
        self._state = CoreState.IDLE
        self._administrator_id = ""
        self._selected_task_code: str = ""
        self._selected_patient: Participant | None = None
        self._patients: dict[ParticipantIdType | None, Participant] = {
            None: no_participant,
        }
        self.hardware_test_running: bool = False
        self._available_serials: list[str] = []
        self.main_framerate = 0
        self._video_playing_index: int = -1
        #
        shared = self._shared_state = RcpSharedState()
        self._message_handler_thread = threading.Thread(
            target=self._handle_message_queue, daemon=True
        )
        self._message_handler_thread.start()
        #
        self._serial_dev = SerialDevice()
        self._lj_msg = None
        self._labjack_tense_sent = False
        self._labjack_path_base_sent = False
        self._labjack_path_base_sent_perf_c = math.nan
        self._labjack = LabJackFrontend(
            constants.PLOT_LENGTH,  # todo: pass length from config
            button_pressed=shared.button_pressed,
            press_count=shared.press_count,
            grasp_ready=shared.grasp_ready,
        )
        self._cams_front = CamerasFrontend(rcp_context=rcp_context)
        self._task_exiting = False
        self._task_run_ctx = RcpTaskContext(patient=no_participant)
        self._stimulus_frontend = StimulusFrontend(shared=shared)
        self._stimulus_frontend.start()

    def _handle_message_queue(self):
        logger.info("starting handling messages")
        get = self._shared_state.main_message_queue.get
        while True:
            try:
                raw = get(timeout=1)
            except queue.Empty:
                continue
            logger.debug("received message: %s", raw)
            if raw is None:
                break
            if isinstance(raw, StimulusResponse):
                if raw == StimulusResponse.STIMULUS_SELF_EXITED:
                    self.stop_trial(source=StopTrialSource.STIMULUS, sender="stimulus")
                elif raw in {
                    StimulusResponse.VIDEO_STOPPED,
                    # StimulusResponse.VIDEO_ERROR,
                }:
                    self.events.video_stopped(self._video_playing_index)
                    self._video_playing_index = -1
                else:
                    logger.error("unhandled stimulus response: %s", raw)
            else:
                logger.error("unhandled stimulus response: %r", raw)

    def _create_metadata(self, meta: dict[str, Any]):
        user_cfg = self._ctx.user_config
        cameras_meta = {}

        meta["version"] = str(__version__)
        meta["actual_scan_rate"] = self._labjack.scan_rate
        meta["framerate"] = user_cfg.cam_config.framerate
        meta["framerate_decrease_factor"] = user_cfg.cam_config.framerate_decrease_factor

        for cam_d in self._cams_front.cam_dict.values():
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

        task_ctx = self._task_run_ctx
        start_datetime = task_ctx.start_time
        meta["StartTime_Local"] = start_datetime.strftime(constants.DATETIME_FORMAT)
        meta["StartTime_UTC"] = start_datetime.astimezone(timezone.utc).strftime(
            constants.DATETIME_FORMAT
        )
        meta["administrator_id"] = self.administrator_id
        patient = self._selected_patient
        if patient is None:
            patient = no_participant
        meta["participant_id"] = patient.id
        meta["participant_details"] = patient.diagnosis

        task_code = task_ctx.task_code
        meta["task"] = task_code
        task_settings = self._ctx.tasks_config.get(task_code)
        if task_settings is None:
            logger.warning("no task settings for task %r", task_code)
        meta["task_settings"] = None if task_settings is None else task_settings.settings
        file_utils.write_metadata(meta, task_ctx.metapath)

    @property
    def context(self) -> RcpRunContext:
        return self._ctx

    @property
    def task_run_ctx(self) -> RcpTaskContext:
        return self._task_run_ctx

    @property
    def session_nbr(self) -> int:
        return self._task_run_ctx.session_nbr

    @property
    def trial_nbr(self) -> int:
        return self._task_run_ctx.trial_nbr

    @property
    def state(self) -> CoreState:
        return self._state

    @property
    def labjack(self) -> LabJackFrontend:
        return self._labjack

    @property
    def cams_frontend(self) -> CamerasFrontend:
        return self._cams_front

    @property
    def stimulus_frontend(self) -> StimulusFrontend:
        return self._stimulus_frontend

    def set_available_serials(self, serials: list[str]):
        self._available_serials = serials

    @property
    def available_serials(self) -> list[str]:
        return self._available_serials

    def ensure_state(self, desired: CoreState) -> None:
        if self._state != desired:
            raise ValueError(f"invalid current state: {self._state} vs desired: {desired}")

    def ensure_hardware_running(self, running: bool) -> None:
        if self.hardware_test_running != running:
            raise ValueError(f"hardware_running {self.hardware_test_running} != desired {running}")

    @put_to_algo
    @perform_with_callback
    def exit_app(self, *, callback: OkCallback = void_ok_callback) -> None:
        match self._state:
            case CoreState.EXIT:
                return
            case CoreState.IDLE:
                pass
            case _:
                self.exit_task(force=True)
        self._stimulus_frontend.request_stop()
        self._serial_dev.close()
        self._cams_front.deinitialize()
        self._labjack.stop_labjack()
        self._shared_state.put_to_main(None)
        self._state = CoreState.EXIT
        self.events.app_exited()

    @property
    def patient_database_path(self) -> Path:
        return self._ctx.run_dir.joinpath("database")

    @property
    def _patients_db(self) -> ParticipantDatabase:
        db = ParticipantDatabase()
        db.connect(self.patient_database_path)
        return db

    @property
    def patients(self) -> dict[ParticipantIdType | None, Participant]:
        return self._patients

    def get_patient_by_id(self, patient_id: ParticipantIdType | None) -> Participant | None:
        if not patient_id:
            return None
        return self._patients.get(patient_id)

    @property
    def administrator_id(self) -> str:
        return self._administrator_id

    def set_administrator(self, administrator_id: str) -> None:
        prev, self._administrator_id = self._administrator_id, administrator_id
        if prev != self._administrator_id:
            self.events.admin_id_changed(administrator_id)

    def select_patient(self, patient: Participant | None) -> None:
        prev, self._selected_patient = self._selected_patient, patient
        if prev == patient:
            return
        logger.info("patient selected: %s", patient)
        self._task_run_ctx.patient = no_participant if patient is None else patient
        self.events.patient_selected(patient)

    @property
    def selected_patient(self) -> Participant | None:
        patient = self._selected_patient
        if Participant.is_no_patient(patient):
            return None
        return patient

    @property
    def _ensured_patient(self) -> Participant:
        patient = self._selected_patient
        if Participant.is_no_patient(patient):
            raise ValueError("selected patient not set")
        assert patient is not None
        return patient

    def load_db(self) -> list[Participant]:
        with self._patients_db as db:
            patients = db.get_participants_list()
        for patient in patients:
            self.add_patient(patient, save_db=False)
        return patients

    def add_patient(
        self, patient: Participant, *, select: bool = False, save_db: bool = False
    ) -> None:
        prev = self._patients.get(patient.id, None)
        if prev is None:
            logger.info("adding patient: %s", patient)
            use = "add"
        else:
            use = "upd"
            logger.info("updating patient: %s", patient)
        self._patients[patient.id] = patient
        if save_db:
            with self._patients_db as db:
                if use == "add":
                    inserted, patient_id = db.add_participant(
                        patient.id,
                        patient.first_name,
                        patient.last_name,
                        patient.age,
                        patient.diagnosis,
                    )
                    if not inserted:
                        raise ValueError("A patient with same id already exists")
                else:
                    db.update_patient(patient)
        # self.events.patients_updated()
        self.events.patient_added(patient)
        if select:
            self.select_patient(patient)

    def remove_patient(self, patient_id: ParticipantIdType) -> None:
        patient = self._patients.pop(patient_id, None)
        if patient is None:
            return
        selected = self._selected_patient
        with self._patients_db as db:
            db.remove_participant(patient_id)
        logger.info("removed patient: %s", patient)
        self.events.patient_removed(patient)
        if selected is not None and selected.id == patient_id:
            self.select_patient(None)

    def select_task(self, task_code: str) -> None:
        prev, self._selected_task_code = self._selected_task_code, task_code
        if prev == task_code:
            return
        logger.info("task selected: %s", task_code)
        self.events.task_selected(task_code)

    @property
    def tasks_list(self) -> list[str]:
        return self._ctx.tasks_config.keys_as_str()

    @property
    def task_code(self) -> str:
        return self._selected_task_code

    @put_to_algo
    @perform_with_callback
    def launch_task(self, *, callback: OkCallback = void_ok_callback) -> None:
        task_code = self._selected_task_code
        self.ensure_state(CoreState.IDLE)
        patient = self._selected_patient
        if patient is None:
            patient = no_participant
        task_class_config = TaskTrialClassConfig.get_task_trial_config(task_code)
        if task_class_config is None:
            raise RuntimeError(f"Missing TaskTrialClassConfig for {task_code}")
        logger.info("launching task: %s with patient %s", task_code, patient)
        ctx = self._ctx
        task_cfg = ctx.tasks_config.get(task_code, None)
        user_cfg = ctx.user_config
        cams_cfg: config.CamerasDictConfig
        task_hard_cfg: config.HardwareDictConfig
        if task_cfg is None:
            logger.warning("no task cfg for %r", task_code)
            cams_cfg = user_cfg.cameras
            task_hard_cfg = ctx.user_config.hardware
        else:
            cams_cfg = config.CamerasDictConfig()  # type: ignore
            task_hard_cfg = config.HardwareDictConfig()  # type: ignore
            for hard_name in task_cfg.settings:
                if hard_name in user_cfg.hardware:
                    task_hard_cfg[hard_name] = user_cfg.hardware[hard_name]
                elif hard_name in user_cfg.cameras:
                    cams_cfg[hard_name] = user_cfg.cameras[hard_name]
                else:
                    logger.warning("unhandled hardware: %r", hard_name)

            assert task_hard_cfg.keys_as_str() == task_cfg.settings[: len(task_hard_cfg)]

        logger.info(
            "prepared task %s with cams %s and hardware %s",
            task_code,
            cams_cfg.keys_as_str(),
            task_hard_cfg.keys_as_str(),
        )
        self._serial_dev.init_serial()
        self._state = CoreState.TASK_LAUNCHED
        task_ctx = self._task_run_ctx = RcpTaskContext(
            patient=patient,
            task_code=task_code,
            cameras=cams_cfg,
            hardware=task_hard_cfg,
            class_config=task_class_config,
        )
        self._labjack.set_array_value(np.nan)
        with err_catcher:
            self._labjack.update_hardware(cams_cfg, task_hard_cfg)
            # self._labjack.update_streams(task_hard_cfg.keys_as_str())
        with err_catcher:
            self._cams_front.setup(
                cams_cfg, user_cfg.cam_config.is_unconnected, self.main_framerate
            )
            self._cams_front.initialize()
        #
        self._prepare_session()
        self._stimulus_frontend.set_task(task_code)
        if task_ctx.is_calibration():
            self.show_patient_cameras()
        #
        self.events.task_launched(task_code)
        self.events.task_configured(cams_cfg, task_hard_cfg)

    @put_to_algo
    @perform_with_callback
    def start_task(self, *, callback: OkCallback = void_ok_callback) -> None:
        selected = self._selected_task_code
        if selected is None:
            raise ValueError("selected task not set")
        self.ensure_state(CoreState.TASK_LAUNCHED)
        self._prepare_session()
        self._serial_dev.init_serial()
        self._start_labjack()
        with self._stimulus_frontend.set_wait_command_completed(True, timeout=5):
            self._stimulus_frontend.start_task()
        logger.info("started task: %s", selected)
        task_ctx = self._task_run_ctx
        task_ctx.task_start_perf_c = time.perf_counter()
        task_ctx.start_time = datetime.datetime.now()
        task_ctx.sessions_cnt += 1
        task_ctx.trial_nbr = 1
        task_ctx.trials_cnt = 0
        task_ctx.step_nbr = 1
        task_ctx.sess_dir.mkdir(parents=True, exist_ok=True)
        meta = file_utils.metadata_template()
        self._create_metadata(meta)
        csv_path = task_ctx.sess_dir.joinpath(f"{task_ctx.path_base}_labjack.txt")
        self._labjack.put_csv(csv_path)
        self._state = CoreState.TASK_RUNNING
        self.events.task_started(selected)

    def _prepare_session(self) -> None:
        ctx = self._ctx
        task_ctx = self._task_run_ctx
        patient = task_ctx.patient
        cls_config = task_ctx.class_config
        logger.verbose("prepare_file called: task=%s patient=%s", cls_config.code, patient)
        user_cfg = ctx.user_config
        unit_ref = user_cfg.unitRef
        date_string = datetime.datetime.now(tz=datetime.timezone.utc).strftime("%Y%m%d")

        if cls_config.is_calibration():
            calibrate_path = Path(user_cfg.RawDataDir).parent
            base_dir = Path(calibrate_path, "CalibrationData", date_string)
            prev_expt_list = [p for p in base_dir.glob("*")]
            file_count = len(prev_expt_list) + 1
            sess_string = "%s_%03d" % (cls_config.code, file_count)
            sess_dir = Path(base_dir, sess_string)
            if not sess_dir.exists():
                sess_dir.mkdir(parents=True, exist_ok=True)
            date_string = datetime.datetime.utcnow().strftime("%Y%m%d")
            path_base = f"{date_string}_{user_cfg.unitRef}_{sess_string}"
            meta_name = f"{path_base}_metadata.yaml"
            metapath = Path(sess_dir, meta_name)
        else:
            base_dir = Path(ctx.user_config.RawDataDir, patient.id, date_string)
            prev_expt_list = (
                [v for v in base_dir.glob("*") if v.is_dir()] if base_dir.exists() else []
            )
            file_count = len(prev_expt_list) + 1
            sess_string = f"{cls_config.path_part}{file_count:03d}"
            sess_dir = Path(base_dir, sess_string)
            path_base = f"{patient.id}_{date_string}_{sess_string}_{unit_ref}"
            meta_name = f"{path_base}_metadata.yaml"
            metapath = Path(sess_dir, meta_name)
        task_ctx.base_dir = base_dir
        task_ctx.date_string = date_string
        task_ctx.session_nbr = file_count
        task_ctx.sess_dir = sess_dir
        task_ctx.path_base = path_base
        task_ctx.metapath = metapath
        logger.notice("prepared new metapath: %s", metapath)

    @put_to_algo
    @perform_with_callback
    def start_trial(self, task_state, *, callback: OkCallback = void_ok_callback) -> None:
        self.ensure_state(CoreState.TASK_RUNNING)
        self.ensure_hardware_running(False)
        task_ctx = self._task_run_ctx
        task_ctx.metapath.parent.mkdir(parents=True, exist_ok=True)
        task_ctx.trial_start_perf_c = time.perf_counter()
        with err_catcher:
            self._cams_front.start_recording(
                task_ctx.base_dir, task_ctx.sess_dir, task_ctx.path_base, task_ctx.trial_nbr
            )
            self._serial_dev.begin_streaming(self.session_nbr, self.trial_nbr)
        with self._stimulus_frontend.set_wait_command_completed(True, timeout=5):
            self._stimulus_frontend.start_trial(task_state)
        self._state = CoreState.TASK_TRIAL_RUNNING
        logger.info("started trial")
        self.events.trial_started()

    @put_to_algo
    @perform_with_callback
    def stop_trial(
        self,
        source: StopTrialSource = StopTrialSource.OPERATOR,
        *,
        callback: OkCallback = void_ok_callback,
        sender: str = "NA",
    ) -> None:
        logger.info("stopping trial ; sender=%s", sender)
        self.ensure_state(CoreState.TASK_TRIAL_RUNNING)
        task_ctx = self._task_run_ctx
        task_ctx.trial_nbr += 1
        task_ctx.trials_cnt += 1
        with err_catcher:
            self._serial_dev.end_streaming()
        with err_catcher:
            self._cams_front.stopAq()
        with err_catcher:
            with self._stimulus_frontend.set_wait_command_completed(True, timeout=5):
                self._stimulus_frontend.stop_trial()
        with err_catcher:
            stimulus_results = self._stimulus_frontend.get_task_results()
            logger.verbose("task stimulus results: %s", stimulus_results)
            task_ctx = self._task_run_ctx
            metadata = file_utils.read_metadata(task_ctx.metapath)
            if "trial_data" not in metadata or metadata["trial_data"] is None:
                # logger.warning("no trial data")
                metadata["trial_data"] = {}
            metadata["trial_data"].update(stimulus_results)
            end_time = datetime.datetime.now()
            metadata["EndTime_Local"] = end_time.strftime(constants.DATETIME_FORMAT)
            metadata["EndTime_UTC"] = end_time.astimezone(timezone.utc).strftime(
                constants.DATETIME_FORMAT
            )
            metadata["task_notes"] = task_ctx.notes
            file_utils.write_metadata(metadata, task_ctx.metapath)
        self._state = CoreState.TASK_RUNNING
        logger.info("stopped trial")
        self.events.trial_stopped()

    @put_to_algo
    @perform_with_callback
    def stop_task(self, *, callback: OkCallback = void_ok_callback) -> None:
        logger.info("stopping task")
        state_on_entry = self._state
        task_ctx = self._task_run_ctx
        if state_on_entry == CoreState.TASK_TRIAL_RUNNING:
            with err_catcher:
                self.stop_trial(sender="stop_task")
        if not self.hardware_test_running:
            with err_catcher:
                self._serial_dev.close()
            with err_catcher:
                self._labjack.stop_labjack()
        self.stop_video()
        if state_on_entry in {CoreState.TASK_TRIAL_RUNNING, CoreState.TASK_RUNNING}:
            with err_catcher:
                metadata = file_utils.read_metadata(task_ctx.metapath)
                file_utils.write_metadata(metadata, task_ctx.metapath)
        self._state = CoreState.TASK_LAUNCHED
        logger.info("stopped task")
        self.events.task_stopped()

    @property
    def task_exiting(self) -> bool:
        return self._task_exiting

    @put_to_algo
    def discard_task_results(self) -> None:
        path = self._task_run_ctx.sess_dir
        if path != Path() and path.exists():
            logger.verbose("deleting %s", path)
            shutil.rmtree(path)
        else:
            logger.verbose("sess dir %s not exists", path)

    @put_to_algo
    def set_task_notes(self, notes: str) -> None:
        self._task_run_ctx.notes = notes
        metapath = self._task_run_ctx.metapath
        with err_catcher:
            metadata = file_utils.read_metadata(metapath)
            metadata["task_notes"] = notes
            file_utils.write_metadata(metadata, metapath)

    @put_to_algo
    @perform_with_callback
    def exit_task(
        self, *, callback: OkCallback = void_ok_callback, task_notes: str = "", force: bool = False
    ) -> None:
        logger.info("exiting task")
        match self._state:
            case CoreState.TASK_TRIAL_RUNNING | CoreState.TASK_RUNNING:
                self.stop_task()
                has_sessions = self._task_run_ctx.has_sessions()
                # must get value after stop_task
            case _:
                has_sessions = False
        if self.hardware_test_running:
            self.stop_hardware_test()
        self._labjack.stop_labjack()  # nb: after stop_hardware_test() on purpose.
        self._task_exiting = has_sessions
        self.hide_patient_cameras()  # always
        if not has_sessions:
            self._state = CoreState.IDLE
            logger.info("exited task")
            self.events.task_exited()

    def _start_labjack(self) -> None:
        self._labjack_tense_sent = False
        self._labjack_path_base_sent = False
        self._labjack.start_labjack()
        logger.debug("labjack started")

    def update_labjack_stream(self) -> None:
        if self._state not in {CoreState.TASK_RUNNING, CoreState.TASK_TRIAL_RUNNING}:
            return
        if self._labjack_tense_sent:
            return
        if math.isnan(self._labjack.array_view[-1]):
            return
        self._update_labjack_stream()

    @put_to_algo(log=False)
    def _update_labjack_stream(self) -> None:
        if self._labjack_tense_sent:
            return
        ser_dev = self._serial_dev
        if not self._labjack_path_base_sent:
            ser_dev.send_path_base(self._task_run_ctx.path_base)
            self._labjack_path_base_sent = True
            self._labjack_path_base_sent_perf_c = time.perf_counter()
            return
        if time.perf_counter() - self._labjack_path_base_sent_perf_c > 2:
            ser_dev.tense_pulse()
            self._labjack_tense_sent = True

    @put_to_algo
    @perform_with_callback
    def start_hardware_test(self, *, callback: OkCallback = void_ok_callback) -> None:
        if self._state == CoreState.TASK_TRIAL_RUNNING:
            raise ValueError(f"hardware test refused when trial running")
        if self.hardware_test_running:
            return
        logger.info("starting hardware test")
        self.hardware_test_running = True
        self._serial_dev.init_serial()
        self._start_labjack()
        self._cams_front.startAq()
        self._stimulus_frontend.start_hardware_test()
        self._serial_dev.begin_streaming(0, 0)
        self.events.hardware_test_started()

    @put_to_algo
    @perform_with_callback
    def stop_hardware_test(self, *, callback: OkCallback = void_ok_callback) -> None:
        if not self.hardware_test_running:
            return
        logger.info("stopping hardware test")
        self._stimulus_frontend.stop_hardware_test()
        self._serial_dev.end_streaming()
        if self._state in {CoreState.IDLE, CoreState.TASK_LAUNCHED}:
            self._labjack.stop_labjack()
        self._cams_front.stopAq()
        # self._serial_dev.close()  keeping connected
        if not self._task_run_ctx.is_calibration():
            self.hide_patient_cameras()  # always
        self.hardware_test_running = False
        self.events.hardware_test_stopped()

    @put_to_algo
    def tense_pulse(self) -> None:
        self._serial_dev.tense_pulse()

    def show_patient_cameras(self) -> None:
        self._stimulus_frontend.hide()
        self.events.patient_cams_shown()

    def hide_patient_cameras(self) -> None:
        self._stimulus_frontend.show()
        self.events.patient_cams_hidden()

    @put_to_algo
    def play_video(self, path: Path, *, index: int = 0) -> None:
        # todo: check not already playing ?
        if not path.is_absolute():
            path = Path(self._ctx.user_config.VideoDir, path)
        self._stimulus_frontend.play_video(path)
        self._video_playing_index = index
        self.events.video_playing(path, index=index)

    @put_to_algo
    def stop_video(self) -> None:
        self._stimulus_frontend.stop_video()

    @put_to_algo
    def pause_video(self, paused: bool) -> None:
        self._stimulus_frontend.set_video_pause(paused)
