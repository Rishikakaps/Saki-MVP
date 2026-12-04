"""The GUI calls the bundled Java engine without a shell or a system-wide Java installation."""

from functools import lru_cache
from pathlib import Path
import os
import shutil
import subprocess
import sys

if getattr(sys, "frozen", False):
    exe = Path(sys.executable).resolve()
    ROOT = (
        exe.parent.parent / "Resources/saki-runtime"
        if sys.platform == "darwin"
        else exe.parent / "saki-runtime"
    )
else:
    ROOT = Path(__file__).resolve().parent / "runtime"


def solve(form):
    """Reuse answers for unchanged inputs as the board, issue list and audit redraw."""
    return _solve(tuple(sorted((key, str(value)) for key, value in form.items())))


@lru_cache(maxsize=128)
def _solve(inputs):
    form = dict(inputs)
    runtime = ROOT / ("bin/java.exe" if os.name == "nt" else "bin/java")
    java = str(runtime) if runtime.is_file() else shutil.which("java")
    if not java or not (ROOT / "bench.jar").is_file():
        raise ValueError(
            "Bench engine missing. Run python tools/build-desktop.py --engine in a source checkout."
        )
    args = [java, "-Dfile.encoding=UTF-8", "-jar", str(ROOT / "bench.jar")]
    for key in ("c1", "v1", "c2", "v2", "c1u", "v1u", "c2u", "v2u"):
        if key in form:
            args.extend([key, str(form[key])])
    result = subprocess.run(
        args,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=8,
        check=True,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    return result.stdout.strip("\r\n").split("\t", 2)
