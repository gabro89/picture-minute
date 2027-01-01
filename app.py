"""Browser UI for enhance.py.

    python app.py            # opens http://127.0.0.1:8765
    python app.py --port 9000 --no-browser

Uploaded photos are saved to photos/originals/ (never modified) and the enhanced
versions to photos/enhanced/, exactly like the command-line tool. The server only listens on
this computer (127.0.0.1).
"""

import argparse
import io
import itertools
import json
import os
import re
import threading
import webbrowser
from datetime import date
from http import HTTPStatus
from pathlib import Path
from urllib.parse import quote, unquote

import cv2
import numpy as np
from PIL import Image

import colours
import config
import cropping
import deleting
import downloads
import enhance as E
import installer
import photos
import progress
import tools
from web import UI, LocalHandler, Server

ORIGINALS, RESULTS = config.ORIGINALS, config.RESULTS
PREVIEWS = config.ROOT / ".previews"
PAGES = {"/": ("index.html", "text/html"), "/app.css": ("app.css", "text/css"), "/app.js": ("app.js", "text/javascript")}
PAGES |= {f"/help/{file.name}": (f"help/{file.name}", "image/jpeg") for file in (UI / "help").glob("*.jpg")}
MAX_UPLOAD = 100 * 1024 * 1024
PREVIEW_SIZE = 1400
EDITS = ("corners", "rotation", "color", "erase", "faces", "tone")  # what can be undone one by one, see photos.load_edits

processing_lock = threading.Lock()  # one photo at a time: the work is CPU-heavy


def settings_status() -> dict:
    """What the settings window shows."""
    def entry(model_id: str, model: dict) -> dict:
        return {"id": model_id, "installed": config.model_path(model_id).exists(),
                **{key: model[key] for key in ("label", "note", "version", "size")}}

    folder = config.models_dir()
    return {
        "colour": [entry(i, m) | {"selected": i == config.colour_model_id()} for i, m in config.COLOUR_MODELS.items()],
        "tools": [entry(i, m) for i, m in config.TOOL_MODELS.items()],
        "folder": {"path": str(folder), "is_default": folder == config.MODELS, "free": installer.free_space(folder)},
        "photos": deleting.storage(ORIGINALS, RESULTS),
        "version": config.VERSION,
        "progress": installer.progress,
    }


def change_settings(change: dict) -> None:
    """change: colour_model"""
    if not isinstance(change, dict) or change.get("colour_model") not in config.COLOUR_MODELS:
        raise ValueError("invalid settings")
    config.update(lambda settings: settings.update(colour_model=change["colour_model"]))


def delete_files(model_id: str, folder: Path) -> None:
    path = folder / config.all_models()[model_id]["file"]
    path.unlink(missing_ok=True)
    path.with_suffix(".part").unlink(missing_ok=True)  # an interrupted download


def remove_model(model_id: str) -> None:
    installer.progress.update(label=f"Removing {config.all_models()[model_id]['label']}…")
    with processing_lock:
        delete_files(model_id, config.models_dir())
        tools.tool_net.cache_clear()  # a model stays in memory once used
        colours.colour_net.cache_clear()
    if model_id == config.colour_model_id():
        for other in config.COLOUR_MODELS:
            if config.model_path(other).exists():
                return change_settings({"colour_model": other})


def switch_folder(folder: Path) -> None:
    """The models are in the new folder already, see installer.copy_models."""
    old = config.models_dir()
    with processing_lock:
        config.update(lambda settings: settings.update(models_dir=None if folder == config.MODELS else str(folder)))
        for model_id in config.all_models():
            delete_files(model_id, old)


def corners_from(query: dict) -> np.ndarray | None:
    """'x,y,x,y,x,y,x,y' (tl, tr, br, bl as 0..1 fractions); missing = automatic crop."""
    if "corners" not in query:
        return None
    try:
        corners = np.array(query["corners"].split(","), np.float32).reshape(4, 2)
    except ValueError:
        raise ValueError("invalid corners") from None
    if not ((corners >= 0) & (corners <= 1)).all():  # also rejects NaN
        raise ValueError("invalid corners")
    # a positive signed area means the corners were not swapped, which would mirror the photo
    if not cv2.isContourConvex(corners) or cv2.contourArea(corners, oriented=True) < 0.005:
        raise ValueError("the frame is too small or its sides cross")
    return corners


