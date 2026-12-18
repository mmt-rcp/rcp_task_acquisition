import importlib.metadata as importlib_metadata
import subprocess
import sys
from pathlib import Path

from rcp_task_acquisition.utils.logger import get_logger

logger = get_logger(__name__)


src_dir = Path(__file__).parent.parent.parent.resolve()


def _get_from_setuptools_scm():
    try:
        bin_out = subprocess.check_output([sys.executable, "-m", "setuptools_scm"], cwd=src_dir)
    except subprocess.CalledProcessError as err:
        logger.error("Cannot check version: %s", err)
        return None
    out = bin_out.decode().strip()
    return out if len(out) > 0 else None


__version__ = _get_from_setuptools_scm()

if __version__ is None:
    try:
        __version__ = importlib_metadata.version("rcp_task_acquisition")
    except importlib_metadata.PackageNotFoundError:
        logger.warning("No version available")
        __version__ = "0.0.0"
