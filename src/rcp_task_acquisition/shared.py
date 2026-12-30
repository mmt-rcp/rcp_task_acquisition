import ctypes
import functools
import multiprocessing as mp
from typing import Any

from rcp_task_acquisition.core_definitions import StopTrialSource
from rcp_task_acquisition.utils.logger import get_logger

logger = get_logger(__name__)


class RcpSharedState:
    def __init__(self) -> None:
        self.button_pressed = mp.Value(ctypes.c_bool, False)
        self.press_count = mp.Value(ctypes.c_int, 0)
        #
        self.grasp_ready = (
            mp.Value(ctypes.c_bool, False),
            mp.Value(ctypes.c_float, 0),
        )
        self.grasp_count = mp.Value(ctypes.c_int, 0)
        self.stimulus_timer = mp.Value(ctypes.c_int, 0)
        self.video_lock = mp.Event()
        self.main_message_queue: mp.Queue[Any] = mp.Queue(maxsize=32)

    def put_to_main(self, data, *, timeout: float = 1):
        self.main_message_queue.put(data, timeout=timeout)


def relay_to_core(func):

    @functools.wraps(func)
    def wrapped(self: "RcpProcInterface", *args, **kwargs):
        shared = self._shared
        if shared is None:
            # local
            func(self, *args, **kwargs)
        else:
            # remote
            raw = (func.__name__, args, kwargs)
            shared.put_to_main(raw)

    return wrapped


class RcpProcInterface:
    _shared: RcpSharedState | None

    def __init__(self, core) -> None:
        from rcp_task_acquisition.core import (
            RcpCore,
        )  # NB: need be after, prevent import cycle error.

        self._core: RcpCore = core  # so to get type hint ok with this.
        self._shared = None

    def __getstate__(self) -> object:
        if self._shared is None:
            return dict(shared=self._core.shared_state)
        else:
            raise RuntimeError("invalid")

    def __setstate__(self, data) -> None:
        self._shared = data["shared"]

    @relay_to_core
    def stimulus_self_exited(self):
        self._core.stop_trial(source=StopTrialSource.STIMULUS, sender="stimulus")

    @relay_to_core
    def video_error(self, error: str):
        self._core.video_error(error)

    @relay_to_core
    def video_stopped(self):
        self._core.video_stopped()

    @relay_to_core
    def ping(self):
        logger.info("PONG")
