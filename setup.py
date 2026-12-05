"""Build hook to bundle single-source-of-truth pkg/inst/ assets into wheels.

During editable installs (`pip install -e .`), the package resolves `pkg/inst/`
directly from the repository root with zero file duplication. During wheel or
non-editable installs (`pip install .` / `pip install git+...`), `build_py`
copies `pkg/inst/tasks` and `pkg/inst/cohorts` into `prediction_task_catalogue/_data`.
"""

from pathlib import Path
import shutil
from setuptools import setup
from setuptools.command.build_py import build_py as _build_py


class BuildPyWithCatalogueData(_build_py):
    def run(self):
        super().run()
        repo_root = Path(__file__).resolve().parent
        src_inst = repo_root / "pkg" / "inst"
        if not src_inst.is_dir():
            return
        dst_data = Path(self.build_lib) / "prediction_task_catalogue" / "_data"
        for sub in ("tasks", "cohorts", "classic_studies"):
            src = src_inst / sub
            dst = dst_data / sub
            if src.is_dir():
                if dst.exists():
                    shutil.rmtree(dst)
                shutil.copytree(src, dst)


setup(cmdclass={"build_py": BuildPyWithCatalogueData})
