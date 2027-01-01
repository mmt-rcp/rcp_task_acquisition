import logging
import platform

import pytest

from rcp_task_acquisition.utils.process import set_high_prio


@pytest.mark.xfail
def test_set_high_prio(caplog):
    with caplog.at_level(logging.DEBUG):
        set_high_prio()
    if platform.system() in {"Windows", "Linux"}:
        assert "Successfully set current process to high prio" in caplog.text
