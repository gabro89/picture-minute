"""Tests of the page in a real browser, on made-up photos in a temporary folder.

    pytest test_page.py --browser firefox          # or chromium, webkit
    pytest test_page.py --browser-channel chrome   # the Chrome that is installed already
"""

import io
import re
import shutil
import sys
import threading
import time
import unicodedata
import zipfile

import cv2
import numpy as np
import pytest
from PIL import Image
from playwright.sync_api import expect

import app
import config
import photos
import start
from web import Server

LANGUAGES = sorted(path.stem for path in (app.UI / "lang").glob("*.json"))
NAMES = ["anna.jpg", "bela.jpg", "cili.jpg"]


def print_on_page(seed: int) -> np.ndarray:
    """A print with some shapes on it, on a dark album page."""
    rng = np.random.default_rng(seed)
    page = np.full((900, 1200, 3), 25, np.uint8)
    page[150:750, 200:1000] = (150, 185, 205)
    for _ in range(12):
        x, y = int(rng.integers(260, 900)), int(rng.integers(210, 650))
        cv2.circle(page, (x, y), int(rng.integers(20, 50)), rng.integers(40, 230, 3).tolist(), -1)
    return page


@pytest.fixture(scope="session")
def album(tmp_path_factory):
    """Three finished photos, copied for every test."""
    folder = tmp_path_factory.mktemp("album")
    app.ORIGINALS, app.RESULTS = folder / "originals", folder / "enhanced"
    app.ORIGINALS.mkdir()
    for seed, name in enumerate(NAMES):
        cv2.imwrite(str(app.ORIGINALS / name), print_on_page(seed))
        app.run_enhance(app.ORIGINALS / name)
    return folder


@pytest.fixture(scope="session")
def server():
    server = Server(("127.0.0.1", 0), app.Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}"
    server.shutdown()


@pytest.fixture
def folder(tmp_path, monkeypatch):
    """An app without photos, settings and downloaded models."""
    monkeypatch.setattr(app, "ORIGINALS", tmp_path / "originals")
    monkeypatch.setattr(app, "RESULTS", tmp_path / "enhanced")
    monkeypatch.setattr(app, "PREVIEWS", tmp_path / "previews")
    monkeypatch.setattr(config, "DELETED", tmp_path / "deleted")
    monkeypatch.setattr(config, "SETTINGS", tmp_path / "settings.json")
    monkeypatch.setattr(config, "models_dir", lambda: tmp_path / "models")
    return tmp_path


@pytest.fixture
def page(page):
    """Any error in the page's own code fails the test."""
    page.set_default_timeout(10_000)
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.on("requestfailed", lambda request: print("failed:", request.url, request.failure))  # shown if the test fails
    yield page
    assert not errors


@pytest.fixture
def empty(page, server, folder):
    page.goto(server)
    expect(page.locator("#albumBtn")).to_be_enabled()
    return page


@pytest.fixture
def shown(page, server, folder, album):
    for name in "originals", "enhanced":
        shutil.copytree(album / name, folder / name)
    page.goto(server)
    expect(page.locator(".card")).to_have_count(3)
    expect(page.locator("#albumBtn")).to_be_enabled()
    return page


def card(page, name="anna"):
    return page.locator(f'.card[data-stem="{name}"]')


def in_menu(card, name):
    """A tool that is not on the card itself."""
    card.locator("[data-act=more]").press("Enter")
    return card.page.locator("#more").get_by_role("button", name=name)


def confirm_delete(page):
    page.locator("#confirmYes").click()
    expect(page.locator("#confirm")).to_be_hidden()


def edits(name="anna") -> dict:
    return photos.load_edits(app.ORIGINALS / f"{name}.jpg")


def set_facts(name: str, **facts) -> None:
    for key, value in facts.items():
        app.set_fact(name, key, value)


# ---------------------------------------------------------------- photos

def test_dropped_photo_is_enhanced(empty, folder):
    expect(empty.locator("#empty")).to_be_visible()
    photo = cv2.imencode(".png", print_on_page(5))[1].tobytes()
    empty.set_input_files("#fileInput", {"name": "nagyi képe.png", "mimeType": "image/png", "buffer": photo})
    expect(card(empty, "nagyi képe").locator(".info")).to_contain_text("cropped")
    expect(empty.locator("#status")).to_have_text("")  # the card tells enough about one photo
    assert (app.ORIGINALS / "nagyi képe.png").read_bytes() == photo
    assert (app.RESULTS / "nagyi képe.jpg").exists()


def test_scan_with_several_prints(empty):
    scan = np.full((1400, 2400, 3), 250, np.uint8)
    for n in range(2):
        scan[300:1100, 200 + 1100 * n:1100 + 1100 * n] = print_on_page(n)[50:850, 150:1050]
    empty.locator("#split").check()
    empty.set_input_files("#fileInput", {"name": "scan.png", "mimeType": "image/png", "buffer": cv2.imencode(".png", scan)[1].tobytes()})
    expect(empty.locator(".card .photo")).to_have_count(2)
    expect(empty.locator(".card .name")).to_have_text(["scan_1.png", "scan_2.png"])
    expect(empty.locator("#status")).to_have_text("Done: 2 photos processed.")
    assert sorted(p.name for p in app.RESULTS.iterdir()) == ["scan_1.jpg", "scan_2.jpg"]


def test_drop_area_is_small_with_photos(shown):
    assert 140 < shown.locator("#drop").bounding_box()["height"] < 150  # small, but easy to hit
    expect(shown.locator("#pickBtn")).to_be_visible()


def test_other_files_are_refused(empty):
    empty.set_input_files("#fileInput", {"name": "notes.txt", "mimeType": "text/plain", "buffer": b"hello"})
    expect(empty.locator("#status")).to_have_text("These are not image files.")
    empty.set_input_files("#fileInput", {"name": "broken.jpg", "mimeType": "image/jpeg", "buffer": b"hello"})
    expect(empty.locator(".tag.err")).to_have_text("this file is damaged or not a photo")


