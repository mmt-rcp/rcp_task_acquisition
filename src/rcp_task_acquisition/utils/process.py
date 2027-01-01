import os
import platform
import warnings

from rcp_task_acquisition.utils import win_os
from rcp_task_acquisition.utils.logger import get_logger

logger = get_logger(__name__)


def set_high_prio_linux():
    before = os.getpriority(os.PRIO_PROCESS, os.getpid())
    try:
        os.setpriority(os.PRIO_PROCESS, os.getpid(), -15)
    except Exception as err:
        logger.warning("Could not set current process to high prio: %s", err)
    after = os.getpriority(os.PRIO_PROCESS, os.getpid())
    logger.debug("New nice value: %s -> %s", before, after)
    if after < before:
        logger.verbose("Successfully set current process to high prio")


def set_high_prio_windows(
    *,
    win32api=win_os.win32api,
    win32process=win_os.win32process,
    win32con=win_os.win32con,  # noqa
):
    if win32api is None:
        raise RuntimeError("win32api cannot be None")
    pid = win32api.GetCurrentProcessId()
    handle = win32api.OpenProcess(win32con.PROCESS_ALL_ACCESS, True, pid)
    try:
        win32process.SetPriorityClass(-1, win32process.HIGH_PRIORITY_CLASS)
        # SetPriorityClass: returns None
    except Exception as err:
        logger.warning("Could not set current process to high prio: %s", err)
    else:
        logger.verbose("Successfully set current process to high prio")
    finally:
        win32api.CloseHandle(handle)


def set_high_prio():
    match platform.system():
        case "Windows":
            set_high_prio_windows()
        case "Linux":
            set_high_prio_linux()
        case _ as plat_sys:
            warnings.warn(f"set_high_prio not implemented on {plat_sys}", UserWarning)
