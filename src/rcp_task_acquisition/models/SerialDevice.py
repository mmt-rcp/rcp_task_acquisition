import serial

from rcp_task_acquisition.utils.constants import BAUDRATE, WRITE_TIMEOUT
from rcp_task_acquisition.utils.logger import get_logger

logger = get_logger(__name__)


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
        ser_dev = None
        self.serSuccess = False
        port = self._port
        if port is not None:
            ser_dev = self._ser_connect(port)
        else:
            for i in range(2, 10):
                port = f"COM{i}"
                logger.verbose("Opening serial port %s", port)
                ser_dev = self._ser_connect(port)
                if ser_dev is not None:
                    self.serSuccess = True
                    break
        if ser_dev is None:
            logger.error("Serial connection failed")
        else:
            self.ser = ser_dev

    def write(self, msg: str | bytes):
        ser_dev = self.ser
        if ser_dev is None:
            logger.warning("Device not connected, skipped write of %r", msg)
            return
        data = msg.encode() if isinstance(msg, str) else msg
        ser_dev.write(data)

    def close(self) -> None:
        ser_dev = self.ser
        if ser_dev is not None:
            ser_dev.close()
            self.ser = None