def tone_from(query: dict) -> list | None:
    """'brightness,warmth,contrast', each -100..100; missing = keep what is saved."""
    if "tone" not in query:
        return None
    try:
        tone = [int(value) for value in query["tone"].split(",")]
    except ValueError:
        raise ValueError("invalid adjustment") from None
    if len(tone) != 3 or not all(-100 <= value <= 100 for value in tone):
        raise ValueError("invalid adjustment")
    return tone


def date_from(text: str) -> str:
    """'1974', '1974-06' or '1974. 06. 15.' as 1974[-06[-15]]; empty = no date."""
    if not text.strip():
        return ""
    match = re.fullmatch(r"([0-9]{4})(?:[-./ ]+([0-9]{1,2})(?:[-./ ]+([0-9]{1,2}))?)?[. ]*", text.strip())
    try:
        parts = [int(part) for part in match.groups() if part]
        if not date(1800, 1, 1) <= date(*(parts + [1, 1])[:3]) <= date.today():
            raise ValueError
    except (AttributeError, ValueError):  # no match, or no such day
        raise ValueError("this is not a date in the past: write it like 1974, 1974-06 or 1974-06-15") from None
    return "-".join([f"{parts[0]:04}", *(f"{part:02}" for part in parts[1:])])


def people_from(text: str) -> list[str]:
    """Names with commas between them; each once."""
    names = ("".join(c for c in " ".join(name.split()) if c.isprintable()) for name in text.split(","))
    names = list(dict.fromkeys(filter(None, names)))
    if len(names) > 60 or any(len(name) > 80 for name in names):
        raise ValueError("too many names, or one is too long")
    return names


def places_from(text: str, people: list[str]) -> list[dict]:
    """Where these people are: [{name, x, y, r}], see photos.load_edits."""
    try:
        places = [{"name": str(p["name"]), **{key: round(float(p[key]), 5) for key in "xyr"}} for p in json.loads(text)]
    except (KeyError, TypeError, ValueError):
        raise ValueError("invalid places") from None
    if len(places) > 60 or not all(abs(p["x"]) < 1000 and abs(p["y"]) < 1000 and 0 < p["r"] < 1000 for p in places):  # far outside after a tight crop; NaN is refused
        raise ValueError("invalid places")
    return [p for p in places if p["name"] in people]


def strokes_from(body: dict) -> list:
    """Brush strokes [{r, points: [[x, y], ...]}] as fractions of the result."""
    try:
        strokes = [{"r": float(s["r"]), "points": [[float(x), float(y)] for x, y in s["points"]]}
                   for s in body["strokes"]]
    except (KeyError, TypeError, ValueError):
        raise ValueError("invalid strokes") from None
    for stroke in strokes:  # written so that NaN is refused too
        if not (0 < stroke["r"] <= 0.5 and stroke["points"]
                and all(-1 <= v <= 2 for point in stroke["points"] for v in point)):
            raise ValueError("invalid strokes")
    return strokes


# ---------------------------------------------------------------- files

def safe_upload_name(name: str) -> str:
    name = Path(name).name.strip()
    if not name or Path(name).suffix.lower() not in photos.IMAGE_EXTENSIONS:
        raise ValueError("unsupported file type")
    return name


def original_by_stem(stem: str) -> Path:
    stem = Path(stem).name
    for path in ORIGINALS.glob("*.*"):  # nothing if there is no such folder yet
        # the names first: result_stem looks at the disk, which adds up with hundreds of photos
        if stem in (path.stem, path.name) and path.suffix.lower() in photos.IMAGE_EXTENSIONS and photos.result_stem(path) == stem:
            return path
    raise FileNotFoundError(stem)


def result_by_stem(stem: str) -> Path:
    path = RESULTS / (Path(stem).name + ".jpg")
    if not path.exists():
        raise FileNotFoundError(stem)
    return path


def store_upload(name: str, data: bytes) -> Path:
    """Save into photos/originals/ without ever overwriting a different photo."""
    def taken(path: Path) -> bool:
        if path.exists():
            return path.read_bytes() != data
        return (photos.result_stem(path) != path.stem  # a.heic is there already, this is a.jpg
                or (RESULTS / (path.stem + ".jpg")).exists())  # a result whose original was deleted

    target = ORIGINALS / name
    n = 2
    while taken(target):
        target = ORIGINALS / f"{Path(name).stem}_{n}{Path(name).suffix}"
        n += 1
    if not target.exists():
        target.write_bytes(data)
        photos.save_edits(target, {})  # leftovers of a deleted photo with the same name
    return target


