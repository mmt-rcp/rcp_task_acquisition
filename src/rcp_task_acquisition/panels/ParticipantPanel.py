from pathlib import Path

import wx
import wx.lib.scrolledpanel as scrolled

from rcp_task_acquisition.models.ParticipantDatabase import ParticipantDatabase
from rcp_task_acquisition.models.participant import Participant, ParticipantIdType
from rcp_task_acquisition.utils.logger import get_logger
from rcp_task_acquisition.utils.run_context import RcpRunContext

logger = get_logger(__name__)


class ParticipantPanel:
    def __init__(self, parent: wx.Panel | None = None, *, rcp_context: RcpRunContext):
        self._rcp_context = rcp_context
        wx_size = wx.Size(525, 250)
        self.dialog = wx.Dialog(
            parent, id=wx.ID_ANY, title="Add Participant", size=wx_size, pos=wx.DefaultPosition
        )
        self.panel = scrolled.ScrolledPanel(self.dialog, -1, style=wx.SUNKEN_BORDER)
        self.panel.SetupScrolling(
            scroll_x=False, scroll_y=False, scrollToTop=False, scrollIntoView=False
        )
        vertical_sizer = wx.BoxSizer(wx.VERTICAL)

        vertical_sizer.Add(self._setup_data(), 0, wx.ALIGN_CENTER_HORIZONTAL | wx.TOP, 15)
        vertical_sizer.Add(self._setup_buttons(), 0, wx.ALIGN_CENTER_HORIZONTAL | wx.TOP, 15)
        self.panel.SetSizerAndFit(vertical_sizer)
        self.participant_id: ParticipantIdType = ""

    @property
    def database_path(self) -> Path:
        return self._rcp_context.base_dir.joinpath("database")

    def _setup_data(self):
        id_text = wx.StaticText(self.panel, label="Id:")
        self.id_box = wx.TextCtrl(self.panel, size=wx.Size(150, -1), style=wx.TE_LEFT, value="")
        first_name_text = wx.StaticText(self.panel, label="First Name:")
        self.first_name_box = wx.TextCtrl(
            self.panel, size=wx.Size(150, -1), style=wx.TE_LEFT, value=""
        )
        last_name_text = wx.StaticText(self.panel, label="Last Name:")
        self.last_name_box = wx.TextCtrl(
            self.panel, size=wx.Size(150, -1), style=wx.TE_LEFT, value=""
        )
        age_text = wx.StaticText(self.panel, label="Age:")
        self.age_box = wx.TextCtrl(self.panel, size=wx.Size(150, -1), style=wx.TE_LEFT, value="")
        diagnosis_text = wx.StaticText(self.panel, label="Diagnosis:")
        self.diagnosis_box = wx.TextCtrl(
            self.panel, size=wx.Size(150, -1), style=wx.TE_LEFT, value=""
        )

        row_sizer = wx.GridBagSizer(6, 6)
        row_sizer.Add(id_text, pos=(0, 0), span=(1, 1), flag=wx.ALIGN_RIGHT | wx.ALL, border=5)
        row_sizer.Add(self.id_box, pos=(0, 1), span=(1, 2), flag=wx.ALIGN_LEFT | wx.ALL, border=5)
        row_sizer.Add(
            first_name_text, pos=(1, 0), span=(1, 1), flag=wx.ALIGN_RIGHT | wx.ALL, border=5
        )
        row_sizer.Add(
            self.first_name_box, pos=(1, 1), span=(1, 2), flag=wx.ALIGN_LEFT | wx.ALL, border=5
        )
        row_sizer.Add(
            last_name_text, pos=(1, 3), span=(1, 1), flag=wx.ALIGN_RIGHT | wx.ALL, border=5
        )
        row_sizer.Add(
            self.last_name_box, pos=(1, 4), span=(1, 2), flag=wx.ALIGN_LEFT | wx.ALL, border=5
        )
        row_sizer.Add(age_text, pos=(2, 0), span=(1, 1), flag=wx.ALIGN_RIGHT | wx.ALL, border=5)
        row_sizer.Add(self.age_box, pos=(2, 1), span=(1, 2), flag=wx.ALIGN_LEFT | wx.ALL, border=5)
        row_sizer.Add(
            diagnosis_text, pos=(2, 3), span=(1, 1), flag=wx.ALIGN_RIGHT | wx.ALL, border=5
        )
        row_sizer.Add(
            self.diagnosis_box, pos=(2, 4), span=(1, 2), flag=wx.ALIGN_LEFT | wx.ALL, border=5
        )
        return row_sizer

    def _setup_buttons(self):

        self.continue_button = wx.Button(self.panel, label="Add Participant", size=wx.Size(100, -1))
        self.cancel_end_button = wx.Button(self.panel, label="Cancel", size=wx.Size(100, -1))
        self.cancel_end_button.Bind(wx.EVT_BUTTON, self.cancel_event)
        self.continue_button.Bind(wx.EVT_BUTTON, self.add_event)
        row_sizer = wx.GridBagSizer(6, 6)

        row_sizer.Add(
            self.continue_button,
            pos=(0, 0),
            span=(2, 3),
            flag=wx.ALIGN_CENTER_HORIZONTAL | wx.ALL,
            border=5,
        )
        row_sizer.Add(
            self.cancel_end_button,
            pos=(0, 3),
            span=(2, 3),
            flag=wx.ALIGN_CENTER_HORIZONTAL | wx.ALL,
            border=5,
        )
        return row_sizer

    def cancel_event(self, event: wx.Event) -> None:
        self.dialog.Close()

    def show_error(self):
        error = wx.MessageDialog(None, "Participant ID Required", "Error", wx.OK | wx.ICON_WARNING)
        error.ShowModal()
        error.Close()

    def add_event(self, event: wx.Event) -> None:
        participant_id = self.id_box.GetValue()
        if participant_id == "":
            self.show_error()
            return
        first_name = self.first_name_box.GetValue()
        last_name = self.last_name_box.GetValue()
        age = self.age_box.GetValue().strip()
        if age.isnumeric():
            age = int(age)
        elif age == "":
            age = 0
        else:
            logger.warning("expected numeric age, got %r", age)
            age = 0
        diagnosis = self.diagnosis_box.GetValue()

        participantDB = ParticipantDatabase()
        participantDB.connect(self.database_path)
        add_success, participant_id = participantDB.add_participant(
            participant_id, first_name, last_name, age, diagnosis
        )
        participantDB.close()

        if not add_success:
            logger.debug("Error adding participant")
            error = wx.MessageDialog(
                None, "Participant ID in use, please use different ID", "", wx.OK | wx.ICON_WARNING
            )
            error.ShowModal()
            error.Close()

        else:
            self.participant_id = participant_id
            self.dialog.Close()
            self.first_name_box.SetValue("")
            self.last_name_box.SetValue("")
            self.age_box.SetValue("")
            self.diagnosis_box.SetValue("")
            self.id_box.SetValue("")

    def show(self):
        self.dialog.ShowModal()

    def get_all_participants(self) -> tuple[list[str], list[Participant]]:
        db = ParticipantDatabase()
        db.connect(self.database_path)
        participant_list = db.get_participants_list()
        db.close()
        display_list = []
        for participant in participant_list:
            id_str = f"Id: {participant.id}"
            first = participant.first_name
            if first is not None:
                id_str += f", First Name: {first}"
            last = participant.last_name
            if last is not None:
                id_str += f", Last Name: {last}"
            display_list.append(id_str)
        return display_list, participant_list

    def remove_participant(self, participant_id: ParticipantIdType) -> None:
        logger.debug("removing participant %r", participant_id)
        db = ParticipantDatabase()
        db.connect(self.database_path)
        db.remove_participant(participant_id)
        db.close()
