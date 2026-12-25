"""Settings chosen in the browser (settings.json) and the models that can be downloaded.

Standard library only: this is needed before the packages are installed.
"""

import json
import os
import sys
import threading
from pathlib import Path

VERSION = "1.30.0"  # a new one needs a section in CHANGELOG.md; pushing it to main publishes the release

ROOT = Path(__file__).resolve().parent
MODELS = ROOT / "models"  # the default folder; the face detection model always stays here
SETTINGS = ROOT / "settings.json"
ORIGINALS = ROOT / "photos" / "originals"  # never changed; the edits are in _edits/ beside them
RESULTS = ROOT / "photos" / "enhanced"
DELETED = ROOT / "photos" / "deleted"  # until they are deleted for good, see deleting.py

# The URLs name an exact revision, so a change or deletion at the source does not break the download.
# strength: how much of the model's colour to keep, as advised by the ONNX exports' authors
COLOUR_MODELS = {
    "tiny": {
        "label": "DDColor Tiny",
        "note": "Faster, good for most photos.",
        "version": "2026-12-06",
        "file": "ddcolor_tiny.onnx",
        "url": "https://huggingface.co/asdfljku/ddcolor-tiny-onnx/resolve/51f36fd774ede5a02d4e0014714df35950e281ea/ddcolor_tiny.fp32.onnx",
        "sha256": "bb14beee0a19180946f5830b8de5403235e2c936eb7ec8048ac78d51d20e7b45",
        "size": 242173952,
        "strength": 0.6,
    },
    "large": {
        "label": "DDColor Large",
        "note": "More natural skin and colours, about 2 seconds slower per photo.",
        "version": "2026-12-18",
        "file": "ddcolor_artistic.onnx",
        "url": "https://huggingface.co/irhamtri/ddcolor-onnx/resolve/d470ba36be379adab77e873cffdf5251a08e64d2/ddcolor-artistic-512-mixed.onnx",
        "sha256": "57976ad3000f7028a63b0cdef433a369e8dadbaee93af48db510923e1d83c808",
        "size": 469647497,
        "strength": 1.0,
    },
}

# Optional tools, each with a model that runs locally
TOOL_MODELS = {
    "eraser": {
        "label": "Eraser (LaMa)",
        "note": "Makes album corners, scratches, stains and small objects disappear.",
        "version": "2025-01",
        "file": "inpainting_lama_2025jan.onnx",
        "url": "https://huggingface.co/opencv/inpainting_lama/resolve/c47be270660574005b6c951b5904f51a1af28f6d/inpainting_lama_2025jan.onnx",
        "sha256": "7df918ac3921d3daf0aae1d219776cf0dc4e4935f035af81841b40adcf74fdf2",
        "size": 92591623,
    },
    "scratches": {
        "label": "Scratch finder",
        "note": "Marks scratches, creases and dust, for you to check.",
        "version": "2026-09-27",
        "file": "scratch_detection.onnx",
        "url": "https://huggingface.co/Saimon8420/old-photo-scratch-detection-web/resolve/fdaf4799eaeb7f0ad50ea9e88ac86505486ce3be/scratch_detection_fp16w.onnx",
        "sha256": "842a7bb191664c3746a635f5a0b9734098d2558712d047e902ef8d39abb96541",
        "size": 75378775,
    },
    "faces": {
        "label": "Face sharpening (GFPGAN)",
        "note": "Makes blurry faces sharp. Part of the detail is made up.",
        "version": "1.4",
        "file": "gfpgan_v1.4.onnx",
        "url": "https://huggingface.co/neurobytemind/GFPGANv1.4.onnx/resolve/e3fd467e3a83420614abb9bf0b1c2c3addd359bc/GFPGANv1.4.onnx",
        "sha256": "cd7311b8d9e13cdb1e208b12363182da58c7bf45e26d1aa67bbeac4751aae92e",
        "size": 340256686,
    },
}

lock = threading.Lock()


def move_old_folders() -> None:
    """Until 1.14 the photos were in original-pictures/ and enhanced/."""
    for old, new in ((ROOT / "original-pictures", ORIGINALS), (ROOT / "enhanced", RESULTS)):
        if not old.is_dir():
            continue
        if new.is_dir() and not any(new.iterdir()):
            new.rmdir()
        if new.exists():
            print(f"{old} was left as it is, because {new} has photos already.")
            continue
        new.parent.mkdir(exist_ok=True)
        try:
            old.rename(new)  # in one step: either all of it is moved or nothing
        except OSError as exc:
            sys.exit(f"Can't move {old} to {new} ({exc.strerror}). Close the programs that use it, then start again.")


def load() -> dict:
    """Both keys are optional: colour_model, models_dir (where the downloaded models are)."""
    try:
        settings = json.loads(SETTINGS.read_text("utf-8"))
    except (FileNotFoundError, ValueError):
        return {}
    return settings if isinstance(settings, dict) else {}


def update(change) -> None:
    """Call change(settings) and save the result."""
    with lock:
        settings = load()
        change(settings)
        temp = SETTINGS.with_suffix(".tmp")  # replaced in one step, never half written
        temp.write_text(json.dumps(settings, indent=2), "utf-8")
        os.replace(temp, SETTINGS)


def colour_model_id() -> str:
    chosen = load().get("colour_model")
    return chosen if chosen in COLOUR_MODELS else "tiny"


def models_dir() -> Path:
    return Path(load().get("models_dir") or MODELS)


def all_models() -> dict:
    return COLOUR_MODELS | TOOL_MODELS


def model_path(model_id: str) -> Path:
    return models_dir() / all_models()[model_id]["file"]
