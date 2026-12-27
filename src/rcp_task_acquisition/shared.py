import ctypes
import multiprocessing as mp
from typing import Any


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
