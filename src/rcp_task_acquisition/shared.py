import ctypes
import multiprocessing as mp


class RcpSharedState:
    def __init__(self):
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