def store_prints(name: str, data: bytes) -> list[Path]:
    """Every print of a scan as an original of its own, with its corners; the whole scan if there are not several."""
    with processing_lock:
        scan, profile = photos.load_raw(io.BytesIO(data))
        quads = cropping.find_prints(scan)
        if len(quads) < 2:
            return [store_upload(name, data)]
        stored = []
        margin = max(scan.shape) // 100  # so that the corners can be corrected by hand
        for n, quad in enumerate(quads, 1):
            x0, y0 = np.maximum(quad.min(axis=0).astype(int) - margin, 0)
            x1, y1 = np.minimum(quad.max(axis=0).astype(int) + margin, scan.shape[1::-1])
            piece = io.BytesIO()
            Image.fromarray(cv2.cvtColor(scan[y0:y1, x0:x1], cv2.COLOR_BGR2RGB)).save(piece, "PNG", compress_level=1, icc_profile=profile)
            path = store_upload(f"{Path(name).stem}_{n}.png", piece.getvalue())
            corners = np.clip((quad - (x0, y0)) / (x1 - x0, y1 - y0), 0, 1).tolist()
            photos.save_edits(path, {"corners": corners} | photos.load_edits(path))  # the same scan again: keep what was done
            stored.append(path)
        return stored


def preview_jpeg(kind: str, stem: str) -> bytes:
    """Browser-friendly downscaled JPEG (HEIC can't be shown directly), cached on disk.
    kind: original, result, or before: the original cut and turned like the result, to compare the two."""
    source = original_by_stem(stem) if kind == "original" else result_by_stem(stem)
    cached, changed = PREVIEWS / kind / (source.name + ".jpg"), source.stat().st_mtime_ns
    if cached.exists() and cached.stat().st_mtime_ns == changed:
        return cached.read_bytes()
    image = photos.load_image(source)
    if kind == "before":
        original = original_by_stem(stem)
        matrix, _ = E.to_result(original, image, photos.load_edits(original))
        image = cv2.warpPerspective(photos.load_image(original), matrix, image.shape[1::-1])
    small = cropping.downscale(image, PREVIEW_SIZE)[0] if max(image.shape[:2]) > PREVIEW_SIZE else image
    ok, jpeg = cv2.imencode(".jpg", small, [cv2.IMWRITE_JPEG_QUALITY, 85])
    if not ok:
        raise RuntimeError("preview encoding failed")
    cached.parent.mkdir(parents=True, exist_ok=True)
    cached.write_bytes(jpeg.tobytes())
    os.utime(cached, ns=(changed, changed))  # equal, not just newer: a photo may be replaced by an older one
    return jpeg.tobytes()


def describe(original: Path) -> dict:
    stem = photos.result_stem(original)
    result = RESULTS / (stem + ".jpg")
    item = {
        "stem": stem,
        "name": original.name,
        "done": result.exists(),
        "edits": photos.load_edits(original),
        "version": result.stat().st_mtime_ns // 1_000_000 if result.exists() else 0,
    }
    if item["done"]:
        try:
            with Image.open(result, formats=photos.FORMATS) as picture:  # reads the header only; for the album's layout
                item["size"], item["info"] = picture.size, photos.info_in(picture)
        except OSError:  # damaged: Redo makes it again
            item["done"] = False
    return item


