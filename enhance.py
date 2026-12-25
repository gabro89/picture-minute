"""Old photo enhancer: crop the print out of a phone photo, turn it upright, restore colours.

Usage:
    python enhance.py                 # photos/originals/ -> photos/enhanced/
    python enhance.py IN_DIR OUT_DIR
    python enhance.py --debug         # also writes detection overlays to photos/enhanced/_debug/

Only global, deterministic adjustments are made (crop, rotate, levels, colour, contrast,
light denoise/sharpen). Edits made in the browser UI (corners, rotation, colourising, eraser, faces)
are stored in IN_DIR/_edits/ and applied here too. Unless the eraser or face sharpening was used on
a photo there, nothing is repainted and faces stay exactly as they are.
The face detector only decides which way is up.
"""

import argparse
import sys
from pathlib import Path

import cv2
import numpy as np

import config
import progress
import tools
from colours import adjust_tone, colourise, denoise_and_sharpen, is_monochrome, restore_colours
from cropping import downscale, find_print, shift, trim_album_margins, warp_quad
from photos import IMAGE_EXTENSIONS, load_edits, load_raw, result_stem, save_image, to_srgb

try:
    cv2.utils.logging.setLogLevel(cv2.utils.logging.LOG_LEVEL_ERROR)
except AttributeError:
    pass


