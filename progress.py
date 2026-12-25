"""How far the photo that is being processed is, and cancelling it. app.py works on one photo at a time."""

import time
from contextlib import contextmanager

# about how long each step takes; only their proportions matter
SECONDS = {"load": 1, "crop": 1.5, "erase": 8, "turn": 0.5, "restore": 1, "clean": 2.5, "faces": 9, "color": 4, "save": 0.5}
OPTIONAL = {"erase", "faces", "color"}  # only with the edit of the same name

current = None  # {job, steps, start, size, since} while a photo is processed
cancelled = ""  # the job to give up; it may not have started yet


class Cancelled(Exception):
    pass


@contextmanager
def tracking(job: str, edits: dict):
    global current
    current = {"job": job, "steps": [step for step in SECONDS if step not in OPTIONAL or edits.get(step)],
               "start": 0, "size": 0, "since": time.monotonic()}
    try:
        yield
    finally:
        current = None


def check() -> None:
    if current and current["job"] and current["job"] == cancelled:
        raise Cancelled


def at(step: str, piece: int = 0, pieces: int = 1) -> None:
    """A step starts, or one of its pieces. Nothing is saved before the last step, so all until then can be cancelled."""
    check()
    if current:
        size = SECONDS[step] / pieces
        before = sum(SECONDS[other] for other in current["steps"][:current["steps"].index(step)])
        current.update(start=before + piece * size, size=size, since=time.monotonic())


def cancel(job: str) -> None:
    global cancelled
    cancelled = job


def status() -> dict:
    """part: 0..1. A model tells nothing while it works, so the time tells how far a step may be, but never that it is done."""
    now = current
    if not now:
        return {"job": "", "part": 0}
    done = now["start"] + min(time.monotonic() - now["since"], 0.9 * now["size"])
    return {"job": now["job"], "part": round(done / sum(SECONDS[step] for step in now["steps"]), 3)}
