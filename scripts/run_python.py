"""Run a Python file, or its tests, with its project's own environment. Used by zed/tasks.json.

run_python.py file.py
run_python.py --test file.py

A script runs from the current folder. If the paths written in it (like
"data/train.csv") are found next to the script instead, it runs from its own folder.
Same rule as nvim (nvim/lua/core/python.lua).
"""

import os
import re
import sys
from pathlib import Path


def run_dir(script: Path, here: Path) -> Path:
    near = script.parent
    quoted = re.findall(r"""(["'])(\w[\w./ -]*)\1""", script.read_text(encoding="utf-8"))
    score = sum((near / path).exists() - (here / path).exists() for _, path in quoted)
    return near if score > 0 else here


def interpreter(script: Path) -> str:
    """The nearest .venv above the file, then an activated environment, then the system Python."""
    environments = [folder / ".venv" for folder in script.parents]
    environments += [
        Path(os.environ[name]) for name in ("VIRTUAL_ENV", "CONDA_PREFIX") if os.environ.get(name)
    ]
    for environment in environments:
        if os.access(environment / "bin/python", os.X_OK):
            return str(environment / "bin/python")
    return "python3"


if __name__ == "__main__":
    testing = sys.argv[1] == "--test"
    script = Path(sys.argv[-1]).absolute()
    python = interpreter(script)
    if testing:
        os.execvp(python, [python, "-m", "pytest", str(script)])
    os.chdir(run_dir(script, Path.cwd()))
    os.execvp(python, [python, str(script)])
