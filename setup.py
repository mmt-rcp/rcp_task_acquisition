import os
import platform
import subprocess
import sysconfig
from pathlib import Path

from setuptools import Command, setup
from setuptools.command.build_py import build_py
from setuptools.command.build_ext import build_ext

this_dir = Path(__file__).parent

rcp_top_src_dir = this_dir.joinpath("src/rcp_task_acquisition")

ui_dir = rcp_top_src_dir.joinpath("ui")

ui_globs = [
    ui_dir,
    rcp_top_src_dir.joinpath("new_tasks"),
]


class BuildQt(Command):
    """
    Defines a command for setup.py that compiles the *.ui and *.qrc files
    into python files.

    It looks for *.ui files in _UI_PATH subfolder.
    It looks for *.qrc files in _QRC_PATH subfolder.
    """

    _UI_PATH = ui_dir
    _QRC_PATH = os.path.join("your_path", "resources")

    # I don't think setuptools uses these options
    user_options = [
        ("rcc=", "r", "Custom rcc command (usually pyside-rcc or pyrcc4)"),
        ("uic=", "u", "Custom uic command (usually pyside-uic or pyuic4)"),
    ]

    def initialize_options(self):
        """
        Sets the proper command names for the compiling tools.
        """
        if platform.system() == "Windows":
            scripts_dir = sysconfig.get_paths()["scripts"]

            def _init(cmd):
                return Path(scripts_dir, cmd + ".exe").as_posix()
        else:

            def _init(cmd):
                return cmd

        self.pyrcc = _init("pyside6-rcc")
        self.pyuic = _init("pyside6-uic")
        self.ruff = _init("ruff")

    def finalize_options(self):
        pass

    def _compile_ui(self, infile: Path, outfile: Path):
        args = [self.pyuic, infile.as_posix(), "-o", outfile.as_posix()]
        subprocess.check_call(args)
        subprocess.check_call(
            [
                self.ruff,
                "format",
                outfile.as_posix(),
                # "--quiet"
            ]
        )

    def _build_rcc(self, infile, outfile):
        option = "-py3"
        subprocess.check_call([self.pyrcc, option, infile, "-o", outfile])

    def run(self):
        # compile ui files
        for path_glob in ui_globs:
            for infile in path_glob.rglob("*.ui"):
                outfile = infile.parent.joinpath(f"ui_{infile.name[:-3]}.py")
                rel = infile.relative_to(rcp_top_src_dir)
                out_rel = outfile.relative_to(rcp_top_src_dir)
                if outfile.exists() and outfile.stat().st_mtime > infile.stat().st_mtime:
                    print(f"skipping {rel} as output ui is more recent")
                else:
                    print(f"Compiling: {rel} -> {out_rel}")
                    self._compile_ui(infile, outfile)

        # build qt resource files
        # for infile in glob(os.path.join(self._QRC_PATH, '*.qrc')):
        #     directory, rc_filename = os.path.split(infile)
        #     py_filename = rc_filename.replace('.qrc', '_rc.py')
        #     outfile = os.path.join('ui', py_filename)
        #     print("Compiling: {0} -> {1}".format(infile, outfile))
        #     self._build_rcc(infile, outfile)


class BuildPy(build_py):
    def run(self):
        self.run_command("build_qt")
        return super().run()


class BuildExt(build_ext):
    def run(self):
        self.run_command("build_qt")
        return super().run()


if __name__ == "__main__":
    setup(
        # ... other params here ...
        cmdclass={
            "build_py": BuildPy,
            "build_ext": BuildExt,
            "build_qt": BuildQt,
        },
    )
