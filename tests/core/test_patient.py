import dataclasses

import pytest
from anyio import pytest_plugin

from rcp_task_acquisition.models.participant import Participant


@pytest.fixture
def patient1():
    return Participant(id="patient1")


@pytest.fixture
def patient2():
    return Participant(id="patient2")


def test_equality(patient1, patient2):
    assert patient1 == patient1
    assert patient2 == patient2
    assert patient1 != patient2
    assert patient2 != patient1
    patient1.id = patient2.id
    assert patient1 == patient2
    assert patient2 == patient1
    for field in dataclasses.fields(patient1):
        new_val = 123
        setattr(patient1, field.name, new_val)
        assert patient2 != patient1
        setattr(patient2, field.name, new_val)
        assert patient2 == patient1