def describe_result(result: Path) -> dict | None:
    """A finished photo whose original was deleted: it can be looked at and downloaded, not edited. None if it is damaged."""
    try:
        with Image.open(result, formats=photos.FORMATS) as picture:
            size = picture.size
    except OSError:
        return None
    return {"stem": result.stem, "name": result.name, "done": True, "original": False, "size": size,
            "edits": photos.edits_of_result(result.stem, ORIGINALS), "version": result.stat().st_mtime_ns // 1_000_000}


def list_items() -> list[dict]:
    items = [describe(p) for p in ORIGINALS.glob("*.*") if p.suffix.lower() in photos.IMAGE_EXTENSIONS]
    stems = {item["stem"] for item in items}
    items += filter(None, (describe_result(p) for p in RESULTS.glob("*.jpg") if p.stem not in stems))
    return sorted(items, key=lambda item: item["name"])


def delete_photos(stems: list[str]) -> str:
    """One deletion, so that they come back together."""
    # shortcut: if a.heic and a.jpg both exist, deleting one renames the other's result, so that one needs a Redo
    with processing_lock:
        files = []
        for stem in dict.fromkeys(stems):
            result = RESULTS / (Path(stem).name + ".jpg")
            found = [result] if result.exists() else []
            try:
                original = original_by_stem(stem)
                found += [p for p in (original, photos.edits_path(original)) if p.exists()]
            except FileNotFoundError:
                if not found:
                    raise
            files += found
        return deleting.delete(files, ORIGINALS, RESULTS)


def delete_all(kind: str) -> None:
    """kind: originals (the edits stay: they hold the captions of the results) or enhanced"""
    with processing_lock:
        files = {"originals": [p for p in ORIGINALS.glob("*.*") if p.suffix.lower() in photos.IMAGE_EXTENSIONS],
                 "enhanced": list(RESULTS.glob("*.jpg"))}.get(kind)
        if files is None:
            raise ValueError("unknown photos")
        if files:
            deleting.delete(files, ORIGINALS, RESULTS)


def auto_corners(stem: str) -> list:
    """Where the automatic crop would cut: the starting frame of the manual editor."""
    small = cropping.downscale(photos.load_raw(original_by_stem(stem))[0])[0]
    quad = cropping.find_print(small)
    if quad is None:
        return [[0, 0], [1, 0], [1, 1], [0, 1]]
    return np.clip(quad / small.shape[1::-1], 0, 1).tolist()


def saved_strokes(stem: str) -> list:
    """The eraser strokes of a photo, as fractions of its result."""
    original, result = original_by_stem(stem), photos.load_image(result_by_stem(stem))
    edits = photos.load_edits(original)
    if not edits.get("erase"):
        return []
    matrix, shape = E.to_result(original, result, edits)
    return E.move_strokes(edits["erase"], matrix, shape, result.shape)


def found_scratches(stem: str) -> list:
    """Suggested eraser strokes for what is still scratched, as fractions of the result."""
    with processing_lock:
        return tools.find_scratches(photos.load_image(result_by_stem(stem)))


def run_enhance(original: Path, query: dict | None = None,
                strokes: list | None = None) -> dict:
    """Re-render from the original; edits in the query are added to the saved ones.
    strokes replace the saved eraser strokes."""
    query = query or {}
    shown = RESULTS / (photos.result_stem(original) + ".jpg")
    corners, tone = corners_from(query), tone_from(query)
    faces = int(query.get("faces", "0"))  # percent
    if not 0 <= faces <= 100:
        raise ValueError("invalid strength")
    if query.get("undo", EDITS[0]) not in EDITS:
        raise ValueError("unknown edit")
    RESULTS.mkdir(parents=True, exist_ok=True)
    with processing_lock:
        edits = photos.load_edits(original)
        before = None
        if edits.get("places") and shown.exists():  # they have to move with a new crop or rotation
            result = photos.load_image(shown)
            before = E.to_result(original, result, edits)[0], result.shape
        if query.get("auto") == "1":  # these are facts about the photo, not corrections
            edits = {key: edits[key] for key in ("date", "caption", "people", "places", "story", "ready") if key in edits}
        edits.pop(query.get("undo"), None)
        if corners is not None:
            edits["corners"] = corners.tolist()
        if query.get("color") == "1":
            edits["color"] = True
        if faces:
            edits["faces"] = faces / 100
        if tone and any(tone):
            edits["tone"] = tone
        elif tone:  # all back in the middle
            edits.pop("tone", None)
        if strokes:  # kept relative to the original, so a later crop or rotation doesn't move them
            result = photos.load_image(result_by_stem(photos.result_stem(original)))
            matrix, shape = E.to_result(original, result, edits)
            edits["erase"] = E.move_strokes(strokes, np.linalg.inv(matrix), result.shape, shape)
        elif strokes is not None:
            edits.pop("erase", None)
        try:
            with progress.tracking(query.get("job", ""), edits):
                E.process_file(original, RESULTS, tools.face_orienter(), edits=edits)
        except progress.Cancelled:  # nothing was saved: the photo is as it was
            return describe(original) | {"cancelled": True}
        if before:
            result = photos.load_image(shown)
            matrix = E.to_result(original, result, edits)[0] @ np.linalg.inv(before[0])
            edits["places"] = moved_places(edits["places"], matrix, before[1], result.shape)
        photos.save_edits(original, edits)
        if before:
            photos.update_exif(shown, original)
    return describe(original)


def moved_places(places: list[dict], matrix: np.ndarray, source: tuple, target: tuple) -> list[dict]:
    circles = E.move_strokes([{"r": p["r"], "points": [[p["x"], p["y"]]]} for p in places], matrix, source, target)
    return [{"name": p["name"], "x": c["points"][0][0], "y": c["points"][0][1], "r": c["r"]} for p, c in zip(places, circles)]


def rotate_result(stem: str, degrees: int) -> dict:
    if degrees % 90:
        raise ValueError("rotation must be a multiple of 90 degrees")
    path, original = result_by_stem(stem), original_by_stem(stem)
    with processing_lock:
        image, edits = photos.load_image(path), photos.load_edits(original)
        if "rotation" not in edits:
            edits["rotation"] = E.current_rotation(original, image, edits)
        edits["rotation"] = (edits["rotation"] + degrees) % 360
        with Image.open(path, formats=photos.FORMATS) as picture:
            info = photos.info_in(picture)
        turned = E.rotate(image, degrees % 360)
        if edits.get("places"):
            edits["places"] = moved_places(edits["places"], E.rotation_matrix(image.shape, degrees), image.shape, turned.shape)
        photos.save_image(turned, path, original, info)
        photos.save_edits(original, edits)
        if edits.get("places"):
            photos.update_exif(path, original)
    return describe(original)


def set_fact(stem: str, key: str, value: str) -> dict:
    """key: date, caption or story; an empty value removes it."""
    path, original = result_by_stem(stem), original_by_stem(stem)
    with processing_lock:
        edits = photos.load_edits(original)
        edits.pop(key, None)
        photos.save_edits(original, edits | ({key: value} if value else {}))
        photos.update_exif(path, original)
    return describe(original)


def set_people(stem: str, people: list[str], places: list[dict] | None = None) -> dict:
    """places: None keeps where they are, also of the one whose name was corrected."""
    path, original = result_by_stem(stem), original_by_stem(stem)
    with processing_lock:
        edits = photos.load_edits(original)
        if places is None:
            before = edits.get("people", [])
            gone, new = [n for n in before if n not in people], [n for n in people if n not in before]
            renamed = dict(zip(gone, new)) if len(gone) == len(new) == 1 else {}
            places = [p | {"name": name} for p in edits.get("places", []) if (name := renamed.get(p["name"], p["name"])) in people]
        edits = {key: value for key, value in edits.items() if key not in ("people", "places")}
        photos.save_edits(original, edits | ({"people": people} if people else {}) | ({"places": places} if places else {}))
        photos.update_exif(path, original)
    return describe(original)


def set_ready(stems: list[str], on: bool) -> None:
    originals = [original_by_stem(stem) for stem in stems]  # all of them or none
    with processing_lock:
        for original in originals:
            edits = photos.load_edits(original)
            edits.pop("ready", None)
            photos.save_edits(original, edits | ({"ready": True} if on else {}))


def chosen_results(query: dict) -> list[tuple[Path, dict]]:
    """[(finished photo, its edits)] of the stems in the query, or of all photos."""
    def edits(stem: str) -> dict:
        try:
            return photos.load_edits(original_by_stem(stem))
        except FileNotFoundError:  # the original was deleted
            return photos.edits_of_result(stem, ORIGINALS)

    paths = [result_by_stem(stem) for stem in query["stems"].split("/")] if "stems" in query else sorted(RESULTS.glob("*.jpg"))
    return [(path, edits(path.stem)) for path in paths]


# ---------------------------------------------------------------- HTTP

class Handler(LocalHandler):
    def stems_sent(self) -> list[str]:
        length = int(self.headers.get("Content-Length", "0"))
        if not 0 < length <= 5_000_000:
            raise ValueError("unknown photos")
        stems = json.loads(self.rfile.read(length))
        if not (isinstance(stems, list) and stems and all(isinstance(stem, str) for stem in stems)):
            raise ValueError("unknown photos")
        return stems

    def send_zip(self, parts):
        """Made while it is sent: hundreds of photos don't fit in the memory, and the download shows at once."""
        first = next(parts)  # an error up to here can still be told
        self.protocol_version = "HTTP/1.1"  # for the chunks: without their end, the browser knows that the file is not whole
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", "application/zip")
        self.send_header("Transfer-Encoding", "chunked")
        self.send_header("Connection", "close")
        self.send_header("Content-Disposition", 'attachment; filename="enhanced-photos.zip"')
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        try:
            for part in itertools.chain([first], parts):
                self.wfile.write(b"%x\r\n%b\r\n" % (len(part), part))
            self.wfile.write(b"0\r\n\r\n")
        except Exception as exc:  # cancelled, or a photo can't be read: too late for an answer
            print(f"The ZIP was not finished: {exc}")

    def do_GET(self):
        if not self.from_this_page():
            return self.fail(HTTPStatus.FORBIDDEN, "not available from other sites")
        path, query = self.route()
        try:
            if path in PAGES:
                file, content_type = PAGES[path]
                self.send_bytes((UI / file).read_bytes(), content_type + "; charset=utf-8")
            elif self.send_translation(path):
                pass
            elif path == "/api/items":
                self.send_json({"items": list_items(), "version": config.VERSION})
            elif path == "/api/settings":
                self.send_json(settings_status())
            elif path == "/api/progress":
                self.send_json(progress.status())
            elif path == "/api/corners":
                self.send_json({"corners": auto_corners(query.get("stem", ""))})
            elif path == "/api/strokes":
                self.send_json({"strokes": saved_strokes(query.get("stem", ""))})
            elif path == "/api/faces":
                with processing_lock:  # the detector can do one photo at a time
                    self.send_json({"faces": tools.find_faces(photos.load_image(result_by_stem(query.get("stem", ""))))})
            elif path == "/api/scratches":
                self.send_json({"strokes": found_scratches(query.get("stem", ""))})
            elif path.startswith("/img/"):
                _, _, kind, stem = path.split("/", 3)
                if kind not in ("original", "result", "before"):
                    raise FileNotFoundError(kind)
                self.send_bytes(preview_jpeg(kind, unquote(stem)), "image/jpeg")
            elif path == "/api/estimate":
                chosen, options = chosen_results(query), downloads.options_from(query)
                self.send_json({"size": downloads.expected_size([result for result, _ in chosen], options),
                                "name": downloads.file_name(chosen[0][0].stem, chosen[0][1], options) if chosen else ""})
            elif path == "/download":
                options = downloads.options_from(query)
                (result, edits), = chosen_results(query)
                name = quote(downloads.file_name(result.stem, edits, options))  # headers can't hold letters like ő
                self.send_bytes(downloads.convert(result, options), downloads.TYPES[options["format"]][1],
                                extra={"Content-Disposition": f"attachment; filename*=UTF-8''{name}"})
            elif path == "/download-all":
                self.send_zip(downloads.zip_parts(chosen_results(query), downloads.options_from(query)))
            else:
                self.fail(HTTPStatus.NOT_FOUND, "no such page")
        except FileNotFoundError:
            self.fail(HTTPStatus.NOT_FOUND, "no such photo")
        except ValueError as exc:
            self.fail(HTTPStatus.BAD_REQUEST, str(exc))
        except ConnectionError:
            pass  # the page was closed or reloaded meanwhile
        except Exception as exc:
            self.fail(HTTPStatus.INTERNAL_SERVER_ERROR, str(exc))

    def do_POST(self):
        if not self.from_this_page():
            return self.fail(HTTPStatus.FORBIDDEN, "not available from other sites")
        path, query = self.route()
        try:
            if path == "/api/upload":
                length = int(self.headers.get("Content-Length", "0"))
                if not 0 < length <= MAX_UPLOAD:
                    return self.fail(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, "the file is empty or too large")
                name = safe_upload_name(query.get("name", ""))
                ORIGINALS.mkdir(parents=True, exist_ok=True)
                data = self.rfile.read(length)
                if len(data) != length:
                    raise ValueError("the upload was interrupted")
                try:
                    Image.open(io.BytesIO(data), formats=photos.FORMATS).load()
                except Exception:  # Pillow raises many kinds
                    raise ValueError("this file is damaged or not a photo") from None
                if query.get("split") == "1":  # the page then asks for them one by one
                    self.send_json({"items": [describe(path) for path in store_prints(name, data)]})
                else:
                    self.send_json(run_enhance(store_upload(name, data), query))
            elif path == "/api/process":
                length = int(self.headers.get("Content-Length", "0"))
                if length > 5_000_000:
                    raise ValueError("too many strokes")
                strokes = strokes_from(json.loads(self.rfile.read(length))) if length > 0 else None
                self.send_json(run_enhance(original_by_stem(query.get("stem", "")), query, strokes))
            elif path == "/api/cancel":
                progress.cancel(query.get("job", ""))
                self.send_json({})
            elif path == "/api/rotate":
                self.send_json(rotate_result(query.get("stem", ""), int(query.get("deg", "90"))))
            elif path == "/api/date":
                self.send_json(set_fact(query.get("stem", ""), "date", date_from(query.get("date", ""))))
            elif path == "/api/caption":
                caption = " ".join(query.get("text", "").split())
                if len(caption) > 200:
                    raise ValueError("the caption is too long")
                self.send_json(set_fact(query.get("stem", ""), "caption", caption))
            elif path == "/api/story":
                story = "\n".join(" ".join(line.split()) for line in query.get("text", "").splitlines()).strip()
                if len(story) > 2000:
                    raise ValueError("the story is too long")
                self.send_json(set_fact(query.get("stem", ""), "story", story))
            elif path == "/api/people":
                self.send_json(set_people(query.get("stem", ""), people_from(query.get("names", ""))))
            elif path == "/api/places":
                people = people_from(query.get("names", ""))
                self.send_json(set_people(query.get("stem", ""), people, places_from(query.get("places", ""), people)))
            elif path == "/api/delete":
                if query.get("all"):
                    delete_all(query["all"])
                    self.send_json({"items": list_items()} | settings_status())
                else:
                    self.send_json({"deletion": delete_photos(self.stems_sent())})
            elif path == "/api/ready":
                set_ready(self.stems_sent(), query.get("on") == "1")
                self.send_json({})
            elif path == "/api/restore":
                with processing_lock:
                    complete = deleting.restore(ORIGINALS, RESULTS, query.get("deletion", ""))
                self.send_json({"items": list_items(), "complete": complete} | settings_status())
            elif path == "/api/empty-deleted":
                with processing_lock:
                    deleting.empty()
                self.send_json(settings_status())
            elif path == "/api/settings":
                length = int(self.headers.get("Content-Length", "0"))
                if not 0 < length <= 10_000:
                    raise ValueError("invalid settings")
                change_settings(json.loads(self.rfile.read(length)))
                self.send_json(settings_status())
            elif path == "/api/download":
                model = query.get("model", "")
                if model in config.TOOL_MODELS:
                    installer.start(lambda: installer.download_model(config.TOOL_MODELS[model]))
                elif model in config.COLOUR_MODELS:
                    installer.start(lambda: installer.download_model(config.COLOUR_MODELS[model]),
                                    lambda: change_settings({"colour_model": model}))
                else:
                    raise ValueError("unknown model")
                self.send_json(settings_status())
            elif path == "/api/remove":
                model = query.get("model", "")
                if model not in config.all_models():
                    raise ValueError("unknown model")
                installer.start(lambda: remove_model(model))
                self.send_json(settings_status())
            elif path == "/api/folder":
                length = int(self.headers.get("Content-Length", "0"))
                if not 0 <= length <= 10_000:
                    raise ValueError("invalid folder")
                folder = installer.usable_folder(self.rfile.read(length).decode())
                installer.start(lambda: installer.copy_models(folder), lambda: switch_folder(folder))
                self.send_json(settings_status())
            else:
                self.fail(HTTPStatus.NOT_FOUND, "no such action")
        except ValueError as exc:
            self.fail(HTTPStatus.BAD_REQUEST, str(exc))
        except FileNotFoundError:
            self.fail(HTTPStatus.NOT_FOUND, "no such photo")
        except Exception as exc:
            self.fail(HTTPStatus.INTERNAL_SERVER_ERROR, str(exc))


def main():
    parser = argparse.ArgumentParser(description="Browser UI for the photo enhancer")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--no-browser", action="store_true", help="don't open a browser tab")
    args = parser.parse_args()

    url = f"http://127.0.0.1:{args.port}"
    try:
        server = Server(("127.0.0.1", args.port), Handler)
    except OSError:
        print(f"Port {args.port} is in use, the app is probably already running: {url}")
        if not args.no_browser:
            webbrowser.open(url)
        return
    config.move_old_folders()  # only now: another copy of the app may have been using them
    print(f"Picture Minute {config.VERSION} is running: {url}   (stop with Ctrl+C)")
    if not args.no_browser:
        threading.Timer(0.5, webbrowser.open, (url,)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
