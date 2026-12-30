import dataclasses
from math import isfinite

import math
import pytest

from rcp_task_acquisition.core import RcpCore
from rcp_task_acquisition.core_definitions import CoreState
from rcp_task_acquisition.models.participant import no_participant, Participant
from rcp_task_acquisition.utils.dict import dataclass_to_dict


def test_normal_empty(rcp_core):
    assert rcp_core.state == CoreState.IDLE
    assert rcp_core.selected_patient is None
    assert rcp_core.task_code == ""
    assert rcp_core.patients == {None: no_participant}


def test_add_patient(rcp_core):
    part = Participant(id="patient_id")
    rcp_core.add_patient(part)
    assert rcp_core.selected_patient is None
    rcp_core.add_patient(part, select=True)
    assert rcp_core.selected_patient is part
    assert rcp_core.load_db() == []
    #
    part.age = 33
    part.first_name = "foo"
    part.last_name = "bar"
    part.diagnosis = "diagnosis"
    rcp_core.add_patient(part, save_db=True)
    loaded = rcp_core.load_db()
    assert len(loaded) == 1
    assert loaded[0] == part


def test_remove_patient(rcp_core, patient1):
    rcp_core.add_patient(patient1, save_db=True, select=True)  # ensure saved
    assert rcp_core.load_db() == [patient1]
    rcp_core.remove_patient(patient1.id)
    assert rcp_core.selected_patient is None
    assert rcp_core.load_db() == []


@pytest.mark.parametrize("field", [f.name for f in dataclasses.fields(Participant)])
def test_update_patient(rcp_core, patient1, field):
    value = getattr(patient1, field)
    if isinstance(value, (int, float)):
        if math.isfinite(value):
            value += 1
        else:
            if math.isnan(value):
                value = 4
            elif value < 0:
                value = -1
            else:
                value = 1
    else:
        # assume str
        value += "foobar"
    setattr(patient1, field, value)
    rcp_core.add_patient(patient1, save_db=True)
    assert rcp_core.load_db() == [patient1]
