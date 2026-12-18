import functools
import logging.config
import multiprocessing
import multiprocessing.queues as mp_queues
import os
import queue
import threading
from multiprocessing import Process, synchronize
from typing import Callable

from rcp_task_acquisition.utils.logger import get_logger
from rcp_task_acquisition.utils.logging import (
    install_log_exception_hook,
    make_log_dict_config,
    setup_logging,
)

logger = get_logger(__name__)


def void_run_no_target(self):
    logger.warning("%s did not declared a target or custom run", self.__class__)


class ProcessWithLogging(Process):
    __orig_run: Callable

    default_daemon: bool = True

    @classmethod
    def __init_subclass__(cls) -> None:
        super().__init_subclass__()
        cls.__orig_run = cls.run
        if cls.run is Process.run:
            # ensure no loop
            cls.__orig_run = void_run_no_target
        else:
            del cls.run

    def __init__(
        self, *args, target: Callable | None = None, name: str | None = None, **kwargs
    ) -> None:
        self._orig_target = target
        kwargs["target"] = self.pre_run
        kwargs["daemon"] = self.default_daemon
        if name is None:
            name = self.__class__.__name__
        super().__init__(*args, **kwargs, name=name)  # type: ignore
        self._logging_config = make_log_dict_config()

    def pre_run(self, *args, **kwargs):
        log_dict_config = self._logging_config
        if log_dict_config is None:
            setup_logging()
        else:
            logging.config.dictConfig(log_dict_config)
            install_log_exception_hook()
        target = self._orig_target
        self._args = args
        self._kwargs = kwargs
        if target is None:
            target = self.__orig_run
            # def run(self): takes no arg/kwarg, so need:
            args = ()
            kwargs = None  # type: ignore
            # before call it.
        # logger.info("target: %s", target)
        # logger.debug("args=%s, kwargs=%s")
        # logger.debug(
        #     "%s: starting target=%s args=%s kwargs=%s", self.name, target, self._args, self._kwargs
        # )
        try:
            target(*args) if kwargs is None else target(*args, **kwargs)
        except BaseException as err:
            logger.exception("exiting due to: %s", err)
            raise


class ProcessWithCommandsThreadLocals(threading.local):
    ack_event: synchronize.Event | None = None
    wait_ack: bool = False
    wait_ack_timeout: float | None = None


class ProcessWithCommands(ProcessWithLogging):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, target=self._pre_start_commands_handler, **kwargs)
        self._command_queue = multiprocessing.Queue(maxsize=32)
        self._exit_requested = False
        self._locals = ProcessWithCommandsThreadLocals()

    def start(self):
        # detach locals temporarily to allow start, thread locals can't be pickled to new process.
        locs, self._locals = self._locals, None
        try:
            super().start()
        finally:
            self._locals = locs

    @classmethod
    def __init_subclass__(cls) -> None:
        cls.__orig_run = cls.run
        super().__init_subclass__()

    @staticmethod
    def relay_to(func=None, *, timeout=1):
        """Decorator to relay (without waiting result) a function call to the process"""

        def wrapped(self: "ProcessWithCommands", *args, **kwargs):
            if self.pid == os.getpid():
                func(self, *args, **kwargs)
            else:
                locs = self._locals
                if locs.wait_ack:
                    evt = locs.ack_event
                    if evt is None:
                        evt = locs.ack_event = multiprocessing.Event()
                else:
                    evt = None
                data = func.__name__, (args, None if len(kwargs) == 0 else kwargs), evt
                if evt is not None:
                    evt.clear()
                self._command_queue.put(data, timeout=timeout)
                if evt is not None:
                    if not evt.wait(locs.wait_ack_timeout):
                        logger.warning(
                            "timeout wait ack on %s ; but continuing anyway", func.__name__
                        )

        return wrapped

    def _pre_start_commands_handler(self) -> None:
        thread = threading.Thread(
            target=self._commands_handler_run, daemon=True, name="commands-handler"
        )
        thread.start()
        self.__orig_run(*self._args, **self._kwargs)

    def request_stop(self) -> None:
        if self.is_alive():
            self._command_queue.put_nowait(None)

    def wait_stopped(self, *, timeout_term: float = 2, timeout_kill: float = 2) -> None:
        self.join(timeout_term)
        if self.exitcode is None:
            logger.warning("timeout waiting %s exited, terminating..", self.name)
            self.terminate()
            self.join(timeout_kill)
            if self.exitcode is None:
                logger.warning("timeout waiting %s terminated, killing..", self.name)
                self.kill()
        logger.verbose("joined process %s, exitcode=%s", self.name, self.exitcode)

    def _commands_handler_run(self) -> None:
        get = self._command_queue.get
        while True:
            try:
                raw = get(timeout=1)
            except queue.Empty:
                continue
            except (SystemExit, KeyboardInterrupt) as err:
                logger.notice("received %s ; exiting", err)
                break
            except Exception as err:
                logger.error("could not read from command queue: %s", err)
                break
            if raw is None:
                logger.verbose("received None, exiting")
                break
            evt: synchronize.Event | None
            try:
                cmd, (args, kwargs), evt = raw
            except (TypeError, ValueError):
                logger.error("invalid data: %s ; exiting", raw)
                break  # don't even try to continue, fatal error.
            try:
                func = getattr(self, cmd)
            except AttributeError:
                logger.error("unhandled command: %s", cmd)
                continue
            logger.notice("executing command %s", cmd)
            try:
                func(*args) if kwargs is None else func(*args, **kwargs)
            except (SystemExit, KeyboardInterrupt) as err:
                logger.notice("received %s ; exiting", err)
                break
            except Exception as err:
                logger.exception("failed exec %s: %s", cmd, err)
            finally:
                if evt is not None:
                    evt.set()

        self._exit_requested = True
