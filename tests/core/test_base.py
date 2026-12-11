from rcp_task_acquisition.core import RcpCore, CoreState


def test_normal_empty(rcp_core):
    assert rcp_core.state == CoreState.IDLE
    assert rcp_core.selected_patient is None
    assert rcp_core.task_code is None
    # assert rcp_core.patients == []
