from PySide6 import QtWidgets
from typing_extensions import Self

from rcp_task_acquisition.core import RcpCore
from rcp_task_acquisition.models.participant import Participant, no_participant
from rcp_task_acquisition.ui.ui_add_participant_window import Ui_add_participant_window


class AddParticipantWindow(QtWidgets.QMainWindow):
    def __init__(self, parent: QtWidgets.QWidget | None = None, *, core: RcpCore):
        super().__init__(parent)
        self._core = core
        ui = self.ui = Ui_add_participant_window()
        ui.setupUi(self)
        ui.add_patient_button.clicked.connect(self._add_patient)

    def _add_patient(self) -> None:
        ui = self.ui
        patient_id = ui.id_line_edit.text().strip()
        last_name = ui.last_name_line_edit.text().strip()
        first_name = ui.first_name_line_edit.text().strip()
        age = ui.age_line_edit.text().strip()
        diagnosis = ui.diagnosis_line_edit.text().strip()
        err = None
        if not patient_id or not last_name or not first_name:
            err = "Patient Data empty"
        elif not age.isnumeric():
            err = "Age must be a positive integer"
        if err is not None:
            QtWidgets.QMessageBox.warning(self, "Error", err)
            return
        patient = Participant(
            id=patient_id,
            last_name=last_name,
            first_name=first_name,
            age=int(age),
            diagnosis=diagnosis,
        )
        try:
            self._core.add_patient(patient, select=True, save_db=True)
        except Exception as err:
            QtWidgets.QMessageBox.warning(self, "Error", f"Could not add patient: {err}")
            return
        self.hide()

    def clear_content(self) -> Self:
        ui = self.ui
        ui.id_line_edit.setEnabled(True)
        for widget in ui.centralwidget.children():
            if isinstance(widget, QtWidgets.QLineEdit):
                widget.setText("")
        return self

    def set_patient(self, patient: Participant | None) -> Self:
        if Participant.is_no_patient(patient):
            self.clear_content()
        else:
            assert isinstance(patient, Participant)
            ui = self.ui
            ui.id_line_edit.setText(str(patient.id))
            ui.id_line_edit.setEnabled(False)
            ui.first_name_line_edit.setText(patient.first_name)
            ui.last_name_line_edit.setText(patient.last_name)
            s_age = str(patient.age)
            ui.age_line_edit.setText(s_age)
            ui.diagnosis_line_edit.setText(patient.diagnosis)
        return self
