import time
from PySide6 import QtWidgets

from rcp_task_acquisition.core import RcpCore
from rcp_task_acquisition.core_definitions import CoreState
from rcp_task_acquisition.models.participant import Participant, no_participant, ParticipantIdType
from rcp_task_acquisition.tasks_definitions.all_hardware import all_hardware_task_config
from rcp_task_acquisition.ui.add_participant_window import AddParticipantWindow
from rcp_task_acquisition.ui.hardware_window import HardwareWindow
from rcp_task_acquisition.ui.helpers import call_on_gui, center_window, signals_blocked
from rcp_task_acquisition.ui.task_master_window import TaskMasterWindow
from rcp_task_acquisition.ui.ui_select_protocol_window import Ui_select_protocol_window
from rcp_task_acquisition.utils.camera_utils import CamProcessListCameras
from rcp_task_acquisition.utils.logger import get_logger
from rcp_task_acquisition.utils.observable_object import (
    register_events_callbacks,
    unregister_events_callbacks,
)

logger = get_logger(__name__)


class SelectProtocolWindow(QtWidgets.QMainWindow):
    """Main selection window"""

    def __init__(self, *, core: RcpCore) -> None:
        super().__init__()
        ui = self.ui = Ui_select_protocol_window()
        ui.setupUi(self)
        self._core = core
        self._main_task = TaskMasterWindow(core=core)
        self._update_hardware_window = HardwareWindow(self, core=core)
        add_patient_window = self._add_patient_window = AddParticipantWindow(core=core)
        self.register_core(core)

        ui.admin_lineEdit.textChanged.connect(self._admin_changed)
        ui.select_protocol_button.clicked.connect(self._launch_task)
        ui.protocol_combo.currentIndexChanged.connect(
            lambda: core.select_task(self._selected_task_code)
        )

        def patient_changed() -> None:
            combo = ui.patient_combo
            patient_id = combo.currentData()
            if patient_id is None:
                combo.setCurrentText("")
            patient = core.patients.get(patient_id, None)
            core.select_patient(None if Participant.is_no_patient(patient) else patient)

        ui.patient_combo.currentIndexChanged.connect(patient_changed)

        def hide_popup(orig=ui.patient_combo.hidePopup) -> None:
            orig()
            combo = ui.patient_combo
            idx = combo.currentIndex()
            patient_id = combo.currentData()
            patient = self._core.patients.get(patient_id, None)
            patient = Participant.filter_no_participant(patient)
            combo.setItemText(idx, "" if patient is None else patient.id)

        ui.patient_combo.hidePopup = hide_popup

        def patient_show_combo(orig=ui.patient_combo.showPopup) -> None:
            combo = ui.patient_combo
            for idx in range(combo.count()):
                part_id = combo.itemData(idx)
                patient = self._core.patients.get(part_id, None)
                patient = Participant.filter_no_participant(patient)
                combo.setItemText(idx, "No Patient" if patient is None else patient.display_name)
            orig()

        ui.patient_combo.showPopup = patient_show_combo
        ui.add_patient_button.clicked.connect(lambda: add_patient_window.clear_content().show())
        ui.del_patient_button.clicked.connect(self._del_patient)
        ui.modify_patient_button.clicked.connect(
            lambda: add_patient_window.set_patient(self._selected_patient).show()
        )
        ui.patient_details_textEdit.textChanged.connect(self._patient_details_changed)
        ui.update_hardware_button.clicked.connect(self._update_hardware_window.show)
        self._populate()

    def _populate(self) -> None:
        ui = self.ui
        ctx = self._core.context
        ui.protocol_combo.clear()
        for task_code in tuple(ctx.tasks_config):
            ui.protocol_combo.addItem(task_code, task_code)
        all_hard_code = all_hardware_task_config.code
        if all_hard_code not in ctx.tasks_config:
            logger.debug("auto-adding %r to possible tasks", all_hard_code)
            ui.protocol_combo.addItem(all_hard_code, all_hard_code)
        self._core.select_task(ui.protocol_combo.currentData())
        serials = CamProcessListCameras.get_serials()  # should be in algo thread
        self._core.set_available_serials(serials)

    def _events_callbacks(self, core: RcpCore):
        evt = core.events
        return (
            (evt.app_exited, self._on_app_exited),
            (evt.admin_id_changed, self._on_admin_id_changed),
            (evt.patient_added, self._on_patient_added),
            (evt.patient_removed, self._on_patient_removed),
            (evt.patient_selected, self._on_patient_selected),
            (evt.task_selected, self._on_task_selected),
            (evt.task_exited, self._on_task_exited),
            (evt.task_launched, self._on_task_launched),
        )

    def register_core(self, core: RcpCore) -> None:
        register_events_callbacks(self._events_callbacks(core))
        self._main_task.register_core(core)

    def unregister_core(self, core: RcpCore) -> None:
        self._main_task.unregister_core(core)
        unregister_events_callbacks(self._events_callbacks(core))

    @property
    def _selected_task_code(self) -> str:
        return self.ui.protocol_combo.currentData()

    @property
    def _selected_patient(self) -> Participant | None:
        patient = self._core.patients.get(self.ui.patient_combo.currentData(), None)
        return None if Participant.is_no_patient(patient) else patient

    @call_on_gui
    def _on_patient_selected(self, patient: Participant | None) -> None:
        combo = self.ui.patient_combo
        idx = combo.findData(None if patient is None else patient.id)
        with signals_blocked(combo):
            combo.setCurrentIndex(idx)
            combo.setItemText(idx, "" if patient is None else patient.id)
        diagnosis = self.ui.patient_details_textEdit
        with signals_blocked(diagnosis):
            diagnosis.setText("" if patient is None else patient.diagnosis)

    @call_on_gui
    def _on_app_exited(self) -> None:
        self.hide()
        self.close()

    @call_on_gui
    def _on_admin_id_changed(self, admin_id: str) -> None:
        line = self.ui.admin_lineEdit
        if line.text().strip() != admin_id:
            line.setText(admin_id)

    @call_on_gui
    def _on_patient_added(self, patient: Participant) -> None:
        combo = self.ui.patient_combo
        idx = combo.findData(patient.id)
        if idx < 0:
            combo.addItem(patient.id, patient.id)
        else:
            if idx == combo.currentIndex():
                before = self.ui.patient_details_textEdit.toPlainText().strip()
                if before != patient.diagnosis:
                    self.ui.patient_details_textEdit.setText(patient.diagnosis)

    @call_on_gui
    def _on_patient_removed(self, patient: Participant) -> None:
        combo = self.ui.patient_combo
        idx = combo.findData(patient.id)
        with signals_blocked(combo):
            combo.removeItem(idx)

    @call_on_gui
    def _on_task_selected(self, task_code: str) -> None:
        combo = self.ui.protocol_combo
        with signals_blocked(combo):
            combo.setCurrentIndex(combo.findData(task_code))

    @call_on_gui
    def _on_task_launched(self, task_code: str) -> None:
        self.hide()

    @call_on_gui
    def _on_task_stopped(self) -> None:
        pass

    @call_on_gui
    def _on_task_exited(self) -> None:
        self.show()

    def _launch_task(self) -> None:
        self.setEnabled(False)
        t0 = time.perf_counter()

        @call_on_gui
        def cb(error) -> None:
            t1 = time.perf_counter()
            logger.verbose("task launched in %.3fs", t1 - t0)
            self.setEnabled(True)

        self._core.launch_task(callback=cb)

    def _del_patient(self) -> None:
        patient = self._selected_patient
        if patient is None:
            return
        ret = QtWidgets.QMessageBox.question(
            self, "Confirmation", f"Are you sure you want to delete patient {patient} ?"
        )
        if ret == QtWidgets.QMessageBox.StandardButton.Yes:
            self._core.remove_patient(patient.id)

    def _admin_changed(self) -> None:
        admin_id = self.ui.admin_lineEdit.text().strip()
        self._core.set_administrator(admin_id)

    def _patient_details_changed(self) -> None:
        patient = self._selected_patient
        if patient is None:
            return
        txt = self.ui.patient_details_textEdit.toPlainText().strip()
        if txt != patient.diagnosis:
            patient.diagnosis = txt
            self._core.add_patient(patient, save_db=True)  # ensure it's updated in db

    def show(self) -> None:
        center_window(self, proportion=(0.5, 0.5))
        super().show()

    def close(self) -> bool:
        self._main_task.hide()
        self._main_task.close()
        self._add_patient_window.close()
        self._update_hardware_window.close()
        return super().close()
