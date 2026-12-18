import os
import platform
from enum import Enum
from pathlib import Path

from psychopy import core

CODE_DIR = Path(__file__).resolve().parent.parent  # src/rcp_task_aquisition
REPO_BASE_DIR = CODE_DIR.parent.parent  # top repo dir

if platform.system() == "Windows":
    DEFAULT_CONFIG_DIR_PATH = Path("C:/Users/Public/Documents/rcp_config")
    DEFAULT_RUN_DIR = Path("C:/Users/Public/Documents/rcp_run")
    DEFAULT_RAW_DATA_DIR = Path("D:/RawDataLocal")
else:
    DEFAULT_CONFIG_DIR_PATH = Path("~/Documents/rcp_config").expanduser()
    DEFAULT_RUN_DIR = Path("~/Documents/rcp_run").expanduser()
    DEFAULT_RAW_DATA_DIR = Path("~/RawDataLocal").expanduser()


DEFAULT_USER_CONFIG_FILE_NAME = Path("userdata.yaml")
DEFAULT_TASKS_CONFIG_FILE_NAME = Path("taskconfig.yaml")

CODE_CONFIG_DIR_PATH = REPO_BASE_DIR / "config_files"
DEFAULT_USER_CONFIG_PATH = DEFAULT_CONFIG_DIR_PATH / DEFAULT_USER_CONFIG_FILE_NAME
DEFAULT_TASKS_CONFIG_PATH = DEFAULT_CONFIG_DIR_PATH / DEFAULT_TASKS_CONFIG_FILE_NAME


STIM_CONFIG_FILE_NAME = "visualStimulusConfig.yaml"
SCREEN_CONFIG_FILE_NAME = "screen_config.yaml"

DEFAULTS = ["Subject Mic", "PC Audio", "Trigger to DS7A"]
PLOT_CONSTANTS = ["Camera Sync TTL", "TTL to E-Phys", "Photodetector"]
LINE_STYLES = ["-", "-", "-", "-"]  # ["--", "-", ":", "-."]
COLORS = [
    "#1f77b4",
    "#ff7f0e",
    "#2ca02c",
    "#d62728",
    "#8c564b",
    "#9467bd",
    "#e377c2",
    "#7f7f7f",
    "#bcbd22",
    "#17becf",
    "#9467bd",
    "#e377c2",
    "#7f7f7f",
    "#bcbd22",
    "#17becf",
    "#7f7f7f",
    "#bcbd22",
    "#17becf",
]
PLOT_LENGTH = 80000

# labjack constants
SCANS_PER_READ = 10000
# Hardcoded the hardware and labjack bc its much easier than pulling from somewhere for now
CAMERA_HEADERS = [
    "In Use",
    "Name",
    "Is Primary",
    "Serial Number",
    "Framerate Decrease",
    "Flip Image",
]
HEADERS = ["In Use", "Hardware", "Labjack Pin", "Voltage Range"]


LABJACK_PIN_LIST: list[str] = [
    "AIN0",
    "AIN1",
    "AIN2",
    "AIN3",
    "AIN4",
    "AIN5",
    "AIN6",
    "AIN7",
    "FIO0",
    "FIO1",
    "FIO2",
    "FIO3",
    "FIO4",
    "FIO5",
    "FIO6",
    "FIO7",
    "EIO0",
    "EIO1",
    "EIO2",
    "EIO3",
    "EIO4",
    "EIO5",
    "EIO6",
    "EIO7",
]

ANALOG_RANGES = [11, 9.6, 4.8, 2.4, 1.2, 0.6, 0.3, 0.15, 0.075, 0.036, 0.015]

# Camera val constants
DOWNSAMPLE_VAL = 2
CAM_MAX_HEIGHT = 1080
CAM_MAX_WIDTH = 1440

# constants for gui layout
RGB_COLOR = (54, 54, 54)

# shorter name for the global clock
GLOBAL_CLOCK = core.monotonicClock

# sound constants
VOLUME = 0.125  # range [0.0, 1.0]
SAMPLING_RATE = 44100  # sampling rate, Hz
DURATION = 1  # in seconds, can be a float
FREQUENCY = 750  # sine frequency, Hz, can be a float

# serial constants
BAUDRATE = 9600
WRITE_TIMEOUT = 0.1


class VideoStatus(int, Enum):
    NOT_PLAYING = 0
    PLAY = 1
    PAUSED = 2
    START_FROM_PAUSE = 3
    STOP = 4
    FINISHED = 5
    ERROR = 6