def rotate(bgr: np.ndarray, degrees_cw: int) -> np.ndarray:
    return np.ascontiguousarray(np.rot90(bgr, -(degrees_cw // 90)))


def rotation_matrix(shape: tuple, degrees_cw: int) -> np.ndarray:
    """What rotate() does to the pixel coordinates of a picture of this shape."""
    h, w = shape[:2]
    return np.array({0: [[1, 0, 0], [0, 1, 0], [0, 0, 1]],
                     90: [[0, -1, h - 1], [1, 0, 0], [0, 0, 1]],
                     180: [[-1, 0, w - 1], [0, -1, h - 1], [0, 0, 1]],
                     270: [[0, 1, 0], [-1, 0, w - 1], [0, 0, 1]]}[degrees_cw % 360], float)


def crop(bgr: np.ndarray, corners: list | None, debug_path: Path | None = None
         ) -> tuple[np.ndarray, bool, np.ndarray]:
    """Cut the print out, at the hand-picked corners if given; also returns whether it was cut
    and the matrix from the photo's pixels to the crop's."""
    small, scale = downscale(bgr)
    if corners is None:
        quad = find_print(small)
    else:
        quad = (np.array(corners) * small.shape[1::-1]).astype(np.float32)
    if debug_path is not None:
        overlay = small.copy()
        if quad is not None:
            cv2.polylines(overlay, [quad.astype(np.int32)], True, (0, 255, 0), 4)
        save_image(overlay, debug_path)
    if corners is not None:  # cut exactly where the user said
        out, matrix = warp_quad(bgr, quad / scale, inset=0)
        return out, True, matrix
    if quad is not None:
        out, matrix = warp_quad(bgr, quad / scale)
        out, left, top = trim_album_margins(out)
        return out, True, shift(-left, -top) @ matrix
    return bgr, False, np.eye(3)


def current_rotation(original: Path, result: np.ndarray, edits: dict) -> int:
    """How far an existing result is turned from its crop, found by comparing the two."""
    return turn_between(crop(load_raw(original)[0], edits.get("corners"))[0], result)


def turn_between(cropped: np.ndarray, result: np.ndarray) -> int:
    def thumb(img: np.ndarray) -> np.ndarray:
        return cv2.resize(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY), (64, 64),
                          interpolation=cv2.INTER_AREA).ravel()

    target = thumb(result)
    return max((0, 90, 180, 270),
               key=lambda deg: np.corrcoef(thumb(rotate(cropped, deg)), target)[0, 1])


def move_strokes(strokes: list, matrix: np.ndarray, source: tuple, target: tuple) -> list:
    """Carry brush strokes from one picture to another; source and target are their shapes."""
    moved = []
    for stroke in strokes:
        points = np.array(stroke["points"], float) * source[1::-1]
        rim = points[0] + (stroke["r"] * source[1], 0)
        *points, rim = cv2.perspectiveTransform(np.vstack([points, rim])[None], matrix)[0]
        moved.append({"r": round(float(np.linalg.norm(rim - points[0])) / target[1], 5),
                      "points": (np.array(points) / target[1::-1]).round(5).tolist()})
    return moved


def to_result(original: Path, result: np.ndarray, edits: dict) -> tuple[np.ndarray, tuple]:
    """Matrix from the original's pixels to those of its existing result, and the original's shape."""
    bgr = load_raw(original)[0]
    cropped, _, matrix = crop(bgr, edits.get("corners"))
    turn = edits["rotation"] if "rotation" in edits else turn_between(cropped, result)
    return rotation_matrix(cropped.shape, turn) @ matrix, bgr.shape


def enhance(bgr: np.ndarray, orienter, debug_path: Path | None = None,
            edits: dict | None = None, profile: bytes | None = None) -> tuple[np.ndarray, dict]:
    """edits: see photos.load_edits; bgr and profile: see photos.load_raw."""
    edits = edits or {}
    info = {}
    shape = bgr.shape
    progress.at("crop")
    bgr, info["cropped"], matrix = crop(bgr, edits.get("corners"), debug_path)
    if edits.get("erase"):  # before the colours are stretched, so a black corner doesn't count there
        progress.at("erase")
        bgr = tools.erase(bgr, move_strokes(edits["erase"], matrix, shape, bgr.shape))

    progress.at("turn")
    if "rotation" in edits:
        bgr = rotate(bgr, edits["rotation"])
        info["rotated"] = edits["rotation"]
    elif orienter is not None:
        deg = orienter.best_rotation(bgr)
        bgr = rotate(bgr, deg)
        info["rotated"] = deg

    progress.at("restore")
    mono = edits.get("color") or is_monochrome(bgr)
    bgr = restore_colours(to_srgb(bgr, profile), mono)
    progress.at("clean")
    bgr = denoise_and_sharpen(bgr)
    if edits.get("faces"):
        progress.at("faces")
        bgr, info["faces"] = tools.sharpen_faces(bgr, edits["faces"])
    if edits.get("color"):
        progress.at("color")
        bgr = colourise(bgr)
    if edits.get("tone"):
        bgr = adjust_tone(bgr, *edits["tone"])
    return bgr, info


def process_file(path: Path, out_dir: Path, orienter, debug_dir: Path | None = None,
                 edits: dict | None = None) -> tuple[Path, dict]:
    """Enhance one image file into out_dir/<result_stem>.jpg; the original is left untouched.

    edits None = use the ones saved for this photo."""
    if edits is None:
        edits = load_edits(path)
    name = result_stem(path) + ".jpg"
    out_path = out_dir / name
    bgr, profile = load_raw(path)
    result, info = enhance(bgr, orienter, debug_dir / name if debug_dir else None, edits, profile)
    progress.at("save")
    save_image(result, out_path, path, info)
    return out_path, info


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    parser.add_argument("input", nargs="?", default=str(config.ORIGINALS))
    parser.add_argument("output", nargs="?", default=str(config.RESULTS))
    parser.add_argument("--debug", action="store_true", help="write crop-detection overlays")
    parser.add_argument("--no-rotate", action="store_true", help="skip automatic upright rotation (saved manual ones still apply)")
    args = parser.parse_args()
    sys.stdout.reconfigure(errors="replace")  # a file name the output can't show must not stop the batch

    if args.input == str(config.ORIGINALS):
        config.move_old_folders()
    src, dst = Path(args.input), Path(args.output)
    dst.mkdir(parents=True, exist_ok=True)
    debug_dir = dst / "_debug" if args.debug else None
    if debug_dir:
        debug_dir.mkdir(exist_ok=True)

    orienter = None if args.no_rotate else tools.face_orienter()

    files = sorted(p for p in src.iterdir() if p.suffix.lower() in IMAGE_EXTENSIONS)
    if not files:
        print(f"No images found in {src}")
        return 1

    for i, path in enumerate(files, 1):
        try:
            out_path, info = process_file(path, dst, orienter, debug_dir)
            crop = "cropped" if info["cropped"] else "no crop found"
            print(f"[{i}/{len(files)}] {path.name} -> {out_path.name}  ({crop}, rotated {info.get('rotated', 0)}°)")
        except Exception as exc:  # keep going with the rest of the batch
            print(f"[{i}/{len(files)}] {path.name} FAILED: {exc}")
    print(f"Done. Results in {dst}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
