"""Self-check of the whole app: python test.py"""

import hashlib
import html
import io
import json
import os
import re
import socket
import subprocess
import sys
import tempfile
import threading
import zipfile
from http.client import IncompleteRead
from http.server import BaseHTTPRequestHandler
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import quote
from urllib.request import Request, urlopen
from xml.etree import ElementTree

import cv2
import numpy as np
from PIL import Image, ImageCms

import app
import colours
import config
import cropping
import deleting
import downloads
import enhance as E
import installer
import photos
import tools


def rejected(corners: str) -> bool:
    try:
        app.corners_from({"corners": corners})
    except ValueError:
        return True
    return False


def zip_names(stems: list[str] | None = None) -> list[str]:
    chosen = app.chosen_results({"stems": "/".join(stems)} if stems else {})
    archive = zipfile.ZipFile(io.BytesIO(b"".join(downloads.zip_parts(chosen, downloads.options_from({})))))
    assert archive.testzip() is None
    return archive.namelist()


assert app.corners_from({}) is None
assert rejected("0,0,1,0,1,1")                    # three corners
assert rejected("0,0,nan,0,1,1,0,1")
assert rejected("0,0,1.2,0,1,1,0,1")              # outside the photo
assert rejected("0,0,1,1,1,0,0,1")                # crossing sides
assert rejected("1,0,0,0,0,1,1,1")                # mirrored
assert rejected("0,0,0.01,0,0.01,0.01,0,0.01")    # tiny

# a bright print on a dark page, cut exactly at its corners: no page may remain
photo = np.full((1200, 1600, 3), 20, np.uint8)
photo[300:900, 400:1200] = np.random.default_rng(0).integers(120, 220, (600, 800, 3), np.uint8)
corners = app.corners_from({"corners": "0.25,0.25,0.75,0.25,0.75,0.75,0.25,0.75"})
seen = []


class Recorder:
    def best_rotation(self, bgr):
        seen.append(bgr)
        return 0


_, info = E.enhance(photo, Recorder(), edits={"corners": corners.tolist()})
assert info["cropped"] and seen[0].shape == (600, 800, 3), seen[0].shape
assert seen[0][5:-5, 5:-5].min() > 60

# prints on a scan: slightly turned ones too, row by row, without the lid; white parts don't cut one in two, dust is left out
def scan_of_prints(lid: int) -> np.ndarray:
    scan = np.random.default_rng(1).normal(lid, 1.5, (1754, 1240, 3)).clip(0, 255).astype(np.uint8)
    for n, (centre, angle) in enumerate([((320, 330), 3), ((900, 300), -4), ((330, 1000), 0), ((900, 1040), 8)]):
        box = cv2.boxPoints((centre, (420, 560), angle)).astype(np.int32)
        cv2.fillConvexPoly(scan, box, (60, 90 + 30 * n, 140))
    cv2.line(scan, (100, 800), (560, 1200), (lid, lid, lid), 40)  # as white as the lid, right across the third print
    scan[1600:1606, 600:606] = 128
    return scan


for lid in 250, 12:
    quads = cropping.find_prints(scan_of_prints(lid))
    centres = np.array([quad.mean(axis=0) for quad in quads])
    assert len(quads) == 4 and np.abs(centres - [(320, 330), (900, 300), (330, 1000), (900, 1040)]).max() < 4, centres
    for quad in quads:
        assert np.allclose(sorted((np.linalg.norm(quad[1] - quad[0]), np.linalg.norm(quad[2] - quad[1]))), (420, 560), atol=6), quad
        assert cv2.contourArea(quad.astype(np.float32), oriented=True) > 0  # not mirrored
assert cropping.find_prints(np.full((1754, 1240, 3), 250, np.uint8)) == []
# a bluish lid that is not the same everywhere, and white paper along the edges of the glass
scan = np.empty((1754, 1240, 3), np.uint8)
scan[:] = (251, 250, 246)
scan[:, 560:620] = (251, 251, 249)
for y, x in (0, 0), (0, 680), (920, 0), (920, 680):
    scan[y:y + 834, x:x + 560] = (244, 250, 250)
    scan[y + 60:y + 774, x + 60:x + 500] = (60, 90, 120)
assert len(cropping.find_prints(scan)) == 4
# prints of different heights that touch, at the edge of the glass, with its shadow running on below them
scan = np.full((1754, 1240, 3), 250, np.uint8)
scan[:, :8] = 60
scan[:600, :400], scan[:450, 400:900] = (150, 190, 205), (60, 90, 120)
quads = cropping.find_prints(scan)
assert np.allclose([quad.mean(axis=0) for quad in quads], [(200, 300), (650, 225)], atol=6), quads

