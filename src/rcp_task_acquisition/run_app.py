import multiprocessing
import os
import shlex

import sys
from typing import Callable

from rcp_task_acquisition import cmdline
from rcp_task_acquisition.utils.run_context import RcpRunContext
from rcp_task_acquisition.utils.task_acquisistion_version import __version__ as app_version
from rcp_task_acquisition.utils import constants, logging, config, trial


def prepare_run_app(*, target_run_app: Callable[[RcpRunContext], int | None]) -> int | None:

    args = cmdline.parse_args()

    cfg_dir = args.config_dir
    if cfg_dir is None:
        cfg_dir = constants.DEFAULT_CONFIG_DIR_PATH

    console_start_log_level = (
        os.getenv("RCP_CONSOLE_LOG_LEVEL", "INFO") if args.log_level is None else args.log_level
    )
    logging.setup_logging(
        multiprocess_enabled=True,
        date_format=logging.DateTimeFormats.hour_time_precise,
        time_precision=3,
        console_handler_level=console_start_log_level,
    )

    logger = logging.get_verbose_logger("rcp")
    logger.notice("Starting application.. version=%s python=%s", app_version, sys.executable)
    logger.debug("start cmdline=%s", shlex.join(sys.argv))
    logger.debug("start env:\n%s", "\n".join(f"{k}={v!r}" for k, v in os.environ.items()))

    logger.info("Loading config from %s", cfg_dir)
    task_cfg: config.RcpTasksGroupConfig
    try:
        user_cfg_data, tasks_cfg_data = config.load_rcp_config(cfg_dir)
        user_cfg = user_cfg_data[0]
        task_cfg = tasks_cfg_data[0]
    except Exception as err:
        # save_err = err
        logger.error("Could not load config from %s: %s", cfg_dir, err)
        logger.notice("Using temporary config..")
        user_cfg = config.RcpUserConfig(
            unitRef="unitME", RawDataDir=str(constants.DEFAULT_RAW_DATA_DIR)
        )
        task_cfg = config.RcpTasksGroupConfig()  # type: ignore

    log_file_path = trial.get_new_log_file(
        base_dir=user_cfg.RawDataDir,
        unit_serial=user_cfg.unitRef,
    )
    log_q_listener = logging.get_log_queue_listener()
    if log_q_listener is not None:
        logger.verbose("adding file handler to %s", log_file_path)
        log_q_listener.add_file_handler(
            log_file_path,
            formatter=logging.PreciseTimeFormatter(
                logging.MULTIPROC_LOG_FORMAT,
                datefmt=logging.DateTimeFormats.hour_time_precise,
                time_precision=3,
            ),
        )

    rcp_context = RcpRunContext(
        config_dir=cfg_dir, user_config=user_cfg, tasks_config=task_cfg, run_dir=args.run_dir
    )

    rc: int | None = -1
    try:
        # if user_cfg_data is None:
        #     # logger.error("Exiting given config load failed.")
        #     return 1
        rc = target_run_app(rcp_context)
        logger.verbose("app main loop returned %s", rc)
        return rc
    except KeyboardInterrupt:
        logger.notice("interrupted by user / keyboard interrupt from:", exc_info=True)
        rc = 1
    except SystemExit as err:
        logger.notice("interrupted by system exit from:", exc_info=True)
        rc = err.code or 1  # type: ignore
    except BaseException as err:
        logger.exception("Fatal error: %s", err)
        rc = 255
    finally:
        (logger.success if rc == 0 else logger.error)("exiting application with exitcode=%s", rc)
        logger.debug("closing log manager..")
        try:
            logging.stop_multiproc_logging()
        finally:
            # logging.setup_logging()
            try:
                ctx = multiprocessing.get_context()
                mgr = ctx.Manager()
                # logger.info("ctx=%s mgr=%s", ctx, mgr)
                # logger.info("%s - %s", vars(ctx), vars(mgr))
                mgr.shutdown()
            except BaseException as err:  # noqa
                # logger.exception("while shutting down multiproc manager: %s", err)
                pass
    return rc
