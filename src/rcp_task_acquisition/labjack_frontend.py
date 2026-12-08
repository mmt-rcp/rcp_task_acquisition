import ctypes
import multiprocessing as mp
from typing import Protocol

from rcp_task_acquisition.utils import config
from rcp_task_acquisition.utils.logger import get_logger
from rcp_task_acquisition.utils.observable_object import ObservableObject

logger = get_logger(__name__)


class StreamUpdatedEvent(Protocol):
    def __call__(self, streams: list[str]):
        """When LabJack "streams" are updated"""


class LabJackEvents(ObservableObject):
    streams_updated: StreamUpdatedEvent


class LabJackFrontend:
    def __init__(self):
        self.hardware_indices = (
            mp.Value(ctypes.c_int, -1),
            mp.Value(ctypes.c_int, -1),
            mp.Value(ctypes.c_int, -1),
        )
        self._cams_cfg = config.CamerasDictConfig()
        self._hard_cfg = config.HardwareDictConfig()
        self.events = LabJackEvents()

    def update_hardware(self, cams: config.CamerasDictConfig, hard: config.HardwareDictConfig):
        self._cams_cfg = cams
        self._hard_cfg = hard
        for ind in self.hardware_indices:
            ind.value = -1
        self.update_streams(hard.keys_as_str())

    def update_streams(self, streams: list[str]):
        options = self._hard_cfg.keys_as_str()
        # options.insert(0, "")
        hard_idx = 0
        for stream in streams:
            if hard_idx >= len(self.hardware_indices):
                # logger.debug("Got extra stream names than what we support: %s", streams)
                break
            if stream == "":
                continue
            try:
                option_idx = options.index(stream)
            except ValueError:
                logger.warning("unknown stream name: %r ; allowed=%s", stream, options)
                continue
            self.hardware_indices[hard_idx].value = option_idx
            hard_idx += 1
        #
        for ind in self.hardware_indices[hard_idx:]:
            ind.value = -1
        #
        self.events.streams_updated(streams)
