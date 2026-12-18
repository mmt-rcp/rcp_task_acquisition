import dataclasses
from pathlib import Path

from rcp_task_acquisition.utils import constants
from rcp_task_acquisition.utils.config import RcpTasksGroupConfig, RcpUserConfig, load_rcp_config
from rcp_task_acquisition.utils.logger import get_logger

logger = get_logger(__name__)


@dataclasses.dataclass(kw_only=True)
class RcpRunContext:
    base_dir: Path = constants.REPO_BASE_DIR  # for "database" files, and also default RawDataDir
    # should be todo: put it in user config file

    run_dir: Path = constants.DEFAULT_RUN_DIR

    config_dir: Path = constants.DEFAULT_CONFIG_DIR_PATH

    user_config: RcpUserConfig
    tasks_config: RcpTasksGroupConfig

    @classmethod
    def load_from_dir(cls, config_dir: Path) -> "RcpRunContext":
        user_cfg_data, tasks_cfg_data = load_rcp_config(config_dir)
        user_cfg = user_cfg_data[0]
        task_cfg = tasks_cfg_data[0]
        rcp_context = cls(
            config_dir=config_dir,
            user_config=user_cfg,
            tasks_config=task_cfg,
        )
        return rcp_context
