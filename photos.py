"""Photo files: loading, saving, and the edits kept next to the originals."""

import io
import json
import os
import re
import time
from pathlib import Path
from xml.sax.saxutils import escape

import cv2
import numpy as np
from PIL import Image, ImageCms, ImageOps
from pillow_heif import register_heif_opener

register_heif_opener()

IMAGE_EXTENSIONS = {".heic", ".heif", ".jpg", ".jpeg", ".png", ".tif", ".tiff", ".bmp", ".webp"}
# Pillow goes by the content, not the name: it would hand an EPS named .jpg to Ghostscript
FORMATS = ("HEIF", "JPEG", "PNG", "TIFF", "BMP", "WEBP")
XMP = b"http://ns.adobe.com/xap/1.0/\0"  # how the block with the names starts in a JPEG


def load_raw(path: Path | io.BytesIO) -> tuple[np.ndarray, bytes | None]:
    """The stored pixel values and the colour profile they are meant in.

    Detection (crop, rotation, black-and-white) works on these: its thresholds were tuned
    on them, and converting first changes some of its decisions."""
    pil = ImageOps.exif_transpose(Image.open(path, formats=FORMATS))
    profile = pil.info.get("icc_profile")
    if pil.mode.startswith("I"):  # 16-bit grey scans: Pillow would cut them off at 255 instead of scaling
        pil = Image.fromarray((np.asarray(pil) / 257).clip(0, 255).astype(np.uint8))
    return cv2.cvtColor(np.asarray(pil.convert("RGB")), cv2.COLOR_RGB2BGR), profile


def to_srgb(bgr: np.ndarray, profile: bytes | None) -> np.ndarray:
    """E.g. iPhone photos are Display P3; shown as sRGB they would look faded."""
    if not profile:
        return bgr
    try:
        pil = ImageCms.profileToProfile(Image.fromarray(cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)),
                                        ImageCms.ImageCmsProfile(io.BytesIO(profile)),
                                        ImageCms.createProfile("sRGB"))
    except (ImageCms.PyCMSError, OSError):  # damaged, or not an RGB profile
        return bgr
    return cv2.cvtColor(np.asarray(pil), cv2.COLOR_RGB2BGR)


def load_image(path: Path) -> np.ndarray:
    return to_srgb(*load_raw(path))


def photo_exif(path: Path) -> Image.Exif:
    """The caption with the story below it, and the date fields only: orientation would be wrong now, and GPS should not spread.
    The date the user gave replaces when it was taken; when it was digitised stays the phone's."""
    source, dates = Image.open(path, formats=FORMATS).getexif(), Image.Exif()
    if 0x0132 in source:  # DateTime
        dates[0x0132] = source[0x0132]
    # DateTimeOriginal, DateTimeDigitized and their time zones
    dates[0x8769] = {tag: value for tag, value in source.get_ifd(0x8769).items()
                     if tag in (0x9003, 0x9004, 0x9010, 0x9011, 0x9012)}
    edits = load_edits(path)
    if text := "\n".join(filter(None, (edits.get("caption"), edits.get("story")))):
        dates[0x010E] = text.encode()  # ImageDescription; as text, Pillow would turn ő into ?
    if taken := edits.get("date"):
        year, month, day = (taken.split("-") + ["01", "01"])[:3]  # EXIF has no way to say "some time in 1974"
        dates[0x8769][0x9003] = f"{year}:{month}:{day} 12:00:00"
        dates[0x8769].pop(0x9011, None)  # the phone's time zone
    return dates


def photo_xmp(path: Path, size: tuple[int, int]) -> bytes:
    """The names of the people, in the field for them and as keywords, which more programs show; EXIF has no place for them.
    Who is where goes into the regions of the Metadata Working Group, as fractions of the finished photo; size: its width and height."""
    edits = load_edits(path)
    if not (people := edits.get("people")):
        return b""
    regions = "".join(
        f'<rdf:li rdf:parseType="Resource"><mwg-rs:Area stArea:x="{place["x"]}" stArea:y="{place["y"]}" stArea:w="{2 * place["r"]:.5f}"'
        f' stArea:h="{2 * place["r"] * size[0] / size[1]:.5f}" stArea:unit="normalized"/><mwg-rs:Name>{escape(place["name"])}</mwg-rs:Name>'
        '<mwg-rs:Type>Face</mwg-rs:Type></rdf:li>'
        for place in edits.get("places", []) if 0 <= place["x"] <= 1 and 0 <= place["y"] <= 1)  # the rest was cut off
    if regions:
        regions = (f'<mwg-rs:Regions rdf:parseType="Resource"><mwg-rs:AppliedToDimensions stDim:w="{size[0]}" stDim:h="{size[1]}" stDim:unit="pixel"/>'
                   f"<mwg-rs:RegionList><rdf:Bag>{regions}</rdf:Bag></mwg-rs:RegionList></mwg-rs:Regions>")
    names = "".join(f"<rdf:li>{escape(name)}</rdf:li>" for name in people)
    return ('<?xpacket begin="\ufeff" id="W5M0MpCehiHzreSzNTczkc9d"?><x:xmpmeta xmlns:x="adobe:ns:meta/">'
            '<rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#"><rdf:Description rdf:about=""'
            ' xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:Iptc4xmpExt="http://iptc.org/std/Iptc4xmpExt/2008-02-29/"'
            ' xmlns:mwg-rs="http://www.metadataworkinggroup.com/schemas/regions/" xmlns:stArea="http://ns.adobe.com/xmp/sType/Area#"'
            ' xmlns:stDim="http://ns.adobe.com/xap/1.0/sType/Dimensions#">'
            f"<dc:subject><rdf:Bag>{names}</rdf:Bag></dc:subject>"
            f"<Iptc4xmpExt:PersonInImage><rdf:Bag>{names}</rdf:Bag></Iptc4xmpExt:PersonInImage>{regions}"
            '</rdf:Description></rdf:RDF></x:xmpmeta><?xpacket end="w"?>').encode()


