import ctypes
import enum
import multiprocessing as mp
from collections.abc import Callable
from typing import Protocol

from rcp_task_acquisition.algo import put_to_algo
from rcp_task_acquisition.cameras_frontend import CamerasFrontend
from rcp_task_acquisition.labjack_frontend import LabJackFrontend
from rcp_task_acquisition.models.SerialDevice import SerialDevice
from rcp_task_acquisition.models.participant import Participant, ParticipantIdType, no_participant
from rcp_task_acquisition.task_context import RcpTaskContext
from rcp_task_acquisition.utils import config, constants
from rcp_task_acquisition.utils.logger import get_logger
from rcp_task_acquisition.utils.observable_object import EventHandler, ObservableObject
from rcp_task_acquisition.utils.run_context import RcpRunContext
from rcp_task_acquisition.utils.typing import OkCallback, void_ok_callback
from rcp_task_acquisition.utils.with_handler import ExceptionCatcher

logger = get_logger(__name__)


class TaskHandlerT(Protocol):
    def __call__(self, task_code: str) -> None:
        """Signature for task related handler"""


class ParticipantHandlerT(Protocol):
    def __call__(self, patient: Participant) -> None:
        """Signature for patient related handler"""


class TaskConfiguredT(Protocol):
    def __call__(self, cams: config.CamerasDictConfig, hard: config.HardwareDictConfig) -> None:
        """When task is launched"""


class RcpCoreEvents(ObservableObject):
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


class CoreState(str, enum.Enum):
    IDLE = "idle"
    TASK_LAUNCHED = "task_launched"
    TASK_RUNNING = "task_running"
    TASK_TRIAL_RUNNING = "task_trial_running"


err_catcher = ExceptionCatcher(logger=logger)


