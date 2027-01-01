import signal

from PySide6 import QtCore

from rcp_task_acquisition import algo
from rcp_task_acquisition.core import RcpCore
from rcp_task_acquisition.run_app import prepare_run_app
from rcp_task_acquisition.ui.helpers import call_on_gui, RcpApplication
from rcp_task_acquisition.utils.run_context import RcpRunContext
from rcp_task_acquisition.utils.logger import get_logger
from rcp_task_acquisition.ui.select_protocol_window import SelectProtocolWindow


def exec_app(rcp_run_context: RcpRunContext):
    # example
    logger = get_logger(__name__)
    algo.Algo.start_algo_thread()
    try:
        core = RcpCore(rcp_run_context)
        app = RcpApplication(["RcpAcquisition"])

        def signal_handler(sig, frame):
            logger.notice("Received signal %s", signal.Signals(sig))

            # main window close and gui app exit are handled via core.events.app_exited()
            @call_on_gui
            def cb(error):
                app.quit()

            core.exit_app(callback=cb)

        signal.signal(signal.SIGINT, signal_handler)
        signal.signal(signal.SIGTERM, signal_handler)

        # 2. Run a dummy timer so Python periodically wakes up to catch signals
        timer = QtCore.QTimer()
        timer.start(200)  # Check every 200 ms
        timer.timeout.connect(lambda: None)

        main_window = SelectProtocolWindow(core=core)
        core.load_db()
        main_window.show()
        return app.exec()
    finally:
        algo.Algo.stop_algo_thread()


def main():
    return prepare_run_app(target_run_app=exec_app)
