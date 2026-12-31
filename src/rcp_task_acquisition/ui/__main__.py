import multiprocessing
import sys


if __name__ == "__main__":
    # set the most early the multiprocess start method to spawn:
    multiprocessing.set_start_method("spawn", force=True)
    import matplotlib

    matplotlib.use("QtAgg")

    # NB: keep all imports in main function,
    # to prevent them to be also imported in spawned subprocesses,
    # via import of this module (as its fully qualified name, not as "main" name)

    from rcp_task_acquisition.ui.application import main

    sys.exit(main())
