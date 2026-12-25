"""Installs the Python packages and downloads models, reporting progress for the browser.

Standard library only: this is needed before the packages are installed.
"""

import hashlib
import importlib
import importlib.util
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import urllib.error
import urllib.request
from importlib.metadata import version
from pathlib import Path

import config

PACKAGES = ("cv2", "numpy", "PIL", "pillow_heif", "onnxruntime")  # import names

# state: idle / working / done / error; total 0 = length unknown
progress = {"state": "idle", "label": "", "done": 0, "total": 0, "error": ""}
start_lock = threading.Lock()


def packages_missing() -> bool:
    importlib.invalidate_caches()
    return any(importlib.util.find_spec(name) is None for name in PACKAGES)


def start(*steps) -> None:
    """Run the steps one after another in the background; one job at a time."""
    with start_lock:
        if progress["state"] == "working":
            raise ValueError("something is already being installed")
        progress.update(state="working", label="Starting…", done=0, total=0, error="")

    def work():
        try:
            for step in steps:
                step()
            progress.update(state="done", label="")
        except Exception as exc:
            progress.update(state="error", error=str(exc))

    threading.Thread(target=work, daemon=True).start()


def install_packages() -> None:
    if not packages_missing():
        return
    progress.update(label="Looking up the packages…", done=0, total=0)
    new_pip = tuple(map(int, re.findall(r"\d+", version("pip"))[:2])) >= (24, 1)  # Python 3.11 brings an older one, without "raw"
    pip = subprocess.Popen(
        [sys.executable, "-u", "-m", "pip", "install", "--progress-bar", "raw" if new_pip else "off",  # -u: report at once
         "--disable-pip-version-check", "-r", str(config.ROOT / "requirements.txt")],
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace")
    errors, line = [], ""
    for line in pip.stdout:
        line = line.strip()
        if match := re.fullmatch(r"Progress (\d+) of (\d+)", line):
            progress.update(done=int(match[1]), total=int(match[2]))
        elif match := re.match(r"Downloading ([^\s/]+?)-\d", line):
            progress.update(label=f"Downloading {match[1]}…", done=0, total=0)
        elif line.startswith("Installing collected"):  # pip reports no progress for this part
            progress.update(label="Unpacking and installing. This can take a few minutes…", done=0, total=0)
        elif line.lower().startswith("error"):
            errors.append(line)
    if pip.wait() != 0:
        raise RuntimeError("Installing the packages failed. " + " ".join(errors[-3:] or [line]))
    if packages_missing():
        raise RuntimeError("The packages were installed but can't be loaded. Restart the app.")


def checksum(path: Path) -> str:
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def free_space(folder: Path) -> int | None:
    """None if the drive is not there."""
    while not folder.exists() and folder != folder.parent:
        folder = folder.parent
    try:
        return shutil.disk_usage(folder).free
    except OSError:
        return None


def check_space(folder: Path, needed: int) -> None:
    free = shutil.disk_usage(folder).free
    if free < needed:
        raise RuntimeError(f"Not enough space in {folder}: {needed // 10**6} MB is needed, {free // 10**6} MB is free.")


def download_model(model: dict) -> None:
    """An interrupted download continues where it stopped; the checksum guards the result."""
    target = config.models_dir() / model["file"]
    if target.exists():
        return
    part = target.with_suffix(".part")
    target.parent.mkdir(parents=True, exist_ok=True)
    have = part.stat().st_size if part.exists() else 0
    progress.update(label=f"Downloading {model['label']}…", done=have, total=model["size"])
    check_space(target.parent, model["size"] - have)
    if have < model["size"]:
        request = urllib.request.Request(model["url"], headers={"Range": f"bytes={have}-"} if have else {})
        try:
            with urllib.request.urlopen(request, timeout=60) as response:
                if response.status != 206:  # the server sends the whole file again
                    have = 0
                with part.open("ab" if have else "wb") as out:
                    while chunk := response.read(1 << 18):
                        out.write(chunk)
                        have += len(chunk)
                        progress.update(done=have)
        except OSError as exc:  # includes URLError and timeouts
            raise RuntimeError(f"Downloading {model['label']} failed ({exc}). "
                               "Try again to continue it.") from None
        if have < model["size"]:
            raise RuntimeError(f"Downloading {model['label']} was cut off. Try again to continue it.")
    progress.update(label=f"Checking {model['label']}…", done=0, total=0)
    if checksum(part) != model["sha256"]:
        part.unlink()
        raise RuntimeError(f"The downloaded {model['label']} is damaged. Try again.")
    part.replace(target)


def usable_folder(text: str) -> Path:
    """The folder typed by the user, created if needed; empty = the default one."""
    folder = Path(text.strip().strip('"') or config.MODELS)  # Windows copies paths in quotes
    if not folder.is_absolute():
        raise ValueError("Give the full path of the folder, such as D:\\models or /home/me/models.")
    try:
        folder.mkdir(parents=True, exist_ok=True)
        tempfile.TemporaryFile(dir=folder).close()
        if config.models_dir().exists() and folder.samefile(config.models_dir()):
            raise ValueError("The models are already in this folder.")
    except OSError as exc:
        raise ValueError(f"This folder can't be used: {exc.strerror or exc}") from None
    return folder


def copy_models(folder: Path) -> None:
    """The old files stay until everything is copied, so a full disk or a crash loses nothing."""
    waiting = []
    for model_id, model in config.all_models().items():
        source, target = config.model_path(model_id), folder / model["file"]
        if not source.exists():
            continue
        if not target.exists():
            waiting.append((model, source, target))
        elif checksum(target) != model["sha256"]:
            raise RuntimeError(f"There is a different file called {target.name} in the new folder.")
    done, total = 0, sum(source.stat().st_size for _, source, _ in waiting)
    check_space(folder, total)
    for model, source, target in waiting:
        progress.update(label=f"Moving {model['label']}…", done=done, total=total)
        temp = target.with_suffix(".tmp")
        try:
            shutil.copyfile(source, temp)
            temp.replace(target)
        finally:
            temp.unlink(missing_ok=True)
        done += target.stat().st_size
