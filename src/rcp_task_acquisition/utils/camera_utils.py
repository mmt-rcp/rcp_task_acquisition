import multiprocessing
import queue
import typing

import PySpin
import numpy as np
import pandas as pd

from rcp_task_acquisition.panels.HardwarePanel import logger
from rcp_task_acquisition.utils.logger import get_logger
from rcp_task_acquisition.utils.multiprocess import ProcessWithLogging

logger = get_logger(__name__)


def identify_dropped_frames(timestamp_file, frame_rate):
    """
    Identify dropped frames in a video based on inter-frame intervals.

    Parameters:
        timestamp_file (str): Path to the CSV file containing timestamps in nanoseconds.
        frame_rate (float): Expected frame rate in frames per second.

    Returns:
        frame_count (int): Number of dropped frames.
    """

    # getting frame count from timestamps (less accurate but catches sync issues)
    timestamps_ns = pd.read_csv(timestamp_file)["timestamp"].values[1:]  # Extract timestamp column
    expected_interval = 1e9 / frame_rate
    current_frame = len(timestamps_ns)
    timestamps_ns = np.asarray(timestamps_ns)
    dropped_frame_count = np.sum((np.round(timestamps_ns / expected_interval)) - 1)
    total_frames = current_frame + dropped_frame_count

    # getting frame count by frame count
    frames_list = pd.read_csv(timestamp_file)["frame_id"].values[1:]
    frame_arr = np.asarray(frames_list)
    frame_len = len(frame_arr)
    total_expected = np.max(frame_arr) - np.min(frame_arr) + 1
    missing_count = total_expected - frame_len

    if missing_count <= 0 and dropped_frame_count > 0:
        logger.debug("using timestamps")
        return dropped_frame_count, total_frames, current_frame
    logger.debug("Using frame count")
    return missing_count, frame_len + missing_count, frame_len


class CamProcessListCameras(ProcessWithLogging):
    """
    For some reason the PySpin instance does not like being created on the main thread.
    (it works here and then will cause freezing when trying to run the main gui)
    So our current fix is to put it on its own process

    Attributes:
        cam_serial_numbers (list): a list of the cameras that pyspin can currently
                                   access.
    """

    def __init__(self):
        super().__init__()
        self.cam_queue = multiprocessing.Queue(maxsize=1)

    @classmethod
    def get_serials(cls, *, timeout=5) -> list[str]:
        self = cls()
        self.start()
        self.join(timeout)
        if self.is_alive():
            self.terminate()
            self.join(1)
        try:
            res = self.cam_queue.get(timeout=0.5)
            res = typing.cast(list[str], res)
        except queue.Empty:
            logger.warning("no result from cameras list process")
            res = []
        return res

    def run(self):
        system = PySpin.System.GetInstance()
        cam_list = system.GetCameras()
        count = 0
        serials = []
        for camera in cam_list:
            nodemap_tldevice = camera.GetTLDeviceNodeMap()
            node_device_serial_number = PySpin.CStringPtr(
                nodemap_tldevice.GetNode("DeviceSerialNumber")
            )
            if PySpin.IsReadable(node_device_serial_number):
                serial = node_device_serial_number.GetValue()
                serials.append(serial)
                count += 1
            camera.DeInit()
            del camera
        self.cam_queue.put(serials)
        cam_list.Clear()
        system.ReleaseInstance()
