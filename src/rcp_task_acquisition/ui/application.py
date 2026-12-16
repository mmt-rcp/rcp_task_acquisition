import multiprocessing
import signal
import sys

import matplotlib

if __name__ == "__main__":
    # set the most early the multiprocess start method to spawn:
    multiprocessing.set_start_method("spawn", force=True)
    matplotlib.use("QtAgg")


from PySide6 import QtWidgets

from rcp_task_acquisition import algo
from rcp_task_acquisition.core import RcpCore
from rcp_task_acquisition.models.participant import Participant
from rcp_task_acquisition.run_app import prepare_run_app
from rcp_task_acquisition.ui.select_protocol_window import SelectProtocolWindow
from rcp_task_acquisition.utils.run_context import RcpRunContext


class Application(QtWidgets.QApplication):
    pass


def exec_app(rcp_run_context: RcpRunContext):
    # example
    algo.Algo.start_algo_thread()
    try:
        core = RcpCore(rcp_run_context)
        app = Application()

        def signal_handler(sig, frame):
            print(f"got {sig}")
            app.quit()

        signal.signal(signal.SIGINT, signal_handler)
        signal.signal(signal.SIGTERM, signal_handler)
        main_window = SelectProtocolWindow(core=core)
        # to have smth:
        # core.add_patient(Participant(id="foobar", first_name="first", last_name="last"))
        core.load_db()
        main_window.show()
        return app.exec()
    finally:
        algo.Algo.stop_algo_thread()


if __name__ == "__main__":
    sys.exit(prepare_run_app(target_run_app=exec_app))
