import sys
import multiprocessing


if __name__ == "__main__":
    # set the most early the multiprocess start method to spawn:
    multiprocessing.set_start_method("spawn", force=True)

    from rcp_task_acquisition import wx_app

    sys.exit(wx_app.run_app())
