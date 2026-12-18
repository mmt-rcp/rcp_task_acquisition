import platform

import serial

from rcp_task_acquisition.utils.constants import BAUDRATE, WRITE_TIMEOUT
from rcp_task_acquisition.utils.logger import get_logger
from rcp_task_acquisition.utils.with_handler import ExceptionCatcher

logger = get_logger(__name__)


err_catcher = ExceptionCatcher(logger=logger)


class SerialDevice:
    def __init__(self, *, port: str | None = None) -> None:
        self.serSuccess = False
        self.ser: serial.Serial | None = None
        self._port = port

    @staticmethod
    def _ser_connect(port) -> serial.Serial | None:
        try:
            ser_dev = serial.Serial(port, baudrate=BAUDRATE, write_timeout=WRITE_TIMEOUT)
        except Exception as err:
            logger.verbose("Failed tried open serial port %s: %s", port, err)
            return None
        logger.success("Serial connected on port %s", port)
        return ser_dev

    def init_serial(self) -> None:
        prev = self.ser
        if prev is not None:
            self.close()
        ser_dev = None
        self.serSuccess = False
        port = self._port
        if port is not None:
            ser_dev = self._ser_connect(port)
        else:
            r_ports = (2, 10) if platform.system() == "Windows" else (0, 10)
            for i in range(*r_ports):
                if platform.system() == "Windows":
                    port = f"COM{i}"
                else:
                    port = f"/dev/ttyACM{i}"
                logger.verbose("Opening serial port %s", port)
                ser_dev = self._ser_connect(port)
                if ser_dev is not None:
                    break
        if ser_dev is None:
            logger.error("Serial connection failed")
        else:
            self.serSuccess = True
            self.ser = ser_dev

    def write(self, msg: str | bytes):
        ser_dev = self.ser
        if ser_dev is None:
            logger.warning("Device not connected, skipped write of %r", msg)
            return
        data = msg.encode() if isinstance(msg, str) else msg
        logger.debug("writing %s to device", data)
        ser_dev.write(data)

    def close(self) -> None:
        ser_dev = self.ser
        if ser_dev is not None:
            logger.info("closing connection to device %s", ser_dev.name)
            with err_catcher:
                ser_dev.close()
            self.ser = None

    def begin_streaming(self, session_nbr: int, trial_nbr: int) -> None:
        self.write(f"S{session_nbr}x{trial_nbr}x")

    def end_streaming(self) -> None:
        self.write("Xx")

    def tense_pulse(self):
        self.write("A")
