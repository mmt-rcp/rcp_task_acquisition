import signal

from PySide6 import QtWidgets

from rcp_task_acquisition import algo
from rcp_task_acquisition.core import RcpCore
from rcp_task_acquisition.models.participant import Participant
from rcp_task_acquisition.ui.select_protocol_window import SelectProtocolWindow
from rcp_task_acquisition.utils import constants
from rcp_task_acquisition.utils.logging import setup_logging
from rcp_task_acquisition.utils.run_context import RcpRunContext


class Application(QtWidgets.QApplication):
    pass


def main():
    # example
    algo.Algo.start_algo_thread()
    try:
        setup_logging(multiprocess_enabled=True)
        cfg_dir = constants.DEFAULT_CONFIG_DIR_PATH
        ctx = RcpRunContext.load_from_dir(cfg_dir)
        core = RcpCore(ctx)
        app = Application()

        def signal_handler(sig, frame):
            print(f"got {sig}")
            app.quit()

        signal.signal(signal.SIGINT, signal_handler)
        signal.signal(signal.SIGTERM, signal_handler)
        main_window = SelectProtocolWindow(core=core)
        # to have smth:
        core.add_patient(Participant(id="foobar", first_name="first", last_name="last"))
        main_window.show()
        app.exec()
    finally:
        algo.Algo.stop_algo_thread()


if __name__ == "__main__":
    main()
