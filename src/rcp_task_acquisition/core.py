import enum
from collections.abc import Callable
from typing import Protocol, TypeVar

from rcp_task_acquisition.algo import Algo
from rcp_task_acquisition.models.participant import Participant, ParticipantIdType, no_participant
from rcp_task_acquisition.utils.config import RcpTasksGroupConfig
from rcp_task_acquisition.utils.logger import get_logger
from rcp_task_acquisition.utils.observable_object import EventHandler, ObservableObject
from rcp_task_acquisition.utils.run_context import RcpRunContext

logger = get_logger(__name__)

HandlerT = TypeVar("HandlerT")


class ProtHandlerT(Protocol[HandlerT]):
    __call__: HandlerT  # noqa

    __iadd__: Callable[[HandlerT], None]
    __isub__: Callable[[HandlerT], None]


class VoidHandler(Protocol):
    def __call__(self) -> None:
        """Void signature"""


class TaskHandlerT(Protocol):
    def __call__(self, task_code: str) -> None:
        """Signature for task related handler"""


class ParticipantHandlerT(Protocol):
    def __call__(self, patient: Participant) -> None:
        """Signature for patient related handler"""


class RcpCoreEvents(ObservableObject):
    task_selected: EventHandler[Callable[[str | None], None]]

    # patients_updated: EventHandler[Callable[[], None]]
    patient_selected: EventHandler[Callable[[Participant | None], None]]
    patient_added: ParticipantHandlerT
    patient_removed: ParticipantHandlerT

    task_launched: TaskHandlerT
    task_started: EventHandler
    trial_started: EventHandler
    trial_stopped: EventHandler
    task_stopped: EventHandler
    task_exited: EventHandler


class CoreState(str, enum.Enum):
    IDLE = "idle"
    TASK_LAUNCHED = "task_launched"
    TASK_RUNNING = "task_running"
    TASK_TRIAL_RUNNING = "task_trial_running"


class RcpCore:
    def __init__(self, rcp_context: RcpRunContext):
        self.events = RcpCoreEvents()
        Algo.start_algo_thread()
        self._selected_task_code: str | None = None
        self._selected_patient: Participant | None = None
        self._ctx = rcp_context
        self._patients: dict[ParticipantIdType | None, Participant] = {
            None: no_participant,
        }
        self._tasks_config: RcpTasksGroupConfig = RcpTasksGroupConfig()
        self._state = CoreState.IDLE
        #
        # self._labjack = LabjackFrontend()

    @property
    def context(self) -> RcpRunContext:
        return self._ctx

    @property
    def state(self) -> CoreState:
        return self._state

    def ensure_state(self, desired: CoreState):
        if self._state != desired:
            raise ValueError(f"invalid current state: {self._state} vs desired: {desired}")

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
        return list(self._tasks_config)

    @property
    def task_code(self) -> str | None:
        return self._selected_task_code

    def launch_task(self) -> None:
        selected = self._selected_task_code
        if selected is None:
            raise ValueError("selected task not set")
        self.ensure_state(CoreState.IDLE)
        patient = self._selected_patient
        if patient is None:
            patient = no_participant
        logger.info("launching task: %s with patient %s", selected, patient)
        self._state = CoreState.TASK_LAUNCHED
        self.events.task_launched(selected)

    def start_task(self) -> None:
        selected = self._selected_task_code
        if selected is None:
            raise ValueError("selected task not set")
        self.ensure_state(CoreState.TASK_LAUNCHED)
        self._state = CoreState.TASK_RUNNING
        logger.info("started task: %s", selected)
        self.events.task_started()

    def start_trial(self) -> None:
        self.ensure_state(CoreState.TASK_RUNNING)
        self._state = CoreState.TASK_TRIAL_RUNNING
        logger.info("started trial")
        self.events.trial_started()

    def stop_trial(self) -> None:
        self.ensure_state(CoreState.TASK_TRIAL_RUNNING)
        self._state = CoreState.TASK_RUNNING
        logger.info("stopped trial")
        self.events.trial_stopped()

    def stop_task(self) -> None:
        if self._state == CoreState.TASK_TRIAL_RUNNING:
            self.stop_trial()
        self._state = CoreState.TASK_LAUNCHED
        logger.info("stopped task")
        self.events.task_stopped()

    def exit_task(self) -> None:
        if self._state in {CoreState.TASK_TRIAL_RUNNING, CoreState.TASK_RUNNING}:
            self.stop_task()
        self._state = CoreState.IDLE
        logger.info("exited task")
        self.events.task_exited()

    def start_hardware_test(self) -> None:
        logger.info("starting hardware test")

    def stop_hardware_test(self) -> None:
        logger.info("stopping hardware test")