# edits survive on disk and win over the automatic rotation; accented names work
with tempfile.TemporaryDirectory() as tmp:
    app.ORIGINALS, app.RESULTS = Path(tmp) / "in", Path(tmp) / "out"
    app.ORIGINALS.mkdir()
    app.RESULTS.mkdir()
    tools.face_orienter = lambda: Recorder()
    photo[300:600, 400:800] = 250  # a landmark, so the four rotations differ
    original = app.ORIGINALS / "képő.png"
    photos.save_image(photo, original)
    app.run_enhance(original, {"corners": "0.25,0.25,0.75,0.25,0.75,0.75,0.25,0.75"})
    server = app.Server(("127.0.0.1", 0), app.Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    with urlopen(f"http://127.0.0.1:{server.server_port}/download?stems={quote('képő')}") as response:
        assert response.read() == (app.RESULTS / "képő.jpg").read_bytes()
        assert response.headers["Content-Disposition"].endswith(quote("képő.jpg"))
    for page in app.PAGES:
        with urlopen(f"http://127.0.0.1:{server.server_port}{page}") as response:
            assert response.status == 200 and response.read()
    for site, status in ("same-origin", 200), ("none", 200), ("cross-site", 403), ("same-site", 403):
        request = Request(f"http://127.0.0.1:{server.server_port}/img/result/{quote('képő')}", headers={"Sec-Fetch-Site": site})
        try:
            assert urlopen(request).status == status, site
        except HTTPError as error:
            assert error.code == status, site
    # a name is stored exactly as it is, an upload that breaks off leaves nothing behind
    upload = original.read_bytes()
    with socket.create_connection(server.server_address) as client:
        client.sendall(b"POST /api/upload?name=half.png HTTP/1.0\r\nHost: 127.0.0.1\r\nContent-Length: %d\r\n\r\n" % len(upload)
                       + upload[:1000])
        client.shutdown(socket.SHUT_WR)
        assert b"interrupted" in client.makefile("rb").read()
    try:
        urlopen(f"http://127.0.0.1:{server.server_port}/api/upload?name=half.png", upload[:1000])
        raise AssertionError("damaged photo accepted")
    except HTTPError as error:
        assert b"damaged" in error.read()
    assert not (app.ORIGINALS / "half.png").exists()
    disguised = io.BytesIO()
    Image.new("RGB", (8, 8)).save(disguised, "GIF")
    try:
        urlopen(f"http://127.0.0.1:{server.server_port}/api/upload?name=gif.png", disguised.getvalue())
        raise AssertionError("a format that is not supported was accepted")
    except HTTPError as error:
        assert error.code == 400
    for extension, kind in (".heic", "HEIF"), (".jpg", "JPEG"), (".jpg", "MPO"), (".png", "PNG"), (".tif", "TIFF"), (".bmp", "BMP"), (".webp", "WEBP"):
        sample = Path(tmp) / f"sample{extension}"
        Image.new("RGB", (64, 48)).save(sample, kind)
        assert photos.load_image(sample).shape == (48, 64, 3), kind
    assert app.safe_upload_name("50%20.jpg") == "50%20.jpg"
    server.shutdown()
    server.server_close()
    # the command line gets through a name that its output can't show
    log = subprocess.run([sys.executable, "enhance.py", app.ORIGINALS, Path(tmp) / "cli"], cwd=config.ROOT,
                         env={**os.environ, "PYTHONUTF8": "0", "PYTHONIOENCODING": "cp1252"}, capture_output=True)
    assert log.returncode == 0 and b"FAILED" not in log.stdout and (Path(tmp) / "cli" / "képő.jpg").exists(), log
    app.rotate_result("képő", 90)
    edits = photos.load_edits(original)
    assert edits["rotation"] == 90 and len(edits["corners"]) == 4, edits
    app.rotate_result("képő", 90)
    before = photos.load_image(app.RESULTS / "képő.jpg")
    E.process_file(original, app.RESULTS, Recorder())  # what the command line does
    after = photos.load_image(app.RESULTS / "képő.jpg")
    assert before.shape == after.shape and np.abs(before.astype(int) - after).mean() < 5
    # the original lines up with its cropped and turned result
    app.PREVIEWS = Path(tmp) / "previews"
    lined, shown = (cv2.cvtColor(cv2.imdecode(np.frombuffer(app.preview_jpeg(kind, "képő"), np.uint8), 1), cv2.COLOR_BGR2GRAY)
                    for kind in ("before", "result"))
    assert lined.shape == shown.shape and np.corrcoef(lined.ravel(), shown.ravel())[0, 1] > 0.8
    del edits["rotation"]  # unknown rotation of an older result is worked out from the pixels
    assert E.current_rotation(original, after, edits) == 180
    app.run_enhance(original, {"auto": "1"})
    assert photos.load_edits(original) == {}
    photos.save_edits(original, {"rotation": 90})
    photos.edits_path(original).write_text("{bro")
    assert app.describe(original)["edits"] == {} and photos.edits_path(original).with_suffix(".damaged").exists()

    # a photo replaced by an older one gets a new preview
    old_preview = app.preview_jpeg("original", "képő")
    photos.save_image(255 - photo, original)
    os.utime(original, (10 ** 9, 10 ** 9))
    assert app.preview_jpeg("original", "képő") != old_preview

    # 16-bit greyscale keeps its shades
    Image.fromarray(np.linspace(0, 65535, 1200).reshape(30, 40).astype(np.uint16)).save(Path(tmp) / "grey.tif")
    grey = photos.load_image(Path(tmp) / "grey.tif")
    assert grey[0, 0, 0] == 0 and 120 < grey[15, 0, 0] < 135 and grey[-1, -1, 0] == 255

    # saving works while the previous result is being read, and leaves no temporary file
    with open(app.RESULTS / "képő.jpg", "rb") as reading:
        threading.Timer(0.3, reading.close).start()
        photos.save_image(photo, app.RESULTS / "képő.jpg")
    assert [p.name for p in app.RESULTS.iterdir()] == ["képő.jpg"]

with tempfile.TemporaryDirectory() as tmp:
    app.ORIGINALS, app.RESULTS = Path(tmp) / "in", Path(tmp) / "out"
    app.ORIGINALS.mkdir()
    app.RESULTS.mkdir()
    # same name, different photo: neither the originals nor the results may collide
    names = [app.store_upload(n, d).name for n, d in
             (("a.heic", b"1"), ("a.jpg", b"2"), ("a.jpg", b"3"), ("a.jpg", b"2"), ("a.heic", b"1"))]
    assert names == ["a.heic", "a_2.jpg", "a_3.jpg", "a_2.jpg", "a.heic"], names
    (app.ORIGINALS / "a.png").write_bytes(b"4")  # copied into the folder by hand
    assert {i["stem"] for i in app.list_items()} == {"a.heic", "a.png", "a_2", "a_3"}
    assert app.original_by_stem("a.png").name == "a.png"

    # every print of a scan is an original of its own; the same scan again makes no copies and keeps the edits
    ok, scan = cv2.imencode(".png", scan_of_prints(250))
    prints = app.store_prints("scan.png", scan.tobytes())
    assert [p.name for p in prints] == [f"scan_{n}.png" for n in range(1, 5)] and not (app.ORIGINALS / "scan.png").exists()
    for path in prints:
        app.corners_from({"corners": ",".join(str(v) for xy in photos.load_edits(path)["corners"] for v in xy)})
        cut = E.crop(photos.load_raw(path)[0], photos.load_edits(path)["corners"])[0]
        assert cut[:, [0, -1]].max() < 200 and np.allclose(cut.shape[:2], (560, 420), atol=8) or path == prints[2], path
    photos.save_edits(prints[0], photos.load_edits(prints[0]) | {"caption": "Anna"})
    assert app.store_prints("scan.png", scan.tobytes()) == prints and photos.load_edits(prints[0])["caption"] == "Anna"
    ok, single = cv2.imencode(".png", np.full((300, 400, 3), 250, np.uint8))
    assert [p.name for p in app.store_prints("one.png", single.tobytes())] == ["one.png"]
    for path in [*prints, app.ORIGINALS / "one.png"]:
        path.unlink()

    # colour profiles are honoured (sRGB changes nothing, a damaged one is ignored)
    # and dates survive while the rest of the EXIF does not
    exif = Image.Exif()
    exif[0x0112], exif[0x0132], exif[0x8769] = 1, "2020:01:02 03:04:05", {0x9003: "2020:01:02 03:04:05"}
    exif[0x8825] = {1: "N"}
    photo_path, out = Path(tmp) / "p.png", Path(tmp) / "o.jpg"
    srgb = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()
    for profile in (srgb, b"broken"):
        Image.new("RGB", (40, 30), (200, 100, 50)).save(photo_path, icc_profile=profile, exif=exif)
        assert np.abs(photos.load_image(photo_path)[0, 0].astype(int) - (50, 100, 200)).max() <= 1
    photos.save_image(photos.load_image(photo_path), out, photo_path)
    saved = Image.open(out).getexif()
    assert saved[0x0132] == saved.get_ifd(0x8769)[0x9003] == "2020:01:02 03:04:05"
    # the user's own date: the picture stays exactly the same, again and again
    pixels = photos.load_image(out)
    for given, expected in (("1974-06", "1974:06:01 12:00:00"), ("1981", "1981:01:01 12:00:00"), ("", "2020:01:02 03:04:05")):
        photos.save_edits(photo_path, {"date": given} if given else {})
        photos.update_exif(out, photo_path)
        saved = Image.open(out).getexif()
        assert saved.get_ifd(0x8769)[0x9003] == expected and saved[0x0132] == "2020:01:02 03:04:05"
        assert (photos.load_image(out) == pixels).all()
    assert 0x0112 not in saved and 0x8825 not in saved

# models load from an accented folder too, which OpenCV's own file reading can't do
with tempfile.TemporaryDirectory() as tmp:
    model_copy = Path(tmp) / "képő.onnx"
    model_copy.write_bytes(tools.FACE_MODEL.read_bytes())
    assert tools.FaceOrienter(model_copy).best_rotation(np.zeros((300, 300, 3), np.uint8)) == 0

# a side on the page's edge moves in to the print; a side already on the print stays
page = np.full((800, 1000), 30, np.uint8)
page[200:700, 100:900] = 160
blurred = cv2.GaussianBlur(page, (5, 5), 0)
gx, gy = (cv2.Sobel(blurred, cv2.CV_32F, *d, ksize=3) for d in ((1, 0), (0, 1)))
quad = np.float32([[100, 60], [900, 60], [900, 700], [100, 700]])
moved = cropping.skip_album_page(quad, blurred, [(200.0, np.pi / 2), (450.0, np.pi / 2)], [(100.0, 0.0)], gx, gy)
assert np.abs(moved - [[100, 200], [900, 200], [900, 700], [100, 700]]).max() < 1, moved

if config.model_path(config.colour_model_id()).exists():  # colourising adds colour but must not touch the lightness
    gray = np.repeat(np.tile(np.linspace(40, 220, 300, dtype=np.uint8), (200, 1))[..., None], 3, 2)
    coloured = colours.colourise(gray)
    lightness = [cv2.cvtColor(i, cv2.COLOR_BGR2LAB)[..., 0].astype(int) for i in (gray, coloured)]
    assert (coloured != gray).any() and np.abs(lightness[0] - lightness[1]).max() <= 6

# eraser: strokes painted on the turned, cropped result come back to the same place, survive a new
# crop, and only the painted spot changes
for bad in ({}, {"strokes": [{"r": 0.1, "points": []}]}, {"strokes": [{"r": float("nan"), "points": [[0, 0]]}]},
            {"strokes": [{"r": 0.1, "points": [[9, 0]]}]}, []):
    try:
        app.strokes_from(bad)
    except ValueError:
        continue
    raise AssertionError(bad)


# noise reduction: about half of the grain stays, an edge stays sharp, grey stays grey
flat = np.repeat(np.clip(np.random.default_rng(0).normal(128, 3, (200, 200, 1)), 0, 255).astype(np.uint8), 3, axis=2)
flat[:, 100:] += 60
quiet = colours.denoise_and_sharpen(flat)
assert 0.35 < quiet[:, :80].std() / flat[:, :80].std() < 0.7
assert quiet[:, 102].mean() - quiet[:, 97].mean() > 55 and np.ptp(quiet.astype(int), axis=2).max() <= 1

# sliders: black and white stay, the middle moves the right way, nothing changes at zero, tones never swap
ramp = np.repeat(np.arange(256, dtype=np.uint8)[None, :, None], 3, axis=2)
assert (colours.adjust_tone(ramp, 0, 0, 0) == ramp).all()
for tone in np.array(np.meshgrid(*[[-100, 0, 100]] * 3)).T.reshape(-1, 3).tolist():
    out = colours.adjust_tone(ramp, *tone)[0].astype(int)
    assert (out[0] == 0).all() and (out[255] == 255).all() and (np.diff(out, axis=0) >= 0).all(), tone
assert colours.adjust_tone(ramp, 50, 0, 0)[0, 128].min() > 150
blue, green, red = colours.adjust_tone(ramp, 0, 50, 0)[0, 128].tolist()
assert blue < green == 128 < red
steep = colours.adjust_tone(ramp, 0, 0, 50)[0, :, 0]
assert steep[64] < 64 and steep[192] > 192
assert app.tone_from({}) is None and app.tone_from({"tone": "10,-20,0"}) == [10, -20, 0]
for bad in ("", "1,2", "1,2,3,4", "0,0,101", "nan,0,0"):
    try:
        app.tone_from({"tone": bad})
    except ValueError:
        continue
    raise AssertionError(bad)


for text, expected in {"": "", "1974": "1974", " 1974. 6. ": "1974-06", "1974. 06. 15.": "1974-06-15", "1974-6-5": "1974-06-05"}.items():
    assert app.date_from(text) == expected, text
for bad in ("74", "1974-13", "1975-02-29", "2999", "0000", "1974-06-15-1", "June 1974"):
    try:
        app.date_from(bad)
    except ValueError:
        continue
    raise AssertionError(bad)


class FakeEraser:
    runs = 0

    def run(self, _, inputs):
        FakeEraser.runs += 1
        return [np.zeros_like(inputs["image"])]  # fills with black


real_net, tools.tool_net = tools.tool_net, lambda tool: FakeEraser()
with tempfile.TemporaryDirectory() as tmp:
    app.ORIGINALS, app.RESULTS = Path(tmp) / "in", Path(tmp) / "out"
    app.ORIGINALS.mkdir()
    original = app.ORIGINALS / "p.png"
    photos.save_image(photo, original)
    app.run_enhance(original, {"corners": "0.25,0.25,0.75,0.25,0.75,0.75,0.25,0.75"})
    app.rotate_result("p", 90)
    strokes = [{"r": 0.05, "points": [[0.8, 0.2], [0.8, 0.3]]}]
    app.run_enhance(original, {}, strokes)
    # result 600x800 turned clockwise: (0.8, 0.2) was (0.2, 0.2) in the crop, so (0.35, 0.35) in the photo
    saved = photos.load_edits(original)["erase"][0]
    assert np.abs(np.array(saved["points"][0]) - (0.35, 0.35)).max() < 0.003, saved
    back = app.saved_strokes("p")[0]
    assert np.abs(np.array(back["points"]) - strokes[0]["points"]).max() < 0.003 and abs(back["r"] - 0.05) < 0.002
    runs = FakeEraser.runs
    app.rotate_result("p", 180)
    app.rotate_result("p", 180)
    app.run_enhance(original)  # the spot has not changed: the model must not run again
    assert FakeEraser.runs == runs > 0
    image = photos.load_image(app.RESULTS / "p.jpg")
    assert image[200, 480].max() < 30 < image[200, 300].min()
    app.run_enhance(original, {"corners": "0.2,0.2,0.8,0.2,0.8,0.8,0.2,0.8"})
    moved = app.saved_strokes("p")[0]["points"][0]
    assert np.abs(np.array(moved) - (0.75, 0.25)).max() < 0.003, moved
    saved, result = photos.load_edits(original), (app.RESULTS / "p.jpg").read_bytes()
    app.progress.cancel("7")
    assert app.run_enhance(original, {"undo": "erase", "job": "7"})["cancelled"]  # leaves everything as it was
    assert photos.load_edits(original) == saved and (app.RESULTS / "p.jpg").read_bytes() == result
    parts, real_at = [], app.progress.at
    app.progress.at = lambda *step: (real_at(*step), parts.append(app.progress.status()["part"]))
    app.run_enhance(original, {"job": "8"})
    app.progress.at = real_at
    assert parts == sorted(parts) and parts[0] < 0.2 and 0.9 < parts[-1] <= 1, parts
    app.run_enhance(original, {"undo": "erase"})  # one edit goes, the others stay
    assert set(photos.load_edits(original)) == {"corners", "rotation"}
    app.run_enhance(original, {}, strokes)
    app.run_enhance(original, {}, [])
    assert "erase" not in photos.load_edits(original)
    app.run_enhance(original, {"undo": "corners"})
    assert set(photos.load_edits(original)) == {"rotation"}
    turned = photos.load_image(app.RESULTS / "p.jpg").shape
    assert app.describe(original)["size"] == turned[1::-1]
    app.run_enhance(original, {"undo": "rotation"})
    app.set_fact("p", "date", "1974")
    before, caption = app.describe(original)["version"], "Nagymama & Őrsi Ödön, <Balaton>"
    app.set_fact("p", "caption", caption)
    assert app.describe(original)["version"] == before  # the previews stay valid
    app.run_enhance(original, {"auto": "1"})  # everything goes back to automatic but the date
    assert photos.load_edits(original) == {"date": "1974", "caption": caption}
    assert zip_names() == ["1974/p.jpg"]
    assert caption.encode() in (app.RESULTS / "p.jpg").read_bytes()
    names = app.people_from(" Őrsi  Ödön, Kiss & <Nagy>,, Őrsi Ödön\x01 ")
    assert names == ["Őrsi Ödön", "Kiss & <Nagy>"]
    for bad in "x" * 81, ",".join(map(str, range(61))):
        try:
            app.people_from(bad)
            raise AssertionError(bad)
        except ValueError:
            pass
    def people_in(data):
        xmp = Image.open(io.BytesIO(data)).info.get("xmp") or b"<none/>"
        return [item.text for item in ElementTree.fromstring(xmp).iter("{http://www.w3.org/1999/02/22-rdf-syntax-ns#}li")]
    app.set_people("p", ["somebody else"])
    app.set_people("p", names)  # replaced, not added
    for _ in range(2):  # both when written into the finished file and when the photo is processed again
        assert people_in((app.RESULTS / "p.jpg").read_bytes()) == names * 2  # as people and as keywords
        assert caption.encode() in (app.RESULTS / "p.jpg").read_bytes()
        app.run_enhance(original, {"auto": "1"})
    for kind in downloads.TYPES:
        assert people_in(downloads.convert(app.RESULTS / "p.jpg", downloads.options_from({"format": kind, "size": "100"}))) == names * 2, kind
    app.set_fact("p", "story", "Első sor\nmásodik <ő>")
    app.run_enhance(original, {"auto": "1"})
    assert f"{caption}\nElső sor\nmásodik <ő>".encode() in (app.RESULTS / "p.jpg").read_bytes()
    app.set_fact("p", "story", "")
    where = lambda: [(p["name"], round(p["x"], 2), round(p["y"], 2)) for p in photos.load_edits(original).get("places", [])]
    app.set_people("p", names, app.places_from('[{"name": "Őrsi Ödön", "x": 0.25, "y": 0.1, "r": 0.1}, {"name": "nobody", "x": 0, "y": 0, "r": 0.1}]', names))
    assert where() == [("Őrsi Ödön", 0.25, 0.1)]
    app.set_people("p", ["Kiss & <Nagy>", "Őrsi Ödön?"])  # a corrected name keeps its place
    app.rotate_result("p", 90)
    assert where() == [("Őrsi Ödön?", 0.9, 0.25)]
    region = ElementTree.fromstring(Image.open(app.RESULTS / "p.jpg").info["xmp"]).find(".//{http://www.metadataworkinggroup.com/schemas/regions/}Area")
    assert abs(float(region.get("{http://ns.adobe.com/xmp/sType/Area#}x")) - 0.9) < 0.01, region.attrib  # in the file as well
    app.run_enhance(original, {"corners": "0,0,1,0,1,1,0,1"})
    app.set_people("p", names, [{"name": names[0], "x": 0.5, "y": 0.5, "r": 0.1}])
    app.run_enhance(original, {"corners": "0.5,0,1,0,1,1,0.5,1"})
    app.run_enhance(original, {"corners": "0,0,1,0,1,1,0,1"})
    assert where() == [(names[0], 0.5, 0.5)]  # cut and back
    app.run_enhance(original, {"auto": "1"})
    for bad in "x", '[{"name": "a"}]', '[{"name": "a", "x": NaN, "y": 0, "r": 1}]':
        try:
            app.places_from(bad, ["a"])
            raise AssertionError(bad)
        except ValueError:
            pass
    app.set_people("p", [])
    assert people_in((app.RESULTS / "p.jpg").read_bytes()) == [] and "people" not in photos.load_edits(original)
    app.set_fact("p", "caption", "")
    assert photos.load_edits(original) == {"date": "1974"} and caption.encode() not in (app.RESULTS / "p.jpg").read_bytes()
    assert Image.open(app.RESULTS / "p.jpg").getexif().get_ifd(0x8769)[0x9003] == "1974:01:01 12:00:00"
    app.set_fact("p", "date", "")
    app.run_enhance(original, {"tone": "60,0,0"})
    brighter = photos.load_image(app.RESULTS / "p.jpg").mean()
    app.run_enhance(original)  # kept when the photo is processed again
    assert photos.load_edits(original) == {"tone": [60, 0, 0]}
    app.run_enhance(original, {"tone": "0,0,0"})
    assert photos.load_image(app.RESULTS / "p.jpg").mean() < brighter - 10
    assert photos.load_edits(original) == {} and photos.load_image(app.RESULTS / "p.jpg").shape != turned
spot = tools.erase(photo, [{"r": 0.02, "points": [[0.5, 0.5]]}])
assert (spot[600, 800] == 0).all() and (spot[:, :700] == photo[:, :700]).all()
corner = tools.erase(photo, [{"r": 0.02, "points": [[1, 0]]}])  # the window reaches over the edge
assert (corner[0, -1] == 0).all() and (corner[100:] == photo[100:]).all()
line = tools.erase(photo, [{"r": 0.005, "points": [[0, 0.1], [1, 0.9]]}])  # long: in pieces, without gaps
changed = (line != photo).any(axis=2)
assert all((line[round(120 + x * 0.6), x] == 0).all() for x in range(0, 1600, 7)) and changed.mean() < 0.05


class FakeFinder:
    """Finds a branching scratch, a dot, and a spot on the face."""
    def run(self, _, inputs):
        assert inputs["input"].shape == (1, 1, 576, 768) and np.abs(inputs["input"]).max() <= 1
        found = np.zeros((576, 768), np.float32)
        found[100, 50:400] = found[100:300, 200] = found[500, 700] = found[300, 600] = 0.9
        return [found[None, None]]


class OneFace:
    def detect(self, bgr, long_side):
        return np.float32([[1100, 500, 300, 300, *[0] * 10, 0.9]]), 1.0  # around (600, 300) of the 768x576 picture


# scratches: one stroke for each, painting over all of it and little else; faces are left out
real_orienter, tools.face_orienter, tools.tool_net = tools.face_orienter, OneFace, lambda tool: FakeFinder()
found = app.strokes_from({"strokes": tools.find_scratches(photo)})  # also what the page sends back
assert len(found) == 2, len(found)
tools.tool_net = lambda tool: FakeEraser()
changed = (tools.erase(photo + 1, found) != photo + 1).any(axis=2)  # + 1: no black pixels
scale = 1600 / 768
assert all(changed[round(100.5 * scale), round((x + 0.5) * scale)] for x in range(50, 400))
assert all(changed[round((y + 0.5) * scale), round(200.5 * scale)] for y in range(100, 300))
assert changed[round(500.5 * scale), round(700.5 * scale)] and not changed[500:800, 1100:1400].any()
assert changed.mean() < 0.02, changed.mean()
tools.face_orienter = real_orienter


class FakeFaces:
    """One face with its landmarks in the usual places, 200 pixels wide or more."""
    size = 1

    def detect(self, bgr, long_side):
        points = tools.FACE_POINTS * 0.6 * self.size + 100
        return np.float32([[0, 0, 0, 0, *points.ravel(), 0.9]]), 1.0


class FakeSharpener:
    def run(self, _, inputs):
        return [np.ones_like(inputs["input"])]  # draws a white face


# faces: only the face changes, by the given strength, grey stays grey, faces with enough detail are left alone
real_orienter, tools.face_orienter, tools.tool_net = tools.face_orienter, FakeFaces, lambda tool: FakeSharpener()
dark = np.full((900, 900, 3), 60, np.uint8)
full, count = tools.sharpen_faces(dark, 1.0)
half, _ = tools.sharpen_faces(dark, 0.5)
assert count == 1 and full[260, 250].min() > 245 and 100 < half[260, 250, 0] < 200
assert (full[500:] == 60).all() and np.ptp(half.astype(int), axis=2).max() <= 1
for FakeFaces.size in (4, 0.5):  # too large, too small
    assert tools.sharpen_faces(dark, 1.0)[1] == 0
tools.face_orienter, tools.tool_net = real_orienter, real_net
for bad in ({"faces": "101"}, {"undo": "everything"}):
    try:
        app.run_enhance(original, bad)
    except ValueError:
        continue
    raise AssertionError(bad)
assert app.settings_status()["version"] == config.VERSION
assert f"## {config.VERSION} " in (config.ROOT / "CHANGELOG.md").read_text("utf-8")  # the release notes

# every language has all texts of the pages and the models, with the same parts to fill in
languages = {path.stem: json.loads(path.read_text("utf-8"))["texts"] for path in (app.UI / "lang").glob("*.json")}
texts = [model[key] for model in config.all_models().values() for key in ("label", "note") if "DDColor" not in model[key]]
for name in "index.html", "setup.html":
    page = (app.UI / name).read_text("utf-8").split("<body>")[1].split("<script")[0]
    texts += re.findall(r">([^<>]*[a-z][^<>]*)<", page) + re.findall(r'(?:title|aria-label|alt|placeholder)="([^"]+)"', page)
for name in "app.js", "setup.html":
    texts += re.findall(r'\b(?:t|ask|setStatus|settingsError|showError)\("([^"]+)"', (app.UI / name).read_text("utf-8"))
needed = {" ".join(html.unescape(text).split()) for text in texts} - {"Picture Minute", "Welcome to", "WebP", "i"}
assert {"hu", "de", "es", "fr"} <= set(languages)
for code, translated in languages.items():
    assert not needed - set(translated), (code, needed - set(translated))
    assert set(translated) == set(languages["hu"]), (code, set(translated) ^ set(languages["hu"]))
    for key, text in translated.items():
        assert text.strip() and re.findall(r"{\*?}", key) == re.findall(r"{\*?}", text), (code, key)

# the folders of older versions are moved, never over existing photos
with tempfile.TemporaryDirectory() as tmp:
    before = config.ROOT, config.ORIGINALS, config.RESULTS
    root = config.ROOT = Path(tmp)
    config.ORIGINALS, config.RESULTS = root / "photos" / "originals", root / "photos" / "enhanced"
    config.move_old_folders()
    assert not list(root.iterdir())  # nothing to do in a new folder
    for name in "original-pictures/_edits/a.jpg.json", "original-pictures/a.jpg", "enhanced/a.jpg":
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text(name)
    config.RESULTS.mkdir(parents=True)  # empty: not in the way
    config.move_old_folders()
    assert (config.ORIGINALS / "_edits" / "a.jpg.json").read_text() == "original-pictures/_edits/a.jpg.json"
    assert (config.RESULTS / "a.jpg").read_text() == "enhanced/a.jpg" and [p.name for p in root.iterdir()] == ["photos"]
    (root / "enhanced").mkdir()
    (root / "enhanced" / "a.jpg").write_text("other")
    config.move_old_folders()
    assert (config.RESULTS / "a.jpg").read_text() == "enhanced/a.jpg" and (root / "enhanced" / "a.jpg").read_text() == "other"
    config.ROOT, config.ORIGINALS, config.RESULTS = before

# downloads: every format carries the caption and the date; the finished photo itself never changes
with tempfile.TemporaryDirectory() as tmp:
    app.ORIGINALS, app.RESULTS = Path(tmp) / "originals", Path(tmp) / "enhanced"
    app.ORIGINALS.mkdir()
    app.RESULTS.mkdir()
    noise, caption = np.random.default_rng(1).integers(0, 255, (300, 600, 3), np.uint8), "Őrsi Ödön: \"Balaton\" / nyár?"
    for name in "a", "b", "c", "d":
        photos.save_image(noise, app.ORIGINALS / f"{name}.jpg")
        photos.save_edits(app.ORIGINALS / f"{name}.jpg", {"date": "1974-06", "caption": caption} if name in "ab" else {})
        photos.save_image(noise, app.RESULTS / f"{name}.jpg", app.ORIGINALS / f"{name}.jpg")
    result = app.RESULTS / "a.jpg"
    kept = result.read_bytes()
    assert downloads.convert(result, downloads.options_from({})) == kept  # not compressed once more
    for kind, (pillow_name, _) in downloads.TYPES.items():
        full = downloads.convert(result, downloads.options_from({"format": kind}))
        small = downloads.convert(result, downloads.options_from({"format": kind, "size": "200", "quality": "60"}))
        assert len(small) < len(full)
        for data, size in (full, (600, 300)), (small, (200, 100)):
            picture = Image.open(io.BytesIO(data))
            assert (picture.format, picture.size) == (pillow_name, size)
            assert caption.encode() in picture.info["exif"] and picture.getexif().get_ifd(0x8769)[0x9003] == "1974:06:01 12:00:00"
    assert Image.open(io.BytesIO(downloads.convert(result, downloads.options_from({"size": "5000"})))).size == (600, 300)  # never enlarged
    assert result.read_bytes() == kept

    facts = downloads.options_from({"names": "facts", "format": "webp"})
    for edits, name in (({"date": "1974-06", "caption": caption}, "1974-06 Őrsi Ödön Balaton nyár.webp"), ({"date": "1974"}, "1974 x.webp"),
                        ({"caption": "Anna"}, "Anna.webp"), ({}, "x.webp"), ({"caption": "..?"}, "x.webp")):
        assert downloads.file_name("x", edits, facts) == name, downloads.file_name("x", edits, facts)
    archive = zipfile.ZipFile(io.BytesIO(b"".join(downloads.zip_parts(app.chosen_results({}), downloads.options_from({"names": "facts"})))))
    assert archive.testzip() is None
    assert archive.namelist() == ["1974/1974-06 Őrsi Ödön Balaton nyár.jpg", "1974/1974-06 Őrsi Ödön Balaton nyár (2).jpg", "c.jpg", "d.jpg"]
    paths = sorted(app.RESULTS.glob("*.jpg"))
    assert downloads.expected_size(paths, downloads.options_from({})) == sum(path.stat().st_size for path in paths)
    assert downloads.expected_size([], downloads.options_from({})) == 0
    for bad in {"format": "gif"}, {"size": "50"}, {"size": "x"}, {"quality": "100"}, {"names": "other"}:
        try:
            downloads.options_from(bad)
            raise AssertionError(bad)
        except ValueError:
            pass

    # a ZIP that breaks off must not look finished
    server = app.Server(("127.0.0.1", 0), app.Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    address = f"http://127.0.0.1:{server.server_port}/download-all"
    assert len(zipfile.ZipFile(io.BytesIO(urlopen(address).read())).namelist()) == 4
    (app.RESULTS / "c.jpg").write_bytes(b"damaged")
    try:
        urlopen(address + "?format=png").read()
        raise AssertionError("half a ZIP looked finished")
    except IncompleteRead:
        pass
    server.shutdown()

# deleting: everything can come back, and nothing is ever overwritten
with tempfile.TemporaryDirectory() as tmp:
    app.ORIGINALS, app.RESULTS, config.DELETED = Path(tmp) / "originals", Path(tmp) / "enhanced", Path(tmp) / "deleted"
    (app.ORIGINALS / "_edits").mkdir(parents=True)
    app.RESULTS.mkdir()
    small = np.full((40, 60, 3), 120, np.uint8)
    for name in "a.png", "b.jpg":
        photos.save_image(small, app.ORIGINALS / name)
        photos.save_image(small, app.RESULTS / f"{name[0]}.jpg")
        photos.save_edits(app.ORIGINALS / name, {"date": "1974", "caption": name})

    def all_files() -> dict:
        return {p.relative_to(tmp).as_posix(): p.read_bytes() for p in Path(tmp).rglob("*.*") if p.is_file()}

    full = all_files()
    deletion = app.delete_photos(["a"])
    assert [item["stem"] for item in app.list_items()] == ["b"]
    assert deleting.storage(app.ORIGINALS, app.RESULTS)["deleted"]["count"] == 1
    assert deleting.restore(app.ORIGINALS, app.RESULTS, deletion) and all_files() == full and not deleting.deletions()

    # without the originals the results stay, with their captions, and a new photo can't take their place
    app.delete_all("originals")
    assert [(i["stem"], i["original"], i["edits"]["caption"]) for i in app.list_items()] == [("a", False, "a.png"), ("b", False, "b.jpg")]
    assert zip_names() == ["1974/a.jpg", "1974/b.jpg"]
    assert app.store_upload("a.png", b"new").name == "a_2.png"
    (app.ORIGINALS / "a_2.png").unlink()
    app.delete_all("enhanced")
    assert app.list_items() == [] and deleting.storage(app.ORIGINALS, app.RESULTS)["deleted"]["count"] == 4
    assert deleting.restore(app.ORIGINALS, app.RESULTS) and all_files() == full

    # several photos are one deletion; an unknown one stops it before anything is moved
    assert zip_names(["b"]) == ["1974/b.jpg"]
    try:
        app.delete_photos(["a", "nothing"])
        raise AssertionError("an unknown photo was deleted")
    except FileNotFoundError:
        assert all_files() == full
    deletion = app.delete_photos(["a", "b", "a"])
    assert app.list_items() == [] and deleting.restore(app.ORIGINALS, app.RESULTS, deletion) and all_files() == full

    # another photo took the name meanwhile: both are kept
    app.delete_photos(["a"])
    (app.ORIGINALS / "a.png").write_bytes(b"other")
    assert not deleting.restore(app.ORIGINALS, app.RESULTS)
    assert (app.ORIGINALS / "a.png").read_bytes() == b"other" and not (app.RESULTS / "a.jpg").exists()
    assert deleting.storage(app.ORIGINALS, app.RESULTS)["deleted"]["count"] == 1

    # a move that fails halfway is taken back
    now = all_files()
    try:
        deleting.move_all([(app.ORIGINALS / "b.jpg", Path(tmp) / "x" / "b.jpg"), (Path(tmp) / "missing", Path(tmp) / "x" / "c")])
        raise AssertionError("a missing file was moved")
    except ValueError:
        assert all_files() == now
    deleting.empty()
    assert not config.DELETED.exists() and (app.ORIGINALS / "b.jpg").exists()

# settings: saved, bad values refused
with tempfile.TemporaryDirectory() as tmp:
    config.SETTINGS, config.MODELS = Path(tmp) / "settings.json", Path(tmp)
    app.change_settings({"colour_model": "large"})
    assert config.colour_model_id() == "large"
    config.SETTINGS.write_text("[]")
    assert config.colour_model_id() == "tiny"
    for bad in ([], {}, {"colour_model": "../x"}):
        try:
            app.change_settings(bad)
        except ValueError:
            continue
        raise AssertionError(bad)

    # downloads: resume a partial file, refuse a damaged one
    payload = bytes(range(256)) * 4000

    class FileServer(BaseHTTPRequestHandler):
        def do_GET(self):
            start = int((self.headers.get("Range") or "bytes=0-")[6:-1])
            ranges.append(start)
            self.send_response(206 if start else 200)
            self.end_headers()
            self.wfile.write(payload[start:])

        def log_message(self, *args):
            pass

    ranges = []
    server = app.Server(("127.0.0.1", 0), FileServer)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    model = {"label": "Test", "file": "t.onnx", "size": len(payload), "strength": 1,
             "url": f"http://127.0.0.1:{server.server_port}/", "sha256": hashlib.sha256(payload).hexdigest()}
    config.COLOUR_MODELS = {"tiny": model}
    (Path(tmp) / "t.part").write_bytes(payload[:1000])
    installer.download_model(model)
    assert ranges == [1000] and (Path(tmp) / "t.onnx").read_bytes() == payload
    (Path(tmp) / "t.onnx").unlink()
    model["sha256"] = "0" * 64
    try:
        installer.download_model(model)
        raise AssertionError("damaged file accepted")
    except RuntimeError:
        assert not list(Path(tmp).glob("t.*"))
    server.shutdown()
    server.server_close()

    # moving: nothing is lost if it fails, only the app's own files are touched; then removing
    model["sha256"] = hashlib.sha256(payload).hexdigest()
    config.COLOUR_MODELS = {"tiny": model, "large": model | {"file": "u.onnx"}}
    old, new = Path(tmp), Path(tmp) / "új hely"
    for name in "t.onnx", "u.onnx", "own.txt":
        (old / name).write_bytes(payload)
    (old / "t.part").write_bytes(b"1")
    for bad in "models", str(old), str(old / "own.txt"):
        try:
            installer.usable_folder(bad)
        except ValueError:
            continue
        raise AssertionError(bad)
    folder = installer.usable_folder(f'"{new}"')
    (new / "u.onnx").write_bytes(b"something else")
    try:
        installer.copy_models(folder)
        raise AssertionError("a different file was overwritten")
    except RuntimeError:
        assert (new / "u.onnx").read_bytes() == b"something else" and config.models_dir() == old
    (new / "u.onnx").write_bytes(payload)  # already there: used as it is
    installer.copy_models(folder)
    app.switch_folder(folder)
    assert config.models_dir() == folder and sorted(p.name for p in new.iterdir()) == ["t.onnx", "u.onnx"]
    assert not list(old.glob("*.onnx")) and not list(old.glob("*.part")) and (old / "own.txt").exists()
    assert config.model_path("tiny").read_bytes() == payload and config.colour_model_id() == "tiny"
    app.remove_model("tiny")
    assert not config.model_path("tiny").exists() and config.colour_model_id() == "large"  # the other one takes over
    folder = installer.usable_folder("")
    installer.copy_models(folder)
    app.switch_folder(folder)
    assert config.models_dir() == old and (old / "u.onnx").exists() and not list(new.iterdir())
print("ok")
