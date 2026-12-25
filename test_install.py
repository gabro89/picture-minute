"""The first start, as a new user does it: the launcher, the setup page, a photo, and a second start.

    pip install playwright && playwright install chromium
    python test_install.py            # or with --channel chrome: the Chrome that is installed already

It installs into a temporary folder and downloads about 350 MB. Needs a Python without the app's packages,
because the launcher uses those if they are there.
"""

import argparse
import os
import shutil
import socket
import subprocess
import tempfile
import time
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parent
WINDOWS = os.name == "nt"
MINUTE = 60_000


def free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


def launch(folder: Path, port: int, log) -> subprocess.Popen:
    command = ["cmd", "/c", ".\\start.bat"] if WINDOWS else ["./start.command"]
    return subprocess.Popen([*command, "--no-browser", "--port", str(port)], cwd=folder,
                            stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT)


def stop(process: subprocess.Popen) -> None:
    if WINDOWS:  # the launcher and the Python it started
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(process.pid)], capture_output=True)
    else:
        process.terminate()
    process.wait(30)


def open_page(page, url: str, process: subprocess.Popen) -> None:
    for _ in range(120):
        assert process.poll() is None, "the launcher stopped"
        try:
            return page.goto(url)
        except Exception:  # it is not listening yet
            time.sleep(1)
    raise AssertionError("the launcher started nothing")


def first_start(page, url: str) -> None:
    expect(page.locator("#install")).to_be_visible()
    page.locator("#colour").check()
    page.locator("#install").click()
    # the setup page turns into the app by itself; an error on it ends the waiting
    expect(page.locator("#grid, #error:not([hidden])")).to_have_count(1, timeout=12 * MINUTE)
    assert page.locator("#grid").count(), page.locator("#error").inner_text()
    expect(page.locator("#albumBtn")).to_be_enabled(timeout=MINUTE)
    page.set_input_files("#fileInput", ROOT / "docs" / "images" / "erased.jpg")
    card = page.locator(".card")
    expect(card.locator(".photo")).to_be_enabled(timeout=2 * MINUTE)
    card.locator("[data-act=color]").click()
    expect(card.locator("[data-act=color][aria-pressed=true]")).to_be_enabled(timeout=3 * MINUTE)
    assert not card.locator(".tag.err").count(), card.inner_text()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--channel", help="a browser that is installed already, such as chrome")
    channel = parser.parse_args().channel
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as temp, sync_playwright() as playwright:
        folder, log_file = Path(temp) / "Picture Minute próba", Path(temp) / "log.txt"  # spaces and accents are usual
        for name in subprocess.check_output(["git", "ls-files", "-z"], cwd=ROOT, encoding="utf-8").split("\0"):
            if name:  # only what a download from GitHub has
                (folder / name).parent.mkdir(parents=True, exist_ok=True)
                shutil.copy(ROOT / name, folder / name)
        page, port = playwright.chromium.launch(channel=channel).new_page(locale="en-US"), free_port()
        url = f"http://127.0.0.1:{port}"
        with log_file.open("w") as log:
            process = None
            try:
                process = launch(folder, port, log)
                open_page(page, url, process)
                first_start(page, url)
                stop(process)
                process = launch(folder, port, log)
                open_page(page, url, process)
                expect(page.locator(".card .photo")).to_be_enabled(timeout=MINUTE)  # no setup this time, and the photo is there
                python = folder / ".venv" / ("Scripts/python.exe" if WINDOWS else "bin/python")
                subprocess.run([python, "-c", "import onnxruntime"], check=True)  # for the eraser and the faces
            except BaseException:
                print(log_file.read_text("utf-8", "replace").encode("ascii", "replace").decode())
                raise
            finally:
                if process:
                    stop(process)
    print("ok")


if __name__ == "__main__":
    main()