def test_compare_before_and_after(shown):
    card(shown).locator(".photo").click()
    line = shown.locator("#compareAt")
    expect(line).to_be_visible()
    box = line.bounding_box()
    shown.mouse.move(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
    shown.mouse.down()
    shown.mouse.move(box["x"] + box["width"] * .8, box["y"] + box["height"] / 2, steps=5)
    shown.mouse.up()
    assert 70 < float(line.input_value()) < 90
    original, enhanced = shown.locator("#compare span").all()
    for value, seen in ("50", "11"), ("0", "01"), ("100", "10"):  # a label goes with its picture
        line.fill(value)
        for label, there in zip((original, enhanced), seen):
            expect(label).to_have_css("opacity", there)


def test_download(shown):
    set_facts("bela", date="1974", caption="Őrsi Béla")
    shown.locator("#zipBtn").click()
    expect(shown.locator("#saveName")).to_have_text("3 photos")
    with shown.expect_download() as download:
        shown.locator("#saveStart").click()
    expect(shown.locator("#save")).to_be_hidden()
    names = zipfile.ZipFile(io.BytesIO(download.value.path().read_bytes())).namelist()
    assert sorted(names) == ["1974/bela.jpg", "anna.jpg", "cili.jpg"]


def test_photos_stay_after_closing_the_browser(shown):
    expect(shown.locator("#drop")).to_contain_text("Your photos stay on this computer.")
    set_facts("anna", caption="Anna")
    page = shown.context.new_page()
    page.goto(shown.url)
    expect(card(page).locator(".caption")).to_have_text("Anna")
    page.close()


def test_leaving_while_photos_wait_asks_first(shown):
    shown.locator("body").click()  # browsers ask only on a page that was used
    questions = []
    shown.on("dialog", lambda dialog: (questions.append(dialog.type), dialog.accept()))
    shown.reload()
    expect(card(shown)).to_be_visible()
    assert questions == []
    shown.locator("body").click()
    shown.evaluate("busy = true")
    shown.reload()
    assert questions == ["beforeunload"]


# ---------------------------------------------------------------- deleting

def test_delete_and_undo(shown, folder):
    set_facts("anna", caption="Anna")
    shown.reload()
    in_menu(card(shown), "Delete this photo").click()
    expect(shown.locator("#confirmName")).to_have_text("Delete anna.jpg?")
    shown.locator("#confirmNever").check()
    shown.keyboard.press("Escape")  # neither deletes nor changes the setting
    expect(shown.locator("#confirm")).to_be_hidden()
    in_menu(card(shown), "Delete this photo").click()
    expect(shown.locator("#confirmNever")).not_to_be_checked()
    confirm_delete(shown)
    expect(card(shown)).to_have_count(0)
    expect(shown.locator("#toastText")).to_have_text("anna.jpg was deleted.")
    assert not (app.ORIGINALS / "anna.jpg").exists() and not (app.RESULTS / "anna.jpg").exists()
    undo = shown.locator("#toastUndo")
    expect(undo).to_be_focused()
    undo.press("Enter")
    expect(card(shown).locator(".caption")).to_have_text("Anna")
    expect(shown.locator("#toast")).to_be_hidden()
    assert (app.ORIGINALS / "anna.jpg").exists() and (app.RESULTS / "anna.jpg").exists()


def test_delete_without_a_question(shown):
    in_menu(card(shown), "Delete this photo").click()
    shown.locator("#confirmNever").check()
    confirm_delete(shown)
    expect(shown.locator(".card")).to_have_count(2)
    in_menu(card(shown, "bela"), "Delete this photo").click()
    expect(shown.locator(".card")).to_have_count(1)
    shown.locator("#settingsBtn").click()
    expect(shown.locator("#askDelete")).not_to_be_checked()
    shown.locator("#askDelete").check()
    shown.locator("#settingsClose").click()
    in_menu(card(shown, "cili"), "Delete this photo").click()
    expect(shown.locator("#confirm")).to_be_visible()


def test_delete_a_photo_that_failed(empty):
    empty.set_input_files("#fileInput", {"name": "broken.jpg", "mimeType": "image/jpeg", "buffer": b"hello"})
    expect(empty.locator(".tag.err")).to_be_visible()
    in_menu(empty.locator(".card"), "Delete this photo").click()
    expect(empty.locator(".card")).to_have_count(0)
    expect(empty.locator("#empty")).to_be_visible()


def test_delete_all_and_restore(shown, folder):
    set_facts("anna", caption="Anna")
    questions = []
    shown.on("dialog", lambda dialog: (questions.append(dialog.message), dialog.accept()))
    shown.locator("#settingsBtn").click()
    rows = shown.locator("#photoRows")
    expect(rows).to_contain_text("3 photos")
    expect(shown.locator("#photosPath")).to_have_text(str(folder))
    shown.get_by_role("button", name="Delete all: Originals").click()
    expect(shown.get_by_role("button", name="Delete all: Originals")).to_be_disabled()
    assert "can't be edited any more" in questions[0] and not list(app.ORIGINALS.glob("*.jpg"))
    shown.locator("#settingsClose").click()
    # the finished photo can be looked at and downloaded, but not edited
    expect(card(shown)).to_contain_text("The original was deleted")
    expect(card(shown).locator(".caption")).to_have_text("Anna")
    expect(card(shown).locator("button.facts")).to_have_count(0)
    expect(card(shown).locator(".actions button:enabled")).to_have_text(["More"])
    in_menu(card(shown), "Download")
    expect(shown.locator("#more button:enabled")).to_have_text(["Download", "Delete"])
    shown.keyboard.press("Escape")
    card(shown).locator(".photo").click()
    expect(shown.locator("#viewerRes")).to_be_visible()
    expect(shown.locator("#compare")).to_be_hidden()
    expect(shown.locator("#captionForm")).to_be_hidden()
    shown.locator("#viewerClose").click()
    shown.locator("#settingsBtn").click()
    shown.get_by_role("button", name="Delete all: Enhanced photos").click()
    expect(shown.locator(".card")).to_have_count(0)
    shown.get_by_role("button", name="Restore: Deleted photos").click()
    expect(shown.locator(".card")).to_have_count(3)
    expect(card(shown).locator(".actions button:enabled")).to_have_count(5)
    assert len(questions) == 2  # bringing back needs no question


def test_delete_for_good(shown, folder):
    shown.on("dialog", lambda dialog: dialog.accept())
    in_menu(card(shown), "Delete this photo").click()
    confirm_delete(shown)
    expect(shown.locator("#toast")).to_be_visible()
    shown.locator("#settingsBtn").click()
    shown.get_by_role("button", name="Delete for good: Deleted photos").click()
    expect(shown.get_by_role("button", name="Restore: Deleted photos")).to_be_disabled()
    expect(shown.locator("#toast")).to_be_hidden()  # there is nothing left to undo
    assert not (folder / "deleted").exists()
    expect(shown.locator(".card")).to_have_count(2)


# ---------------------------------------------------------------- edits

def test_rotate_and_undo(shown):
    card(shown).get_by_role("button", name="Rotate right").click()
    expect(card(shown).locator(".info")).to_contain_text("rotated by hand")
    assert Image.open(app.RESULTS / "anna.jpg").height > Image.open(app.RESULTS / "anna.jpg").width
    chip = card(shown).locator(".chip")
    chip.click()
    expect(chip).to_have_count(0)
    assert edits() == {}


def test_automatic_steps_are_still_told_later(shown):
    expect(card(shown).locator(".info")).to_contain_text("cropped")  # by another page than the one that processed it
    card(shown).get_by_role("button", name="Rotate right").click()
    expect(card(shown).locator(".chip")).to_have_count(1)
    set_facts("anna", caption="Anna")
    shown.reload()
    expect(card(shown).locator(".tag")).to_have_text("cropped")


def test_crop_by_hand(shown):
    card(shown).get_by_role("button", name="Crop").click()
    corner = shown.get_by_role("button", name="Top left corner")
    expect(corner).to_be_visible()
    corner.focus()
    for _ in range(3):
        shown.keyboard.press("Shift+ArrowRight")
    shown.locator("#cropSave").click()
    expect(card(shown).locator(".info")).to_contain_text("cropped by hand")
    assert edits()["corners"][0][0] > .167  # where the print starts
    expect(shown.locator("#viewer")).to_be_hidden()  # back to the cards, where it was started
    tools = shown.locator("#viewerTools")
    card(shown).locator(".photo").click()
    tools.get_by_role("button", name="Crop", exact=True).click()
    expect(corner).to_be_visible()
    expect(shown.locator("#compare")).to_be_hidden()
    expect(shown.locator("dialog[open]")).to_have_count(1)
    stage, body = shown.locator("#cropStage").bounding_box(), shown.locator("#viewerBody").bounding_box()
    assert stage["y"] + stage["height"] + 18 <= body["y"] + body["height"]  # the lower corners can be reached
    shown.keyboard.press("Escape")
    expect(corner).to_be_hidden()
    expect(tools.get_by_role("button", name="Crop", exact=True)).to_be_focused()


def test_nothing_changed_nothing_processed(shown, monkeypatch):
    app.run_enhance(app.ORIGINALS / "bela.jpg", {"corners": "0.1,0.1,0.9,0.1,0.9,0.9,0.1,0.9"})
    shown.reload()
    monkeypatch.setattr(app, "run_enhance", lambda *args: pytest.fail("processed"))
    requests = []
    shown.on("request", lambda request: requests.append(request.url))
    for name in "anna", "bela":  # cut by itself, and by hand
        card(shown, name).locator("[data-act=crop]").click()
        expect(shown.locator("#cropSave")).to_be_enabled()
        shown.locator("#cropSave").click()
        expect(shown.locator("#viewer")).to_be_hidden()
        expect(card(shown, name).locator(".work")).to_have_count(0)
    assert not [url for url in requests if "/api/process" in url]


def test_done_photos_have_their_own_tab(shown):
    cards, (todo, ready) = shown.locator(".card:visible"), (shown.locator(f"#tabs [data-tab={name}]") for name in ("todo", "ready"))
    expect(todo).to_have_text("To do 3")
    with shown.expect_response("**/api/ready?*"):  # saved: wait_for_function does not wait for a promise
        in_menu(card(shown), "Done").click()
    expect(cards).to_have_count(2)
    expect(ready).to_have_text("Done 1")
    expect(todo).to_be_focused()
    shown.locator("#chooseAll").click()
    expect(shown.locator("#batchCount")).to_have_text("2 photos chosen")  # not the done one
    tick(shown, "bela")
    card(shown, "cili").locator(".choose input").uncheck()
    with shown.expect_response("**/api/ready?*"):
        batch(shown, "Done").click()
    expect(shown.locator("#batch")).to_be_hidden()
    expect(ready).to_have_text("Done 2")
    shown.reload()
    expect(cards).to_have_count(1)
    ready.click()
    expect(cards).to_have_count(2)
    shown.locator("#chooseAll").click()
    with shown.expect_response("**/api/ready?*"):
        batch(shown, "Not done").click()
    expect(todo).to_have_text("To do 3")
    # new photos are shown, whichever tab is open
    shown.set_input_files("#fileInput", {"name": "new.png", "mimeType": "image/png", "buffer": cv2.imencode(".png", print_on_page(5))[1].tobytes()})
    expect(todo).to_have_attribute("aria-pressed", "true")
    expect(cards).to_have_count(4)
    expect(card(shown, "new").locator(".info")).to_contain_text("cropped")


def test_erase(shown, monkeypatch):
    monkeypatch.setattr(config, "model_path", lambda model_id: app.UI / "app.js")  # as if every model was downloaded
    shown.reload()
    in_menu(card(shown), "Erase").click()
    stage, save = shown.locator("#eraseStage"), shown.locator("#eraseSave")
    expect(save).to_be_enabled()
    expect(save).to_have_text("Erase")
    expect(shown.locator("#eraseUndo")).to_be_disabled()

    def paint():
        box = stage.bounding_box()
        shown.mouse.move(box["x"] + 100, box["y"] + 100)
        shown.mouse.down()
        shown.mouse.move(box["x"] + 160, box["y"] + 120, steps=4)
        shown.mouse.up()
        expect(shown.locator("#eraseUndo")).to_be_enabled()

    paint()
    for leave in lambda: shown.keyboard.press("Escape"), shown.locator("#eraseCancel").click:
        shown.once("dialog", lambda dialog: dialog.dismiss())  # nothing painted is lost by accident
        leave()
        expect(stage).to_be_visible()
    shown.once("dialog", lambda dialog: dialog.accept())
    shown.keyboard.press("Escape")
    expect(shown.locator("#viewer")).to_be_hidden()
    card(shown).locator(".photo").click()
    shown.locator("#viewerTools").get_by_role("button", name="Erase").click()
    expect(save).to_be_enabled()
    expect(shown.locator("#eraseUndo")).to_be_disabled()
    paint()
    with shown.expect_request("**/api/process?*") as request:
        save.click()
    [stroke] = request.value.post_data_json["strokes"]
    assert len(stroke["points"]) > 1 and abs(stroke["points"][0][0] - 100 / stage_width(shown)) < .02
    expect(shown.locator("#viewer")).to_be_visible()
    expect(shown.locator("#viewerTools .err")).to_be_visible()  # the pretended model can't erase


def test_scratches(shown, monkeypatch):
    monkeypatch.setattr(config, "model_path", lambda model_id: app.UI / "app.js")
    monkeypatch.setattr(app, "found_scratches", lambda stem: [{"r": .01, "points": [[.2, .2], [.4, .4]]}])
    shown.reload()
    in_menu(card(shown), "Scratches").press("Enter")
    expect(shown.locator("#eraseTitle")).to_have_text("Scratches")
    expect(shown.locator("#eraseHelp")).to_contain_text("1 spots marked")
    expect(shown.locator("#eraseSearch")).to_be_hidden()
    expect(shown.locator("#eraseSave")).to_have_text("Repair")
    assert len(shown.evaluate("strokes")) == 1 and edits() == {}  # only marked
    with shown.expect_request("**/api/process?*") as request:
        shown.locator("#eraseSave").click()
    assert len(request.value.post_data_json["strokes"]) == 1
    expect(shown.locator("#viewer")).to_be_visible()  # it shows the progress, though it was opened from a card
    expect(shown.locator("#viewerTools .err")).to_be_visible()  # the pretended model can't erase
    shown.locator("#viewerTools").get_by_role("button", name="Scratches").click()
    expect(shown.locator("#eraseSave")).to_be_enabled()
    shown.once("dialog", lambda dialog: dialog.accept())
    shown.keyboard.press("Escape")
    expect(shown.locator("#viewerTools").get_by_role("button", name="Scratches")).to_be_focused()


def test_erase_with_the_keyboard(shown, monkeypatch):
    monkeypatch.setattr(config, "model_path", lambda model_id: app.UI / "app.js")
    status = app.settings_status
    monkeypatch.setattr(app, "settings_status", lambda: time.sleep(.5) or status())  # a tool works as soon as it is shown
    shown.reload()
    in_menu(card(shown), "Erase").press("Enter")
    expect(shown.locator("#eraseSave")).to_be_enabled()
    shown.locator("#eraseSize").press("ArrowRight")  # as if it was reached with Tab
    shown.locator("#eraseStage").focus()
    expect(shown.locator("#eraseHelp")).to_contain_text("arrow keys")
    for key in "Shift+ArrowLeft", "Space", "ArrowDown", "Shift+ArrowRight", "Space", "ArrowUp":
        shown.keyboard.press(key)
    [stroke] = shown.evaluate("strokes")
    (left, top), (_, below), (right, _) = stroke["points"]
    assert left < .5 and top == .5 and below > top and right == pytest.approx(.5)
    shown.locator("#eraseUnmark").press("Enter")
    shown.locator("#eraseStage").focus()
    shown.keyboard.press("Space")
    assert shown.evaluate("strokes") == []


def stage_width(page) -> float:
    return page.locator("#compareRes").bounding_box()["width"]


def test_adjust(shown):
    card(shown).get_by_role("button", name="Adjust").click()
    shown.get_by_role("slider", name="Brightness").fill("40")
    shown.locator("#toneSave").click()
    expect(card(shown).locator(".info")).to_contain_text("light adjusted")
    assert edits()["tone"] == [40, 0, 0]


def test_undo_all_keeps_caption_and_year(shown):
    set_facts("anna", date="1974", caption="Anna")
    shown.reload()
    in_menu(card(shown), "Rotate left").click()
    expect(card(shown).locator(".info")).to_contain_text("rotated by hand")
    card(shown).get_by_role("button", name="Adjust").click()
    shown.get_by_role("slider", name="Contrast").fill("20")
    shown.locator("#toneSave").click()
    chips, undo_all = card(shown).locator(".chip"), card(shown).get_by_role("button", name="Undo all")
    expect(chips).to_have_count(2)
    assert undo_all.bounding_box()["y"] >= max(chip.bounding_box()["y"] + chip.bounding_box()["height"] for chip in chips.all())  # below them
    shown.on("dialog", lambda dialog: dialog.accept())
    undo_all.click()
    expect(chips).to_have_count(0)
    assert edits() == {"date": "1974", "caption": "Anna"}


@pytest.mark.parametrize("tool, message", [
    ("Erase", "Download the eraser first."), ("Scratches", "Download the eraser first."), ("Faces", "Download face sharpening first."), ("Colour", "Download a colourising model first.")])
def test_tool_without_its_model_opens_settings(shown, tool, message):
    (in_menu(card(shown), tool) if tool != "Colour" else card(shown).get_by_role("button", name=tool, exact=True)).click()
    expect(shown.locator("#settingsError")).to_have_text(message)


# ---------------------------------------------------------------- captions and years

def test_caption_and_year(shown):
    pencil = card(shown).locator(".facts")
    expect(pencil).to_have_text("Add caption and year")
    expect(pencil.locator(".missing")).to_be_visible()  # paler than a caption
    pencil.click()
    caption, year = shown.locator("#caption"), shown.locator("#takenText")
    expect(caption).to_be_focused()
    caption.fill("Őrsi <b>Anna</b> & co")
    caption.press("Enter")
    expect(shown.locator("#captionNote")).to_have_text("Saved")
    year.fill("2999")
    year.press("Enter")
    expect(shown.locator("#captionNote")).to_contain_text("this is not a date in the past")
    year.fill("1974. 06.")
    year.press("Enter")
    expect(year).to_have_value("1974-06")
    people = shown.locator("#people")
    people.fill("Anna,  Őrsi Ödön, Anna")
    people.press("Enter")
    expect(people).to_have_value("Anna, Őrsi Ödön")
    shown.locator("#story").fill("  Első   sor\nmásodik ")
    shown.locator("#story").blur()
    expect(shown.locator("#story")).to_have_value("Első sor\nmásodik")
    shown.keyboard.press("Escape")
    expect(card(shown).locator(".caption")).to_have_text("Őrsi <b>Anna</b> & co")  # as text, not as a tag
    expect(card(shown).locator(".taken")).to_have_text("1974-06")
    expect(card(shown).locator(".people")).to_have_text("Anna, Őrsi Ödön")
    assert "Őrsi <b>Anna</b> & co".encode() in (app.RESULTS / "anna.jpg").read_bytes()


def test_who_is_where(shown, monkeypatch):
    monkeypatch.setattr(app.tools, "find_faces", lambda bgr: [{"x": .7, "y": .3, "r": .05}, {"x": .2, "y": .4, "r": .05}])
    card(shown).locator(".facts").click()
    shown.locator("#people").fill("Péter, Anna")
    shown.locator("#whoBtn").click()
    marks, name = shown.locator("#whoMarks button"), shown.locator("#whoName")
    expect(marks).to_have_text(["?", "?"])
    marks.first.click()
    name.fill("Anna")
    shown.locator("#whoUnsure").check()
    name.press("Enter")
    expect(marks).to_have_text(["1", "?"])
    shown.locator("#whoImg").click(position={"x": 30, "y": 30})  # where no face was found
    name.fill("Őrsi Ödön")
    name.press("Enter")
    expect(shown.locator("#whoList li")).to_have_text(["Őrsi Ödön", "Anna?"])
    expect(shown.locator("#people")).to_have_value("Péter, Anna?, Őrsi Ödön")
    marks.first.click()
    shown.locator("#whoRemove").click()
    expect(shown.locator("#whoList li")).to_have_text(["Anna?"])
    shown.locator("#whoClose").click()
    edits = app.photos.load_edits(app.ORIGINALS / "anna.jpg")
    assert edits["people"] == ["Péter", "Anna?", "Őrsi Ödön"] and edits["places"] == [{"name": "Anna?", "x": .7, "y": .3, "r": .05}]


def test_caption_is_saved_when_the_photo_is_closed(shown):
    card(shown).locator(".facts").click()
    shown.locator("#caption").press_sequentially("Anna")
    shown.keyboard.press("Escape")
    expect(card(shown).locator(".caption")).to_have_text("Anna")
    assert edits() == {"caption": "Anna"}


# ---------------------------------------------------------------- help

def test_help_for_a_tool(shown):
    assert card(shown).locator(".info").bounding_box()["width"] > 150  # the labels do not take the look of the small button
    card(shown).get_by_role("button", name="Adjust").click()
    shown.get_by_role("slider", name="Brightness").fill("25")
    shown.locator("#tonePanel .how").click()
    part = shown.locator("#help section:visible")
    expect(part).to_have_id("helpTone")
    shown.wait_for_function("[...document.querySelectorAll('#helpTone img')].every((img) => img.naturalWidth === 960)")
    shown.keyboard.press("Escape")
    expect(shown.locator("#help")).to_be_hidden()
    expect(shown.get_by_role("slider", name="Brightness")).to_have_value("25")  # still open, as it was
    shown.locator("#toneCancel").click()
    expect(shown.locator("#viewer")).to_be_hidden()
    shown.locator("#settingsBtn").click()
    shown.locator("#settings .how").click()
    expect(part).to_have_id("helpColour")
    shown.locator("#helpClose").click()
    shown.locator("#settingsClose").click()
    shown.locator("#helpBtn").click()
    shown.wait_for_function("getComputedStyle(document.getElementById('help')).transform === 'none'")
    top = shown.locator("#helpTabs").bounding_box()["y"]
    for tab in shown.locator("#helpTabs button").all():
        tab.click()
        assert shown.locator("#helpTabs").bounding_box()["y"] == top
        expect(tab).to_have_attribute("aria-pressed", "true")
        expect(part).to_have_id(tab.get_attribute("data-part"))  # only this one
    shown.locator("#helpTabs button").first.click()
    before = part.locator(".before")
    assert "50%" in before.evaluate("(img) => getComputedStyle(img).clipPath")
    part.get_by_role("slider").fill("100")
    assert "50%" not in before.evaluate("(img) => getComputedStyle(img).clipPath")


# ---------------------------------------------------------------- one by one

def test_step_through_the_photos(shown):
    name, count = shown.locator("#viewerName"), shown.locator("#viewerCount")
    card(shown).locator(".photo").click()
    expect(count).to_have_text("1 / 3")
    expect(shown.locator("#viewerPrev")).to_be_disabled()
    # what was typed belongs to the photo it was typed for
    shown.locator("#caption").fill("Anna")
    shown.keyboard.press("ArrowRight")  # moves in the text, not to the next photo
    expect(name).to_have_text("anna.jpg")
    shown.locator("#viewerNext").click()
    expect(name).to_have_text("bela.jpg")
    expect(shown.locator("#caption")).to_have_value("")
    shown.locator("#viewerNext").focus()  # Safari does not do it on a click
    shown.keyboard.press("ArrowRight")
    expect(count).to_have_text("3 / 3")
    expect(shown.locator("#viewerNext")).to_be_disabled()
    expect(shown.locator("#viewerPrev")).to_be_focused()
    shown.keyboard.press("ArrowLeft")
    shown.keyboard.press("ArrowLeft")
    expect(name).to_have_text("anna.jpg")
    expect(shown.locator("#caption")).to_have_value("Anna")
    expect(card(shown).locator(".caption")).to_have_text("Anna")  # it is saved
    assert (edits("anna"), edits("bela")) == ({"caption": "Anna"}, {})


def test_step_back_before_the_caption_is_saved(shown, monkeypatch):
    go_on, real = threading.Event(), app.set_fact
    monkeypatch.setattr(app, "set_fact", lambda *args: go_on.wait(10) and real(*args))
    card(shown).locator(".photo").click()
    shown.locator("#caption").fill("Anna")
    shown.locator("#viewerNext").click()
    shown.locator("#viewerPrev").click()
    expect(shown.locator("#caption")).to_have_value("Anna")
    go_on.set()
    expect(shown.locator("#captionNote")).to_have_text("Saved")
    expect(shown.locator("#caption")).to_have_value("Anna")
    assert edits() == {"caption": "Anna"}


def test_step_through_the_chosen(shown):
    tick(shown, "anna", "cili")
    batch(shown, "One by one").click()
    expect(shown.locator("#viewerCount")).to_have_text("1 / 2")
    shown.locator("#viewerNext").click()
    expect(shown.locator("#viewerName")).to_have_text("cili.jpg")
    shown.keyboard.press("Escape")
    card(shown, "bela").locator(".photo").click()  # not chosen: all photos
    expect(shown.locator("#viewerCount")).to_have_text("2 / 3")


def test_tools_in_the_large_view(shown):
    card(shown).locator(".photo").click()
    tools, picture = shown.locator("#viewerTools"), shown.locator("#compareRes")
    before = picture.get_attribute("src")
    right = tools.get_by_role("button", name="Rotate right")
    right.focus()
    right.press("Enter")
    expect(tools.locator(".chip")).to_contain_text("rotated by hand")
    expect(right).to_be_focused()  # ready for the next press
    expect(picture).not_to_have_attribute("src", before)
    tools.get_by_role("button", name="Adjust").click()
    shown.get_by_role("slider", name="Brightness").fill("25")
    shown.locator("#toneSave").click()
    expect(tools.locator(".chip")).to_have_count(2)
    expect(card(shown).locator(".chip")).to_have_count(2)
    tools.locator('.chip[data-key="rotation"]').click()
    expect(tools.locator(".chip")).to_have_count(1)
    expect(tools.get_by_role("button", name="Undo all")).to_have_count(0)  # the × does the same
    assert edits() == {"tone": [25, 0, 0]}


def test_tool_beside_the_large_photo(shown, monkeypatch):
    monkeypatch.setattr(config, "model_path", lambda model_id: app.UI / "app.js")  # as if every model was downloaded
    shown.reload()
    card(shown).get_by_role("button", name="Adjust").press("Enter")  # from the card too; with a key, because a click in Safari does not focus a button
    viewer, tools, panel = shown.locator("#viewer"), shown.locator("#viewerTools"), shown.locator("#viewerSide #tonePanel")
    expect(panel).to_be_visible()
    expect(tools).to_be_hidden()
    expect(shown.locator("dialog[open]")).to_have_count(1)
    brightness = shown.get_by_role("slider", name="Brightness")
    expect(brightness).to_be_focused()
    brightness.fill("30")
    look = "getComputedStyle(document.getElementById('compareRes')).filter"
    assert "toneFilter" in shown.evaluate(look)
    shown.locator("#toneReset").focus()
    shown.keyboard.press("ArrowRight")  # does not leave the photo that is being adjusted
    expect(shown.locator("#viewerName")).to_have_text("anna.jpg")
    shown.keyboard.press("Escape")  # back to the card it was started from
    expect(viewer).to_be_hidden()
    expect(card(shown).get_by_role("button", name="Adjust")).to_be_focused()
    card(shown).locator(".photo").click()
    expect(tools).to_be_visible()
    tools.get_by_role("button", name="Adjust").click()
    brightness.fill("30")
    shown.keyboard.press("Escape")  # started here: leaves the tool, not the photo
    expect(viewer).to_be_visible()
    expect(tools).to_be_visible()
    assert shown.evaluate(look) == "none" and edits() == {}
    expect(tools.get_by_role("button", name="Adjust")).to_be_focused()
    go_on, real = threading.Event(), app.run_enhance
    monkeypatch.setattr(app, "run_enhance", lambda *args: go_on.wait(10) and real(*args))
    tools.get_by_role("button", name="Adjust").click()
    expect(brightness).to_have_value("0")
    brightness.fill("30")
    shown.locator("#toneSave").click()
    expect(viewer).to_have_class(re.compile("working"))
    assert "toneFilter" in shown.evaluate(look)  # the preview stays until the photo is ready
    go_on.set()
    expect(tools.locator(".chip")).to_have_text(re.compile("light adjusted"))
    assert shown.evaluate(look) == "none" and edits() == {"tone": [30, 0, 0]}
    tools.get_by_role("button", name="Faces").click()
    expect(shown.locator("#viewerSide #facesPanel")).to_be_visible()
    expect(shown.locator("#viewerClose")).to_be_hidden()  # Cancel is the way out
    shown.locator("#facesCancel").click()
    shown.locator("#viewerClose").click()
    expect(viewer).to_be_hidden()
    card(shown, "bela").locator(".photo").click()
    expect(tools).to_be_visible()
    expect(shown.locator("#viewerSide .panel:visible")).to_have_count(0)
    shown.locator("#viewerClose").click()
    tick(shown, "anna", "cili")
    batch(shown, "Adjust").click()  # several photos: in a window of its own, with a preview
    expect(shown.locator("#tone #tonePanel")).to_be_visible()
    expect(shown.locator("#toneImg")).to_be_visible()


def test_go_on_while_a_photo_is_processed(shown, monkeypatch):
    go_on, real = threading.Event(), app.run_enhance
    monkeypatch.setattr(app, "run_enhance", lambda *args: go_on.wait(10) and real(*args))
    card(shown).locator(".photo").click()
    redo = shown.locator("#viewerTools").get_by_role("button", name="Redo")
    redo.click()
    expect(shown.locator("#viewerWork")).to_contain_text("Processing…")
    expect(shown.locator("#viewerTools .tag")).to_have_text("cropped")  # as before, so nothing jumps
    shown.locator("#viewerNext").click()
    redo.click()
    expect(shown.locator("#viewerWork")).to_contain_text("Waiting…")
    go_on.set()
    expect(redo).to_be_enabled()
    expect(shown.locator("#viewerName")).to_have_text("bela.jpg")
    expect(shown.locator("#status")).to_have_text("Done: 2 photos processed.")


def test_progress_and_cancel(shown, monkeypatch):
    started, go_on, real = threading.Event(), threading.Event(), app.E.denoise_and_sharpen

    def slow(bgr):
        started.set()
        assert go_on.wait(10)
        return real(bgr)
    monkeypatch.setattr(app.E, "denoise_and_sharpen", slow)
    before = (app.RESULTS / "anna.jpg").read_bytes()
    card(shown).get_by_role("button", name="Adjust").click()
    shown.get_by_role("slider", name="Brightness").fill("40")
    shown.locator("#toneSave").click()
    tick(shown, "bela", "cili")
    batch(shown, "Redo").click()
    assert started.wait(10)
    shown.wait_for_function("document.querySelector('.card[data-stem=anna] .bar').ariaValueNow > 20")
    card(shown, "bela").get_by_role("button", name="Cancel").click()  # was only waiting
    expect(card(shown, "bela").locator(".work")).to_have_count(0)
    card(shown).get_by_role("button", name="Cancel").click()
    expect(card(shown).locator(".work")).to_contain_text("Cancelling…")
    go_on.set()
    expect(shown.locator("#status")).to_have_text("Stopped: 1 of 3 photos processed.")
    assert edits() == {} and (app.RESULTS / "anna.jpg").read_bytes() == before
    expect(card(shown).locator(".chip, .err, .work")).to_have_count(0)
    # in the large view
    started.clear(), go_on.clear()
    card(shown).locator(".photo").click()
    shown.locator("#viewerTools").get_by_role("button", name="Redo").press("Enter")  # Safari gives no focus on a click
    assert started.wait(10)
    expect(shown.locator("#viewerWork .bar")).to_be_visible()
    shown.locator("#viewerWork button").press("Enter")
    expect(shown.locator("#viewerWork button")).to_be_disabled()
    go_on.set()
    expect(shown.locator("#status")).to_have_text("Cancelled. The photo is as it was.")
    expect(shown.locator("#viewerTools").get_by_role("button", name="Redo")).to_be_focused()


def test_cancelled_new_photo_can_go_on(empty, monkeypatch):
    started, go_on, real = threading.Event(), threading.Event(), app.E.crop
    monkeypatch.setattr(app.E, "crop", lambda *args: started.set() or go_on.wait(10) and real(*args))
    empty.set_input_files("#fileInput", {"name": "new.png", "mimeType": "image/png", "buffer": cv2.imencode(".png", print_on_page(5))[1].tobytes()})
    assert started.wait(10)
    empty.locator(".card .work button").click()
    expect(empty.locator(".card .work button")).to_be_disabled()
    go_on.set()
    expect(empty.locator(".card")).to_contain_text("Not processed yet")
    empty.locator(".card .frame").get_by_role("button", name="Redo").click()
    expect(empty.locator(".card [data-act=tone]:enabled")).to_have_count(1)
    assert len(list(app.ORIGINALS.glob("*.png"))) == 1


def test_delete_in_the_large_view(shown):
    card(shown, "bela").locator(".photo").click()
    remove, name = shown.locator("#viewerTools").get_by_role("button", name="Delete this photo"), shown.locator("#viewerName")
    remove.click()
    confirm_delete(shown)
    expect(name).to_have_text("cili.jpg")
    expect(shown.locator("#viewerCount")).to_have_text("2 / 2")
    shown.locator("#toastUndo").click()
    expect(name).to_have_text("bela.jpg")
    expect(shown.locator("#viewerCount")).to_have_text("2 / 3")
    for left in ("cili.jpg", "anna.jpg"):
        remove.click()
        confirm_delete(shown)
        expect(name).to_have_text(left)
    remove.click()
    confirm_delete(shown)
    expect(shown.locator("#viewer")).to_be_hidden()  # nothing left to show
    shown.locator("#toastUndo").click()
    expect(card(shown)).to_be_visible()


# ---------------------------------------------------------------- many photos

def tick(page, *names) -> None:
    for name in names:
        card(page, name).locator(".choose input").check()


def batch(page, name: str):
    return page.locator("#batch").get_by_role("button", name=name, exact=True)


def test_search(shown):
    set_facts("anna", caption="Ági néni Őriszentpéteren", date="1974-06")
    set_facts("bela", caption="Balaton", date="1981")
    shown.reload()
    search, cards = shown.locator("#search"), shown.locator(".card:visible")
    for text, found in ("agi", ["anna"]), ("ŐRISZ 1974", ["anna"]), ("1981", ["bela"]), ("cili.jpg", ["cili"]), ("nobody", []):
        search.fill(text)
        expect(shown.locator("#found")).to_have_text(f"{len(found)} of 3 photos")
        expect(cards).to_have_count(len(found))
        assert cards.evaluate_all("cards => cards.map((card) => card.dataset.stem)") == found
    search.fill("")
    expect(cards).to_have_count(3)
    expect(shown.locator("#found")).to_have_text("")
    # new photos are not hidden by an old search
    search.fill("nobody")
    shown.set_input_files("#fileInput", {"name": "new.png", "mimeType": "image/png", "buffer": cv2.imencode(".png", print_on_page(5))[1].tobytes()})
    expect(cards).to_have_count(4)
    expect(card(shown, "new").locator(".info")).to_contain_text("cropped")


def test_more_tools_on_a_card(shown, browser_name):
    shown.set_viewport_size({"width": 1024, "height": 700})
    tops = "[...document.querySelectorAll('.card')[0].querySelectorAll('.actions button')].map((button) => button.offsetTop)"
    assert len(set(shown.evaluate(tops))) == 1  # one row
    menu, more = shown.locator("#more"), card(shown).locator("[data-act=more]")
    in_menu(card(shown), "Rotate left")
    expect(menu.get_by_role("button")).to_have_text(["Rotate left", "Erase", "Scratches", "Faces", "Redo", "Download", "Done", "Delete"])
    box = menu.bounding_box()
    assert box["y"] >= 0 and box["y"] + box["height"] <= 700 and box["x"] >= 0
    # from the button into the menu; Safari on a Mac steps to buttons only with Option
    shown.keyboard.press("Alt+Tab" if browser_name == "webkit" and sys.platform == "darwin" else "Tab")
    expect(menu.get_by_role("button", name="Rotate left")).to_be_focused()
    shown.keyboard.press("Escape")
    expect(menu).to_be_hidden()
    expect(more).to_be_focused()
    in_menu(card(shown), "Rotate left").click()
    expect(menu).to_be_hidden()
    expect(card(shown).locator(".info")).to_contain_text("rotated by hand")
    expect(more).to_be_focused()
    more.click()
    expect(menu).to_be_visible()
    more.click()
    expect(menu).to_be_hidden()


def test_choose_the_tools_on_the_cards(shown):
    tools, boxes = card(shown).locator(".actions button"), shown.locator("#cardTools")
    names = lambda: [name.strip() for name in tools.all_text_contents()]
    assert names() == ["Right", "Crop", "Colour", "Adjust", "More"]
    shown.locator("#settingsBtn").click()
    expect(boxes.get_by_label("Erase")).to_be_disabled()  # four are chosen already
    for name in ("Rotate right", "Colour"):
        boxes.get_by_label(name).uncheck()
    for name in ("Erase", "Delete"):
        boxes.get_by_label(name).check()
    expect(boxes.get_by_label("Faces")).to_be_disabled()
    shown.reload()
    expect(tools).to_have_text(["Crop", "Erase", "Adjust", "Delete", "More"])  # always in the same order
    in_menu(card(shown), "Rotate right")
    expect(shown.locator("#more").get_by_role("button")).to_have_text(["Rotate left", "Rotate right", "Scratches", "Faces", "Colour", "Redo", "Download", "Done"])
    shown.keyboard.press("Escape")
    card(shown).locator("[data-act=delete]").click()
    expect(shown.locator("#confirm")).to_be_visible()
    shown.keyboard.press("Escape")
    place = card(shown).locator("[data-act=more]").bounding_box()
    shown.locator("#settingsBtn").click()
    for name in ("Crop", "Erase", "Adjust", "Delete"):
        boxes.get_by_label(name).uncheck()
    shown.locator("#settingsClose").click()
    expect(tools).to_have_text(["More"])
    assert card(shown).locator("[data-act=more]").bounding_box()["x"] == place["x"]
    shown.reload()
    expect(tools).to_have_text(["More"])


def test_nothing_jumps(shown):
    """The large view and the tools stay where they are, whatever photo it is and whatever was done to it."""
    app.run_enhance(app.ORIGINALS / "bela.jpg", {"corners": "0,0,.3,0,.3,.9,0,.9"})  # a narrow one
    shown.reload()
    def places():
        shown.wait_for_function("getComputedStyle(document.getElementById('viewer')).transform === 'none' && document.getElementById('compareRes').complete")
        return [shown.locator(where).bounding_box() for where in ("#viewer", "#viewerTools .actions")]
    card(shown).locator(".photo").click()
    first = places()
    shown.locator("#viewerNext").click()
    expect(shown.locator("#viewerTools .chip")).to_have_text(re.compile("cropped by hand"))
    assert places() == first
    shown.locator("#viewerTools").get_by_role("button", name="Rotate right").click()
    expect(shown.locator("#viewerTools .chip")).to_have_count(2)
    assert places() == first


def test_appearance(shown):
    shown.emulate_media(color_scheme="light")
    background = "getComputedStyle(document.body).backgroundColor"
    light = shown.evaluate(background)
    shown.locator("#settingsBtn").click()
    shown.locator("#theme").select_option("dark")
    dark = shown.evaluate(background)
    assert dark != light
    shown.reload()
    assert shown.evaluate(background) == dark
    shown.locator("#settingsBtn").click()
    shown.locator("#theme").select_option("system")
    assert shown.evaluate(background) == light
    shown.emulate_media(color_scheme="dark")
    assert shown.evaluate(background) == dark


def test_original_and_enhanced_on_all_cards(shown):
    original, enhanced = (shown.locator("#viewAll").get_by_role("button", name=name) for name in ("Original", "Enhanced"))
    expect(enhanced).to_have_attribute("aria-pressed", "true")
    original.click()
    expect(original).to_have_attribute("aria-pressed", "true")
    expect(shown.locator('.card .photo img:not([hidden])[src*="original"]')).to_have_count(3)
    card(shown).get_by_role("button", name="Rotate right").click()  # the change can be seen
    expect(enhanced).to_have_attribute("aria-pressed", "true")
    expect(shown.locator('.card .photo img:not([hidden])[src*="original"]')).to_have_count(0)
    expect(card(shown).locator(".chip")).to_have_count(1)


def test_choose_what_is_shown(shown):
    bar = shown.locator("#batch")
    expect(bar).to_be_hidden()
    shown.locator("#search").fill("a.jpg")  # anna, bela
    expect(shown.locator(".card:visible")).to_have_count(2)
    shown.locator("#chooseAll").click()
    expect(shown.locator("#batchCount")).to_have_text("2 photos chosen")
    shown.locator("#search").fill("cili")
    tick(shown, "cili")
    expect(shown.locator("#batchCount")).to_have_text("3 photos chosen")
    expect(shown.locator("#batchNote")).to_have_text("2 not shown")
    shown.locator("#chooseNone").click()
    expect(bar).to_be_hidden()
    expect(shown.locator("#chooseAll")).to_be_focused()


def test_edit_several_photos(shown):
    tick(shown, "anna", "cili")
    expect(batch(shown, "Undo all")).to_be_disabled()  # nothing to undo yet
    batch(shown, "Adjust").click()
    expect(shown.locator("#toneName")).to_have_text("2 photos")
    shown.get_by_role("slider", name="Brightness").fill("25")
    shown.locator("#toneSave").click()
    expect(shown.locator("#status")).to_have_text("Done: 2 photos processed.")
    expect(card(shown).locator(".info")).to_contain_text("light adjusted")
    expect(card(shown, "cili").locator(".info")).to_contain_text("light adjusted")
    expect(shown.locator("#batchCount")).to_have_text("2 photos chosen")  # for the next edit
    for name in "anna", "cili":
        assert edits(name) == {"tone": [25, 0, 0]}
    assert edits("bela") == {}
    shown.once("dialog", lambda dialog: dialog.accept())
    batch(shown, "Undo all").click()
    expect(shown.locator(".card .info", has_text=re.compile("light adjusted|processing"))).to_have_count(0)
    assert edits("anna") == edits("cili") == {}


def test_find_the_frame_again(shown):
    app.run_enhance(app.ORIGINALS / "anna.jpg", {"corners": "0,0,.5,0,.5,.5,0,.5"})
    shown.reload()
    expect(card(shown).locator(".info")).to_contain_text("cropped by hand")
    tick(shown, "anna", "bela")
    questions = []
    shown.on("dialog", lambda dialog: (questions.append(dialog.message), dialog.accept()))
    batch(shown, "Detect frame").click()
    expect(shown.locator("#status")).to_have_text("Done: 2 photos processed.")
    assert len(questions) == 1 and edits() == {}


def test_batch_tool_without_its_model_opens_settings(shown):
    tick(shown, "anna", "bela")
    batch(shown, "Colour").click()
    expect(shown.locator("#settingsError")).to_have_text("Download a colourising model first.")


def test_date_several_photos(shown):
    set_facts("bela", date="1950")
    shown.reload()
    shown.locator("#chooseAll").click()
    batch(shown, "Date").click()
    shown.locator("#dateText").fill("2999")
    questions = []
    shown.on("dialog", lambda dialog: (questions.append(dialog.message), dialog.accept()))
    shown.locator("#dateSave").click()
    expect(shown.locator("#dateError")).to_contain_text("this is not a date in the past")
    shown.locator("#dateText").fill("1961")
    shown.locator("#dateSave").click()
    expect(shown.locator("#date")).to_be_hidden()
    expect(shown.locator(".card .taken")).to_have_text(["1961"] * 3)
    expect(shown.locator("#status")).to_have_text("Done: 3 photos processed.")
    assert questions[-1] == "1 of these photos already has a date. Replace it?"
    assert [edits(name).get("date") for name in ("anna", "bela", "cili")] == ["1961"] * 3


def test_download_chosen(shown):
    set_facts("bela", date="1974")
    tick(shown, "anna", "bela")
    batch(shown, "Download").click()
    with shown.expect_download() as download:
        shown.locator("#saveStart").click()
    assert sorted(zipfile.ZipFile(download.value.path()).namelist()) == ["1974/bela.jpg", "anna.jpg"]
    card(shown, "bela").locator(".choose input").uncheck()
    batch(shown, "Download").click()
    with shown.expect_download() as download:
        shown.locator("#saveStart").click()
    assert download.value.suggested_filename == "anna.jpg"


def test_download_in_another_way(shown, browser_name):
    set_facts("anna", date="1974-06", caption="Őrsi Anna")
    size = Image.open(app.RESULTS / "anna.jpg").size
    in_menu(card(shown), "Download").click()
    facts = shown.locator("#saveFacts")
    expect(facts).to_contain_text("anna.jpg · about 0")
    expect(shown.locator("#customSize")).to_be_hidden()
    shown.locator("#saveSize").select_option("custom")
    shown.locator("#customSize input").fill("50")
    shown.locator("#saveStart").click()  # refused by the field itself
    expect(shown.locator("#save")).to_be_visible()
    shown.locator("#customSize input").fill("300")
    shown.locator("#saveNames").select_option("facts")
    shown.get_by_role("radio", name="PNG").check()
    expect(shown.locator("#saveQuality")).to_be_hidden()  # it has none
    shown.get_by_role("radio", name="WebP").check()
    expect(facts).to_contain_text("1974-06 Őrsi Anna.webp · about 0")
    kind = "WebP"
    if browser_name == "firefox":  # Playwright doesn't notice its WebP downloads, though Firefox saves them
        kind = "PNG"
        shown.get_by_role("radio", name=kind).check()
    with shown.expect_download() as download:
        shown.locator("#saveStart").click()
    assert unicodedata.normalize("NFC", download.value.suggested_filename) == f"1974-06 Őrsi Anna.{kind.lower()}"  # macOS splits the accents off
    picture = Image.open(download.value.path())
    assert picture.format == kind.upper() and max(picture.size) == 300 and "Őrsi Anna".encode() in picture.info["exif"]
    assert Image.open(app.RESULTS / "anna.jpg").size == size
    # the choice is still there the next time, also for others
    shown.reload()
    in_menu(card(shown, "bela"), "Download").click()
    expect(shown.get_by_role("radio", name=kind)).to_be_checked()
    expect(shown.locator("#customSize input")).to_have_value("300")
    expect(facts).to_contain_text(f"bela.{kind.lower()} · about 0")


def test_delete_several_and_undo(shown):
    tick(shown, "anna", "cili")
    batch(shown, "Delete").click()
    expect(shown.locator("#confirmName")).to_have_text("Delete 2 photos?")
    confirm_delete(shown)
    expect(shown.locator(".card")).to_have_count(1)
    expect(shown.locator("#toastText")).to_have_text("2 photos were deleted.")
    expect(shown.locator("#batch")).to_be_hidden()
    shown.locator("#toastUndo").click()
    expect(shown.locator(".card")).to_have_count(3)


def test_photos_without_original_are_left_out(shown):
    app.delete_all("originals")
    shutil.copy(app.config.DELETED / app.deleting.deletions()[0].name / "originals" / "anna.jpg", app.ORIGINALS)
    shown.reload()
    tick(shown, "bela")
    expect(shown.locator("#batchNote")).to_have_text("1 can't be edited")
    expect(shown.locator("#batch .actions button:enabled")).to_have_text(["One by one", "Download", "Delete"])
    tick(shown, "anna")
    with shown.expect_response("**/api/process?*") as answer:
        batch(shown, "Redo").click()
    assert answer.value.ok and "stem=anna" in answer.value.url


def test_stop(shown, monkeypatch):
    started, go_on, real = threading.Event(), threading.Event(), app.run_enhance

    def slow(*args):
        started.set()
        assert go_on.wait(10)
        return real(*args)
    monkeypatch.setattr(app, "run_enhance", slow)
    shown.locator("#chooseAll").click()
    batch(shown, "Redo").click()
    assert started.wait(10)
    expect(shown.locator("#progressText")).to_have_text("Processing: 1 / 3")
    shown.locator("#zipBtn").click()
    with shown.expect_download():  # no question about leaving the page
        shown.locator("#saveStart").click()
    shown.locator("#stop").click()
    expect(card(shown, "cili").locator(".note")).to_have_count(0)  # not waiting any more
    go_on.set()
    expect(shown.locator("#status")).to_have_text("Stopped: 1 of 3 photos processed.")
    expect(shown.locator("#progress")).to_be_hidden()


def test_stopped_new_photos_can_go_on(empty, monkeypatch):
    go_on, real = threading.Event(), app.run_enhance
    monkeypatch.setattr(app, "run_enhance", lambda *args: go_on.wait(10) and real(*args))
    empty.set_input_files("#fileInput", [{"name": f"{seed}.png", "mimeType": "image/png", "buffer": cv2.imencode(".png", print_on_page(seed))[1].tobytes()}
                                         for seed in range(3)])
    empty.locator("#stop").click()
    go_on.set()
    expect(empty.locator("#status")).to_have_text("Stopped: 1 of 3 photos processed.")
    empty.locator(".card .frame").get_by_role("button", name="Redo").first.click()
    expect(empty.locator(".card [data-act=tone]:enabled")).to_have_count(2)
    empty.locator("#chooseAll").click()
    batch(empty, "Redo").click()
    expect(empty.locator(".card [data-act=tone]:enabled")).to_have_count(3)
    assert len(list(app.ORIGINALS.glob("*.png"))) == 3


# ---------------------------------------------------------------- album

def test_album_without_photos(empty):
    empty.locator("#albumBtn").click()
    expect(empty.locator("#bookRight")).to_contain_text("Your finished photos will appear here")
    expect(empty.locator("#albumPrev")).to_be_disabled()
    expect(empty.locator("#albumNext")).to_be_disabled()


def test_album(shown):
    set_facts("cili", date="1961", caption="Cili")
    set_facts("anna", date="1974")
    shown.reload()
    shown.locator("#albumBtn").click()
    count = shown.locator("#albumCount")
    expect(shown.locator("#bookRight h3")).to_contain_text("1961 – 1974")
    shown.locator("#albumNext").click()
    expect(shown.locator("#leaf")).to_be_hidden()  # the page has landed
    expect(count).to_have_text("2 / 3")
    expect(shown.locator("#bookLeft h3")).to_have_text("1961")
    expect(shown.locator("#bookLeft .caption")).to_have_text("Cili")
    expect(shown.locator("#bookRight h3")).to_have_text("1974")
    photo, caption = shown.locator("#bookLeft .mount").bounding_box(), shown.locator("#bookLeft .caption").bounding_box()
    assert caption["y"] > photo["y"] + photo["height"]
    shown.keyboard.press("ArrowRight")
    expect(count).to_have_text("3 / 3")
    expect(shown.locator("#leaf")).to_be_hidden()
    expect(shown.locator("#bookLeft h3")).to_have_text("Undated")
    expect(shown.locator("#albumNext")).to_be_disabled()
    book = shown.locator("#book").bounding_box()  # swipe back
    shown.mouse.move(book["x"] + 300, book["y"] + 20)
    shown.mouse.down()
    shown.mouse.move(book["x"] + 450, book["y"] + 20, steps=5)
    shown.mouse.up()
    expect(count).to_have_text("2 / 3")
    expect(shown.locator("#leaf")).to_be_hidden()
    shown.locator("#bookRight .mount").click()
    expect(shown.locator("#viewerName")).to_have_text("anna.jpg")


def test_large_photo_from_the_album(shown):
    set_facts("anna", date="1961", caption="Anna")
    set_facts("bela", date="1974")
    shown.reload()
    shown.locator("#albumBtn").click()
    shown.locator("#albumNext").click()
    expect(shown.locator("#leaf")).to_be_hidden()
    shown.locator("#bookLeft .mount").click()
    photo, facts, name = shown.locator("#viewerRes"), shown.locator("#viewerFacts"), shown.locator("#viewerName")
    expect(photo).to_be_visible()
    expect(facts.locator(".caption")).to_have_text("Anna")
    for hidden in "#compare", "#viewerTools", "#captionForm":
        expect(shown.locator(hidden)).to_be_hidden()
    shown.wait_for_function("document.getElementById('viewerRes').naturalWidth > 0 && getComputedStyle(document.getElementById('viewer')).transform === 'none'")
    box = photo.bounding_box()  # swipe to the next photo
    shown.mouse.move(box["x"] + 300, box["y"] + 50)
    shown.mouse.down()
    shown.mouse.move(box["x"] + 150, box["y"] + 50, steps=5)
    shown.mouse.up()
    expect(name).to_have_text("bela.jpg")
    expect(shown.locator("#albumCount")).to_have_text("2 / 3")  # the book below stays where it was
    shown.keyboard.press("ArrowLeft")
    expect(name).to_have_text("anna.jpg")
    facts.get_by_role("button").click()
    expect(shown.locator("#caption")).to_be_focused()
    shown.locator("#caption").fill("Anna <1961>")
    shown.keyboard.press("Enter")
    expect(shown.locator("#captionForm")).to_be_hidden()
    expect(facts.locator(".caption")).to_have_text("Anna <1961>")
    expect(facts.get_by_role("button")).to_be_focused()
    facts.get_by_role("button").click()
    shown.locator("#takenText").fill("tegnap")  # what can't be saved can be corrected
    shown.keyboard.press("Enter")
    expect(shown.locator("#captionNote")).to_contain_text("Not saved")
    expect(shown.locator("#takenText")).to_be_visible()
    shown.locator("#takenText").fill("1961")
    shown.locator("#viewerClose").click()
    expect(shown.locator("#bookLeft .caption")).to_have_text("Anna <1961>")
    shown.locator("#albumClose").click()
    card(shown).locator(".photo").click()  # from the card, everything is there again
    expect(shown.locator("#compare")).to_be_visible()
    expect(shown.locator("#viewerTools")).to_be_visible()
    expect(shown.locator("#captionForm")).to_be_visible()
    expect(facts).to_be_hidden()


def test_album_cover(shown):
    shown.locator("#albumBtn").click()
    shown.locator("#albumNext").click()
    shown.locator("#coverBtn").click()  # goes back to the cover
    heading, title = shown.locator("#bookRight h3"), shown.locator("#coverTitle")
    title.fill("Őrsi <család>")
    expect(heading).to_have_text("Őrsi <család>")
    title.press("ArrowRight")  # moves in the text, turns no page
    expect(shown.locator("#albumCount")).to_have_text(re.compile("^1 /"))
    colour = "getComputedStyle(document.querySelector('#bookRight .cover')).backgroundColor"
    green = shown.evaluate(colour)
    shown.locator("#coverColour").select_option("navy")
    navy = shown.evaluate(colour)
    assert navy != green
    shown.reload()
    shown.locator("#albumBtn").click()
    expect(heading).to_have_text("Őrsi <család>")
    assert shown.evaluate(colour) == navy
    shown.locator("#coverBtn").click()
    title.fill("")
    expect(heading).to_have_text("Photo album")


# ---------------------------------------------------------------- languages and layout

@pytest.mark.parametrize("code", LANGUAGES)
def test_language_can_be_chosen(empty, code):
    empty.locator("#settingsBtn").click()
    empty.locator("#language").select_option(code)
    expect(empty.locator("html")).to_have_attribute("lang", code)
    expect(empty.locator("#settingsBtn")).not_to_have_text("Settings")
    expect(empty.locator("#caption")).not_to_have_attribute("placeholder", "Where was it, what happened?")
    empty.reload()
    expect(empty.locator("html")).to_have_attribute("lang", code)


@pytest.mark.parametrize("locale, code", [("de-AT", "de"), ("fr-FR", "fr"), ("pt-BR", "en")])
def test_language_follows_the_browser(browser, server, folder, locale, code):
    with browser.new_context(locale=locale) as context:
        page = context.new_page()
        page.goto(server)
        expect(page.locator("html")).to_have_attribute("lang", code)


@pytest.mark.parametrize("code", ["en", *LANGUAGES])
@pytest.mark.parametrize("width", [360, 1024, 1260])
def test_texts_fit(shown, code, width):
    set_facts("anna", date="1974", caption="Anna")
    shown.set_viewport_size({"width": width, "height": 900})
    shown.evaluate("code => localStorage.setItem('language', code)", code)
    shown.reload()
    expect(card(shown).locator(".caption")).to_be_visible()
    wide = "document.documentElement.scrollWidth - document.documentElement.clientWidth"
    assert shown.evaluate(wide) <= 0
    # the labels of the tools don't run into each other
    touching = shown.evaluate("""() => {
        const boxes = [...document.querySelectorAll('.card')].at(-1).querySelectorAll('.actions button');
        const labels = [...boxes].map((button) => {
            const range = document.createRange();
            range.selectNode([...button.childNodes].find((node) => node.nodeType === 3 && node.data.trim()));
            return [button.textContent.trim(), range.getBoundingClientRect()];
        });
        return labels.slice(1).filter(([, box], i) => box.top === labels[i][1].top && box.left < labels[i][1].right + 1).map(([text]) => text);
    }""")
    assert not touching
    shown.locator("#settingsBtn").click()
    expect(shown.locator("#photoRows button")).to_have_count(4)
    shown.locator("#photosPath").evaluate("path => path.textContent = '/a-long-folder-name'.repeat(8)")
    assert shown.evaluate("""() => [...document.querySelectorAll('#settings, #settings :not(input)')]
        .filter((box) => box.scrollWidth > box.clientWidth + 1 && getComputedStyle(box).overflowX !== 'visible').map((box) => box.id || box.className)""") == []
    shown.locator("#settingsClose").click()
    shown.locator("#helpBtn").click()
    shown.evaluate("document.querySelectorAll('#help section').forEach((part) => { part.hidden = false; })")
    too_wide = """(id) => [document.getElementById(id), ...document.querySelectorAll(`#${id} *`)]
        .filter((box) => box.scrollWidth > box.clientWidth + 1 && !box.closest('svg') && getComputedStyle(box).display !== 'inline').map((box) => box.id || box.textContent)"""
    assert shown.evaluate(too_wide, "help") == []
    shown.locator("#helpClose").click()
    shown.locator("#albumBtn").click()
    shown.locator("#coverBtn").click()
    assert shown.evaluate(too_wide, "coverEdit") == []
    shown.locator("#coverTitle").fill("W" * 40)
    assert shown.evaluate("""() => {  // the longest title stays on the cover
        const page = document.querySelector('#bookRight .cover'), title = page.querySelector('h3');
        return title.scrollWidth <= title.clientWidth + 1 && title.getBoundingClientRect().bottom < page.getBoundingClientRect().bottom;
    }""")
    shown.locator("#coverClose").click()
    shown.locator("#albumClose").click()
    shown.locator("#search").fill("jpg")
    shown.locator("#chooseAll").click()
    expect(shown.locator("#batch")).to_be_visible()
    assert shown.evaluate(wide) <= 0
    assert shown.evaluate("""() => [...document.querySelectorAll('#batch, #batch button')]
        .filter((box) => box.scrollWidth > box.clientWidth + 1).map((box) => box.textContent.trim())""") == []
    batch_download = shown.locator('#batch [data-act="down"]')
    batch_download.click()
    shown.locator("#saveSize").select_option("custom")
    expect(shown.locator("#saveFacts")).to_contain_text(re.compile("M[Bo]"))
    assert shown.evaluate("""() => [...document.querySelectorAll('#save, #save :not(input, select)')]
        .filter((box) => box.scrollWidth > box.clientWidth + 1 && getComputedStyle(box).display !== 'inline').map((box) => box.id || box.className || box.textContent)""") == []
    shown.locator("#saveCancel").click()
    shown.locator("#chooseNone").click()
    card(shown).locator(".facts").click()
    shown.wait_for_function("""() => {  // the fields stay inside the window, once it has grown to its size
        const bottom = (id) => document.getElementById(id).getBoundingClientRect().bottom;
        return document.getElementById('viewer').open && bottom('captionForm') <= bottom('viewer') + 1;
    }""", timeout=5000)
    assert shown.evaluate("""() => [...document.querySelectorAll('#viewer, #viewerBody, #viewerSide, #viewerTools button, #viewer .bar *')]
        .filter((box) => box.scrollWidth > box.clientWidth + 1 && getComputedStyle(box).display !== 'inline').map((box) => box.id || box.textContent.trim())""") == []
    shown.evaluate("toolReady = { eraser: true, faces: true }")
    for tool, panel in ("tone", "tonePanel"), ("faces", "facesPanel"), ("crop", "cropPanel"), ("erase", "erasePanel"):
        shown.locator(f"#viewerTools [data-act={tool}]").click()
        expect(shown.locator(f"#{panel}")).to_be_visible()
        assert shown.evaluate(too_wide, "viewerSide") == []
        shown.keyboard.press("Escape")


@pytest.mark.parametrize("locale, title", [("en-US", "Welcome to Picture Minute"), ("hu-HU", "Üdvözöl a Picture Minute")])
def test_setup_page(browser, locale, title):
    setup = Server(("127.0.0.1", 0), start.SetupHandler)
    threading.Thread(target=setup.serve_forever, daemon=True).start()
    with browser.new_context(locale=locale) as context:
        page = context.new_page()
        page.goto(f"http://127.0.0.1:{setup.server_port}")
        expect(page.get_by_role("heading", level=1)).to_have_text(re.compile(re.escape(title)))
        expect(page.locator("#install")).to_be_enabled()
    setup.shutdown()


# ---------------------------------------------------------------- files that were changed or damaged

def test_text_in_the_files_is_not_run(shown):
    """A folder of photos may come from someone else."""
    code = "<img src=x onerror=window.hit=1>"
    path = photos.edits_path(app.ORIGINALS / "anna.jpg")
    path.parent.mkdir(exist_ok=True)
    path.write_text(f'{{"date": "{code}"}}', "utf-8")
    result = app.RESULTS / "bela.jpg"
    photos.save_image(photos.load_image(result), result, info={"rotated": code})
    shown.reload()
    expect(card(shown, "bela").locator(".info")).to_contain_text(code)
    assert edits() == {}
    assert shown.evaluate("window.hit") is None


def test_damaged_result_can_be_made_again(shown):
    (app.RESULTS / "anna.jpg").write_bytes(b"")
    (app.RESULTS / "other.jpg").write_bytes(b"")  # there is no original for this one
    shown.reload()
    expect(shown.locator(".card")).to_have_count(3)
    card(shown).locator(".note [data-act=redo]").click()
    expect(card(shown).locator(".photo")).to_be_enabled()
    assert Image.open(app.RESULTS / "anna.jpg").size


# ---------------------------------------------------------------- things that happen at the same time

def test_waiting_photo_is_not_turned(shown, monkeypatch):
    go_on, enhance = threading.Event(), app.run_enhance
    monkeypatch.setattr(app, "run_enhance", lambda *args: go_on.wait(10) and enhance(*args))
    for name in "anna", "bela":
        in_menu(card(shown, name), "Redo").click()
    expect(card(shown, "bela").locator(".work")).to_contain_text("Waiting…")
    expect(card(shown, "bela").locator("[data-act=rotate]").first).to_be_disabled()
    go_on.set()
    expect(card(shown, "bela").locator("[data-act=rotate]").first).to_be_enabled()


def test_deleted_photo_does_not_come_back_with_a_wrong_date(shown):
    shown.evaluate("localStorage.setItem('askDelete', 'no')")
    for name in "bela", "cili":
        in_menu(card(shown, name), "Delete").click()
        expect(card(shown, name)).to_have_count(0)
    card(shown).locator(".photo").click()
    shown.locator("#takenText").fill("abc")
    shown.locator("#takenText").press("Enter")
    expect(shown.locator("#captionNote")).to_contain_text("Not saved")
    shown.locator("#viewerTools [data-act=delete]").click()
    expect(shown.locator("#viewer")).to_be_hidden()
    shown.wait_for_timeout(500)
    expect(shown.locator(".card")).to_have_count(0)


def test_scratches_found_too_late_are_dropped(shown, monkeypatch):
    go_on = threading.Event()
    monkeypatch.setattr(app, "found_scratches", lambda stem: go_on.wait(10) and [{"r": .01, "points": [[.5, .5]]}])
    shown.evaluate("toolReady = { eraser: true, scratches: true }")
    in_menu(card(shown), "Scratches").click()
    expect(shown.locator("#eraseHelp")).to_contain_text("Looking for scratches")
    expect(shown.locator("#eraseSearch")).to_be_visible()
    shown.locator("#eraseCancel").click()
    expect(shown.locator("#viewer")).to_be_hidden()
    in_menu(card(shown), "Erase").click()
    expect(shown.locator("#eraseSave")).to_be_enabled()
    with shown.expect_response("**/api/scratches*"):
        go_on.set()
    shown.wait_for_timeout(300)
    assert shown.evaluate("strokes.length") == 0
