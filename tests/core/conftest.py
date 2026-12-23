import pytest

from rcp_task_acquisition.algo import Algo
from rcp_task_acquisition.core import RcpCore
from rcp_task_acquisition.models.participant import Participant
from rcp_task_acquisition.utils import config
from rcp_task_acquisition.utils.run_context import RcpRunContext


@pytest.fixture
def algo():
    Algo.start_algo_thread()
    try:
        yield
    finally:
        Algo.stop_algo_thread()


@pytest.fixture
def rcp_core(algo, tmp_path):
    base_dir = tmp_path.joinpath("base_dir")
    cfg_dir = base_dir.joinpath("config_files")
    run_dir = base_dir.joinpath("run_dir")
    ctx = RcpRunContext(
        base_dir=base_dir,
        config_dir=cfg_dir,
        user_config=config.RcpUserConfig(),
        run_dir=run_dir,
        tasks_config=config.RcpTasksGroupConfig(),
    )
    core = RcpCore(rcp_context=ctx)
    try:
        yield core
    finally:
        core.exit_task()


@pytest.fixture
def patient1(rcp_core):
    part = Participant(
        id="part1",
    )
    rcp_core.add_patient(part)
    return part
