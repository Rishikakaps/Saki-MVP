"""Build a native distributable on its target OS. Use --engine for source development."""

import argparse
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import tarfile
import tempfile

ROOT = Path(__file__).resolve().parents[1]
NAME = "SAKI Studio"


def run(*args):
    subprocess.run([str(a) for a in args], cwd=ROOT, check=True)


def build_engine():
    runtime = ROOT / "desktop/runtime"
    with tempfile.TemporaryDirectory() as tmp:
        stage = Path(tmp) / "runtime"
        classes = Path(tmp) / "classes"
        classes.mkdir()
        # jlink takes its module set from the build JDK. Ship just java.base for arithmetic.
        run(
            "jlink",
            "--add-modules",
            "java.base",
            "--strip-debug",
            "--no-header-files",
            "--no-man-pages",
            "--compress=2",
            "--output",
            stage,
        )
        run(
            "javac",
            "--release",
            "17",
            "-encoding",
            "UTF-8",
            "-d",
            classes,
            ROOT / "desktop/java/BenchCalculation.java",
        )
        run(
            "jar",
            "--create",
            "--file",
            stage / "bench.jar",
            "--main-class",
            "saki.BenchCalculation",
            "-C",
            classes,
            ".",
        )
        shutil.copytree(stage, runtime, dirs_exist_ok=True, symlinks=True)
    return runtime


def package():
    runtime = build_engine()
    target = platform.system()
    dist = ROOT / "dist"
    archives = ROOT / "release"
    archives.mkdir(exist_ok=True)
    sep = os.pathsep
    run(
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--clean",
        "--windowed",
        "--onedir",
        "--name",
        NAME,
        "--add-data",
        str(ROOT / "desktop/assets") + sep + "desktop/assets",
        "--hidden-import",
        "PySide6.QtPrintSupport",
        ROOT / "desktop_main.py",
    )
    folder = dist / (NAME + ".app" if target == "Darwin" else NAME)
    destination = (
        folder / "Contents/Resources/saki-runtime"
        if target == "Darwin"
        else folder / "saki-runtime"
    )
    shutil.copytree(runtime, destination, symlinks=True)
    arch = (
        platform.machine()
        .lower()
        .replace("amd64", "x86_64")
        .replace("aarch64", "arm64")
    )
    label = {"Darwin": "macOS", "Windows": "Windows", "Linux": "Linux"}[target]
    base = archives / ("SAKI-Studio-" + label + "-" + arch)
    if target == "Darwin":
        run("codesign", "--force", "--deep", "--sign", "-", folder)
        run(
            "ditto",
            "-c",
            "-k",
            "--sequesterRsrc",
            "--keepParent",
            folder,
            str(base) + ".zip",
        )
    elif target == "Windows":
        shutil.make_archive(str(base), "zip", dist, folder.name)
    else:
        with tarfile.open(str(base) + ".tar.gz", "w:gz") as archive:
            archive.add(folder, arcname=folder.name)
    return folder


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--engine", action="store_true")
    args = parser.parse_args()
    print(build_engine() if args.engine else package())