def update_exif(result: Path, original: Path) -> None:
    """Write the dates, the caption and the names into a finished JPEG again; the picture itself is copied as it is."""
    data, start, kept = result.read_bytes(), 2, b""
    while data[start + 1] != 0xDA:  # up to the picture data, every block is FF, type, length, content
        end = start + 2 + int.from_bytes(data[start + 2:start + 4], "big")
        if not data.startswith((b"Exif\0\0", XMP), start + 4):
            kept += data[start:end]
        start = end
    with Image.open(io.BytesIO(data), formats=FORMATS) as picture:
        size = picture.size
    facts = b"".join(b"\xff\xe1" + (len(block) + 2).to_bytes(2, "big") + block
                     for block in (photo_exif(original).tobytes(), XMP + photo_xmp(original, size)) if block != XMP)
    temp = result.with_name(result.name + ".tmp")
    temp.write_bytes(data[:2] + facts + kept + data[start:])
    changed = result.stat().st_mtime_ns
    os.utime(temp, ns=(changed, changed))  # the picture is the same: its previews stay valid
    replace_file(temp, result)


def replace_file(temp: Path, target: Path) -> None:
    """Put a finished file in place in one step, so a crash can't leave half a file."""
    for attempt in range(20):
        try:
            return os.replace(temp, target)
        except PermissionError:  # Windows refuses while the target is being read, e.g. for a preview
            if attempt == 19:
                temp.unlink()
                raise
            time.sleep(0.1)


def info_in(picture: Image.Image) -> dict:
    """What was done to a finished photo by itself, see save_image; {} if it was made before 1.27.0."""
    try:
        info = json.loads(picture.info.get("comment", b""))
    except ValueError:
        return {}
    return info if isinstance(info, dict) else {}


def save_image(bgr: np.ndarray, path: Path, original: Path | None = None, info: dict | None = None) -> None:
    """original: the photo whose facts (dates, caption, names) the saved file should carry; info: what enhance() tells, kept as the JPEG's comment."""
    temp = path.with_name(path.name + ".tmp")
    Image.fromarray(cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)).save(
        temp, Image.registered_extensions()[path.suffix.lower()], quality=95, subsampling=0,
        **({"exif": photo_exif(original), "xmp": photo_xmp(original, bgr.shape[1::-1])} if original else {}), **({"comment": json.dumps(info)} if info else {}))
    replace_file(temp, path)


def result_stem(photo: Path) -> str:
    """Name of a photo's result: "a" for a.heic, but "a.heic" / "a.jpg" if both exist."""
    twins = any(photo.with_suffix(ext).exists()
                for ext in IMAGE_EXTENSIONS if ext != photo.suffix.lower())
    return photo.name if twins else photo.stem


def edits_path(photo: Path) -> Path:
    return photo.parent / "_edits" / (photo.name + ".json")


def load_edits(photo: Path) -> dict:
    """Manual choices for one photo; every key is optional, missing = automatic.

    corners: tl, tr, br, bl as 0..1 fractions; rotation: degrees clockwise; color: bool;
    erase: brush strokes [{r, points}] as fractions of the original (r: of its width);
    faces: strength of the face sharpening, 0..1; tone: [brightness, warmth, contrast], each -100..100;
    date: when the photo was taken, "1974", "1974-06" or "1974-06-15"; caption: text;
    people: names of who is in the photo; places: where they are, [{name, x, y, r}] as fractions of the finished photo (r: of its width); story: longer text, with line breaks;
    ready: the user needs nothing more done to it
    """
    path = edits_path(photo)
    if not path.exists():
        return {}
    try:
        edits = json.loads(path.read_text("utf-8"))
        # the date becomes the name of a folder in the ZIP
        if not isinstance(edits, dict) or not re.fullmatch(r"[0-9]{4}(-[0-9]{2}){0,2}", str(edits.get("date", "1900"))):
            raise ValueError
        return edits
    except ValueError:  # start again from automatic, but keep the damaged file for a look
        replace_file(path, path.with_suffix(".damaged"))
        return {}


def edits_of_result(stem: str, originals: Path) -> dict:
    """The edits of a result whose original was deleted; see result_stem for the two possible names."""
    for path in (originals / "_edits").glob("*.json"):
        if stem in (path.stem, Path(path.stem).stem):
            return load_edits(originals / path.stem)
    return {}


def save_edits(photo: Path, edits: dict) -> None:
    path = edits_path(photo)
    if not edits:
        path.unlink(missing_ok=True)
        return
    path.parent.mkdir(exist_ok=True)
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(edits), "utf-8")
    replace_file(temp, path)
