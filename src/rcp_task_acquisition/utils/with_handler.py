from verboselogs import VerboseLogger


class ExceptionCatcher:
    def __init__(self, *, logger: VerboseLogger) -> None:
        self.logger = logger

    def __enter__(self):
        pass

    def __exit__(self, exc_type, exc_val, exc_tb):
        if exc_val is not None:
            self.logger.exception("Exception ignored: %s", exc_val)
            return True
        return None
