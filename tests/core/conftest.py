import pytest

from rcp_task_acquisition.core import RcpCore
from rcp_task_acquisition.utils import config
from rcp_task_acquisition.utils.run_context import RcpRunContext


@pytest.fixture
def rcp_core():
    ctx = RcpRunContext(
        user_config=config.RcpUserConfig(),
        tasks_config=config.RcpTasksGroupConfig(),
    )
    core = RcpCore(rcp_context=ctx)
    try:
        yield core
    finally:
        core.exit_task()
