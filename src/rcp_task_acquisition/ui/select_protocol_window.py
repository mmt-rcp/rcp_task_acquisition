from PySide6 import QtWidgets

from rcp_task_acquisition.core import RcpCore
from rcp_task_acquisition.models.participant import Participant, no_participant
from rcp_task_acquisition.ui.add_participant_window import AddParticipantWindow
from rcp_task_acquisition.ui.hardware_window import HardwareWindow
from rcp_task_acquisition.ui.helpers import call_on_gui, center_window, signals_blocked
from rcp_task_acquisition.ui.task_master_window import TaskMasterWindow
from rcp_task_acquisition.ui.ui_select_protocol_window import Ui_select_protocol_window
from rcp_task_acquisition.utils.camera_utils import CamProcessListCameras
from rcp_task_acquisition.utils.logger import get_logger

logger = get_logger(__name__)


class SelectProtocolWindow(QtWidgets.QMainWindow):
    def __init__(self, *, core: RcpCore):
        super().__init__()
        ui = self.ui = Ui_select_protocol_window()
        ui.setupUi(self)
        self._core = core
        self._main_task = TaskMasterWindow(core=core)
        self._update_hardware_window = HardwareWindow(self, core=core)
        add_patient_window = self._add_patient_window = AddParticipantWindow(core=self._core)
        self.register_core(core)
        ui.select_protocol_button.clicked.connect(self._launch_task)
        ui.protocol_combo.currentIndexChanged.connect(
            lambda: core.select_task(self._selected_task_code)
        )

        def patient_changed():
            patient_id = ui.patient_combo.currentData()
            patient = core.patients.get(patient_id, None)
            core.select_patient(None if Participant.is_no_patient(patient) else patient)

        ui.patient_combo.currentIndexChanged.connect(patient_changed)

        def patient_show_combo(orig=ui.patient_combo.showPopup):
            combo = ui.patient_combo
            for idx in range(combo.count()):
                part_id = combo.itemData(idx)
                part = self._core.patients.get(part_id, None)
                if part is not None and part.is_no_patient(part):
                    part = None
                with signals_blocked(combo):
                    combo.setItemText(idx, "" if part is None else part.display_name)
            orig()

        ui.patient_combo.showPopup = patient_show_combo
        # ui.patient_combo.activated.connect(self._patient_combo_activated)
        ui.add_patient_button.clicked.connect(lambda: add_patient_window.clear_content().show())
        ui.del_patient_button.clicked.connect(self._del_patient)
        ui.modify_patient_button.clicked.connect(
            lambda: add_patient_window.set_patient(self._selected_patient).show()
        )
        ui.patient_details_textEdit.textChanged.connect(self._patient_details_changed)
        ui.update_hardware_button.clicked.connect(self._update_hardware_window.show)
        self._populate()

    def _populate(self):
        ui = self.ui
        ctx = self._core.context
        ui.protocol_combo.clear()
        for task_code in tuple(ctx.tasks_config):
            ui.protocol_combo.addItem(task_code, task_code)
        self._core.select_task(ui.protocol_combo.currentData())
        serials = CamProcessListCameras.get_serials()  # should be in algo thread
        serials += list(map(str, range(4)))
        serials.append("24044011")
        serials.append("24041797")
        self._core.set_available_serials(serials)

    def register_core(self, core: RcpCore) -> None:
        evt = core.events
        evt.patient_added += self._on_patient_added
        evt.patient_removed += self._on_patient_removed
        evt.patient_selected += self._on_patient_selected
        evt.task_selected += self._on_task_selected
        evt.task_exited += self._on_task_exited
        evt.task_launched += self._on_task_launched
        self._main_task.register_core(core)

    @property
    def _selected_task_code(self):
        return self.ui.protocol_combo.currentData()

    @property
    def _selected_patient_id(self):
        return self.ui.patient_combo.currentData()

    @property
    def _selected_patient(self) -> Participant | None:
        patient = self._core.patients.get(self._selected_patient_id, None)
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
    def _on_task_selected(self, task_code: str):
        combo = self.ui.protocol_combo
        with signals_blocked(combo):
            combo.setCurrentIndex(combo.findData(task_code))

    @call_on_gui
    def _on_task_launched(self, task_code: str) -> None:
        self.hide()

    @call_on_gui
    def _on_task_exited(self):
        self.show()

    def _launch_task(self) -> None:
        self.setEnabled(False)

        @call_on_gui
        def cb(error):
            self.setEnabled(True)

        self._core.launch_task(callback=cb)

    def _patient_combo_activated(self):
        combo = self.ui.patient_combo
        idx = combo.currentIndex()
        part: Participant | None
        if idx < 0:
            part = None
        else:
            part = combo.currentData()
        logger.verbose("selected participant: %s", part)
        for idx in range(combo.count()):
            part_id = combo.itemData(idx)
            part = self._core.patients.get(part_id, None)
            if part is not None and part.is_no_patient(part):
                part = None
            combo.setItemText(idx, "" if part is None else part.display_name)
        # def doit():
        #     with signals_blocked(combo):
        #         combo.setCurrentText("" if part is None else f"{part.id}")
        #     # NB: this also reset the current Selection...
        #
        # call_on_gui(doit, force_signal=True)

    def _del_patient(self) -> None:
        patient = self._selected_patient
        if patient is None:
            return
        ret = QtWidgets.QMessageBox.question(
            self, "Confirmation", f"Are you sure you want to delete patient {patient} ?"
        )
        if ret == QtWidgets.QMessageBox.StandardButton.Yes:
            self._core.remove_patient(self._selected_patient_id)

    def _patient_details_changed(self):
        patient = self._selected_patient
        if patient is None:
            return
        txt = self.ui.patient_details_textEdit.toPlainText().strip()
        if txt != patient.diagnosis:
            patient.diagnosis = txt
            self._core.add_patient(patient)  # ensure it's updated in db

    def show(self) -> None:
        center_window(self)
        super().show()

    def close(self) -> bool:
        self._main_task.hide()
        self._main_task.close()
        self._add_patient_window.close()
        return super().close()