class RcpCore:
    def __init__(self, rcp_context: RcpRunContext):
        self.events = RcpCoreEvents()
        self._ctx = rcp_context
        self._state = CoreState.IDLE
        self._selected_task_code: str | None = None
        self._selected_patient: Participant | None = None
        self._patients: dict[ParticipantIdType | None, Participant] = {
            None: no_participant,
        }
        self.hardware_test_running: bool = False
        self._available_serials: list[str] = []
        self.main_framerate = 0
        #
        self.button_pressed = mp.Value(ctypes.c_bool, False)
        self.press_count = mp.Value(ctypes.c_int, 0)
        #
        self.grasp_ready = (
            mp.Value(ctypes.c_bool, False),
            mp.Value(ctypes.c_float, 0),
        )
        self.grasp_count = mp.Value(ctypes.c_int, 0)
        #
        self._serial_dev = SerialDevice()
        self._labjack = LabJackFrontend(
            constants.PLOT_LENGTH,  # todo: pass length from config
            button_pressed=self.button_pressed,
            press_count=self.press_count,
            grasp_ready=self.grasp_ready,
        )
        self._cams_front = CamerasFrontend(rcp_context=rcp_context, ser_dev=self._serial_dev)
        self._task_run_ctx = RcpTaskContext()

    @property
    def context(self) -> RcpRunContext:
        return self._ctx

    @property
    def state(self) -> CoreState:
        return self._state

    @property
    def labjack(self) -> LabJackFrontend:
        return self._labjack

    @property
    def cams_frontend(self) -> CamerasFrontend:
        return self._cams_front

    def set_available_serials(self, serials: list[str]):
        self._available_serials = serials

    @property
    def available_serials(self) -> list[str]:
        return self._available_serials

    def ensure_state(self, desired: CoreState | tuple[CoreState, ...]):
        if self._state != desired:
            raise ValueError(f"invalid current state: {self._state} vs desired: {desired}")

    def ensure_hardware_running(self, running: bool):
        if self.hardware_test_running != running:
            raise ValueError(f"hardware_running")

    @property
    def patients(self) -> dict[ParticipantIdType | None, Participant]:
        return self._patients

    def select_patient(self, patient: Participant | None) -> None:
        prev, self._selected_patient = self._selected_patient, patient
        if prev == patient:
            return
        logger.info("patient selected: %s", patient)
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

    def add_patient(self, patient: Participant, *, select: bool = False) -> None:
        prev = self._patients.get(patient.id, None)
        if prev is None:
            logger.info("adding patient: %s", patient)
        else:
            logger.info("updating patient: %s", patient)
        self._patients[patient.id] = patient
        # self.events.patients_updated()
        self.events.patient_added(patient)
        if select:
            self.select_patient(patient)

    def remove_patient(self, patient_id: ParticipantIdType) -> None:
        patient = self._patients.pop(patient_id, None)
        if patient is None:
            return
        selected = self._selected_patient
        logger.info("removed patient: %s", patient)
        self.events.patient_removed(patient)
        if selected is not None and selected.id == patient_id:
            self.select_patient(None)

    def select_task(self, task_code: str | None) -> None:
        prev, self._selected_task_code = self._selected_task_code, task_code
        if prev == task_code:
            return
        logger.info("task selected: %s", task_code)
        self.events.task_selected(task_code)

    @property
    def tasks_list(self) -> list[str]:
        return self._ctx.tasks_config.keys_as_str()

    @property
    def task_code(self) -> str | None:
        return self._selected_task_code

    @put_to_algo
    def launch_task(self, *, callback: OkCallback = void_ok_callback) -> None:
        try:
            self._launch_task()
        except BaseException as err:
            callback(err)
        else:
            callback(None)

    def _launch_task(self) -> None:
        task_code = self._selected_task_code
        if task_code is None:
            raise ValueError("selected task not set")
        self.ensure_state(CoreState.IDLE)
        patient = self._selected_patient
        if patient is None:
            patient = no_participant
        logger.info("launching task: %s with patient %s", task_code, patient)
        ctx = self._ctx
        task_cfg = ctx.tasks_config.get(task_code, None)
        user_cfg = ctx.user_config
        cams_cfg: config.CamerasDictConfig
        task_hard_cfg: config.HardwareDictConfig
        if task_cfg is None:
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
        logger.info(
            "prepared task %s with cams %s and hardware %s",
            task_code,
            cams_cfg.keys_as_str(),
            task_hard_cfg.keys_as_str(),
        )
        self._state = CoreState.TASK_LAUNCHED
        with err_catcher:
            self._labjack.update_hardware(cams_cfg, task_hard_cfg)
            self._labjack.update_streams(task_hard_cfg.keys_as_str())
        with err_catcher:
            self._cams_front.setup(
                cams_cfg, user_cfg.cam_config.is_unconnected, self.main_framerate
            )
            self._cams_front.initialize()
        self._task_run_ctx = RcpTaskContext(
            task_code=task_code,
            cameras=cams_cfg,
            hardware=task_hard_cfg,
        )
        self.events.task_launched(task_code)
        self.events.task_configured(cams_cfg, task_hard_cfg)

    def start_task(self) -> None:
        selected = self._selected_task_code
        if selected is None:
            raise ValueError("selected task not set")
        self._serial_dev.init_serial()
        self.ensure_state(CoreState.TASK_LAUNCHED)
        self._state = CoreState.TASK_RUNNING
        logger.info("started task: %s", selected)
        self.events.task_started(selected)

    @put_to_algo
    def start_trial(self) -> None:
        self.ensure_state(CoreState.TASK_RUNNING)
        self.ensure_hardware_running(False)
        with err_catcher:
            self._cams_front.startAq()
        self._state = CoreState.TASK_TRIAL_RUNNING
        logger.info("started trial")
        self.events.trial_started()

    @put_to_algo
    def stop_trial(self) -> None:
        self.ensure_state(CoreState.TASK_TRIAL_RUNNING)
        self._cams_front.stopAq()
        self._labjack.stop_labjack()
        self._state = CoreState.TASK_RUNNING
        logger.info("stopped trial")
        self.events.trial_stopped()

    @put_to_algo
    def stop_task(self) -> None:
        if self._state == CoreState.TASK_TRIAL_RUNNING:
            self.stop_trial()
        if not self.hardware_test_running:
            self._serial_dev.close()
        self._state = CoreState.TASK_LAUNCHED
        logger.info("stopped task")
        self.events.task_stopped()

    @put_to_algo
    def exit_task(self) -> None:
        logger.info("exiting task")
        if self._state in {CoreState.TASK_TRIAL_RUNNING, CoreState.TASK_RUNNING}:
            self.stop_task()
        self.stop_hardware_test()
        self._state = CoreState.IDLE
        logger.info("exited task")
        self.events.task_exited()

    def start_hardware_test(self) -> None:
        if self._state == CoreState.TASK_TRIAL_RUNNING:
            raise ValueError(f"hardware test refused when trial running")
        self._start_hard_test()

    @put_to_algo
    def _start_hard_test(self):
        if self.hardware_test_running:
            return
        logger.info("starting hardware test")
        self.hardware_test_running = True
        self._labjack.start_labjack()
        self._cams_front.startAq()
        self.events.hardware_test_started()

    @put_to_algo
    def stop_hardware_test(self) -> None:
        if not self.hardware_test_running:
            return
        logger.info("stopping hardware test")
        self.hardware_test_running = False
        self._labjack.stop_labjack()
        self._cams_front.stopAq()
        self.events.hardware_test_stopped()
